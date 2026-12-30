"""캐릭터 정보 가져오기: 블리자드 API, Raider.IO, SimC 애드온 문자열."""
import base64
import hashlib
import json
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import gamedata as gd

CACHE = Path(__file__).parent / ".cache"
LOCALES = {"kr": "ko_KR", "us": "en_US", "eu": "en_GB", "tw": "zh_TW"}
DAY = 86400

KR_REALMS = {
    "아즈샤라": "azshara", "하이잘": "hyjal", "듀로탄": "durotan", "줄진": "zuljin", "불타는 군단": "burning-legion",
    "헬스크림": "hellscream", "노르간논": "norgannon", "굴단": "guldan", "달라란": "dalaran", "세나리우스": "cenarius",
    "스톰레이지": "stormrage", "와일드해머": "wildhammer", "렉사르": "rexxar", "데스윙": "deathwing",
    "말퓨리온": "malfurion", "가로나": "garona", "윈드러너": "windrunner", "알렉스트라자": "alexstrasza",
}


class SourceError(Exception):
    """화면에 그대로 보여줄 수 있는 오류."""


class NotFound(SourceError):
    pass


def realm_slug(realm):
    realm = realm.strip()
    for name, slug in KR_REALMS.items():
        if realm.replace(" ", "") == name.replace(" ", ""):
            return slug
    return re.sub(r"\s+", "-", realm.lower().replace("'", ""))


# ---------- HTTP ----------

def http_json(url, headers=None, data=None, timeout=15):
    req = urllib.request.Request(url, data=data, headers={"User-Agent": "wow-gear-sim", **(headers or {})})
    host = urllib.parse.urlsplit(url).hostname
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code in (400, 404):
            raise NotFound(f"{host}: 찾을 수 없음({e.code})") from e
        raise SourceError(f"{host} 응답 오류({e.code})") from e
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise SourceError(f"{host}에 연결하지 못했습니다: {getattr(e, 'reason', e)}") from e
    except ValueError as e:
        raise SourceError(f"{host} 응답을 읽지 못했습니다") from e


def cached(key, max_age, load):
    path = CACHE / (hashlib.sha1(key.encode()).hexdigest() + ".json")
    try:
        if time.time() - path.stat().st_mtime < max_age:
            return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    value = load()
    CACHE.mkdir(exist_ok=True)
    tmp = path.with_suffix(f".{threading.get_ident()}.tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)
    return value


# ---------- 블리자드 API ----------

class Blizzard:
    def __init__(self, client_id, client_secret):
        self._auth = base64.b64encode(f"{client_id}:{client_secret}".encode()).decode()
        self._token, self._expires = "", 0
        self._lock = threading.Lock()

    def token(self):
        with self._lock:
            if time.time() >= self._expires:
                try:
                    r = http_json("https://oauth.battle.net/token", {"Authorization": f"Basic {self._auth}"},
                                  b"grant_type=client_credentials")
                except SourceError as e:
                    if "(401)" in str(e):
                        raise SourceError("블리자드 API 키가 올바르지 않습니다. 설정에서 다시 확인하세요.") from e
                    raise
                self._token, self._expires = r["access_token"], time.time() + r["expires_in"] - 60
            return self._token

    def get(self, region, path, namespace, locale=None):
        query = urllib.parse.urlencode({"namespace": f"{namespace}-{region}", "locale": locale or LOCALES[region]})
        return http_json(f"https://{region}.api.blizzard.com{path}?{query}",
                         {"Authorization": f"Bearer {self.token()}"})


BLIZZARD_SLOTS = {
    "HEAD": "head", "NECK": "neck", "SHOULDER": "shoulders", "BACK": "back", "CHEST": "chest", "WRIST": "wrists",
    "HANDS": "hands", "WAIST": "waist", "LEGS": "legs", "FEET": "feet", "FINGER_1": "finger1", "FINGER_2": "finger2",
    "TRINKET_1": "trinket1", "TRINKET_2": "trinket2", "MAIN_HAND": "main_hand", "OFF_HAND": "off_hand",
}
# simc가 전투정보실 능력치를 읽는 방식(bcp_api.cpp)과 같다: 촉매로 바꾼 티어의 실제 능력치를 살리기 위함
BLIZZARD_STATS = {
    "AGILITY": "agi", "STRENGTH": "str", "INTELLECT": "int", "STAMINA": "sta", "CRIT_RATING": "crit",
    "HASTE_RATING": "haste", "MASTERY_RATING": "mastery", "VERSATILITY": "vers",
    "COMBAT_RATING_LIFESTEAL": "leech", "COMBAT_RATING_SPEED": "runspeed", "COMBAT_RATING_AVOIDANCE": "avoidance",
}
QUALITY = {"POOR": 0, "COMMON": 1, "UNCOMMON": 2, "RARE": 3, "EPIC": 4, "LEGENDARY": 5, "ARTIFACT": 6, "HEIRLOOM": 7}


def _blizzard_item(raw):
    item = {"id": raw["item"]["id"], "name": raw.get("name", ""), "ilvl": raw.get("level", {}).get("value", 0), "force_ilvl": True,
            "quality": QUALITY.get(raw.get("quality", {}).get("type"), 4), "bonus": raw.get("bonus_list", []),
            "gems": [s["item"]["id"] for s in raw.get("sockets", []) if s.get("item")],
            "crafted_stats": [s["id"] for s in raw.get("modified_crafting_stat", [])]}
    for ench in raw.get("enchantments", []):
        if ench.get("enchantment_slot", {}).get("id") == 0:
            item["enchant"] = ench["enchantment_id"]
    stats = [f"{s['value']}{BLIZZARD_STATS[s['type']['type']]}" for s in raw.get("stats", [])
             if not s.get("is_negated") and s.get("type", {}).get("type") in BLIZZARD_STATS]
    if stats:
        item["stats"] = "_".join(stats)
    return item


def blizzard_character(api, region, slug, name):
    base = f"/profile/wow/character/{urllib.parse.quote(slug)}/{urllib.parse.quote(name.lower())}"
    with ThreadPoolExecutor(4) as pool:
        profile, equipment, specs, media = [
            pool.submit(api.get, region, base + tail, "profile")
            for tail in ("", "/equipment", "/specializations", "/character-media")]
        profile = profile.result()
        equipment, specs = equipment.result(), specs.result()
        try:
            media = media.result()
        except SourceError:
            media = {}
    spec_id = profile.get("active_spec", {}).get("id")
    if spec_id not in gd.SPECS:
        raise SourceError("전문화를 선택하지 않은 캐릭터입니다")
    talents = ""
    for s in specs.get("specializations", []):
        if s["specialization"]["id"] == spec_id:
            for loadout in s.get("loadouts", []):
                if loadout.get("is_active"):
                    talents = loadout.get("talent_loadout_code", "")
    assets = {a["key"]: a["value"] for a in media.get("assets", [])}
    return {
        "source": "blizzard", "name": profile["name"], "realm": profile["realm"].get("name") or slug, "region": region,
        "level": profile["level"], "race": gd.RACES.get(profile["race"]["id"], "human"), "spec_id": spec_id,
        "talents": talents, "updated": profile.get("last_login_timestamp", 0) / 1000,
        "render": assets.get("main-raw") or assets.get("main") or "",
        "items": {BLIZZARD_SLOTS[raw["slot"]["type"]]: _blizzard_item(raw)
                  for raw in equipment.get("equipped_items", []) if raw["slot"]["type"] in BLIZZARD_SLOTS},
    }


def journal_groups(api, region):
    """모험 안내서의 '현재 시즌' 공격대·던전 전리품: [[인스턴스, [[아이템, 우두머리]]]]"""
    def load():
        tiers = api.get(region, "/data/wow/journal-expansion/index", "static")["tiers"]
        # 505 = '현재 시즌' 묶음. 없으면 가장 최근 확장팩을 쓴다.
        tier = 505 if any(t["id"] == 505 for t in tiers) else max(t["id"] for t in tiers)
        tier = api.get(region, f"/data/wow/journal-expansion/{tier}", "static")
        groups = []
        with ThreadPoolExecutor(12) as pool:
            places = list(pool.map(lambda i: api.get(region, f"/data/wow/journal-instance/{i['id']}", "static"),
                                   tier.get("raids", []) + tier.get("dungeons", [])))
            bosses = {(p["id"], b["id"]): pool.submit(api.get, region, f"/data/wow/journal-encounter/{b['id']}", "static")
                      for p in places for b in p.get("encounters", [])}
            for p in places:
                loot = []
                for b in p.get("encounters", []):
                    for drop in bosses[p["id"], b["id"]].result().get("items", []):
                        loot.append([drop["item"]["id"], b["name"]])
                groups.append([p["name"], loot])
        if not any(loot for _, loot in groups):
            raise SourceError("모험 안내서에 전리품이 없습니다")
        return groups
    groups = cached(f"journal/{region}", 3 * DAY, load)
    keep = [g for g in gd.GROUPS if g[0] in (gd.TIER_GROUP, gd.CRAFTED_GROUP)]
    return groups + keep


# ---------- Raider.IO ----------

RAIDERIO_SLOTS = {
    "head": "head", "neck": "neck", "shoulder": "shoulders", "back": "back", "chest": "chest", "wrist": "wrists",
    "hands": "hands", "waist": "waist", "legs": "legs", "feet": "feet", "finger1": "finger1", "finger2": "finger2",
    "trinket1": "trinket1", "trinket2": "trinket2", "mainhand": "main_hand", "offhand": "off_hand",
}


def _token(name):
    return re.sub(r"[^a-z]+", "_", name.lower().replace("'", "")).strip("_")


def raiderio_character(region, slug, name):
    query = urllib.parse.urlencode({"region": region, "realm": slug, "name": name, "fields": "gear,talents"})
    d = http_json(f"https://raider.io/api/v1/characters/profile?{query}")
    cls = _token(d["class"]).replace("_", "")
    spec_id = gd.SPEC_BY_NAME.get((cls, _token(d.get("active_spec_name") or "")))
    if not spec_id:
        raise SourceError("전문화를 알 수 없는 캐릭터입니다")
    items = {}
    for key, raw in d.get("gear", {}).get("items", {}).items():
        if key in RAIDERIO_SLOTS and raw.get("item_id"):
            item = {"id": raw["item_id"], "name": raw.get("name", ""), "ilvl": raw.get("item_level", 0), "force_ilvl": True,
                    "quality": raw.get("item_quality", 4), "icon": raw.get("icon", ""),
                    "bonus": raw.get("bonuses") or [], "gems": raw.get("gems") or [], "crafted_stats": []}
            if raw.get("enchant"):
                item["enchant"] = raw["enchant"]
            items[RAIDERIO_SLOTS[key]] = item
    if not items:
        raise SourceError("Raider.IO에 장비 정보가 없습니다")
    updated = 0
    try:
        updated = time.mktime(time.strptime(d["last_crawled_at"][:19], "%Y-%m-%dT%H:%M:%S")) - time.timezone
    except (KeyError, TypeError, ValueError):
        pass
    thumb = (d.get("thumbnail_url") or "").split("?")[0]
    return {
        "source": "raiderio", "name": d["name"], "region": region, "level": 90,
        "realm": next((ko for ko, en in KR_REALMS.items() if region == "kr" and en == slug), d.get("realm", slug)),
        "race": _token(d.get("race", "human")), "spec_id": spec_id,
        "talents": (d.get("talentLoadout") or {}).get("loadout_text", ""), "updated": updated,
        "render": re.sub(r"-(avatar|inset)\.jpg$", "-main-raw.png", thumb), "items": items,
    }


def lookup(api, region, realm, name):
    """캐릭터 조회. 블리자드 키가 있으면 공식 API, 없으면 Raider.IO."""
    if region not in LOCALES:
        raise SourceError("지원하지 않는 지역입니다")
    slug, name = realm_slug(realm), name.strip()
    if not slug or not name:
        raise SourceError("서버와 캐릭터 이름을 입력하세요")
    try:
        return blizzard_character(api, region, slug, name) if api else raiderio_character(region, slug, name)
    except NotFound as e:
        raise NotFound(f"'{realm}' 서버에서 '{name}' 캐릭터를 찾지 못했습니다. 서버와 이름을 확인하세요.") from e


# ---------- SimC 애드온 문자열 ----------

_SLOT_ALIAS = {"shoulder": "shoulders", "wrist": "wrists", "ring1": "finger1", "ring2": "finger2"}
_CLASS_ALIAS = {"death_knight": "deathknight", "demon_hunter": "demonhunter"}


def _ints(text):
    return [int(x) for x in re.split(r"[/:]", text or "") if x.isdigit()]


def _parse_item(value, label):
    opts = dict(p.split("=", 1) for p in value.split(",") if "=" in p)
    if not opts.get("id", "").isdigit():
        return None
    item = {"id": int(opts["id"]), "name": "", "ilvl": 0, "quality": 4, "bonus": _ints(opts.get("bonus_id")),
            "gems": _ints(opts.get("gem_id")), "crafted_stats": _ints(opts.get("crafted_stats"))}
    if _ints(opts.get("enchant_id")):
        item["enchant"] = _ints(opts["enchant_id"])[0]
    for src, dst in (("redirected_base_stats", "redirect"), ("ilevel", "ilvl"), ("drop_level", "drop_level")):
        if opts.get(src, "").isdigit():
            item[dst] = int(opts[src])
    if opts.get("ilevel", "").isdigit():
        item["force_ilvl"] = True
    m = re.fullmatch(r"(.+?) \((\d+)\)", label)
    if m:
        item["name"], item["ilvl"] = m[1], int(m[2])
    known = gd.ITEMS.get(item["id"])
    if known:
        item["name"], item["quality"] = item["name"] or known[0], known[1]
    return item


def parse_simc(text):
    """애드온의 /simc 출력. 가방 아이템은 주석 줄에 들어 있어 후보로 따로 모은다."""
    char = {"source": "simc", "name": "", "realm": "", "region": "kr", "level": 90, "race": "human", "talents": "",
            "updated": 0, "render": "", "items": {}, "bags": []}
    cls = spec = label = ""
    classes = {c[0] for c in gd.CLASSES.values()}
    for line in text.splitlines():
        line = line.strip()
        comment = line.startswith("#")
        body = line.lstrip("# ").strip()
        key, sep, value = body.partition("=")
        key, value = key.strip().lower(), value.strip()
        slot = _SLOT_ALIAS.get(key, key)
        if sep and slot in gd.SLOTS:
            item = _parse_item(value, label)
            if item and comment:
                char["bags"].append({**item, "slot": slot})
            elif item:
                char["items"][slot] = item
            label = ""
        elif comment:
            label = body
        elif sep and _CLASS_ALIAS.get(key, key) in classes:
            cls, char["name"] = _CLASS_ALIAS.get(key, key), value.strip('"')
        elif key == "spec":
            spec = value.lower()
        elif key == "level" and value.isdigit():
            char["level"] = int(value)
        elif key == "server":
            char["realm"] = value
        elif key in ("race", "region", "talents"):
            char[key] = value if key == "talents" else value.lower()
        elif key == "omnium_talents":
            char["omnium"] = value
    if not cls or not char["items"]:
        raise SourceError("SimC 문자열이 아닙니다. 게임에서 /simc 를 입력해 나온 내용을 모두 붙여 넣으세요.")
    char["spec_id"] = gd.SPEC_BY_NAME.get((cls, spec))
    if not char["spec_id"]:
        raise SourceError(f"알 수 없는 전문화입니다: {cls} {spec}")
    return char


# ---------- 이름과 아이콘 ----------

ICON_URL = "https://render.worldofwarcraft.com/us/icons/56/{}.jpg"


def _name_icon(api, region, kind, ident):
    if api:
        def load():
            name = api.get(region, f"/data/wow/{kind}/{ident}", "static").get("name", "")
            assets = api.get(region, f"/data/wow/media/{kind}/{ident}", "static").get("assets", [])
            return {"name": name, "icon": next((a["value"] for a in assets if a["key"] == "icon"), "")}
    else:
        def load():
            d = http_json(f"https://nether.wowhead.com/tooltip/{kind}/{ident}?dataEnv=1&locale={1 if region == 'kr' else 0}")
            return {"name": d.get("name", ""), "icon": ICON_URL.format(d["icon"].lower()) if d.get("icon") else ""}
    try:
        return cached(f"{'blizzard' if api else 'wowhead'}/{region}/{kind}/{ident}", 30 * DAY, load)
    except NotFound:
        return {"name": "", "icon": ""}


def names_icons(api, region, items, spells):
    """여러 아이템·주문의 현지 이름과 아이콘 주소. 못 가져온 것은 빼고 돌려준다."""
    jobs = [("item", i) for i in items] + [("spell", i) for i in spells]
    out = {"item": {}, "spell": {}}
    failed = threading.Event()

    def one(job):
        if failed.is_set():
            return None
        try:
            return _name_icon(api, region, *job)
        except SourceError:
            failed.set()  # 연결이 안 되면 나머지도 기다리지 않는다
            return None
    with ThreadPoolExecutor(12) as pool:
        for (kind, ident), found in zip(jobs, pool.map(one, jobs)):
            if found:
                out[kind][ident] = found
    return {**out, "failed": failed.is_set()}
