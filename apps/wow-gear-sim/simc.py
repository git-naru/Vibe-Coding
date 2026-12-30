"""SimulationCraft 실행: 프로필 작성, 1인·5인 시뮬레이션, 아이템 비교."""
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import uuid
from pathlib import Path

import gamedata as gd

HERE = Path(__file__).parent
PRECISION = {"fast": 0.4, "normal": 0.2, "high": 0.1}  # target_error(%)
TARGETS = (1, 5)


class SimError(Exception):
    pass


class Cancelled(Exception):
    pass


def find_simc(configured=""):
    """설정 → 환경 변수 → PATH → 앱 폴더 아래 simc 폴더 순서로 찾는다."""
    exe = "simc.exe" if os.name == "nt" else "simc"
    for given in (configured, os.environ.get("SIMC_PATH", "")):
        if given:
            path = Path(given.strip('" ')).expanduser()
            path = path / exe if path.is_dir() else path
            if path.is_file():
                return str(path.resolve())
    return shutil.which("simc") or next((str(p) for p in sorted(HERE.glob(f"simc*/**/{exe}")) if p.is_file()), "")


def simc_version(path):
    try:
        out = subprocess.run([path], capture_output=True, text=True, errors="replace", timeout=20).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""
    m = re.search(r"SimulationCraft (\S+) for World of Warcraft ([\d.]+)", out)
    return f"{m[1]} (와우 {m[2]})" if m else ""


# ---------- 프로필 작성 ----------
# 화면이나 붙여 넣은 문자열에서 온 값이 simc 옵션(파일 쓰기 등)으로 새지 않도록 형식을 모두 확인한다.

def _match(pattern, value, what):
    if not re.fullmatch(pattern, str(value)):
        raise SimError(f"잘못된 값: {what}")
    return str(value)


def _ids(values):
    return "/".join(str(int(v)) for v in values)


def item_line(slot, item):
    if slot not in gd.SLOTS:
        raise SimError("잘못된 칸")
    if not item:
        return f"{slot}="
    parts = [f"{slot}=", f"id={int(item['id'])}"]
    if item.get("bonus"):
        parts.append("bonus_id=" + _ids(item["bonus"]))
    # 전투정보실·Raider.IO·후보 아이템은 아이템 레벨을 알고 있으므로 그대로 고정한다
    if item.get("force_ilvl") and item.get("ilvl"):
        parts.append(f"ilevel={int(item['ilvl'])}")
    if item.get("gems"):
        parts.append("gem_id=" + _ids(item["gems"]))
    if item.get("enchant"):
        parts.append(f"enchant_id={int(item['enchant'])}")
    if item.get("crafted_stats"):
        parts.append("crafted_stats=" + _ids(item["crafted_stats"]))
    if item.get("redirect"):
        parts.append(f"redirected_base_stats={int(item['redirect'])}")
    if item.get("drop_level"):
        parts.append(f"drop_level={int(item['drop_level'])}")
    if item.get("stats"):
        parts.append("stats=" + _match(r"[\da-z_]+", item["stats"], "능력치"))
    return ",".join(parts)


def profile(char):
    spec_id = int(char["spec_id"])
    if spec_id not in gd.SPECS:
        raise SimError("알 수 없는 전문화")
    class_id, spec = gd.SPECS[spec_id][:2]
    lines = [
        f'{gd.CLASSES[class_id][0]}="gear_sim"',
        f"level={int(char.get('level') or 90)}",
        f"race={_match(r'[a-z_]+', char.get('race') or 'human', '종족')}",
        f"spec={spec}",
    ]
    if char.get("talents"):
        lines.append("talents=" + _match(r"[A-Za-z0-9+/]+", char["talents"], "특성 코드"))
    if char.get("omnium"):
        lines.append("omnium_talents=" + _match(r"[\w:/]+", char["omnium"], "omnium 룬"))
    lines += [item_line(slot, item) for slot, item in char["items"].items() if item]
    return "\n".join(lines)


def candidate_item(slot, spec_id, current, pick):
    """후보를 지금 칸에 낀 모습으로 만든다. 보석·마법부여는 지금 아이템 것을 옮긴다."""
    if pick.get("own"):  # 가방 아이템이나 지금 아이템의 강화: 자기 보너스를 유지
        item = {k: pick[k] for k in ("id", "bonus", "gems", "enchant", "crafted_stats", "redirect", "drop_level",
                                     "ilvl", "force_ilvl") if pick.get(k)}
    else:
        item = {"id": pick["id"], "ilvl": pick["ilvl"], "force_ilvl": True}
        if pick.get("crafted_stats"):
            item["crafted_stats"] = pick["crafted_stats"]
    same_kind = not current or gd.ITEMS.get(current["id"], [0] * 4)[3] == gd.ITEMS.get(int(pick["id"]), [0] * 4)[3]
    if current and not item.get("gems") and current.get("gems"):
        item["gems"] = current["gems"]
    if current and not item.get("enchant") and current.get("enchant") and same_kind:
        item["enchant"] = current["enchant"]
    return item, gd.clears_off_hand(int(pick["id"]), slot, spec_id)


def compare_lines(char, slot, picks):
    current = char["items"].get(slot)
    lines = []
    for n, pick in enumerate(picks):
        item, clears = candidate_item(slot, int(char["spec_id"]), current, pick)
        lines.append(f'profileset."c{n}"+={item_line(slot, item)}')
        if clears and char["items"].get("off_hand"):
            lines.append(f'profileset."c{n}"+=off_hand=')
    return "\n".join(lines)


# ---------- 실행 ----------

_run_lock = threading.Lock()  # simc는 CPU를 모두 쓰므로 한 번에 하나만
_PROGRESS = re.compile(r"Generating (Baseline|Profileset)[^\r]*? (\d+)/(\d+) \[([=>.]+)\]")


class Job:
    def __init__(self, simc, char, options, slot=None, picks=None):
        self.id = uuid.uuid4().hex
        self.simc, self.char, self.options, self.slot, self.picks = simc, char, options, slot, picks or []
        self.state, self.progress, self.error, self.result = "waiting", 0.0, "", None
        self._proc, self._cancel = None, False

    def cancel(self):
        self._cancel = True
        if self._proc and self._proc.poll() is None:
            self._proc.kill()

    def view(self):
        return {"id": self.id, "state": self.state, "progress": round(self.progress, 3), "error": self.error,
                "result": self.result}

    def run(self):
        with _run_lock:
            try:
                self.state = "running"
                runs = {t: self._simulate(t, i / len(TARGETS)) for i, t in enumerate(TARGETS)}
                self.result = self._collect(runs)
                self.state = "done"
            except Cancelled:
                self.state = "cancelled"
            except SimError as e:
                self.state, self.error = "error", str(e)
            except Exception as e:  # 화면이 끝없이 기다리지 않도록 상태를 남긴다
                self.state, self.error = "error", f"예상하지 못한 오류: {type(e).__name__}: {e}"
                raise

    def _simulate(self, targets, done):
        opts = self.options
        lines = [profile(self.char), f"desired_targets={targets}", "fight_style=Patchwerk",
                 f"max_time={max(60, min(900, int(opts.get('fight', 300))))}", "iterations=20000",
                 f"target_error={PRECISION.get(opts.get('precision'), 0.2)}",
                 f"optimal_raid={1 if opts.get('buffs', True) else 0}", f"threads={os.cpu_count() or 1}"]
        if self.picks:
            lines.append(compare_lines(self.char, self.slot, self.picks))
        with tempfile.TemporaryDirectory(prefix="wow-gear-sim-") as tmp:
            source, target = Path(tmp) / "in.simc", Path(tmp) / "out.json"
            source.write_text("\n".join(lines) + "\n", encoding="utf-8")
            if self._cancel:
                raise Cancelled
            self._proc = subprocess.Popen([self.simc, str(source), f"json2={target}"], cwd=tmp,
                                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            if self._cancel:
                self._proc.kill()
            tail = b""
            while chunk := self._proc.stdout.read1(65536):
                tail = (tail + chunk)[-20000:]
                self._track(tail.decode("utf-8", "replace"), done)
            code = self._proc.wait()
            if self._cancel:
                raise Cancelled
            if code or not target.exists():
                raise SimError(_explain(tail.decode("utf-8", "replace")))
            return json.loads(target.read_text(encoding="utf-8"))

    def _track(self, text, done):
        found = _PROGRESS.findall(text)
        if found:
            _, phase, total, bar = found[-1]
            part = (int(phase) - 1 + (bar.count("=") + bar.count(">")) / len(bar)) / int(total)
            self.progress = max(self.progress, min(1.0, done + part / len(TARGETS)))

    def _collect(self, runs):
        out = {"base": {}, "items": [{} for _ in self.picks]}
        for t, data in runs.items():
            sim = data["sim"]
            player = sim["players"][0]
            dps = player["collected_data"]["dps"]
            # 95% 신뢰 구간
            out["base"][t] = {"dps": dps["mean"], "error": dps.get("mean_std_dev", 0) * 1.96}
            for r in sim.get("profilesets", {}).get("results", []):
                out["items"][int(r["name"][1:])][t] = {"dps": r["mean"], "error": r["mean_error"]}
        player = runs[TARGETS[0]]["sim"]["players"][0]
        out["ilvl"] = {slot: g["ilevel"] for slot, g in player["gear"].items() if g.get("ilevel")}
        stats = player["collected_data"]["buffed_stats"]
        s = stats["stats"]
        out["stats"] = {
            "primary": max(stats["attribute"][k] for k in ("strength", "agility", "intellect")),
            "crit": s["spell_crit"] if s["spell_crit"] > s["attack_crit"] else s["attack_crit"],
            "haste": s["haste_pct"], "mastery": s["mastery_pct"], "vers": s["versatility_pct"]}
        return out


def _explain(output):
    if "No active players" in output:
        return "SimulationCraft가 이 전문화의 데미지 계산을 지원하지 않습니다."
    lines = [x.strip() for x in re.split(r"[\r\n]+", output) if x.strip()]
    errors = [x for x in lines if re.search(r"error|unable|invalid|not supported|cannot", x, re.I)
              and "DPS-Error" not in x and "target_error" not in x and "Error=" not in x]
    return "SimulationCraft 오류: " + (" / ".join(errors[-3:]) or " / ".join(lines[-2:]) or "출력 없음")[:600]
