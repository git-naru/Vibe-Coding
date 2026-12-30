"""와우 장비 데미지 비교 — 로컬 웹 서버. 파이썬 표준 라이브러리만 쓴다.

실행: python server.py [--port 8714] [--no-browser]
"""
import argparse
import json
import os
import re
import sys
import threading
import traceback
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import gamedata as gd
import simc
import sources

HERE = Path(__file__).parent
CONFIG = Path(os.environ.get("WOW_GEAR_SIM_CONFIG", HERE / "config.json"))
MAX_BODY = 1_000_000
MAX_PICKS = 60


class State:
    def __init__(self):
        self.config = {}
        try:
            self.config = json.loads(CONFIG.read_text(encoding="utf-8"))
        except FileNotFoundError:
            pass
        except ValueError:
            print(f"설정 파일을 읽지 못했습니다: {CONFIG}", file=sys.stderr)
        self.jobs = {}
        self.apply()

    def apply(self):
        cid = os.environ.get("BLIZZARD_CLIENT_ID") or self.config.get("blizzard_client_id")
        secret = os.environ.get("BLIZZARD_CLIENT_SECRET") or self.config.get("blizzard_client_secret")
        self.api = sources.Blizzard(cid, secret) if cid and secret else None
        self.simc = simc.find_simc(self.config.get("simc_path", ""))
        self.version = simc.simc_version(self.simc) if self.simc else ""

    def save(self, new):
        for key in ("blizzard_client_id", "blizzard_client_secret", "simc_path"):
            if new.get(key):  # 빈 칸은 그대로 둔다는 뜻
                self.config[key] = str(new[key]).strip()
        if new.get("forget_blizzard"):
            self.config.pop("blizzard_client_id", None)
            self.config.pop("blizzard_client_secret", None)
        CONFIG.write_text(json.dumps(self.config, ensure_ascii=False, indent=2), encoding="utf-8")
        CONFIG.chmod(0o600)
        self.apply()

    def status(self):
        return {"simc": self.version, "simc_path": self.config.get("simc_path", ""), "blizzard": bool(self.api),
                "game_version": gd.GAME_VERSION, "season": gd.SEASON, "tracks": gd.TRACKS,
                "crafted_max": gd.CRAFTED_MAX, "realms": list(sources.KR_REALMS)}


STATE = None


def present(char):
    """조회한 캐릭터에 화면용 정보(직업 이름, 특성표)를 붙인다."""
    class_id, _, spec_ko, _, _, _, role = gd.SPECS[char["spec_id"]]
    char.update(class_id=class_id, class_name=gd.CLASSES[class_id][1], spec_name=spec_ko, role=role)
    char["talent_view"], char["talent_error"] = None, ""
    try:
        if char["talents"]:
            char["talent_view"] = gd.talent_view(char["talents"], char["spec_id"])
        else:
            char["talent_error"] = "특성 정보가 없습니다"
    except ValueError as e:
        char["talent_error"] = str(e)
    for item in [*char["items"].values(), *char.get("bags", [])]:
        if item["id"] in gd.ITEMS:
            item.update({k: v for k, v in gd.describe(item["id"]).items() if k in ("type", "secondary")})
    return char


# ---------- API ----------

def api_character(q):
    return present(sources.lookup(STATE.api, q.get("region", "kr"), q.get("realm", ""), q.get("name", "")))


def api_import(body):
    char = sources.parse_simc(body.get("text", ""))
    if char["realm"] and char["name"]:
        try:  # 외형 그림만 덤으로 가져온다. 안 되면 그림 없이 진행
            char["render"] = sources.lookup(STATE.api, char["region"], char["realm"], char["name"])["render"]
        except sources.SourceError:
            pass
    return present(char)


def api_sample(_):
    char = sources.parse_simc((HERE / "data" / "sample.simc").read_text(encoding="utf-8"))
    return present({**char, "source": "sample", "name": "예시 전사", "realm": "가상 캐릭터"})


def api_candidates(body):
    char, slot, note = body["char"], body["slot"], ""
    spec_id = int(char["spec_id"])
    if spec_id not in gd.SPECS or slot not in gd.SLOTS:
        raise sources.SourceError("잘못된 요청")
    groups = gd.GROUPS
    if STATE.api:
        try:
            groups = sources.journal_groups(STATE.api, char.get("region", "kr"))
        except sources.SourceError as e:
            note = f"모험 안내서를 읽지 못해 내장 목록을 씁니다({e})"
    return {"items": gd.candidates(slot, spec_id, groups, char["items"]), "note": note,
            "journal": groups is not gd.GROUPS}


def api_names(body):
    ids = lambda key: list(dict.fromkeys(int(i) for i in body.get(key, []) if int(i) > 0))[:400]
    region = body.get("region") if body.get("region") in sources.LOCALES else "kr"
    return sources.names_icons(STATE.api, region, ids("items"), ids("spells"))


def api_sim(body):
    if not STATE.version:
        raise sources.SourceError("SimulationCraft를 찾지 못했습니다. 설정에서 실행 파일 위치를 지정하세요.")
    char, slot, picks = body["char"], body.get("slot"), body.get("picks") or []
    if len(picks) > MAX_PICKS:
        raise sources.SourceError(f"한 번에 {MAX_PICKS}개까지 비교할 수 있습니다")
    simc.profile(char)  # 형식 오류는 바로 알린다
    simc.compare_lines(char, slot, picks)
    job = simc.Job(STATE.simc, char, body.get("options") or {}, slot, picks)
    for old in list(STATE.jobs)[:-20]:
        if STATE.jobs[old].state not in ("waiting", "running"):
            del STATE.jobs[old]
    STATE.jobs[job.id] = job
    threading.Thread(target=job.run, daemon=True).start()
    return job.view()


def api_settings(body):
    STATE.save(body)
    if body.get("blizzard_client_secret") and STATE.api:
        STATE.api.token()  # 키가 틀리면 여기서 알린다
    return STATE.status()


GET = {"/api/status": lambda q: STATE.status(), "/api/character": api_character, "/api/sample": api_sample}
POST = {"/api/import": api_import, "/api/candidates": api_candidates, "/api/names": api_names, "/api/sim": api_sim,
        "/api/settings": api_settings}


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def send(self, code, body, ctype="application/json; charset=utf-8"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def reply(self, code, data):
        self.send(code, json.dumps(data, ensure_ascii=False).encode())

    def local(self):
        """다른 웹사이트가 이 서버를 부르지 못하게, 내 컴퓨터 주소로 온 요청만 받는다."""
        host = re.sub(r":\d+$", "", self.headers.get("Host", ""))
        origin = self.headers.get("Origin")
        return host in ("localhost", "127.0.0.1", "[::1]") and \
            (not origin or urlsplit(origin).netloc == self.headers.get("Host"))

    def call(self, func, arg):
        try:
            self.reply(200, func(arg))
        except (sources.SourceError, simc.SimError) as e:
            self.reply(400, {"error": str(e)})
        except (KeyError, TypeError, ValueError, AttributeError) as e:
            traceback.print_exc()
            self.reply(400, {"error": f"처리하지 못한 데이터입니다({type(e).__name__}: {e})"})

    def do_GET(self):
        if not self.local():
            return self.reply(403, {"error": "로컬 주소로만 접속할 수 있습니다"})
        url = urlsplit(self.path)
        if url.path in GET:
            return self.call(GET[url.path], {k: v[0] for k, v in parse_qs(url.query).items()})
        if url.path.startswith("/api/job/"):
            job = STATE.jobs.get(url.path.rsplit("/", 1)[1])
            return self.reply(200, job.view()) if job else self.reply(404, {"error": "없는 작업"})
        types = {".html": "text/html", ".css": "text/css", ".js": "text/javascript"}
        name = "index.html" if url.path == "/" else url.path.lstrip("/")
        path = HERE / "static" / name
        if re.fullmatch(r"[\w-]+\.\w+", name) and path.suffix in types and path.is_file():
            return self.send(200, path.read_bytes(), types[path.suffix] + "; charset=utf-8")
        self.reply(404, {"error": "없는 주소"})

    def do_POST(self):
        size = int(self.headers.get("Content-Length") or 0)
        if not self.local() or size > MAX_BODY or "application/json" not in self.headers.get("Content-Type", ""):
            self.close_connection = True
            return self.reply(403, {"error": "받을 수 없는 요청"})
        try:
            body = json.loads(self.rfile.read(size) or b"{}")
        except ValueError:
            return self.reply(400, {"error": "JSON 형식 오류"})
        cancel = re.fullmatch(r"/api/job/(\w+)/cancel", self.path)
        if cancel:
            job = STATE.jobs.get(cancel[1])
            if job:
                job.cancel()
            return self.reply(200, {})
        if self.path in POST:
            return self.call(POST[self.path], body)
        self.reply(404, {"error": "없는 주소"})


def main():
    global STATE
    sys.stdout.reconfigure(errors="replace")  # 한국어 윈도우 콘솔에서 글자 때문에 멈추지 않게
    ap = argparse.ArgumentParser(description="와우 장비 데미지 비교")
    ap.add_argument("--port", type=int, default=8714)
    ap.add_argument("--host", default="127.0.0.1", help="도커에서는 0.0.0.0")
    ap.add_argument("--no-browser", action="store_true")
    args = ap.parse_args()
    STATE = State()
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    address = f"http://localhost:{args.port}"
    print(f"열린 주소: {address}")
    print(f"SimulationCraft: {STATE.version or '찾지 못함 — 화면의 설정에서 위치를 지정하세요'}")
    if not args.no_browser:
        webbrowser.open(address)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        for job in STATE.jobs.values():
            job.cancel()


if __name__ == "__main__":
    main()
