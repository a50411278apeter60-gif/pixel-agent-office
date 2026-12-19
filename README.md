# Pixel Agent Office — 무료 AI 에디션

픽셀 아트 사무실에서 **AI 직원들이 실제로 돌아다니고, 일하고, 커피 마시고, 대화하는** 프로그램입니다.
같은 오피스를 **3가지 형태**로 제공합니다.

| 형태 | 파일 | 실행 방법 |
|---|---|---|
| 🖥️ **파이썬 데스크톱 앱** (네이티브 창, 웹서버 아님) | `main.py` | `python main.py` |
| 📦 **Windows 실행 파일** | `dist/pixel_agent_office.exe` | `build_windows.bat` 로 빌드 (아래 설명) |
| 🌐 **HTML 웹 버전** (단일 파일) | `web/index.html` | 브라우저로 열기 (서버 불필요) |
| 📱 **Android APK** | `android/pixel-agent-office.apk` | 폰에 설치 |

> ⚠️ 이 프로젝트는 **기존 오픈소스를 실행하는 것이 아니라, 같은 컨셉의 프로그램을 파이썬/자바스크립트로 처음부터 똑같이 구현**한 것입니다.
> 모든 그래픽(캐릭터·가구·조명·창밖 하늘·시계)은 외부 이미지 없이 **코드로 직접 그립니다.**


---

## 0. AI 도구 50개 (tools.py / tool_agent.py)

AI 직원은 **말만 하는 것이 아니라 사무실을 실제로 바꿉니다.** 도구 50개가 등록되어 있고,
대화창에 자연어로 말하면 AI가 알맞은 도구를 골라 실행합니다.

| 분류 | 개수 | 도구 |
|---|---|---|
| 이동 | 6 | `move_to_desk` `move_to_coffee` `move_to_meeting` `move_to_agent` `wander` `go_to_xy` |
| 대화 | 6 | `say` `whisper` `broadcast` `ask_colleague` `set_mood` `compliment` |
| 업무 | 12 | `create_task` `list_tasks` `complete_task` `assign_task` `set_priority` `delete_task` `start_focus` `stop_focus` `log_work` `write_note` `read_notes` `search_notes` |
| 회의 | 5 | `book_meeting` `list_meetings` `cancel_meeting` `join_meeting` `write_minutes` |
| 개발 | 11 | `run_build` `run_tests` `check_ci` `deploy` `open_pr` `review_pr` `merge_pr` `restart_server` `check_server` `create_ticket` `close_ticket` |
| 휴식 | 5 | `brew_coffee` `drink_coffee` `take_break` `stretch` `water_plant` |
| 정보 | 5 | `get_time` `office_stats` `list_agents` `agent_info` `calc` |

### 실행 흐름 (tool_agent.py)

1. **규칙 기반 계획** — 한국어/영어 문장을 도구로 변환 (모델이 꺼져 있어도 100% 동작)
2. **도구 실행** — `World.call()` 이 인자를 보정하고, 예외를 막고, 로그를 남긴 뒤 사무실 상태를 바꿈
3. **모델 라운드** — 무료 로컬 모델이 `{"tool": ...}` JSON 으로 도구를 더 부르거나 최종 답변을 작성
4. **사실 보존** — 모델이 도구 결과의 숫자를 빠뜨리거나 도구 이름을 흘리면 정확한 결과 문장으로 대체

### 예시 (그대로 입력해 보세요)

```
빌드 돌려봐                     → run_build (실패하면 배포가 자동 차단됨)
커피 한 잔 마시고 스트레칭 해        → drink_coffee + stretch (복합 명령)
'결제 버그 수정' 할 일 추가하고 나한테 배정해 → create_task + assign_task
15시에 '스프린트 계획' 회의 잡아     → book_meeting (시간 자동 추출)
PR 올리고 리뷰까지 해             → open_pr + review_pr
서연이 옆으로 가서 뭐 하는지 물어봐   → move_to_agent + ask_colleague (동료 AI 호출)
사무실 현황 알려줘               → office_stats (정확한 수치 그대로)
```

### 화면에서 보기

* **파이썬 앱**: `T` 키 → 도구 50개 패널 (분류 탭 · 검색(`/`) · ↑↓ 선택 · `Enter` 즉시 실행)
* **웹/APK**: 하단 **도구 50** 버튼 또는 `T` 키 → 같은 패널
* 사무실 좌측 하단 **사무실 보드**에 빌드/서버/커피/할 일/회의/집중 수치가 실시간 반영됩니다.

### 도구 추가하는 법

```python
# tools.py
@tool("my_tool", "업무", "무엇을 하는 도구인지 한 줄 설명",
      [Param("text", "str", "인자 설명", True)],
      triggers=(r"내 ?도구\s*(실행|해)",), usage="내 도구 실행해")
def t_my_tool(w: World, a, text="", **_):
    a.say(text)
    return ToolResult(True, f"{a.name}: {text}")
```

`python gen_web_tools.py && python build_web.py` 를 실행하면 **웹 버전에도 같은 도구가 자동 반영**됩니다
(도구 이름·설명·인자·트리거는 `tools.py` 가 유일한 원본).

---

## 1. AI 모델 — 완전 무료 (Pollinations 미사용)

`ai_client.py` 는 아래 순서로 자동 시도합니다. **API 키가 없어도 동작**합니다.

| 순서 | 백엔드 | 주소 | 키 | 비용 |
|---|---|---|---|---|
| 1 | **Ollama** (권장) | `http://127.0.0.1:11434` | 불필요 | 100% 무료 · 로컬 |
| 2 | LM Studio | `http://127.0.0.1:1234` | 불필요 | 100% 무료 · 로컬 |
| 3 | llama.cpp 서버 | `http://127.0.0.1:8080` | 불필요 | 100% 무료 · 로컬 |
| 4 | Groq | `api.groq.com` | 필요(무료 등급) | 무료 한도 내 |
| 5 | Google Gemini | `generativelanguage…` | 필요(무료 등급) | 무료 한도 내 |
| 6 | OpenRouter `:free` | `openrouter.ai` | 필요(무료 등급) | 무료 모델 |
| 7 | 오프라인 | — | — | 규칙 기반 대체 응답 |

### Ollama 로컬 모델 쓰기 (가장 추천)

```bash
# 1) 설치 (Windows/macOS 는 https://ollama.com/download)
curl -fsSL https://ollama.com/install.sh | sh

# 2) 모델 내려받기 (3B~8B면 충분히 빠릅니다)
ollama pull llama3.2
# 또는 ollama pull qwen2.5 / gemma2 / phi3

# 3) 서버 실행 (이미 실행 중이면 생략)
ollama serve
```

그 다음 앱에서 **`A` 키 → 제공자 `Ollama` → 모델 `llama3.2` → 연결 테스트 → 완료**.

* 웹 버전에서 Ollama를 쓰려면 CORS 허용이 필요합니다:
  ```bash
  OLLAMA_ORIGINS=* ollama serve        # macOS/Linux
  setx OLLAMA_ORIGINS *                # Windows (새 터미널에서 ollama serve)
  ```
* 앱 안의 **`A` 키 설정 패널**에서 제공자·모델·API 키를 바꿀 수 있고, `~/.pixel_agent_office_ai.json` 에 저장됩니다.
* 환경변수도 지원합니다: `OLLAMA_HOST`, `GROQ_API_KEY`, `GEMINI_API_KEY`, `OPENROUTER_API_KEY`,
  `PIXEL_OFFICE_PROVIDER`, `PIXEL_OFFICE_MODEL`.

---

## 2. 파이썬 데스크톱 앱

```bash
pip install -r requirements.txt      # pygame, pyinstaller
python main.py                       # 창이 뜹니다 (브라우저 아님)
python main.py --agents 6            # 직원 수 1~6
python main.py --fullscreen
```

### 조작

| 키 | 동작 |
|---|---|
| 캐릭터 클릭 / 좌측 목록 클릭 | 그 직원과 대화 |
| `Enter` / `C` | 대화창 열기 |
| `E` | **캐릭터 꾸미기** (이름·직책·피부·머리·옷·액세서리) |
| `A` | **AI 설정** (제공자·모델·API 키·연결 테스트) |
| `R` | 선택한 직원에게 AI 한마디 시키기 |
| `Tab` | 다음 직원 선택 |
| `F1` | 동봉된 HTML 버전을 브라우저로 열기 |
| `F11` | 전체화면 |
| `Esc` | 닫기 / 종료 |
| `Ctrl+V` | (대화·이름 입력창) 붙여넣기 |

### 캐릭터 커스터마이징 (7가지 축)

| 항목 | 선택지 |
|---|---|
| 이름 | 10자까지 직접 입력 |
| 직책 | 8종 (백엔드·프론트·PM·데이터·QA·디자이너·DevOps·인턴) |
| **헤어스타일** | 6종 (짧은 머리·긴 머리·포니테일·번 헤어·삐죽 머리·곱슬) |
| **의상** | 4종 (반팔 티·후디·셔츠+넥타이·재킷) |
| 피부 | 4색 |
| 머리색 | 6색 |
| 옷색 | 8색 |
| 액세서리 | 6종 (없음·안경·헤드폰·모자·마스크·선글라스) |

* 미리보기를 클릭하면 **정면/좌/우/뒷면** 4방향으로 돌려볼 수 있습니다.
* 변경은 즉시 반영되고 **자동 저장**됩니다 → `~/.pixel_agent_office.json` (웹은 `localStorage`).

### 캐릭터 아트

* 12×20px 스프라이트를 코드로 직접 그립니다 (외부 이미지 0개)
* 1px 외곽선 + 발밑 그림자 + 머리카락 림라이트로 어떤 바닥에서도 또렷
* 걷기 2프레임 · 타이핑 손동작 · 눈 깜빡임 · 방향별 얼굴(뒷면은 헤어가 얼굴을 덮음)
* 파츠 조합 미리보기: `python gallery.py` → `character_gallery.png`

### 사무실 디테일

창밖 하늘(아침·낮·노을·밤 + 해/달/별), 벽시계(실제 시각), 천장 조명 번짐, 시간대별 실내 밝기,
먼지 입자, 커피 머신 김, 화분 흔들림, 모니터 코드 스크롤, 물 cooler 기포, 서버 LED 점멸,
회의 테이블/의자/노트북, 러그, 출입문 매트, **채용 중 책상 표시**, 캐릭터 눈 깜빡임·걷기 애니메이션,
머리 위 상태 아이콘(코딩/커피/회의/멍때리기/대화), 이름표, 말풍선.

---

## 3. Windows `.exe` 빌드 (PyInstaller)

> PyInstaller는 **크로스 컴파일을 지원하지 않습니다.** `.exe` 는 Windows에서 만들어야 합니다.
> (이 저장소에는 빌드 검증용 **Linux 실행 파일** `dist/pixel_agent_office` 가 들어 있습니다.)

**가장 쉬운 방법** — Windows에서 `build_windows.bat` 더블클릭.
결과: `dist\pixel_agent_office.exe` (단일 파일, 콘솔 창 없음, 아이콘 포함)

**수동 빌드**

```bat
pip install pygame pyinstaller
pyinstaller --noconfirm --clean pixel_agent_office.spec
```

`pixel_agent_office.spec` 에 이미 설정되어 있는 것:
* `--onefile` 단일 실행 파일, `console=False`
* `web/index.html` 과 아이콘을 exe 안에 동봉 (F1로 웹 버전 실행 가능)
* `assets/icon.ico` 앱 아이콘
* 불필요 모듈 제외로 용량 최소화

---

## 4. HTML 웹 버전

`web/index.html` **파일 하나**로 완결됩니다. 서버 없이 더블클릭으로 열립니다.

* `index.html#custom` → 꾸미기 패널 바로 열기
* `index.html#ai` → AI 설정 바로 열기
* 모바일 브라우저에서도 동작 (반응형, 터치 지원)

---

## 5. Android APK

`android/pixel-agent-office.apk` — **이미 빌드·서명 완료**된 파일입니다 (디버그 키, v1+v2 서명, minSdk 21 / targetSdk 33).

**설치**: 파일을 폰으로 옮긴 뒤 실행 → "출처를 알 수 없는 앱" 허용 → 설치.
USB로 설치하려면: `adb install -r android/pixel-agent-office.apk`

**재빌드** (JDK 17 + Android SDK build-tools 34 + platform 33 필요):

```bash
cd android
export ANDROID_SDK=/path/to/android-sdk
export JAVA_HOME=/path/to/jdk
bash build_apk.sh          # → android/pixel-agent-office.apk
```

Gradle 없이 `aapt2 → javac → d8 → zipalign → apksigner` 만으로 빌드합니다.
앱은 `assets/index.html`(웹 버전과 동일한 파일)을 전체화면 WebView로 띄웁니다.

> 모바일에서는 PC의 Ollama에 접근할 수 없으므로, APK에서는 **AI 설정에서 Groq/Gemini 무료 키를 넣거나 오프라인 모드**로 쓰세요.

---

## 6. 폴더 구조

```
pixel-agent-office/
├─ main.py                  # pygame 앱 진입점 (창 띄우기, 입력, 렌더 루프)
├─ office.py                # 타일맵 · 가구 · A* 길찾기 · 조명/입자 디테일
├─ agents.py                # AI 직원 상태머신 · 이동 · 대화 워커
├─ sprite.py                # 캐릭터 스프라이트 엔진 (12x20, 4방향, 파츠 조합)
├─ gallery.py               # 캐릭터 파츠 갤러리 이미지 생성
├─ ui.py                    # 말풍선 · 이름표 · 채팅 · 꾸미기 · AI 설정 패널
├─ ai_client.py             # 무료 AI 백엔드 (Ollama/LM Studio/llama.cpp/Groq/Gemini/OpenRouter)
├─ custom.py                # 캐릭터 외형 데이터 + 저장
├─ settings.py              # AI 설정 저장
├─ web/index.html           # 단일 파일 웹 버전
├─ android/                 # APK 프로젝트 (Manifest, MainActivity, build_apk.sh, APK)
├─ pixel_agent_office.spec  # PyInstaller 스펙
├─ build_windows.bat        # Windows exe 빌드
├─ build_linux.sh           # Linux/macOS 빌드
├─ requirements.txt
└─ dist/pixel_agent_office  # 빌드 검증된 Linux 실행 파일
```

## 7. 참고

* 한국어 입력: Windows pygame은 IME 조합 입력이 제한적입니다. 이름/대화 입력 시 **Ctrl+V 붙여넣기**를 권장합니다 (웹 버전은 IME 완벽 지원).
* 폰트: 시스템의 맑은 고딕 / Apple SD Gothic / Noto Sans CJK / 나눔고딕을 자동 탐색합니다.
* 인터넷·로컬 모델이 모두 없을 때도 앱은 **오프라인 대체 응답**으로 계속 동작합니다.

## 이번 업데이트 (2026-12-14)

**내장 모델이 앱 안에서 직접 뜹니다 (모바일 포함)**
- 외부 서버(Ollama 등)를 찾지 않습니다. 앱이 런타임(WASM llama.cpp)과 GGUF 모델을 직접 내려받아 실행합니다.
- 안드로이드 앱은 `LocalServer`(127.0.0.1)로 assets 를 서빙해 `file://` 제약을 없앴습니다. 모델은 앱이 직접 내려받아 `/model.gguf` 로 제공합니다.
- 모델의 채팅 템플릿(`createChatCompletion`)을 그대로 사용해 한글 출력이 깨지지 않습니다.

**직업 18종**
백엔드·프론트엔드·PM·데이터 분석가·QA·디자이너·DevOps·인턴 + 모바일 개발자·ML 엔지니어·보안 엔지니어·마케터·HR 매니저·테크니컬 라이터·고객지원·리서처·영업·사운드 디자이너.

**협업 프롬프트**
`ai_client.COLLAB_PROMPT` — 역할 분담, 확인/추측 구분, 다음 행동 1개 제안, 사람 탓하지 않기, 2~3문장. `ask_colleague` 도구가 이 프롬프트로 동료에게 묻습니다.

**사무실 소품 7종 추가**
소파, 자판기, 복합기, 사내 뉴스 보드(TV), 서류 캐비닛, 액자 2개, 바닥 케이블 트레이 (총 45개 소품).

## 2026-12-16 업데이트 — 개발 도구 40개 · 병렬 처리 · 휴식 행동

**도구 90개** (기존 50 + 개발용 40, `dev_tools.py`)
| 분류 | 도구 |
|---|---|
| 파일 | file_read · file_write · file_append · file_list · file_mkdir · file_delete · file_move · file_copy · file_info |
| 코드 | grep_files · find_todos · count_lines · check_syntax · format_python · json_pretty · csv_preview |
| 웹 | fetch_url · search_web · browse_page(헤드리스 크롬) · screenshot_url · extract_links |
| 실행 | run_command · run_python · pip_install · run_pytest · env_info |
| 깃 | git_status · git_diff · git_commit |
| 팀 | assign_to_agent · team_workload · broadcast_task · spawn_agent · set_agent_role · pause_agent · resume_agent |
| 미리보기 | preview_html · preview_file |
| 유틸 | hash_text · base64_codec |

* 파일/실행 도구의 기본 폴더는 `~/.pixel_agent_office/workspace` 이고, 없으면 앱 폴더에서도 찾습니다.
* `browse_page` / `screenshot_url` 은 설치된 크롬을 헤드리스로 실제 실행합니다.
* 웹/APK 버전에는 이 40개가 포함되지 않습니다(브라우저 샌드박스 제약). 웹은 기존 50개 도구를 그대로 씁니다.

**병렬 처리**
* `ChatWorker(workers=3)` — 여러 직원이 동시에 생각합니다.
* `tools.run_parallel()` — 한 턴에서 계획된 도구들을 동시에 실행합니다.

**직원 추가**
* 앱: `N` 키 → 새 직원 추가 후 커스터마이즈 패널에서 이름/직책/외형 수정. 책상이 모자라면 핫데스크로 합류.
* 도구: `spawn_agent(name, role)` 로 AI가 직접 채용.
* 웹: 좌측 직원 목록 아래 **+ 직원 추가** 버튼.

**휴식 행동**
* 일할 때: 책상에 앉아 타이핑. 쉴 때: 커피 → 소파에 눕기 → 잠(💤). 눕는 모습은 스프라이트를 회전해 그립니다.

**모델 속도**
* 스레드 = 코어-1(최대 8), 컨텍스트 1536, 배치 256, 준비 직후 워밍업 1회, 기본 응답 토큰 120.

## 2026-12-16 (2) — 안드로이드 실행 연동 + 직업별 업무 배정

**Termux 연동 (안드로이드에서도 셸/파이썬/pip 실행)**
* APK 에 `TermuxBridge` 를 넣었습니다. Termux 의 `RUN_COMMAND` 서비스로 명령을 보내고 결과(stdout/stderr/exitCode)를 브로드캐스트로 받습니다.
* 준비(사용자 1회):
  1) Termux 설치
  2) Termux 에서 `echo "allow-external-apps=true" >> ~/.termux/termux.properties`
  3) (파이썬용) `pkg install python git`
* 앱 저장소 파일 도구는 Termux 없이도 동작합니다(`/data/data/com.pixeloffice.agent/files/workspace`).
* 웹/APK 도구가 50 → **67개**로 늘었습니다(모바일 지원 17개: 파일·실행·pip·pytest·git·미리보기).

**직업별 업무 배정 (`team.py`)**
* 코드 작업이면 **거의 항상 담당 직원에게 자동 배정**합니다. 담당이 자기 직업이면 직접 처리.
* 라우팅 예: API/DB→백엔드, UI/화면→프론트엔드, 테스트→QA, 배포→DevOps, 데이터→데이터 분석가,
  모바일→모바일 개발자, ML→ML 엔지니어, 보안→보안 엔지니어, 문서→테크니컬 라이터, 디자인→디자이너.
* `delegate_work` 도구 + `auto_delegate_args()` 로 모델이 없어도 동작하고, 있으면 프롬프트 규칙으로도 유도합니다.
* 웹 버전에도 같은 라우팅(`TEAM_ROUTES`, `pickTeammate`, `autoDelegateArgs`)을 넣었습니다.

## 2026-12-16 (3) — 데이터 영속성 (앱을 나가도, 업데이트해도 유지)

**저장 위치**
* 데스크톱/리눅스/윈도우: 앱 폴더 안 `data/` (설정·대화·모델·로그), `project/` (도구 작업 폴더)
  - 앱 폴더가 쓰기 불가(예: Program Files)면 `~/.pixel_agent_office/` 로 자동 대체
* 안드로이드: `files/data/` (설정·대화·모델), 작업 폴더는 **`/sdcard/project`**
  - 전체 파일 접근 권한이 없으면 `Android/data/<pkg>/files/project` → `files/project` 로 자동 대체
  - AI 설정 패널의 **저장소 전체 접근 허용** 버튼으로 권한 요청 가능

**무엇이 저장되나**
* `data/chat_history.json` — 직원별 대화 기록(최근 40개)
* `data/state.json` — 업무 보드 · 메모 · 회의 · 커피 잔량
* `data/looks.json` — 캐릭터 설정 · `data/ai.json` — AI 백엔드 설정
* `data/models/*.gguf` — 내장 모델 (이전 위치에서 자동 이전)

**자동 저장**: 데스크톱 20초마다 + 종료 시, 웹/APK 15초마다 + 앱을 나갈 때(pagehide/visibilitychange)

**안드로이드 데이터가 사라지던 원인 수정**
* 내장 서버가 매번 임의 포트(`ServerSocket(0)`)를 써서 `http://127.0.0.1:PORT` 오리진이 바뀌었고,
  localStorage 가 매번 초기화된 것처럼 보였습니다. → **고정 포트(8734~8737)** 로 바꾸고,
  데이터는 localStorage 대신 **files/data 의 실제 JSON 파일**에 저장하도록 변경했습니다.

### 저장 항목 (하나도 빠짐없이)
| 파일 | 내용 |
|---|---|
| `data/agents.json` | 직원 전체 정보 — 이름·직책·외형(피부/머리/옷/액세서리)·자리·자세·일시정지·맡은 일·위치 |
| `data/chat_history.json` | 직원별 대화 기록(최근 40개) |
| `data/state.json` | 업무·메모·회의·회의록·티켓·PR·빌드·작업로그·집중 타이머·커피 잔량·서버 상태·화분·아이디어 인덱스·공지·번호 카운터 |
| `data/looks.json` | 캐릭터 커스터마이즈 값 |
| `data/ai.json` | AI 백엔드 설정(내장 모델/키) |
| `data/models/*.gguf` | 내장 모델 |
| `data/logs/` | 실행 로그 |

복원 시 직원 수(추가한 직원 포함), 일시정지 상태, 맡은 일, 위치까지 그대로 돌아옵니다.

## 2026-12-16 (4) — 큰 문맥 + 적은 램 + 빠른 모델

| 모델 | 크기 | 문맥 | 특징 |
|---|---|---|---|
| Qwen3 0.6B | 378MB | 32K | 모바일 추천 (기본) |
| LFM2 350M | 208MB | 32K | 초경량·가장 빠름 |
| Qwen3 1.7B | 1056MB | 32K | 성능 최고·PC 추천 (데스크톱 기본) |

**램 절약**
* 4비트(Q4_K_M) 가중치
* KV 캐시 8비트(`--cache-type-k/v q8_0`) → 문맥 메모리 절반
* 데스크톱 `-np 1` 단일 슬롯 (기본 4슬롯 → 1슬롯)
* 문맥 창: 데스크톱 8K / 모바일·웹 4K (32K 지원 모델을 필요만큼만)
* 프롬프트 예산(데스크톱 6000자, 웹 4600자)으로 컨텍스트 초과 방지

**속도**
* Flash Attention (`-fa on`, wllama `flash_attn:true`)
* 스레드 = 물리 코어 수(최대 12), 배치 512(데스크톱)/256(웹)
* Qwen3 `/no_think` — 사고 과정 생략으로 체감 2~3배 빠름
* 워밍업 1회 유지

**생성 실패 (ABORT) 수정**
* 원인: wllama 기본 컨텍스트 1024토큰을 프롬프트가 넘겨 llama_decode 가 중단
* 프롬프트 예산 + `n_ctx 4096` + 실패 시 짧은 프롬프트로 1회 자동 재시도
* 모델 다운로드 크기 검증(잘린 파일을 ready 로 올리지 않음) + **모델 파일 다시 받기** 버튼
* 오류는 `data/errors.json` 에 기록, 사람이 읽을 수 있는 문구로 표시

## 2026-12-18 — ERR_CLEARTEXT_NOT_PERMITTED 수정

**증상**: 안드로이드에서 `http://127.0.0.1:8734/index.html` 이 열리지 않음 (net::ERR_CLEARTEXT_NOT_PERMITTED)

**원인**: targetSdk 33 부터 평문 HTTP 가 기본 차단됩니다. 앱이 내장 서버(127.0.0.1)로 화면을 띄우는데
이 정책에 걸려 WebView 가 페이지를 못 열었습니다.

**수정**
* `AndroidManifest.xml`: `android:usesCleartextTraffic="true"` + `networkSecurityConfig` 추가
* `res/xml/network_security_config.xml`: 127.0.0.1 / localhost / 10.0.2.2 만 평문 허용 (나머지는 HTTPS 유지)
* WebView 로드 실패 시: 새 포트로 1회 재시도 → 그래도 실패하면 내장 자산(file://)으로 폴백 + 안내 토스트
* "http 주소로 열어주세요" 안내 문구 제거 (그 주소는 **앱 내부 서버**라 브라우저에서는 열리지 않습니다)

## 2026-12-18 (2) — AI 램 사용 줄이기 (실측)

| 항목 | 이전 | 지금 |
|---|---|---|
| 기본 모델 | Qwen3 1.7B (1.1GB) | **Qwen3 0.6B (379MB)** |
| 문맥 창 | 데스크톱 8K / 웹 4K | **2K** |
| 배치 | 512/512 | **256/128** |
| 유휴 시 | 계속 메모리 상주 | **5분 미사용 → 자동 언로드(0MB)** |
| 실측 RSS (0.6B) | 1169MB | **802MB** (유휴 시 0MB) |

* KV 캐시는 q8_0 유지 (q4_0 은 답변 품질이 깨져서 사용하지 않음 — 실측으로 확인)
* 프롬프트 예산도 2K 창에 맞춰 조정 (데스크톱 2400자 / 웹 2400자)
* 자동 언로드 후 첫 대화에서 약 2초 만에 다시 올라옵니다 (체감 지연 거의 없음)
* 더 가볍게 쓰려면 AI 설정에서 **LFM2 350M (208MB)** 선택

## 2026-12-18 (3) — 모델 재다운로드 문제 수정

**증상**: 한 번 받은 모델인데 다시 내려받느라 시간/데이터가 낭비됨

**원인**
* 안드로이드: 모델을 `model.gguf` **한 파일**로만 보관해서, 다른 모델을 골랐다가 돌아오면
  기존 파일을 지우고 처음부터 다시 받았습니다.
* 중간에 끊긴 다운로드는 `.part` 를 버리고 처음부터 다시 받았습니다.

**수정**
* 모델별 파일로 분리: `data/models/<모델id>.gguf` — 한 번 받은 모델은 다시 받지 않습니다.
  (예전 `model.gguf` / `model.id` 는 자동으로 새 이름으로 이전)
* **이어받기(Range)** 지원: 끊긴 다운로드는 받은 지점부터 계속 (데스크톱·안드로이드 모두).
  HuggingFace 는 206 Partial Content 로 응답하는 것을 확인했습니다.
* 다운로드 완결성 검사: Content-Length 와 실제 바이트가 다르면 저장하지 않고 오류 처리,
  데스크톱은 `.ok` 마커(크기 기록)로 완전한 파일만 재사용합니다.
* `has_model()` 이 크기 기록을 확인하므로 잘린 파일을 "이미 받음"으로 오인하지 않습니다.

## 2026-12-19 — 모델 다운로드 시작하자 앱이 닫히던 문제 (치명 버그)

**증상**: 모델을 내려받으려 하면 앱이 즉시 종료됨

**원인**: `LocalServer.modelDir()` 가 매번 `migrateLegacy()` 를 호출하고,
`migrateLegacy()` → `readLastId()` → `lastIdFile()` → `modelDir()` 로 되돌아오는
**무한 재귀(StackOverflowError)**. `StackOverflowError` 는 `Exception` 이 아니라 `Error` 라서
`catch (Exception)` 에 잡히지 않고 프로세스가 죽었습니다.

**수정**
* `modelDir()` 는 경로만 반환, 마이그레이션은 `ensureMigrated()` 로 **1회만** 실행
* 요청 루프와 다운로드 스레드를 `catch (Throwable)` 로 감싸 어떤 오류도 앱을 죽이지 않게
* `MainActivity` 에 전역 예외 핸들러 추가 → 원인을 `files/data/crash.log` 에 기록하고 앱 유지
* 모델 경로 로직을 JVM에서 따로 돌려 검증: 새 설치/예전 파일 이전/모델 전환 후 복귀/2000회 호출 시 재귀 없음

## 2026-12-19 (2) — OpenRouter / 파일 첨부·멀티모달 / 상사

**1) OpenRouter가 갑자기 오프라인으로 바뀌던 문제**
* 원인: 실패해도 `catch(e){}` 로 조용히 넘어가 마지막에 오프라인 답변을 반환.
  무료 모델 이름이 바뀌면 404가 나는데 사용자는 이유를 알 수 없었음.
* 수정: 오류 본문을 그대로 전달(`HTTP 404 · {...}`), 무료 모델 실패 시 **openrouter/auto** 로 재시도,
  직접 고른 백엔드가 실패하면 오프라인 대신 원인을 채팅에 표시. parts 배열 응답도 처리.

**2) 파일 업로드 · 멀티모달**
* 웹/APK: 입력줄 📎 버튼 + 드래그 없이 파일 선택, 이미지는 1024px로 줄여 JPEG(품질 0.82),
  텍스트는 12,000자까지. 첨부 칩을 지울 수 있고 대화 기록에도 이미지/파일명이 표시됨.
* 이미지는 OpenRouter/Gemini(비전)에서 `image_url` 파트로 전송, 로컬 모델은 텍스트만 인라인.
* 데스크톱: 창에 파일을 끌어다 놓거나 **Ctrl+O** 로 선택.

**3) 상사(팀장) 추가**
* 기본 명단에 상사 `정우` 포함 (기존 저장 명단에도 자동 합류).
* 상사에게 말하면 `dispatch_orders` 도구가 문장을 직업별로 나눠 직원들에게 지시하고,
  각 직원이 자기 업무를 받아 바로 작업 상태가 됨. 웹/데스크톱 동일.

## 2026-12-19 (3) — "요청을 아예 안 보내는 것 같다" 진단 도구

**증상**: OpenRouter 활동 로그에 연결 테스트만 보이고 채팅(질문) 요청은 없음

**확인한 사실**: 현재 코드는 채팅에서 실제로 `https://openrouter.ai/api/v1/chat/completions` 로
POST 를 보냅니다(헤드리스 브라우저에서 fetch 가로채기로 확인: send/runToolsTurn 모두 전송됨).
따라서 요청이 없다면 (a) 저장된 provider/key 가 채팅 시점에 비어 있거나,
(b) 다른 기기(웹↔앱↔데스크톱)의 설정이 서로 다르거나, (c) 이전 빌드일 가능성이 큽니다.

**추가한 것**
* **AI 요청 기록**: AI 설정 패널에 마지막 요청들을 표시 (성공/실패, provider, 모델, 오류 본문).
  웹/APK는 패널 안 목록, 데스크톱은 패널 하단 + `data/ai_log.json`.
* 채팅 시 provider 가 클라우드인데 키가 비어 있으면 "API 키가 저장되어 있지 않아 요청을 보내지 못했어요"를
  채팅에 그대로 표시 (조용히 오프라인으로 가지 않음).
* 패널 상단에 "채팅 사용 설정: openrouter · 키 저장됨/키 없음" 요약 표시.
* `ai_client.py` 에 `import os` 누락 버그 수정 (로그/파일 경로 처리에서 NameError 로 조용히 실패하던 원인).

## 2026-12-19 (4) — "요청 기록이 비어 있다" 의 실제 원인

**확인**: AI 요청 기록이 **비어 보이는 경우는 내장(embedded) 모드로 채팅했을 때**였습니다.
이전 로그는 OpenRouter/Gemini 같은 외부 백엔드 시도만 기록해서, 내장 모델로 답한 대화는
아무 흔적도 남기지 않았습니다. (헤드리스 검증: embedded 채팅 → rows 0, openrouter 실패 → rows 1)

**수정**
* **모든** AI 호출을 기록: 내장 모델 성공/실패, 채팅 전송 시점의 provider, 외부 백엔드 시도/오류.
* AI 설정 패널에서 provider/모델/키를 **바꾸는 즉시 저장** (이전에는 '완료'를 눌러야 반영.
  ✕로 닫으면 선택이 사라져 채팅은 계속 embedded 로 나갔습니다).
* **진단** 버튼 추가: 저장된 키로 실제 완성 요청을 보내고 상태/본문을 그대로 표시.
  키가 없으면 "키가 없어 요청을 보낼 수 없습니다"를 바로 알려줍니다.
* 데스크톱도 동일: `ai_log.json` 에 내장 모델 시도까지 기록, 키 입력 중에도 설정 저장.

## 2026-12-19 (5) — "진단은 성공인데 채팅은 오프라인"

**원인**
* '진단' 은 패널의 키로 **직접** OpenRouter 를 호출하므로 성공이 뜨지만,
  채팅은 `provider` 설정을 따릅니다. provider 가 `embedded` 면 채팅은 내장 모델로 가고,
  내장 모델이 준비되지 않으면 곧바로 오프라인 답변이 나갔습니다(이유 표시도 없었음).
* 즉 "테스트 성공 ≠ 채팅 성공" 이었고, 채팅은 클라우드를 아예 시도하지 않았습니다.

**수정**
* 내장 모델이 응답하지 않아도 **API 키가 있으면 OpenRouter/Groq/Gemini 로 계속 시도**합니다.
  (키도 없을 때만 오프라인 + 이유 표시)
* 연결 테스트/진단이 OpenRouter 로 성공하면 **채팅 provider 를 OpenRouter 로 자동 전환**
  (웹·APK·데스크톱 동일, 패널에 "채팅도 OpenRouter로 전환했습니다" 표시).
* 오프라인 답변에는 항상 이유를 붙입니다: "내장 모델이 준비되지 않았고 API 키도 없어…" /
  "설정된 백엔드가 응답하지 않아…".
* 배지에 `offline · 내장` / `offline · 키/설정 확인` 처럼 어느 쪽 문제인지 표시.

## 2026-12-19 (7) — AI 코딩 상태 대시보드 + 완료 알림 + 결과/도구 표시

* 하단 내비 **📊 대시보드** 버튼(웹/APK). 2초마다 자동 갱신.
* 직원 카드: 이름·직책·상태(코딩 중/대화 중/휴식/대기), 현재 업무, 진행 막대,
  진행/완료 개수, 마지막 응답 시각, **도구 사용 횟수와 최근 도구**.
* 요약줄: 인원 · 코딩 중 인원 · 진행 업무 · 완료 업무 · 도구 호출 수 · 현재 AI 백엔드.
* **완료된 작업 결과** 섹션: 작업명·담당자·결과 요약·완료 시각.
* **최근 도구 사용** 섹션: 시각 · 직원 · 도구 · 결과 메시지.
* **작업 완료 알림**: `complete_task` 가 끝나면 화면 토스트 + (권한 허용 시) 브라우저 알림.
  대시보드의 '🔔 알림 켜기' 로 권한 요청. 결과 텍스트는 직원의 마지막 답변에서 저장.

## 2026-12-19 (9) — 연속 도구 사용 · 일은 도구로 · 직원끼리 대화 · 도구 프롬프트 강화

* **연속 도구 사용**: 네이티브 `tool_calls` 루프를 추가(최대 5스텝). 모델 요청에 도구 목록을
  직접 넘기고(`tools`, `tool_choice:auto`), 도구 결과를 `role:"tool"` 로 되돌려 다음 도구를 이어서 쓰게 함.
  OpenRouter/Groq/LM Studio/llama.cpp 지원. 실패하면 기존 텍스트 JSON 계획 루프로 자동 폴백.
* **일은 도구로**: 도구 프롬프트에 강제 규칙 추가 — 남에게는 `delegate_work`, 상사는 `dispatch_orders`,
  직접 처리는 `create_task` 후 `start_focus`. 말로만 "했습니다" 금지.
* **직원끼리 대화**: `talk_to_agent` 도구 추가(웹·데스크톱). 동료에게 묻고 답하며, 대화 내용이
  양쪽 대화 기록에 남고, 업무 요청이 섞이면 그 동료에게 실제 업무로 배정된다.
  "서연에게 ~ 전해" 같은 표현은 자동으로 이 도구로 연결.
* 데스크톱은 `ai_client.chat_with_tools()` 추가(도구 스키마 전달 + 다단계 실행).
