# pixel-agents — Python 백엔드 + 원본 UI + Android 앱

원본: https://github.com/pixel-agents-hq/pixel-agents (TypeScript 모노레포)
이 프로젝트는 **원본 webview(React) 를 실제로 빌드해 그대로 쓰고**, 백엔드를 파이썬으로 구현한 것.

## 구성
```
pixel-agents-py/
  web/                 # 원본 webview-ui 를 vite build 한 산출물 (UI 동일)
  core/                # 원본 core/ 의 파이썬 이식
    messages.py        # 프로토콜 (원본 판별 유니온 이름 유지)
    layout.py          # TileType·ColorValue·PlacedFurniture·Area·Layout
    characters.py      # Look{palette,repeat}·repeat_for·프로필
    furniture.py       # interactive 계약 + 단일 검증기 + 카탈로그
    assets.py          # 기본 레이아웃·캐스트 프로필·가구 카탈로그·좌석(seats) 로더
    office.py          # 에이전트·좌석 배정·상태·도구 이벤트
  data/
    layout.json              # 원본 기본 레이아웃(21×22, 가구 36개) 그대로
    character_profiles.json  # 원본 기본 캐스트 6명(wardrobe 파츠 id 그대로)
  server.py            # aiohttp: /ws 프로토콜, /api/tool(실제 명령 실행), 정적 서빙
  android/             # Android WebView 앱 (원본 UI 오프라인 실행)
```

## 실행 (웹/데스크톱)
```
python3 server.py --port 8760
# 브라우저 → http://127.0.0.1:8760/
```

## 앱 빌드 (APK)
```
cd android && bash build_apk.sh     # → pixel-agents.apk
```
앱은 assets 에 원본 UI 빌드를 넣고 `LocalServer`(127.0.0.1:8738)로 서빙한다.
file:// 에서 막히는 fetch(JSON/PNG)를 피하려는 것. 오프라인에서도 원본 UI 가 뜬다.

## 프로토콜 (원본과 동일 이름)
서버→클라: `existingAgents`(agents·agentMeta{palette,repeat,seatId}) · `layoutLoaded`(cols,rows,tiles,furniture,areas,seats) · `characterProfilesLoaded`(profiles·agentLooks) · `areaMappingsLoaded` · `agentStatus` · `agentToolStart/Done`
클라→서버: `setTile` · `placeFurniture` · `removeFurniture` · `importLayout` · `addAgent` · `closeAgent` 등

## 파이썬 백엔드 도구 실행
```
POST /api/tool  {"cmd": "python3 -c 'print(6*7)'", "cwd": "...", "timeout": 60, "agentId": 1}
→ {"ok": true, "code": 0, "stdout": "42\n", "stderr": ""}
```
실행 시 `agentToolStart` / `agentToolDone` 를 브로드캐스트해 UI 에 도구 활동이 표시된다.

## 검증한 것
- 빌드: `npm install --ignore-scripts` → `npx vite build` (산출물 dist/webview)
- 정적 서빙: /assets/*.js 가 404(text/plain) → MIME 문제로 빈 화면이던 것 수정
- WS 스냅샷: 레이아웃 21×22·가구 36·좌석 8·프로필 6(Byte…)·agentLooks 5
- /api/tool: `echo` + `python3` 실행 → stdout 42
- 헤드리스 렌더: 1100×700 스크린샷 50KB(225색)

## 남은 작업
- 캐릭터 스프라이트/가구 스프라이트 메시지(`characterSpritesLoaded`, `furnitureAssetsLoaded`)는
  원본과 동일하게 PNG 디코드를 파이썬에서 구현해야 함(현재는 브라우저 런타임 목이 디코드)
- Claude Code PTY/JSONL 감시 대응물, autoResume, VS Code 어댑터

---

## 추가 완료 (에셋 파이프라인 + 파이썬 실행기)

### 1) PNG 에셋 디코드를 파이썬으로 (`core/asset_decode.py`)
원본 `core/src/assets/pngDecoder.ts` 를 그대로 옮겼다. 인코딩 규약 동일:
`''`=투명, `#RRGGBB`=불투명, `#RRGGBBAA`=반투명.
- `decode_floors` → `floorTilesLoaded {sprites}` (floor_*.png, 16×16, 9개)
- `decode_walls` → `wallTilesLoaded {sets}` (wall_*.png, 4×4 그리드 → 16 비트마스크, 조각 16×32, 9세트)
- `decode_carpets` → `carpetTilesLoaded {sets}` (carpet_*.png, 16 marching-squares, 16×16, 3세트)
- `decode_furniture` → `furnitureAssetsLoaded {catalog, sprites}` (카탈로그 38종 PNG)
- `decode_pets` → `petSpritesLoaded {pets, petNames}` (claudio·gitcat, 96×96 레이아웃)

전송 순서도 원본 `assetMessages.ts` 와 같다: 캐릭터 → 펫 → 타일 → 가구.
측정: 디코드 0.11초, 전송 1.2MB (walls 768KB · furniture 221KB · pets 112KB · carpets 102KB · floors 25KB).
렌더 확인: 헤드리스 스크린샷 65KB / 751색 (에셋 전 225색 → 가구·벽·카펫이 실제로 그려짐).

### 2) 파이썬 에이전트 실행기 (`core/runtime.py`)
원본 `server/` 의 Claude Code 터미널·JSONL 트랜스크립트 감시를 파이썬으로 대응 구현.
- 작업 = 실제 셸 명령. 실행 중 `agentStatus(working)` → `agentToolStart` → stdout 스트리밍(`agentMessageShow`) → `agentToolDone` → `agentStatus(idle)`
- 트랜스크립트: `data/transcripts/agent-<id>.jsonl` (task_start/stdout/task_end)
- 영속: `data/tasks.json`
- **autoResume**: 서버를 껐다 켜도 pending/running 작업을 자동 재개
- API: `POST /api/tasks {agentId,title,cmd}` · `GET /api/tasks` · `POST /api/tasks/{id}/cancel`

검증: `python3 -c "print(6*7)"` 작업 → exit 0, 출력 42, 상태 이벤트 5종 순서대로 브로드캐스트.
재개 검증: 25초 작업 실행 중 서버 강제 종료 → 재시작 로그 `[runtime] tasks 2 · resumed 1` → 작업이 끝까지 실행돼 `resumed-ok`.

---

## 추가 완료 (오피스 MCP 도구 25종 · 파이썬 이식)

원본 `server/src/mcp/officeMcp.ts` 의 도구 이름을 그대로 옮겼다.

| 도구 | 실제 동작 |
|---|---|
| `list_agents` | 에이전트·상태·좌석·좌표 반환 |
| `launch_agent` | 새 직원 고용 + 빈 좌석 배정 + `agentCreated` 브로드캐스트 |
| `close_agent` | 퇴사 처리 + `agentClosed` |
| `send_message` | 담당자에게 지시 전달 + `agentMessageShow` + 트랜스크립트 기록 |
| `read_agent_terminal` | `data/transcripts/agent-N.jsonl` 최근 N줄 |
| `get_layout` / `edit_layout` / `undo_layout_edit` | 타일 칠하기·가구 배치/제거·1단계 되돌리기 + `layoutLoaded` 재전송, 좌석 자동 재계산 |
| `picture_layout` | 레이아웃을 PNG 로 렌더해 `data/pictures/` 에 저장 (ColorValue{h,s,b,c} → RGB 변환) |
| `host_chair` | 빈 좌석 배정 + `agentVisit` |
| `list_catalog` / `list_characters` / `edit_characters` / `undo_character_edit` / `list_wardrobe` | 가구 38종·캐스트 6명·프로필 수정/되돌리기·옷장 파츠 목록 |
| `open_pc_shell` / `type_in_pc_shell` / `read_pc_shell` / `close_pc_shell` / `list_pc_shells` | 세션형 셸(작업 폴더 유지), 출력 버퍼 누적 |
| `list_directories` / `edit_directories` | 작업 폴더 목록 영속(`data/directories.json`) |
| `get_feature_guide` | README 안내문 반환 |
| `new_layout_reader` / `new_layout_changer` | 읽기 전용/편집 가능 레이아웃 뷰 |

API: `GET /api/mcp/tools` (25개 스키마) · `POST /api/mcp/call {name,args}`

검증(실행 로그):
- `launch_agent(하린/QA)` → id 6, seatId 배정
- `edit_layout` → 타일 1개 칠함·가구 1개 배치(36→37), `undo_layout_edit` → 36 복원
- `picture_layout` → 252×264 PNG 저장
- `open_pc_shell` → `type_in_pc_shell('echo shell-ok && python3 -c "print(7*6)"')` → `shell-ok / 42`
- `edit_characters(char-0 hair→long)` → 되돌리기 정상
- WS 브로드캐스트 확인: agentCreated · agentStatus · agentToolStart · agentToolDone · agentMessageShow + 에셋 6종 + 스냅샷 4종

## 실행
```
pip install -r requirements.txt
./start.sh          # 또는 python3 server.py --port 8760
```

---

## APK 설치 실패 수정 (2026-12-20, v1.1)

증상: "앱이 설치되지 않았습니다" — 설치 자체가 안 됨.

원인 2개(둘 다 실제 확인):
1. **classes.dex 누락** — build_apk.sh 가 d8 로 `build/dex/classes.dex` 를 만들고도 APK 에 넣지 않았다.
   코드가 없는 껍데기 APK 라 Android 가 패키지를 거부한다.
2. **v1 서명만 존재** — targetSdk 33 인데 APK Signature Scheme v2 가 없어 Android 11+ 에서 무효 처리.

수정:
- 빌드 6단계에서 `classes.dex` 를 APK 에 삽입(파이썬 zipfile 로 재패키징)
- `zipalign -p 4` 후 `apksigner` 로 **v1+v2+v3 동시 서명**
- versionCode 2 / versionName 1.1, 런처 아이콘(`@mipmap/ic_launcher`) 지정
- 검증: `apksigner verify` → v1 true / v2 true / v3 true, `dexdump` 로 MainActivity·LocalServer·Ws 10개 클래스 확인

### 앱이 실제로 동작하도록 WebSocket 서버 추가
이전 APK 는 정적 파일만 서빙해서 UI 는 떠도 오피스가 비어 있었다(ws:// 연결 실패).
- `Ws.java`: RFC 6455 최소 구현 — `Sec-WebSocket-Accept`(SHA-1+base64), 텍스트/핑/클로즈 프레임,
  7/16/64비트 길이 인코딩, 클라 마스크 해제, 헤더를 1바이트씩 읽어 바디 삼킴 방지
- `/ws` 로 접속하면 `assets/protocol/snapshot.jsonl`(파이썬이 만든 10개 메시지, 1.09MB)을 그대로 전송
- `tools/gen_snapshot.py` 가 빌드 때마다 파이썬 백엔드와 **같은 코드 경로**로 스냅샷을 생성
- `MainActivity` 는 서버 소켓이 열린 뒤에 loadUrl(최대 5초 재시도) → 빈 화면 방지

검증:
- JVM 에서 `Ws.acceptKey("dGhlIHNhbXBsZSBub25jZQ==")` = `s3pPLMBiTxaQ9kYGzzhZRbK+xOo=` (RFC 예시와 일치)
- 실제 소켓 테스트: Java 서버에 aiohttp 클라이언트가 붙어 10개 메시지 수신
  (`characterSpritesLoaded … areaMappingsLoaded`, walls 768KB 프레임 포함)
- APK: 903KB · classes.dex 13,628B(10클래스) · snapshot.jsonl 포함 · v1/v2/v3 서명
