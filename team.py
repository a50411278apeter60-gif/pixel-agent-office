"""
team.py -- 직업별 업무 라우팅 + 팀 협업 배정
=============================================
"거의 항상 코드 작업은 팀원에게 배정" 을 실제로 동작하게 만드는 모듈.

  * WORK_ROUTES : 작업 종류 → 담당 직업(우선순위 순)
  * route_for() : 문장에서 작업 종류를 판별
  * pick_teammate(): 그 일을 가장 잘할 직원 고르기 (업무량 적은 사람 우선)
  * delegate_work 도구 : 배정 + 말풍선 + 업무 보드 반영
  * auto_delegate() : 코드 작업이면 계획 앞에 자동으로 배정을 끼워 넣는다
"""

from __future__ import annotations

import re

from tools import Param, ToolResult, World, _ag, _say, tool

# --------------------------------------------------------------------------
# 작업 종류 → 담당 직업
#   (키워드, 담당 직업 목록, 사람에게 보여줄 설명)
# --------------------------------------------------------------------------
WORK_ROUTES: list[tuple[str, list[str], list[str]]] = [
    ("백엔드", ["API", "api", "서버", "DB", "db", "쿼리", "엔드포인트", "로그인", "결제",
                "웹훅", "마이그레이션", "크론", "백엔드", "인증서버"],
     ["백엔드 엔지니어"]),
    ("프론트엔드", ["UI", "ui", "화면", "버튼", "레이아웃", "CSS", "css", "스타일", "컴포넌트",
                    "프론트", "페이지", "모달", "렌더"],
     ["프론트엔드 엔지니어", "디자이너"]),
    ("테스트", ["테스트", "버그", "QA", "qa", "재현", "검증", "리그레션", "엣지케이스", "커버리지"],
     ["QA 엔지니어"]),
    ("배포", ["배포", "CI", "ci", "CD", "도커", "docker", "파이프라인", "모니터링",
              "무중단", "릴리스", "서버 운영"],
     ["DevOps"]),
    ("데이터", ["데이터", "지표", "분석", "리포트", "SQL", "sql", "대시보드", "집계", "통계"],
     ["데이터 분석가"]),
    ("모바일", ["앱", "안드로이드", "android", "iOS", "ios", "모바일", "APK", "apk", "웹뷰"],
     ["모바일 개발자"]),
    ("ML", ["모델", "학습", "추론", "프롬프트", "임베딩", "LLM", "llm", "파인튜닝", "토크나이저"],
     ["ML 엔지니어"]),
    ("보안", ["보안", "권한", "토큰", "취약", "암호", "해시", "시크릿", "샌드박스"],
     ["보안 엔지니어"]),
    ("문서", ["문서", "README", "readme", "가이드", "주석", "설명서", "API 문서", "튜토리얼"],
     ["테크니컬 라이터"]),
    ("디자인", ["디자인", "색", "여백", "아이콘", "폰트", "시안", "픽셀아트", "스프라이트"],
     ["디자이너"]),
    ("마케팅", ["마케팅", "문구", "광고", "카피", "SNS", "sns", "랜딩", "홍보"],
     ["마케터"]),
    ("고객지원", ["문의", "고객", "장애 대응", "응대", "환불", "버그 리포트"],
     ["고객지원"]),
    ("리서치", ["조사", "리서치", "근거", "자료", "벤치마크", "비교 분석"],
     ["리서처"]),
    ("채용", ["채용", "온보딩", "평가", "컨디션", "면접"],
     ["HR 매니저"]),
    ("영업", ["영업", "제안서", "견적", "고객사", "미팅 요청"],
     ["영업"]),
    ("사운드", ["사운드", "음악", "효과음", "오디오", "bgm", "BGM"],
     ["사운드 디자이너"]),
    ("기획", ["기획", "일정", "로드맵", "우선순위", "스프린트", "요구사항"],
     ["PM"]),
]

# 코드 작업으로 볼 강한 신호 (이게 있으면 거의 항상 팀원에게 배정)
CODE_VERBS = [
    "구현", "만들어", "작성해", "고쳐", "수정해", "리팩터", "리팩토링", "추가해", "붙여",
    "고쳐줘", "짜줘", "작성", "개발해", "연동해", "연결해", "테스트해", "검증해", "배포해",
    "커밋", "리뷰", "최적화", "디버그", "에러", "버그", "함수", "클래스", "리팩터링",
    "정리", "점검", "개선", "보완", "올려", "정비", "고도화", "리뷰해", "점검해",
]

CODE_NOUNS = [
    "코드", "함수", "클래스", "모듈", "API", "api", "버그", "테스트", "빌드", "배포",
    "리팩터", "쿼리", "스키마", "엔드포인트", "UI", "화면", "컴포넌트", "스크립트",
    "패치", "릴리스", "커밋", "PR", "pr",
]

_NOT_CODE = ["커피", "인사", "농담", "기분", "점심", "회의 잡아", "공지"]


def route_for(text: str) -> tuple[str, list[str]]:
    """문장 → (작업 종류, 담당 직업 후보). 못 찾으면 ('일반', [])."""
    low = str(text or "")
    best: tuple[int, str, list[str]] = (0, "일반", [])
    for kind, keys, roles in WORK_ROUTES:
        hits = sum(1 for k in keys if k in low)
        if hits > best[0]:
            best = (hits, kind, roles)
    return best[1], best[2]


def is_code_work(text: str) -> bool:
    low = str(text or "")
    if any(x in low for x in _NOT_CODE):
        return False
    verbs = sum(1 for v in CODE_VERBS if v in low)
    nouns = sum(1 for n in CODE_NOUNS if n in low)
    return verbs >= 1 and nouns >= 1 or verbs >= 2


def open_tasks(world: World, name: str) -> int:
    return sum(1 for t in world.tasks if t.get("owner") == name and not t.get("done"))


def pick_teammate(world: World, caller, text: str, prefer_role: str | None = None):
    """그 일을 맡을 직원. 같은 직업이 여럿이면 업무가 적은 사람."""
    _, roles = route_for(text)
    if prefer_role:
        roles = [prefer_role] + [r for r in roles if r != prefer_role]
    pool = [a for a in world.agents if a is not caller and not getattr(a, "paused", False)]
    if not pool:
        return None, "일반", "배정할 동료가 없어요."
    for role in roles:
        cand = [a for a in pool if a.role == role]
        if cand:
            cand.sort(key=lambda a: open_tasks(world, a.name))
            return cand[0], role, f"{role} 담당"
    # 담당 직업이 팀에 없으면: 내 직업이 그 일이면 내가 한다
    if caller is not None and caller.role in roles:
        return caller, caller.role, "본인 담당"
    # 그래도 없으면 개발 계열 중 업무가 적은 사람 (같은 직업끼리만)
    devs = [a for a in pool if any(k in a.role for k in ("엔지니어", "개발", "DevOps"))]
    if not devs:
        return caller, (caller.role if caller else ""), "담당 없음(본인 처리)"
    devs.sort(key=lambda a: open_tasks(world, a.name))
    return devs[0], devs[0].role, "개발 담당(직업 미지정)"


# --------------------------------------------------------------------------
# 도구: delegate_work
# --------------------------------------------------------------------------
@tool("delegate_work", "팀", "업무를 직업에 맞는 동료에게 배정한다 (코드 작업은 거의 항상)",
      [Param("task", "str", "업무 내용", True),
       Param("to", "str", "담당자 (비우면 자동 선택)", False),
       Param("priority", "enum", "우선순위", False, "보통", ("낮음", "보통", "높음", "긴급"))],
      triggers=(r"(?P<task>.+?)\s*(?:누구에게|담당자|팀에)\s*(?:맡겨|배정)",),
      usage="로그인 API 구현을 팀에 맡겨", native=True)
def t_delegate_work(w: World, a, task="", to="", priority="보통", **_):
    title = str(task or "").strip()[:60] or "새 업무"
    kind, roles = route_for(title)
    if to:
        tgt = _ag(w, to, None)
        why = "지정"
    else:
        tgt, _role, why = pick_teammate(w, a, title)
    if tgt is None or tgt is a:
        return ToolResult(False, "배정할 동료를 찾지 못했어요.")

    item = {"id": w._task_no, "title": title, "priority": priority, "owner": tgt.name,
            "done": False, "by": a.name, "kind": kind}
    w._task_no += 1
    w.tasks.append(item)
    try:
        tgt.assign_task(item)
    except Exception:                                          # noqa: BLE001
        tgt.state = "work"

    _say(a, f"{tgt.name}님, '{title}' 부탁드려요. ({why})", 7)
    _say(tgt, f"네, {kind} 건은 제가 맡을게요.", 7)
    w.notify(f"{a.name} → {tgt.name} : {title}", 5)
    return ToolResult(True, f"{tgt.name}({tgt.role}) ← #{item['id']} {title} · {kind} · {priority}",
                      {"task": item, "why": why, "kind": kind})


# --------------------------------------------------------------------------
# 자동 배정 (모델이 없어도 동작)
# --------------------------------------------------------------------------
def auto_delegate(world: World, caller, text: str) -> ToolResult | None:
    """코드 작업이면 담당 직원에게 자동 배정. 이미 그 직업이면 배정하지 않는다."""
    if caller is None or not is_code_work(text):
        return None
    tgt, role, why = pick_teammate(world, caller, text)
    if tgt is None:
        return None
    if tgt is caller or (role and caller.role == role):
        return None                    # 이미 담당 직업이면 직접 한다
    kind, _ = route_for(text)
    return t_delegate_work(world, caller, task=text, to=tgt.name, priority="보통")


def auto_delegate_args(world: World, caller, text: str) -> dict | None:
    """코드 작업이면 delegate_work 인자를 돌려준다 (월드 호출은 호출자가)."""
    if caller is None or not is_code_work(text):
        return None
    tgt, role, _why = pick_teammate(world, caller, text)
    if tgt is None or tgt is caller or (role and caller.role == role):
        return None
    return {"task": str(text)[:60], "to": tgt.name, "priority": "보통"}


def team_summary(world: World) -> str:
    """현재 팀 구성 요약 (프롬프트에 넣어 모델이 담당을 고르게 한다)."""
    rows = []
    for a in world.agents:
        n = open_tasks(world, a.name)
        rows.append(f"{a.name}({a.role}, 업무 {n})")
    return " · ".join(rows)


def role_guide() -> str:
    """직업별 담당 안내 (프롬프트용, 짧게)."""
    lines = []
    for kind, _keys, roles in WORK_ROUTES:
        lines.append(f"{kind}→{roles[0]}")
    return ", ".join(lines)

# --------------------------------------------------------------------------
# 도구: dispatch_orders — 상사가 직원들에게 명령을 내린다
# --------------------------------------------------------------------------
def is_boss(agent) -> bool:
    """상사/팀장/매니저 역할인지."""
    try:
        return bool(agent) and ("상사" in (agent.role or "") or "팀장" in (agent.role or "")
                                or "매니저" in (agent.role or ""))
    except Exception:                                          # noqa: BLE001
        return False


_ORDER_RULES = (
    (r"api|서버|db|데이터베이스|쿼리|백엔드|로그인|결제|인증", "백엔드 엔지니어"),
    (r"ui|화면|버튼|디자인|색|레이아웃|css|스타일", "프론트엔드 엔지니어"),
    (r"테스트|버그|검증|qa|오류|에러", "QA 엔지니어"),
    (r"배포|도커|ci|릴리즈|운영", "DevOps"),
    (r"데이터|분석|지표|통계|리포트", "데이터 분석가"),
    (r"안드로이드|모바일|앱|apk|ios", "모바일 개발자"),
    (r"문서|가이드|readme|설명서|정리", "테크니컬 라이터"),
    (r"보안|권한|취약|암호화", "보안 엔지니어"),
    (r"마케팅|홍보|광고|sns", "마케터"),
    (r"회의|일정|계획|우선순위", "PM"),
)


def split_goal(world: World, caller, goal: str) -> list[dict]:
    """목표 문장을 직업별 지시로 나눈다."""
    text = str(goal or "").strip()
    orders: list[dict] = []
    seen: set[str] = set()
    for pat, role in _ORDER_RULES:
        if not re.search(pat, text, re.I):
            continue
        tgt = next((x for x in world.agents if x is not caller and x.role == role), None)
        if tgt is None:
            key = role.split()[0]
            tgt = next((x for x in world.agents if x is not caller and key in (x.role or "")), None)
        if tgt is not None and tgt.name not in seen:
            seen.add(tgt.name)
            orders.append({"to": tgt.name, "title": text[:70]})
        if len(orders) >= 4:
            break
    if not orders:
        others = [x for x in world.agents if x is not caller][:2]
        for i, x in enumerate(others):
            orders.append({"to": x.name,
                           "title": (text + (f" ({i + 1}파트)" if len(others) > 1 else ""))[:70]})
    return orders


@tool("dispatch_orders", "팀", "상사가 직원들에게 업무를 나눠 지시한다",
      [Param("goal", "str", "직원들에게 내릴 지시 내용", True),
       Param("to", "str", "특정 직원에게만 지시할 때 이름", False)],
      triggers=(r"(?P<goal>.+?)\s*(?:지시|명령|시키|맡겨|나눠)",),
      usage="로그인 API 고치고 화면도 고쳐줘. 테스트랑 배포도 해", native=True)
def t_dispatch_orders(w: World, a, goal="", to="", **_):
    text = str(goal or "").strip()
    if not text:
        return ToolResult(False, "지시할 내용이 없어요.")
    if to:
        orders = [{"to": to, "title": text[:70]}]
    else:
        orders = split_goal(w, a, text)
    done: list[str] = []
    for o in orders[:6]:
        tgt = _ag(w, o["to"], None)
        if tgt is None or tgt is a:
            continue
        title = str(o.get("title") or text)[:70]
        item = {"id": w._task_no, "title": title, "priority": "높음",
                "owner": tgt.name, "done": False, "by": a.name, "kind": "지시"}
        w._task_no += 1
        w.tasks.append(item)
        try:
            tgt.assign_task(item)
            tgt.paused = False
        except Exception:                                      # noqa: BLE001
            tgt.state = "work"
        _say(tgt, f"상사 지시: {title}", 7)
        done.append(f"{tgt.name}({tgt.role}) ← #{item['id']} {title}")
    if not done:
        return ToolResult(False, "지시할 직원을 찾지 못했어요.")
    _say(a, f"지시 완료! {len(done)}명에게 맡겼어요.", 7)
    w.notify(f"{a.name} 지시 → {len(done)}명", 5)
    return ToolResult(True, "상사 지시: " + " / ".join(done), {"orders": done})


def auto_dispatch_args(world: World, caller, text: str) -> dict | None:
    """상사에게 말하면 항상 직원 지시로 이어진다."""
    if not is_boss(caller):
        return None
    if not str(text or "").strip():
        return None
    return {"goal": str(text).strip()[:200]}


# --------------------------------------------------------------------------
# 도구: talk_to_agent — 직원끼리 대화 (질문·전달·협의)
# --------------------------------------------------------------------------
@tool("talk_to_agent", "팀", "동료와 직접 대화한다 (질문·전달·협의). 업무 요청이면 그 동료에게 업무로 배정된다",
      [Param("agent", "str", "대화할 동료 이름", True),
       Param("message", "str", "전할 말이나 질문", True)],
      triggers=(r"(?P<agent>[\w가-힣]{1,8})\s*(?:에게|한테|랑|와)\s*(?P<message>.+?)\s*(?:전해|말해|물어|알려|협의)",),
      usage="서연에게 로그인 화면 확인해 달라고 전해", native=True)
def t_talk_to_agent(w: World, a, agent="", message="", **_):
    tgt = _ag(w, agent, None)
    if tgt is None or tgt is a:
        return ToolResult(False, "대화할 동료를 찾지 못했어요.")
    q = str(message or "").strip() or "지금 상황 공유해 주세요."
    _say(a, f"{tgt.name}님, {q}", 6)
    reply = ""
    try:
        reply, _src = ai_client.ask([
            {"role": "system", "content": f"너는 픽셀 오피스의 {tgt.name}({tgt.role})이다. "
                                          f"성격: {tgt.persona}. 동료 {a.name}({a.role})과 대화 중이다. "
                                          f"한국어 존댓말 1~3문장으로 답하고 필요하면 맡을 일을 제안한다."},
            {"role": "user", "content": q}], fallback_user_text=q, wait=15)
    except Exception:
        reply = ""
    if not reply:
        reply = "확인해서 알려드릴게요!"
    _say(tgt, reply, 9)
    try:
        tgt.history.append(("user", f"{a.name}: {q}"))
        tgt.history.append(("assistant", reply))
        a.history.append(("assistant", f"→ {tgt.name}: {q}"))
    except Exception:
        pass
    w.notify(f"💬 {a.name} ↔ {tgt.name}", 4)
    # 업무 요청이면 실제 업무로 배정
    if re.search(r"해\s*줘|해줘|부탁|맡아|진행|수정|고쳐|만들", q):
        item = {"id": w._task_no, "title": q[:60], "priority": "보통", "owner": tgt.name,
                "done": False, "by": a.name, "kind": "대화"}
        w._task_no += 1
        w.tasks.append(item)
        try:
            tgt.assign_task(item)
            tgt.paused = False
        except Exception:
            tgt.state = "work"
    return ToolResult(True, f"{a.name} → {tgt.name}: \"{q[:40]}\" / 답: {reply[:60]}")


def auto_talk_args(world: World, caller, text: str) -> dict | None:
    """'서연에게 ~ 전해' 같은 표현이면 대화 도구로 연결."""
    m = re.search(r"([\w가-힣]{1,8})\s*(?:에게|한테|랑|와)\s*(.+?)\s*(?:전해|말해|물어|알려)", text or "")
    if not m:
        return None
    return {"agent": m.group(1), "message": m.group(2).strip()}
