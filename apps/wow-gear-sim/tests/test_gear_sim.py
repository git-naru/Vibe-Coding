"""네트워크 없이 도는 테스트. SIMC_PATH가 있으면 실제 시뮬레이션도 한 번 돌린다."""
import json
import os
import sys
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

APP = Path(__file__).parents[1]
sys.path.insert(0, str(APP))
import gamedata as gd  # noqa: E402
import server  # noqa: E402
import simc  # noqa: E402
import sources  # noqa: E402

FURY = 72


@pytest.fixture
def sample():
    return sources.parse_simc((APP / "data/sample.simc").read_text(encoding="utf-8"))


# ---------- 데이터와 착용 규칙 ----------

def test_recommended_items_are_usable():
    """시즌 추천 프로필의 아이템은 그 전문화가 어느 칸엔가 낄 수 있어야 한다."""
    assert len(gd.BIS) > 25
    for key, ids in gd.BIS.items():
        spec = gd.SPEC_BY_NAME[tuple(key.split("/"))]
        bad = [i for i in ids if not any(gd.usable(i, s, spec) for s in gd.SLOTS)]
        assert not bad, (key, bad)


def test_every_spec_has_candidates():
    for spec in gd.SPECS:
        for slot in gd.SLOTS[:-1]:
            assert gd.candidates(slot, spec, gd.GROUPS, {}), (spec, slot)


def test_wrong_gear_is_rejected():
    plate, two_hand_axe = 271456, 268213
    assert gd.usable(plate, "head", FURY) and not gd.usable(plate, "head", 63)  # 마법사는 판금 불가
    assert not gd.usable(plate, "chest", FURY)
    assert gd.usable(two_hand_axe, "off_hand", FURY)  # 티탄의 손아귀
    assert not gd.usable(two_hand_axe, "off_hand", 71)


def test_candidates_skip_equipped_pair_and_blocked_off_hand():
    ring = 268249
    ids = lambda eq: {c["id"] for c in gd.candidates("finger1", FURY, gd.GROUPS, eq)}
    assert ring in ids({}) and ring not in ids({"finger2": {"id": ring}}) and ring not in ids({"finger1": {"id": ring}})
    staff = {"main_hand": {"id": 268205}}
    assert gd.is_two_hand(268205) and gd.candidates("off_hand", 63, gd.GROUPS, staff) == []


# ---------- 특성 ----------

def test_talent_points(sample):
    view = gd.talent_view(sample["talents"], sample["spec_id"])
    points = {t: sum(n["rank"] for n in view[t] if not n["granted"]) for t in ("class", "spec", "hero")}
    assert points == {"class": 34, "spec": 34, "hero": 13} and view["hero_name"] == "Slayer"
    with pytest.raises(ValueError):
        gd.talent_view(sample["talents"], 71)


# ---------- 캐릭터 읽기 ----------

def test_simc_string_with_bags():
    char = sources.parse_simc('''# 시험 - Fury
demonhunter="시험용"
level=90
race=night_elf
region=kr
server=azshara
spec=devourer
talents=ABC+/1
# Vile Alchemist's Band (321)
finger1=,id=268249,enchant_id=7967,gem_id=1/2,bonus_id=10/20
### Gear from Bags
# Apex Brute's Claw Ring (308)
# finger1=,id=268252,bonus_id=30
''')
    assert (char["name"], char["realm"], char["spec_id"]) == ("시험용", "azshara", 1480)
    ring = char["items"]["finger1"]
    assert (ring["ilvl"], ring["gems"], ring["bonus"], ring["enchant"]) == (321, [1, 2], [10, 20], 7967)
    assert [(b["id"], b["ilvl"], b["slot"]) for b in char["bags"]] == [(268252, 308, "finger1")]
    with pytest.raises(sources.SourceError):
        sources.parse_simc("아무 글")


def test_blizzard_character():
    stat = lambda kind, value, **kw: {"type": {"type": kind}, "value": value, **kw}
    replies = {
        "": {"name": "시험용", "level": 90, "race": {"id": 4}, "active_spec": {"id": 72},
             "realm": {"name": "아즈샤라"}, "last_login_timestamp": 5000},
        "/equipment": {"equipped_items": [
            {"slot": {"type": "WAIST"}, "item": {"id": 268259}, "name": "허리띠", "level": {"value": 334},
             "quality": {"type": "EPIC"}, "bonus_list": [1, 2], "sockets": [{"item": {"id": 9}}, {}],
             "enchantments": [{"enchantment_id": 77, "enchantment_slot": {"id": 0}},
                              {"enchantment_id": 88, "enchantment_slot": {"id": 6}}],
             "stats": [stat("STRENGTH", 155), stat("INTELLECT", 155, is_negated=True), stat("CRIT_RATING", 110)]},
            {"slot": {"type": "TABARD"}, "item": {"id": 1}}]},
        "/specializations": {"specializations": [{"specialization": {"id": 72}, "loadouts": [
            {"is_active": False, "talent_loadout_code": "X"}, {"is_active": True, "talent_loadout_code": "Y"}]}]},
        "/character-media": {"assets": [{"key": "main-raw", "value": "https://render.worldofwarcraft.com/a.png"}]},
    }

    class Api:
        def get(self, region, path, namespace, locale=None):
            base, _, tail = path.partition("/azshara/")
            assert base == "/profile/wow/character" and namespace == "profile"
            return replies["/" + tail.split("/")[1] if "/" in tail else ""]
    char = sources.lookup(Api(), "kr", "아즈샤라", "시험용")
    assert (char["spec_id"], char["race"], char["talents"]) == (72, "night_elf", "Y") and char["render"]
    assert list(char["items"]) == ["waist"]
    assert simc.item_line("waist", char["items"]["waist"]) == \
        "waist=,id=268259,bonus_id=1/2,ilevel=334,gem_id=9,enchant_id=77,stats=155str_110crit"


def test_raiderio_character(monkeypatch):
    seen = []
    monkeypatch.setattr(sources, "http_json", lambda url, *a: seen.append(url) or {
        "name": "시험용", "race": "Night Elf", "class": "Death Knight", "active_spec_name": "Frost", "realm": "Zul'jin",
        "last_crawled_at": "2026-12-29T01:38:30.000Z", "talentLoadout": {"loadout_text": "Z"},
        "thumbnail_url": "https://render.worldofwarcraft.com/kr/character/x/1/2-avatar.jpg?alt=/a.jpg",
        "gear": {"items": {"mainhand": {"item_id": 268209, "item_level": 344, "item_quality": 4, "name": "A",
                                        "icon": "i", "bonuses": [3], "gems": [], "enchant": 5}, "shirt": {"item_id": 6}}}})
    char = sources.lookup(None, "kr", "줄진", "시험용")
    assert "realm=zuljin" in seen[0] and char["realm"] == "줄진"
    assert char["spec_id"] == 251 and char["render"].endswith("/2-main-raw.png")
    assert simc.item_line("main_hand", char["items"]["main_hand"]) == \
        "main_hand=,id=268209,bonus_id=3,ilevel=344,enchant_id=5"


def test_missing_character_message(monkeypatch):
    def missing(*a):
        raise sources.NotFound("raider.io: 400")
    monkeypatch.setattr(sources, "http_json", missing)
    with pytest.raises(sources.NotFound, match="찾지 못했습니다"):
        sources.lookup(None, "kr", "아즈샤라", "없는이름")


# ---------- 시뮬레이션 입력 ----------

def test_profile_blocks_option_injection(sample):
    assert "\nspec=fury\n" in simc.profile(sample)
    for key, value in (("race", "orc\nhtml=/tmp/x"), ("talents", "A\noutput=x"), ("omnium", "1:1\njson2=x")):
        with pytest.raises(simc.SimError):
            simc.profile({**sample, key: value})
    bad = {**sample, "items": {"head": {"id": 1, "stats": "5str\nhtml=x"}}}
    with pytest.raises(simc.SimError):
        simc.profile(bad)
    with pytest.raises(ValueError):
        simc.profile({**sample, "items": {"head": {"id": "1,ilevel=999"}}})


def test_compare_moves_gems_and_clears_off_hand():
    char = {"spec_id": 63, "items": {"main_hand": {"id": 271092, "gems": [7], "enchant": 8}, "off_hand": {"id": 268197}}}
    lines = simc.compare_lines(char, "main_hand", [{"id": 268205, "ilvl": 334}, {"id": 268211, "ilvl": 334}])
    assert lines.splitlines() == [
        'profileset."c0"+=main_hand=,id=268205,ilevel=334,gem_id=7,enchant_id=8', 'profileset."c0"+=off_hand=',
        'profileset."c1"+=main_hand=,id=268211,ilevel=334,gem_id=7,enchant_id=8']


def test_progress():
    job = simc.Job("", {}, {})
    job._track("Generating Baseline: 1/4 [====>.....] 5/10 \rGenerating Profileset: c1 3/4 [====>.....] 5/10 1.0", 0.5)
    assert job.progress == pytest.approx(0.5 + (2.5 / 4) / 2)


# ---------- 서버 ----------

@pytest.fixture
def address(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "CONFIG", tmp_path / "config.json")
    monkeypatch.setattr(server, "STATE", server.State())
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_port}"
    httpd.shutdown()


def call(url, body=None, **headers):
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(url, data, {"Content-Type": "application/json", **headers})
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def test_server(address):
    assert b"<!DOCTYPE html>" in call(address + "/")[1]
    code, body = call(address + "/api/sample")
    char = json.loads(body)
    assert code == 200 and char["class_name"] == "전사" and char["talent_view"]["spec"]
    code, body = call(address + "/api/candidates", {"char": char, "slot": "waist"})
    assert code == 200 and len(json.loads(body)["items"]) > 3
    assert call(address + "/../server.py")[0] == 404 and call(address + "/config.json")[0] == 404


def test_server_rejects_other_sites(address):
    assert call(address + "/api/status", Host="evil.example")[0] == 403
    assert call(address + "/api/settings", {}, Origin="https://evil.example")[0] == 403
    assert call(address + "/api/settings", {}, **{"Content-Type": "text/plain"})[0] == 403


def test_settings_never_return_secret(address):
    body = call(address + "/api/settings", {"blizzard_client_id": "abc", "simc_path": "/none"})[1]
    assert b"abc" not in body and json.loads(body)["blizzard"] is False


@pytest.mark.skipif(not os.environ.get("SIMC_PATH"), reason="SIMC_PATH 없음")
def test_real_simulation(sample):
    picks = [{"id": 270173, "ilvl": 200}, {"id": 270165, "ilvl": 344}]
    job = simc.Job(simc.find_simc(), sample, {"precision": "fast", "fight": 60}, "trinket1", picks)
    job.run()
    assert job.state == "done", job.error
    base, items = job.result["base"], job.result["items"]
    assert base[5]["dps"] > base[1]["dps"] > 50000 and all(set(i) == {1, 5} for i in items)
    assert items[1][1]["dps"] > base[1]["dps"]  # 308 → 344 장신구는 확실히 올라야 한다
    assert job.result["ilvl"]["neck"] == 344
