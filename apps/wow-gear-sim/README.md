# 와우 장비 데미지 비교

월드 오브 워크래프트: 한밤 캐릭터의 장비를 불러와, 아이템을 바꾸면 데미지가 얼마나 달라지는지 계산하는 로컬 웹 앱입니다. 데미지는 [SimulationCraft](https://www.simulationcraft.org/)(simc)를 실제로 돌려 구합니다.

- 서버와 캐릭터 이름으로 조회: 칸별 장착 아이템, 외형, 특성표, 1인(대상 1명)·5인(대상 5명) 데미지
- 장비 칸을 누르면 그 전문화가 낄 수 있는 시즌 2 아이템 목록(아이콘, 능력치, 획득처). 하나를 누르면 그 아이템의 데미지 변화를, "모두 비교"를 누르면 전체 순위를 계산
- 아이템 레벨(용사·영웅·신화 등급)과 제작 능력치를 바꿔 비교. 지금 아이템을 강화했을 때도 비교
- "이 아이템으로 바꿔 끼기"로 여러 칸을 바꾼 세팅의 총 변화 확인

## 실행

필요한 것: Python 3.9 이상(추가 패키지 없음)과 SimulationCraft.

1. [SimulationCraft 내려받기](https://www.simulationcraft.org/download.html)에서 한밤용 최신 빌드를 받아 압축을 풉니다. 이 폴더 안에 `simc`로 시작하는 이름으로 풀면 자동으로 찾습니다. 패치나 핫픽스가 나오면 새 빌드로 바꾸세요.
2. 서버를 켭니다. 윈도우는 `start.bat`을 더블클릭해도 됩니다.

   ```bash
   python server.py
   ```

3. 브라우저가 `http://localhost:8714`를 엽니다. simc를 못 찾았다고 나오면 "설정"에서 `simc.exe` 위치를 지정합니다.

도커를 쓰면 simc를 따로 받지 않아도 됩니다.

```bash
docker build --pull -t wow-gear-sim .
```

```bash
docker run --rm -p 127.0.0.1:8714:8714 wow-gear-sim
```

## 캐릭터를 불러오는 방법

| 방법 | 준비 | 특징 |
|---|---|---|
| 이름 조회 (기본) | 없음 | Raider.IO에서 읽습니다. Raider.IO가 마지막으로 읽어 간 시점의 장비입니다 |
| 이름 조회 (블리자드 API) | [develop.battle.net](https://develop.battle.net/)에서 무료 키 발급 후 "설정"에 입력 | 공식 전투정보실. 아이템 목록도 게임 내 모험 안내서에서 읽습니다 |
| SimC 문자열 | 게임에 Simulationcraft 애드온 설치 후 `/simc` | 가장 정확합니다. 가방 아이템과 Omnium 룬까지 들어옵니다 |

키는 `config.json`(git 제외)이나 환경 변수 `BLIZZARD_CLIENT_ID`·`BLIZZARD_CLIENT_SECRET`로 넣습니다. 서버는 내 컴퓨터에서 온 요청만 받습니다.

## 결과를 읽을 때

- 완벽하게 조작했을 때의 이론값입니다. 실제 데미지보다 높게 나오므로 절대값보다 **차이**를 보세요.
- 5인 데미지는 대상 5명이 전투 내내 함께 있는 조건입니다.
- 회색 결과는 오차 범위 안이라 차이가 없다고 볼 수 있습니다. 정밀도를 올리면 더 구분됩니다.
- 비교할 때 보석과 마법부여는 지금 칸의 것을 옮겨 끼운다고 가정합니다. 물약·음식은 simc 기본값입니다.
- 이름 조회에는 Omnium 룬이 없어 데미지가 그만큼 낮게 나옵니다(예시 캐릭터에서 1인 약 4%).
- Raider.IO로 조회하면 촉매로 바꾼 티어 아이템의 보조 능력치가 기본값으로 계산됩니다.
- simc에 구현되지 않은 장신구 효과(주로 치유·방어용)는 능력치만 계산됩니다. 치유 전문화는 simc가 제대로 지원하지 않습니다.
- 한국어 이름과 아이콘은 블리자드 API(키가 있을 때) 또는 와우헤드에서 받아 `.cache/`에 저장합니다.

## 구조

| 파일 | 내용 |
|---|---|
| `server.py` | 로컬 웹 서버와 API |
| `sources.py` | 블리자드 API·Raider.IO·SimC 문자열 읽기, 이름·아이콘 |
| `gamedata.py` | 아이템·전문화 데이터, 착용 규칙, 특성 코드 해석 |
| `simc.py` | simc 프로필 작성과 실행, 결과 정리 |
| `static/` | 화면 |
| `data/` | simc 클라이언트 데이터에서 뽑은 아이템·특성(12.1.7), 드롭 우두머리, 예시 캐릭터 |
| `build_data.py` | `data/`를 다시 만드는 스크립트 |

새 시즌에는 `build_data.py`의 `SEASON_GROUPS`·`DROP_RANGES`·`SEASON_PROFILES`와 `gamedata.py`의 `TRACKS`·`CRAFTED_MAX`를 고친 뒤 다시 만듭니다.

```bash
python build_data.py <simc 소스 폴더> --drops
```

테스트(`SIMC_PATH`를 지정하면 실제 시뮬레이션도 한 번 돌립니다):

```bash
python -m pytest tests
```
