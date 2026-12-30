"""아이템·전문화·특성 데이터와 착용 규칙."""
import gzip
import json
from pathlib import Path

DATA = Path(__file__).parent / "data"


def _load(name):
    with gzip.open(DATA / name, "rt", encoding="utf-8") as f:
        return json.load(f)


_items = _load("items.json.gz")
_traits = _load("traits.json.gz")
GAME_VERSION = _items["version"]
SEASON = _items["season"]
ITEMS = {int(k): v for k, v in _items["items"].items()}
GROUPS = _items["groups"]
BIS = {k: set(v) for k, v in _items["bis"].items()}
SUB_TREES = {int(k): v for k, v in _traits["sub_trees"].items()}

STR, AGI, INT = 1, 2, 4
SLOTS = ["head", "neck", "shoulders", "back", "chest", "wrists", "hands", "waist", "legs", "feet",
         "finger1", "finger2", "trinket1", "trinket2", "main_hand", "off_hand"]
SLOT_INV = {
    "head": {1}, "neck": {2}, "shoulders": {3}, "back": {16}, "chest": {5, 20}, "wrists": {9}, "hands": {10},
    "waist": {6}, "legs": {7}, "feet": {8}, "finger1": {11}, "finger2": {11}, "trinket1": {12}, "trinket2": {12},
}
PAIRS = {"finger1": "finger2", "finger2": "finger1", "trinket1": "trinket2", "trinket2": "trinket1"}
TWO_HAND_INV = {15, 17, 26}
WAND = 19

# 클래스 번호: (simc 이름, 한국어, 방어구 종류 1천 2가죽 3사슬 4판금)
CLASSES = {
    1: ("warrior", "전사", 4), 2: ("paladin", "성기사", 4), 3: ("hunter", "사냥꾼", 3), 4: ("rogue", "도적", 2),
    5: ("priest", "사제", 1), 6: ("deathknight", "죽음의 기사", 4), 7: ("shaman", "주술사", 3), 8: ("mage", "마법사", 1),
    9: ("warlock", "흑마법사", 1), 10: ("monk", "수도사", 2), 11: ("druid", "드루이드", 2),
    12: ("demonhunter", "악마사냥꾼", 2), 13: ("evoker", "기원사", 3),
}
# 무기 하위 종류: 0 도끼 1 양손도끼 2 활 3 총 4 둔기 5 양손둔기 6 장창 7 도검 8 양손도검 9 전투검 10 지팡이
#                13 장착무기 15 단검 18 석궁 19 마법봉
_TWO = {1, 5, 6, 8}
_ONE = {0, 4, 7}
_CASTER = {7, 15, 10, WAND}
# 전문화 번호: (클래스, simc 이름, 한국어, 주 능력치, 주장비 무기, 보조장비 종류, 역할)
SPECS = {
    71: (1, "arms", "무기", STR, _TWO, "", "dps"),
    72: (1, "fury", "분노", STR, _TWO | _ONE, "dual", "dps"),
    73: (1, "protection", "방어", STR, _ONE | {13, 15}, "shield", "tank"),
    65: (2, "holy", "신성", INT, _ONE, "shield holdable", "healer"),
    66: (2, "protection", "보호", STR, _ONE, "shield", "tank"),
    70: (2, "retribution", "징벌", STR, _TWO, "", "dps"),
    253: (3, "beast_mastery", "야수", AGI, {2, 3, 18}, "", "dps"),
    254: (3, "marksmanship", "사격", AGI, {2, 3, 18}, "", "dps"),
    255: (3, "survival", "생존", AGI, _TWO | _ONE | {10, 13, 15}, "dual", "dps"),
    259: (4, "assassination", "암살", AGI, {15}, "dual", "dps"),
    260: (4, "outlaw", "무법", AGI, _ONE | {13, 15}, "dual", "dps"),
    261: (4, "subtlety", "잠행", AGI, {15}, "dual", "dps"),
    256: (5, "discipline", "수양", INT, {4, 15, 10, WAND}, "holdable", "healer"),
    257: (5, "holy", "신성", INT, {4, 15, 10, WAND}, "holdable", "healer"),
    258: (5, "shadow", "암흑", INT, {4, 15, 10, WAND}, "holdable", "dps"),
    250: (6, "blood", "혈기", STR, _TWO, "", "tank"),
    251: (6, "frost", "냉기", STR, _TWO | _ONE, "dual", "dps"),
    252: (6, "unholy", "부정", STR, _TWO, "", "dps"),
    262: (7, "elemental", "정기", INT, {0, 4, 13, 15, 10}, "shield holdable", "dps"),
    263: (7, "enhancement", "고양", AGI, {0, 4, 13}, "dual", "dps"),
    264: (7, "restoration", "복원", INT, {0, 4, 13, 15, 10}, "shield holdable", "healer"),
    62: (8, "arcane", "비전", INT, _CASTER, "holdable", "dps"),
    63: (8, "fire", "화염", INT, _CASTER, "holdable", "dps"),
    64: (8, "frost", "냉기", INT, _CASTER, "holdable", "dps"),
    265: (9, "affliction", "고통", INT, _CASTER, "holdable", "dps"),
    266: (9, "demonology", "악마", INT, _CASTER, "holdable", "dps"),
    267: (9, "destruction", "파괴", INT, _CASTER, "holdable", "dps"),
    268: (10, "brewmaster", "양조", AGI, _ONE | {6, 10, 13}, "dual", "tank"),
    269: (10, "windwalker", "풍운", AGI, _ONE | {6, 10, 13}, "dual", "dps"),
    270: (10, "mistweaver", "운무", INT, _ONE | {6, 10, 13}, "holdable", "healer"),
    102: (11, "balance", "조화", INT, {4, 13, 15, 10}, "holdable", "dps"),
    103: (11, "feral", "야성", AGI, {5, 6, 10}, "", "dps"),
    104: (11, "guardian", "수호", AGI, {5, 6, 10}, "", "tank"),
    105: (11, "restoration", "회복", INT, {4, 13, 15, 10}, "holdable", "healer"),
    577: (12, "havoc", "파멸", AGI, {0, 7, 9, 13}, "dual", "dps"),
    581: (12, "vengeance", "복수", AGI, {0, 7, 9, 13}, "dual", "tank"),
    1480: (12, "devourer", "포식", INT, {0, 7, 9, 13, 15}, "dual", "dps"),
    1467: (13, "devastation", "황폐", INT, _ONE | {10, 13, 15}, "holdable", "dps"),
    1468: (13, "preservation", "보존", INT, _ONE | {10, 13, 15}, "holdable", "healer"),
    1473: (13, "augmentation", "증강", INT, _ONE | {10, 13, 15}, "holdable", "dps"),
}
SPEC_BY_NAME = {(CLASSES[s[0]][0], s[1]): k for k, s in SPECS.items()}

RACES = {
    1: "human", 2: "orc", 3: "dwarf", 4: "night_elf", 5: "undead", 6: "tauren", 7: "gnome", 8: "troll", 9: "goblin",
    10: "blood_elf", 11: "draenei", 22: "worgen", 24: "pandaren", 25: "pandaren_alliance", 26: "pandaren_horde",
    27: "nightborne", 28: "highmountain_tauren", 29: "void_elf", 30: "lightforged_draenei", 31: "zandalari_troll",
    32: "kul_tiran", 34: "dark_iron_dwarf", 35: "vulpera", 36: "maghar_orc", 37: "mechagnome",
    52: "dracthyr_alliance", 70: "dracthyr_horde", 84: "earthen_horde", 85: "earthen_alliance",
    86: "haranir_alliance", 91: "haranir_horde",
}

# 한밤 시즌 2 강화 등급별 아이템 레벨. SimulationCraft로 등급 보너스를 하나씩 적용해 읽은 값이다.
TRACKS = [
    {"name": "용사", "levels": [292, 295, 298, 302, 305, 308]},
    {"name": "영웅", "levels": [305, 308, 311, 315, 318, 321]},
    {"name": "신화", "levels": [318, 321, 324, 328, 331, 334]},
    {"name": "신화 공격대 막바지 우두머리", "levels": [344]},
]
CRAFTED_MAX = 331  # 시즌 프로필의 제작 아이템 최고 레벨
CRAFTED_GROUP = "제작"
TIER_GROUP = "시즌 2 티어 세트"
_crafted = set(next(ids for label, ids in GROUPS if label == CRAFTED_GROUP))

ARMOR_KO = {1: "천", 2: "가죽", 3: "사슬", 4: "판금", 6: "방패"}
WEAPON_KO = {0: "도끼", 1: "양손 도끼", 2: "활", 3: "총", 4: "둔기", 5: "양손 둔기", 6: "장창", 7: "도검", 8: "양손 도검",
             9: "전투검", 10: "지팡이", 13: "장착 무기", 15: "단검", 18: "석궁", 19: "마법봉"}


def is_two_hand(item_id):
    it = ITEMS.get(item_id)
    return bool(it and it[3] == 2 and it[2] in TWO_HAND_INV and it[4] != WAND)


def usable(item_id, slot, spec_id):
    """이 전문화가 이 칸에 착용해 데미지를 비교할 만한 아이템인지."""
    it = ITEMS.get(item_id)
    if not it or slot not in SLOTS:
        return False
    _, _, inv, cls, sub, primary, _, class_mask = it
    class_id, _, _, stat, weapons, off, _ = SPECS[spec_id]
    if not class_mask & (1 << (class_id - 1)):
        return False
    if primary and not primary & stat:
        return False
    if slot == "main_hand":
        return cls == 2 and sub in weapons and inv != 22
    if slot == "off_hand":
        if cls == 4:
            return (inv == 14 and "shield" in off) or (inv == 23 and "holdable" in off)
        if off != "dual" or sub not in weapons or inv == 21:
            return False
        return inv not in TWO_HAND_INV or spec_id == 72
    if inv not in SLOT_INV[slot]:
        return False
    return sub in (0, CLASSES[class_id][2]) or slot == "back"


def clears_off_hand(item_id, slot, spec_id):
    """주장비로 양손 무기를 들면 보조장비가 빠진다(분노 전사 제외)."""
    return slot == "main_hand" and is_two_hand(item_id) and spec_id != 72


def item_type(item_id):
    it = ITEMS[item_id]
    if it[3] == 2:
        return WEAPON_KO.get(it[4], "")
    if it[2] == 23:
        return "보조장비"
    return ARMOR_KO.get(it[4], "") if it[2] != 16 else ""


def describe(item_id, spec_id=None):
    it = ITEMS[item_id]
    out = {"id": item_id, "name": it[0], "quality": it[1], "type": item_type(item_id), "secondary": it[6],
           "crafted": item_id in _crafted}
    if spec_id:
        cls, spec = CLASSES[SPECS[spec_id][0]][0], SPECS[spec_id][1]
        out["bis"] = item_id in BIS.get(f"{cls}/{spec}", ())
    return out


def candidates(slot, spec_id, groups, equipped):
    """칸에 낄 수 있는 아이템 목록. groups: [[출처, [번호 또는 [번호, 우두머리]]]]"""
    pair = equipped.get(PAIRS.get(slot), {}).get("id")
    current = equipped.get(slot, {}).get("id")
    # 양손 무기를 든 채로는 보조장비를 낄 수 없다
    if slot == "off_hand" and clears_off_hand(equipped.get("main_hand", {}).get("id"), "main_hand", spec_id):
        return []
    seen, out = set(), []
    for label, ids in groups:
        for entry in ids:
            item_id, boss = entry if isinstance(entry, (list, tuple)) else (entry, "")
            if item_id in seen or item_id in (pair, current) or not usable(item_id, slot, spec_id):
                continue
            seen.add(item_id)
            out.append({**describe(item_id, spec_id), "group": label, "boss": boss,
                        "clears_off_hand": clears_off_hand(item_id, slot, spec_id)})
    return out


# ---------- 특성 ----------

_B64 = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
_TREES = {1: "class", 2: "spec", 3: "hero"}


def _entry(row):
    return dict(zip(_traits["fields"], row))


def decode_talents(code, spec_id):
    """특성 문자열(게임의 '특성 불러오기' 코드)을 노드별 투자 상태로 푼다."""
    bits = []
    for ch in code:
        value = _B64.index(ch)
        bits.extend(value >> i & 1 for i in range(6))
    pos = 0

    def take(n):
        nonlocal pos
        part = bits[pos:pos + n]
        pos += n
        return sum(b << i for i, b in enumerate(part))

    if len(bits) < 152 or take(8) != 2:
        raise ValueError("특성 코드 형식이 다릅니다")
    if take(16) != spec_id:
        raise ValueError("특성 코드의 전문화가 캐릭터와 다릅니다")
    take(128)
    nodes = {}
    for row in sorted(_traits["classes"][str(SPECS[spec_id][0])], key=lambda r: r[0]):
        e = _entry(row)
        nodes.setdefault(e["node"], []).append(e)
    picked, hero = {}, None
    for node_id in sorted(nodes):
        if not take(1):
            continue
        entries = nodes[node_id]
        tiered = entries[0]["type"] == 1
        rank = sum(e["max"] for e in entries) if tiered else entries[0]["max"]
        index = 0
        if not take(1):
            rank = 1
        else:
            if take(1):
                rank = take(6)
            if take(1):
                index = take(2)
        if index >= len(entries):
            raise ValueError("특성 코드가 이 패치의 특성표와 맞지 않습니다")
        picked[node_id] = (rank, index)
        if entries[0]["tree"] == 4 and spec_id in entries[index]["specs"]:
            hero = entries[index]["sub_tree"]
    return nodes, picked, hero


def talent_view(code, spec_id):
    """화면에 그릴 특성표: 직업·전문화·영웅 특성의 노드 위치와 투자한 점수."""
    nodes, picked, hero = decode_talents(code, spec_id)
    trees = {"class": [], "spec": [], "hero": []}
    for node_id, entries in nodes.items():
        first = entries[0]
        name = _TREES.get(first["tree"])
        if not name or first["row"] <= 0 or first["col"] <= 0:
            continue
        if name == "hero" and first["sub_tree"] != hero:
            continue
        if name != "hero" and first["specs"] and spec_id not in first["specs"]:
            continue
        rank, index = picked.get(node_id, (0, 0))
        trees[name].append({
            "node": node_id, "row": first["row"], "col": first["col"], "rank": rank,
            "max": sum(e["max"] for e in entries) if first["type"] == 1 else entries[index]["max"],
            "choice": first["type"] == 2, "spell": entries[index]["spell"], "name": entries[index]["name"],
            "granted": spec_id in first["starters"],
            "others": [e["name"] for i, e in enumerate(entries) if first["type"] == 2 and i != index],
        })
    for name, tree in trees.items():
        # 같은 자리에 노드가 겹치면(다른 전문화용·교체된 노드) 투자한 쪽만 남긴다
        spots = {}
        for n in sorted(tree, key=lambda n: n["rank"]):
            spots[n["row"], n["col"]] = n
        trees[name] = [spots[k] for k in sorted(spots)]
    return {"hero_name": SUB_TREES.get(hero, ""), **trees}
