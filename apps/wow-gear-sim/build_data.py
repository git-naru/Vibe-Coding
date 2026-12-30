"""SimulationCraft 소스에서 아이템·특성 데이터를 뽑아 data/ 에 저장한다.

사용법: python build_data.py <simc 소스 폴더> [--drops]
  git clone --depth 1 -b midnight https://github.com/simulationcraft/simc 로 받은 폴더를 준다.
  새 패치나 새 시즌이 나오면 다시 돌리고, 아래 SEASON_GROUPS·DROP_RANGES를 고친다.
  --drops를 붙이면 우두머리별 드롭을 와우헤드에서 다시 받는다(없으면 저장해 둔 data/drops.json을 쓴다).
"""
import gzip
import html
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

OUT = Path(__file__).parent / "data"

# 시즌 2 전리품 출처: (이름, 아이템 번호 구간, 우두머리). 클라이언트 데이터에는 드롭 위치가 없다.
# 새로 만든 던전은 아이템 번호가 이어져 있어 구간으로, 예전 던전은 data/drops.json의 우두머리로 고른다.
# 블리자드 API 키가 있으면 앱이 이 목록 대신 게임 내 모험 안내서를 읽는다.
SEASON_GROUPS = [
    ("맹독 심연", [(268196, 268266), (270160, 270175), (271092, 271093), (271874, 271878)], ()),
    ("해일결속 동굴", [], ("Nymrissa Wavecaller",)),
    ("키식스 해방", [(280617, 280617), (280799, 280799), (280835, 280835), (281029, 281239)], ("Kith'ix",)),
    ("Sporefall", [(268282, 268292)], ()),
    ("송곳니의 제단", [(273773, 273797), (275070, 275070)], ()),
    ("날로라크의 소굴", [(251143, 251156), (251158, 251160)], ("The Hoardmonger", "Sentinel of Winter", "Nalorakk")),
    ("왕들의 안식처", [], ("The Golden Serpent", "Mchimba the Embalmer", "Aka'ali the Conqueror", "King Dazar")),
    ("죽음의 골목", [(251124, 251142)], ("Kystia Manaheart", "Zaen Bladesorrow", "Xathuux the Annihilator")),
    ("루비 생명의 웅덩이", [(193748, 193756)], ("Melidrussa Chillworn", "Kokia Blazehoof")),
    ("세스랄리스 사원", [], ("Adderis", "Aspix", "Merektha", "Galvazzt", "Avatar of Sethraliss")),
    ("눈부신 골짜기", [(251180, 251200)], ("Lightwarden Ruia", "Meittik", "Ikuzz the Light Hunter", "Ziekket")),
    ("공허흉터 투기장", [(251218, 251233)], ("Taz'Rah", "Atroxus", "Charonus")),
    ("시즌 2 티어 세트", [(271434, 271567)], ()),
    ("제작", [(237828, 237850), (239648, 239656), (240949, 240950), (241139, 241140), (244569, 244614)], ()),
]
# 드롭 우두머리를 확인할 번호 구간: 시즌 아이템과, 이번 시즌에 돌아온 예전 던전
DROP_RANGES = [(158301, 158375), (158710, 158714), (159130, 159679), (193690, 193830), (239045, 239048),
               (250214, 250259), (251124, 251233), (252258, 252258), (268196, 268292), (270160, 270175),
               (271092, 271093), (271874, 271878), (273649, 273649), (273773, 273797), (275070, 275070),
               (280617, 281239)]
SEASON_PROFILES = "MID2"

EQUIP_TYPES = {1, 2, 3, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 20, 21, 22, 23, 26}
# item_mod_type → 주 능력치 비트(힘 1, 민첩 2, 지능 4)
PRIMARY = {4: 1, 3: 2, 5: 4, 71: 7, 72: 3, 73: 6, 74: 5}
SECONDARY = {32: "crit", 36: "haste", 49: "mastery", 40: "vers"}
STRING_ROW = re.compile(r'^  \{ "((?:[^"\\]|\\.)*)", (.*) \},$', re.M)


def in_range(item_id, ranges):
    return any(a <= item_id <= b for a, b in ranges)


def unescape(text):
    return text.replace('\\"', '"').replace("\\\\", "\\")


def read_bis(simc):
    """시즌 프로필에서 (전문화 → 쓰인 아이템 번호)를 모은다."""
    bis = {}
    for path in sorted((simc / "profiles" / SEASON_PROFILES).glob("*.simc")):
        text = path.read_text(encoding="utf-8")
        cls = re.search(r'^([a-z_]+)="', text, re.M).group(1).replace("_", "")
        spec = re.search(r"^spec=(\w+)", text, re.M).group(1)
        ids = {int(i) for i in re.findall(r"^\w+=[^#\n]*?,id=(\d+)", text, re.M)}
        bis.setdefault(f"{cls}/{spec}", set()).update(ids)
    return {k: sorted(v) for k, v in bis.items()}


def read_items(simc, wanted):
    src = (simc / "engine/dbc/generated/item_data.inc").read_text(encoding="utf-8")
    stats = [(int(a), int(b)) for a, b in re.findall(r"^  \{\s*(-?\d+),\s*(-?\d+), [-\d.]+f \},", src, re.M)]
    items = {}
    for name, rest in STRING_ROW.findall(src):
        f = [x.strip() for x in rest.split(",")]
        item_id, quality, inv, cls, sub = (int(f[k]) for k in (0, 8, 9, 10, 11))
        if cls not in (2, 4) or inv not in EQUIP_TYPES:
            continue
        # 오래된 던전도 쐐기에 다시 나오므로 100000번 이후 희귀·영웅은 모두 남긴다
        if item_id not in wanted and (item_id < 100000 or quality not in (3, 4)):
            continue
        ref = re.search(r"__item_stats_data\[(\d+)\]", f[16])
        own = stats[int(ref.group(1)):int(ref.group(1)) + int(f[17])] if ref else []
        if not own and item_id not in wanted:
            continue
        primary = 0
        for t, _ in own:
            primary |= PRIMARY.get(t, 0)
        second = [SECONDARY[t] for t, alloc in sorted(own, key=lambda s: -s[1]) if t in SECONDARY]
        items[item_id] = [unescape(name), quality, inv, cls, sub, primary, second, int(f[18], 16)]
    return items


def read_traits(simc):
    src = (simc / "engine/dbc/generated/trait_data.inc").read_text(encoding="utf-8")
    row = re.compile(r'^  \{ (.*?),\s*"((?:[^"\\]|\\.)*)", \{([^}]*)\}, \{([^}]*)\},\s*(\d+), (\d+) \},$', re.M)
    traits = {}
    for head, name, specs, starters, sub_tree, node_type in row.findall(src):
        h = [int(x) for x in head.split(",")]
        ids = lambda s: [int(x) for x in s.split(",") if int(x)]
        traits.setdefault(h[1], []).append(
            [h[0], h[2], h[3], h[4], h[7], h[10], h[11], h[12], unescape(name), ids(specs), ids(starters),
             int(sub_tree), int(node_type)])
    expected = int(re.search(r"trait_data_t, (\d+)> __trait_data_data", src).group(1))
    assert sum(map(len, traits.values())) == expected, "특성 행을 모두 읽지 못함"
    tail = src[src.index("__trait_sub_tree_data"):]
    names = {int(i): unescape(n) for i, n in re.findall(r'\{\s*(\d+),\s*"((?:[^"\\]|\\.)*)"', tail)}
    return {"fields": ["tree", "entry", "node", "max", "spell", "row", "col", "sel", "name", "specs", "starters",
                       "sub_tree", "type"], "classes": traits, "sub_trees": names}


def read_drops(items, refresh):
    """아이템 → [우두머리 영어 이름, 한국어 이름]. 와우헤드 툴팁에서 한 번 받아 data/drops.json에 둔다."""
    path = OUT / "drops.json"
    if not refresh:
        return {int(k): v for k, v in json.loads(path.read_text(encoding="utf-8")).items()}
    from sources import NotFound, http_json

    def one(item_id):
        names = []
        for locale in (0, 1):
            try:
                tip = http_json(f"https://nether.wowhead.com/tooltip/item/{item_id}?dataEnv=1&locale={locale}")
            except NotFound:
                return item_id, None
            m = re.search(r'whtt-droppedby">[^:<]*: ([^<]*)<', tip.get("tooltip", ""))
            if not m:
                return item_id, None
            names.append(html.unescape(m[1]))
        return item_id, names
    with ThreadPoolExecutor(8) as pool:
        found = pool.map(one, [i for i in sorted(items) if in_range(i, DROP_RANGES)])
        drops = {i: names for i, names in found if names}
    path.write_text(json.dumps(drops, ensure_ascii=False, indent=0) + "\n", encoding="utf-8")
    return drops


def dump(name, data):
    raw = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()
    path = OUT / name
    path.write_bytes(gzip.compress(raw, 9, mtime=0))
    print(f"{path.name}: {path.stat().st_size / 1024:.0f} KB")


def main():
    args = [a for a in sys.argv[1:] if a != "--drops"]
    if len(args) != 1:
        sys.exit(__doc__)
    simc = Path(args[0])
    version = re.search(r'CLIENT_DATA_WOW_VERSION "([\d.]+)"',
                        (simc / "engine/dbc/generated/client_data_version.inc").read_text()).group(1)
    bis = read_bis(simc)
    used = {i for ids in bis.values() for i in ids}
    wanted = used | {i for _, rs, _ in SEASON_GROUPS for a, b in rs for i in range(a, b + 1)}
    items = read_items(simc, wanted)
    OUT.mkdir(exist_ok=True)
    drops = read_drops(items, "--drops" in sys.argv)
    groups, taken = [], set()
    # 우두머리로 고르는 출처가 번호 구간보다 우선한다
    by_boss = {boss: label for label, _, bosses in SEASON_GROUPS for boss in bosses}
    for label, ranges, bosses in SEASON_GROUPS:
        # 능력치가 없는 것은 형상변환용이다(제작 아이템은 능력치를 고르기 전이라 비어 있음)
        ids = [i for i in sorted(items) if items[i][1] >= 3 and i not in taken
               and (items[i][5] or items[i][6] or label == "제작")
               and by_boss.get(drops.get(i, [""])[0], label if in_range(i, ranges) else None) == label]
        taken.update(ids)
        groups.append([label, [[i, drops[i][1]] if i in drops else i for i in ids]])
    groups.append(["추천 세팅에 쓰인 그 밖의 아이템", sorted(i for i in used - taken if i in items)])
    for label, ids in groups:
        print(f"{label}: {len(ids)}")
    dump("items.json.gz", {"version": version, "season": "한밤 시즌 2", "items": items, "groups": groups, "bis": bis})
    dump("traits.json.gz", read_traits(simc))


if __name__ == "__main__":
    main()
