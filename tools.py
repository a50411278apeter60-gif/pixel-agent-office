"""
tools.py -- AI 직원이 실제로 쓸 수 있는 도구 50개
=================================================
각 도구는 사무실 세계(Office / Agent / World)를 **진짜로** 바꿉니다.
말풍선, 이동, 상태, 업무 보드, 빌드/서버 상태, 커피 잔량, 회의록까지 전부 반영됩니다.

  * Tool          : 이름 / 분류 / 설명 / 파라미터 / 실행함수 / 자연어 트리거
  * World         : 도구들이 공유하는 사무실 상태 + 호출 로그
  * plan(text)    : 한국어/영어 문장 → 실행할 도구 목록 (규칙 기반, 모델 없이도 동작)
  * World.call()  : 인자 보정 + 예외 방어 + 로그 기록까지 책임지는 단일 실행 경로

분류(7): 이동 · 대화 · 업무 · 회의 · 개발 · 휴식 · 정보
"""

from __future__ import annotations

import ast
import datetime
import math
import operator
import random
import re
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Iterable

CATS = ["이동", "대화", "업무", "회의", "개발", "휴식", "정보",
        "파일", "코드", "웹", "실행", "깃", "팀", "미리보기", "유틸"]
CAT_DESC = {
    "이동": "직원을 실제로 걸어가게 만든다 (A* 길찾기)",
    "대화": "말풍선 · 귓속말 · 전원 공지 · 동료 AI 호출",
    "업무": "업무 보드 · 메모 · 집중 타이머",
    "회의": "회의 예약 · 참석 · 회의록",
    "개발": "빌드 · 테스트 · 배포 · PR · 서버",
    "휴식": "커피 · 휴식 · 화분",
    "정보": "시각 · 현황 · 직원 · 계산",
    "파일": "실제 파일 읽기/쓰기/복사/삭제",
    "코드": "문법 검사 · grep · TODO · 줄 수 · CSV/JSON",
    "웹": "HTTP · 검색 · 헤드리스 브라우저 · 스크린샷",
    "실행": "셸 명령 · 파이썬 실행 · pip · pytest",
    "깃": "git status/diff/commit",
    "팀": "업무 배정 · 업무량 · 직원 추가/직책 변경",
    "미리보기": "HTML/이미지 바로 열기",
    "유틸": "해시 · base64",
}

PRIORITIES = ("낮음", "보통", "높음", "긴급")
MOODS = ("평온", "집중", "신남", "피곤", "짜증", "뿌듯")


# --------------------------------------------------------------------------
# 자료 구조
# --------------------------------------------------------------------------
@dataclass
class Param:
    name: str
    type: str = "str"          # str | int | float | bool | enum
    desc: str = ""
    required: bool = False
    default: Any = None
    choices: tuple = ()

    def label(self) -> str:
        t = self.type if self.type != "enum" else "|".join(self.choices)
        return f"{self.name}:{t}" + ("" if self.required else "?")


@dataclass
class ToolResult:
    ok: bool = True
    msg: str = ""
    data: dict = field(default_factory=dict)


@dataclass
class Tool:
    name: str
    cat: str
    desc: str
    params: list[Param]
    run: Callable
    triggers: tuple = ()
    usage: str = ""
    native: bool = False        # True = 네이티브 전용(브라우저 단독 실행 불가)
    mobile: bool = False        # True = 안드로이드 앱에서도 동작(Termux/앱 저장소)

    def signature(self) -> str:
        return f"{self.name}({', '.join(p.name for p in self.params)})"


@dataclass
class Call:
    agent: str
    tool: str
    args: dict
    ok: bool
    msg: str
    at: str
    ms: float = 0.0

    def line(self) -> str:
        return f"{self.agent} → {self.tool}({_short_args(self.args)})"


def _short_args(args: dict) -> str:
    if not args:
        return ""
    bits = []
    for k, v in list(args.items())[:2]:
        s = str(v)
        bits.append(f"{k}={s[:16] + ('…' if len(s) > 16 else '')}")
    return ", ".join(bits)


TOOLS: dict[str, Tool] = {}


def tool(name: str, cat: str, desc: str, params: Iterable[Param] = (),
         triggers: Iterable[str] = (), usage: str = "", native: bool = False,
         mobile: bool = False):
    def deco(fn):
        trig = (triggers,) if isinstance(triggers, str) else tuple(triggers)
        TOOLS[name] = Tool(name, cat, desc, list(params), fn, trig, usage, native, mobile)
        return fn
    return deco


# --------------------------------------------------------------------------
# 공용 유틸
# --------------------------------------------------------------------------
def _now() -> str:
    return datetime.datetime.now().strftime("%H:%M")


_STAGE = {"brew_coffee": 1, "drink_coffee": 2, "create_task": 0, "book_meeting": 0, "open_pr": 0, "create_ticket": 0, "write_note": 0,
          "assign_task": 1, "set_priority": 1, "complete_task": 1, "join_meeting": 1,
          "cancel_meeting": 1, "review_pr": 1, "merge_pr": 2, "close_ticket": 1}

_JUNK = {"이", "가", "은", "는", "을", "를", "해", "줘", "좀", "해줘", "pr", "pr 올려",
         "올려", "빌드", "배포", "테스트", "회의", "메모", "티켓", "계산", "공지", "말해"}

_SUFFIX = ("에게", "한테", "님", "씨", "이", "가", "은", "는", "야", "아", "도", "만")


def _norm(s) -> str:
    return re.sub(r"\s+", "", str(s or "")).lower()


def _ag(w: "World", who, caller=None):
    """이름/직책/'나' 로 에이전트 찾기. 조사(서연이 → 서연)도 떼어낸다."""
    if who is None or _norm(who) in ("", "나", "me", "self", "본인"):
        return caller
    key = _norm(who)
    cands = [key]
    for suf in _SUFFIX:
        if key.endswith(suf) and len(key) > len(suf):
            cands.append(key[: -len(suf)])
    if any(c in ("나", "me", "self", "본인", "내") for c in cands):
        return caller
    for cand in cands:
        for a in w.agents:
            if _norm(a.name) == cand:
                return a
    for cand in cands:
        for a in w.agents:
            if len(cand) >= 1 and _norm(a.name).startswith(cand):
                return a
    for cand in cands:
        for a in w.agents:
            if len(cand) >= 2 and cand in _norm(a.role):
                return a
    return None if who is not None else caller


def _tile_of(agent) -> tuple[int, int]:
    from office import TILE
    return int(agent.px // TILE), int(agent.py // TILE)


def _walk_to(w: "World", agent, tile, state: str) -> bool:
    if w.office is None or agent is None:
        return False
    agent._go_to(tile, state)
    return True


def _say(agent, text: str, sec: float = 7.0):
    if agent is not None:
        agent.say(text, sec)


def _next_id(items: list[dict], start: int) -> int:
    return max([i.get("id", 0) for i in items] + [start - 1]) + 1


def _find_task(w: "World", ref) -> dict | None:
    if not w.tasks:
        return None
    if ref is None and getattr(w, "last_task", None) in w.tasks:
        return w.last_task
    s = str(ref).strip()
    if s.isdigit():
        for t in w.tasks:
            if t["id"] == int(s):
                return t
    for t in w.tasks:
        if s and s.lower() in t["title"].lower():
            return t
    return w.tasks[0]


# --------------------------------------------------------------------------
# 사무실 세계 상태
# --------------------------------------------------------------------------
class World:
    """도구들이 공유하는 사무실 상태. UI가 이 객체를 그대로 읽어서 보여준다."""

    def __init__(self, office=None, agents: list | None = None):
        self.office = office
        self.agents: list = list(agents or [])
        self.ask_fn: Callable | None = None      # 다른 직원에게 물어볼 때 쓰는 AI 호출
        self.tasks: list[dict] = []
        self.meetings: list[dict] = []
        self.notes: list[dict] = []
        self.tickets: list[dict] = []
        self.prs: list[dict] = []
        self.minutes: list[dict] = []
        self.builds: list[dict] = []
        self.worklog: list[dict] = []
        self.focus: dict[int, dict] = {}
        self.log: list[Call] = []
        self.notice = ""
        self.notice_t = 0.0
        self.coffee_level = 78
        self.server = {"up": True, "load": 21, "restarts": 0, "version": "1.4.2"}
        self.plant_water = 0.0
        self.idea_i = 0
        self.t = 0.0
        self._task_no = 1
        self.last_task: dict | None = None
        self._meeting_no = 1
        self._ticket_no = 431
        self._pr_no = 88
        self._build_no = 12
        self._rng = random.Random(4)
        self._seed_demo()

    # ---------------------------------------------------------- 초기 상태 --
    def _seed_demo(self):
        for title, pri in (("로그인 리팩터링", "높음"), ("모바일 레이아웃 QA", "보통"),
                           ("결제 웹훅 재시도", "긴급")):
            self.tasks.append({"id": self._task_no, "title": title, "priority": pri,
                               "owner": self.agents[(self._task_no) % max(1, len(self.agents))].name
                               if self.agents else "나", "done": False})
            self._task_no += 1
        self.builds.append({"no": self._build_no, "ok": True, "tests": 42, "fail": 0,
                            "at": _now(), "by": "CI"})

    # ------------------------------------------------------------- 상태 갱신 --
    def tick(self, dt: float):
        self.t += dt
        if self.notice_t > 0:
            self.notice_t -= dt
        # 서버 부하 시뮬레이션
        base = 18 + 14 * math.sin(self.t * 0.11) + self._rng.uniform(-2, 2)
        if not self.server["up"]:
            base = 0
        self.server["load"] = max(1, min(99, int(base)))
        # 집중 타이머 만료
        for idx in list(self.focus):
            f = self.focus[idx]
            if time.time() >= f["until"]:
                a = next((x for x in self.agents if x.idx == idx), None)
                _say(a, f"집중 {f['minutes']}분 끝! 🎉")
                self.focus.pop(idx, None)

    def notify(self, text: str, sec: float = 5.0):
        self.notice = text
        self.notice_t = sec

    # ------------------------------------------------------------- 실행 경로 --
    def call(self, caller, name: str, args: dict | None = None) -> Call:
        args = dict(args or {})
        tl = TOOLS.get(name)
        stamp = _now()
        if tl is None:
            c = Call(getattr(caller, "name", "?"), name, args, False,
                     f"그런 도구는 없어요: {name}", stamp)
            self.log.append(c)
            return c
        clean = {}
        if not tl.params:
            # 파라미터 선언이 없는 도구(예: dispatch_orders)는 받은 인자를 그대로 넘긴다
            clean = dict(args or {})
        for p in tl.params:
            v = args.get(p.name, None)
            if v is None or (isinstance(v, str) and not v.strip()):
                if p.default is not None:
                    clean[p.name] = p.default
                continue
            if p.type == "int":
                try:
                    clean[p.name] = int(float(str(v).strip()))
                except Exception:
                    clean[p.name] = p.default if p.default is not None else 0
            elif p.type == "float":
                try:
                    clean[p.name] = float(str(v).strip())
                except Exception:
                    clean[p.name] = p.default if p.default is not None else 0.0
            elif p.type == "bool":
                clean[p.name] = str(v).lower() in ("1", "true", "yes", "y", "네", "예")
            elif p.type == "enum" and p.choices and str(v) not in p.choices:
                clean[p.name] = p.default if p.default is not None else p.choices[0]
            else:
                clean[p.name] = str(v).strip()
        t0 = time.perf_counter()
        try:
            res = tl.run(self, caller, **clean)
            if isinstance(res, str):
                res = ToolResult(True, res, {})
            elif isinstance(res, tuple):
                res = ToolResult(bool(res[0]), str(res[1]), {})
            elif res is None:
                res = ToolResult(True, "완료했어요.", {})
        except Exception as exc:                      # 도구 하나가 앱을 죽이면 안 됨
            res = ToolResult(False, f"도구 실행 중 문제가 생겼어요 ({type(exc).__name__}).", {})
        ms = (time.perf_counter() - t0) * 1000
        c = Call(getattr(caller, "name", "?"), name, clean, res.ok, res.msg, stamp, ms)
        self.log.append(c)
        if len(self.log) > 200:
            del self.log[:100]
        self.notify(("✅ " if res.ok else "⚠️ ") + res.msg, 4.0)
        return c

    # --------------------------------------------------------------- 보드 --
    def board(self) -> list[tuple[str, str, bool]]:
        open_tasks = [t for t in self.tasks if not t["done"]]
        last = self.builds[-1] if self.builds else None
        return [
            ("빌드", f"#{last['no']} {'통과' if last['ok'] else '실패'}" if last else "없음",
             bool(last and last["ok"])),
            ("서버", f"{self.server['load']}%" if self.server["up"] else "다운", self.server["up"]),
            ("커피", f"{self.coffee_level}%", self.coffee_level > 20),
            ("할 일", f"{len(open_tasks)}개", len(open_tasks) < 6),
            ("회의", f"{len(self.meetings)}건", True),
            ("집중", f"{len(self.focus)}명", True),
        ]

    def stats(self) -> dict:
        return {
            "직원": len(self.agents),
            "열린 업무": len([t for t in self.tasks if not t["done"]]),
            "회의": len(self.meetings),
            "티켓": len([t for t in self.tickets if t["status"] == "열림"]),
            "PR": len([p for p in self.prs if p["status"] != "머지"]),
            "빌드": len(self.builds),
            "커피": self.coffee_level,
            "서버": self.server["load"] if self.server["up"] else "다운",
        }


# ==========================================================================
# 1) 이동 (6)
# ==========================================================================
@tool("move_to_desk", "이동", "자기 책상으로 걸어가서 코딩 상태가 된다",
      triggers=(r"(책상|자리|데스크)(으로|로|에)?\s*(가|돌아|복귀|앉)", r"go to (my )?desk"),
      usage="내 자리로 돌아가")
def t_move_desk(w: World, a, **_):
    if not _walk_to(w, a, a.home, "work"):
        return ToolResult(False, "책상을 찾지 못했어요.")
    _say(a, "자리로 돌아갑니다 💻")
    return ToolResult(True, f"{a.name}이(가) 책상으로 복귀했어요.", {"tile": a.home})


@tool("move_to_coffee", "이동", "커피 머신 앞으로 이동한다",
      triggers=(r"커피\s*(머신|포트|타러|마시러)", r"coffee (machine|run)"),
      usage="커피 타러 가")
def t_move_coffee(w: World, a, **_):
    if not _walk_to(w, a, w.office.coffee_point(), "coffee"):
        return ToolResult(False, "커피 머신 위치를 몰라요.")
    _say(a, "커피 타러 갑니다 ☕")
    return ToolResult(True, f"{a.name}이(가) 커피 머신으로 이동했어요.")


@tool("move_to_meeting", "이동", "회의실 테이블로 이동한다",
      triggers=(r"회의실(로|에)?\s*(가|이동|들어)", r"go to (the )?meeting"),
      usage="회의실로 가")
def t_move_meeting(w: World, a, **_):
    if not _walk_to(w, a, w.office.meeting_point(), "meeting"):
        return ToolResult(False, "회의실 위치를 몰라요.")
    _say(a, "회의실로 이동합니다 🚶")
    return ToolResult(True, f"{a.name}이(가) 회의실로 이동했어요.")


@tool("move_to_agent", "이동", "다른 직원 옆으로 걸어간다",
      [Param("agent", "str", "찾아갈 직원 이름", True)],
      triggers=(r"(?P<agent>[\w가-힣]+)\s*(에게|한테|옆으로|쪽으로)\s*(가|가서|이동)",),
      usage="서연이 옆으로 가")
def t_move_agent(w: World, a, agent=None, **_):
    tgt = _ag(w, agent, None)
    if tgt is None or tgt is a:
        # 이름이 '나' 로 해석된 경우엔 다른 직원으로
        tgt = next((x for x in w.agents if x is not a), None)
    if tgt is None or tgt is a:
        return ToolResult(False, "그 직원을 찾지 못했어요.")
    tx, ty = _tile_of(tgt)
    tile = w.office._nearest_walkable((tx, ty)) if hasattr(w.office, "_nearest_walkable") else (tx, ty)
    _walk_to(w, a, tile, "walk")
    _say(a, f"{tgt.name}님 옆으로 갑니다 👋")
    return ToolResult(True, f"{a.name}이(가) {tgt.name} 옆으로 이동했어요.")


@tool("wander", "이동", "아무 데나 어슬렁어슬렁 걷는다",
      triggers=(r"(산책|어슬렁|돌아다|배회|걷)", r"wander|stroll"),
      usage="좀 돌아다녀봐")
def t_wander(w: World, a, **_):
    if not _walk_to(w, a, w.office.random_walkable(), "walk"):
        return ToolResult(False, "이동할 곳을 찾지 못했어요.")
    _say(a, "잠깐 사무실 한 바퀴 돌아볼게요.")
    return ToolResult(True, f"{a.name}이(가) 사무실을 배회 중이에요.")


@tool("go_to_xy", "이동", "지정한 타일 좌표로 이동한다 (x:1~22, y:2~13)",
      [Param("x", "int", "가로 타일", True), Param("y", "int", "세로 타일", True)],
      triggers=(r"좌표\s*(?P<x>\d+)\s*[, ]\s*(?P<y>\d+)",),
      usage="좌표 12 8 로 가")
def t_go_xy(w: World, a, x=12, y=8, **_):
    from office import COLS, ROWS
    x = max(1, min(COLS - 2, int(x)))
    y = max(2, min(ROWS - 2, int(y)))
    if not w.office.walkable(x, y):
        x, y = w.office._nearest_walkable((x, y))
    _walk_to(w, a, (x, y), "walk")
    return ToolResult(True, f"{a.name}이(가) ({x}, {y}) 로 이동 중이에요.", {"x": x, "y": y})


# ==========================================================================
# 2) 대화 (6)
# ==========================================================================
@tool("say", "대화", "말풍선으로 한마디 한다",
      [Param("text", "str", "할 말", True)],
      triggers=(r"(말해|외쳐|소리쳐|한마디)", r"\bsay\b"),
      usage="'배포 시작합니다' 라고 말해")
def t_say(w: World, a, text="", **_):
    text = text or "안녕하세요!"
    _say(a, text, 8)
    return ToolResult(True, f"{a.name}: “{text}”")


@tool("whisper", "대화", "특정 직원에게만 조용히 말한다",
      [Param("agent", "str", "대상 직원", True), Param("text", "str", "속삭일 말", True)],
      triggers=(r"(?P<agent>[\w가-힣]+)\s*(에게|한테)\s*(귓속말|속삭|살짝)",),
      usage="지호에게 귓속말로 '테스트 깨졌어'")
def t_whisper(w: World, a, agent=None, text="", **_):
    tgt = _ag(w, agent, None)
    if tgt is None or tgt is a:
        return ToolResult(False, "대상 직원을 찾지 못했어요.")
    text = text or "잠깐 얘기 좀 할 수 있어요?"
    _say(tgt, f"(속닥) {text}", 7)
    return ToolResult(True, f"{a.name} → {tgt.name} 귓속말: “{text}”")


@tool("broadcast", "대화", "사무실 전원에게 공지한다",
      [Param("text", "str", "공지 내용", True)],
      triggers=(r"(?:전원|모두|다들|전체).{0,24}(?:공지|알려|말해|방송|외쳐)", r"\bbroadcast\b"),
      usage="전원에게 '잠깐 회의합시다' 공지해")
def t_broadcast(w: World, a, text="", **_):
    text = text or "다들 잠깐 손 비워주세요!"
    for ag in w.agents:
        _say(ag, f"📢 {text}", 8)
    w.notify(f"📢 {text}", 6)
    return ToolResult(True, f"전원 공지: “{text}” ({len(w.agents)}명)")


@tool("ask_colleague", "대화", "동료에게 질문하고 AI 답변을 받아온다",
      [Param("agent", "str", "물어볼 동료", True), Param("question", "str", "질문", True)],
      triggers=(r"(?P<agent>[\w가-힣]+)\s*(에게|한테)\s*(물어|질문|물어봐)",
                r"(물어봐|질문해)\s*(?P<agent>[\w가-힣]+)?"),
      usage="도윤에게 '빌드 왜 깨졌어?' 물어봐")
def t_ask_colleague(w: World, a, agent=None, question="", **_):
    tgt = _ag(w, agent, None)
    if tgt is None or tgt is a:
        return ToolResult(False, "물어볼 동료를 찾지 못했어요.")
    question = question or "지금 뭐 하고 있어요?"
    _say(a, f"{tgt.name}님, {question}", 5)
    reply = ""
    if w.ask_fn is not None:
        msgs = None
        try:
            import ai_client as _ac
            msgs = _ac.collab(tgt, a, question, topic=getattr(w, "topic", ""))
        except Exception:
            msgs = [{"role": "system", "content":
                     f"너는 픽셀 오피스의 {tgt.name}({tgt.role})이다. 성격: {tgt.persona}. "
                     f"동료 {a.name}의 질문에 한국어 존댓말 1~2문장으로 답한다."},
                    {"role": "user", "content": question}]
        try:
            reply, _src = w.ask_fn(msgs)
        except Exception:
            reply = ""
    if not reply:
        reply = w._rng.choice(["지금 확인해볼게요!", "그건 제가 보고 있을게요.",
                               "조금만 기다려 주세요, 거의 다 됐어요."])
    _say(tgt, reply, 9)
    return ToolResult(True, f"{tgt.name}: “{reply}”", {"question": question})


@tool("set_mood", "대화", "기분/컨디션을 바꾼다",
      [Param("mood", "enum", "기분", True, "평온", MOODS)],
      triggers=(r"(기분|컨디션|무드)\s*(을|를|:)?\s*(?P<mood>평온|집중|신남|피곤|짜증|뿌듯)",),
      usage="기분을 신남으로 바꿔")
def t_set_mood(w: World, a, mood="평온", **_):
    a.mood = mood
    face = {"평온": "😌", "집중": "🧠", "신남": "😄", "피곤": "😪", "짜증": "😤", "뿌듯": "😎"}[mood]
    _say(a, f"기분 {mood} {face}", 5)
    return ToolResult(True, f"{a.name}의 기분이 '{mood}' 이(가) 되었어요.")


@tool("compliment", "대화", "동료를 칭찬해서 사기를 올린다",
      [Param("agent", "str", "칭찬할 동료", True), Param("text", "str", "칭찬 내용", False)],
      triggers=(r"(칭찬|고마워|멋지|잘했)",),
      usage="서연이 칭찬해줘")
def t_compliment(w: World, a, agent=None, text="", **_):
    tgt = _ag(w, agent, None) or a
    text = text or "오늘 작업 정말 깔끔했어요!"
    tgt.mood = "뿌듯"
    _say(tgt, f"칭찬 감사합니다! {w._rng.choice(['힘이 나네요 😊', '더 잘할게요!', '뿌듯하네요 ✨'])}", 7)
    return ToolResult(True, f"{a.name} → {tgt.name} 칭찬: “{text}”")


# ==========================================================================
# 3) 업무 (12)
# ==========================================================================
@tool("create_task", "업무", "업무 보드에 새 할 일을 추가한다",
      [Param("title", "str", "할 일 제목", True),
       Param("priority", "enum", "우선순위", False, "보통", PRIORITIES)],
      triggers=(r"(할 일|태스크|업무|todo)\s*(추가|만들|등록|생성)", r"(추가|등록)해"),
      usage="'API 문서 정리' 할 일 추가해")
def t_create_task(w: World, a, title="", priority="보통", **_):
    title = (title or "").strip() or "새 업무"
    task = {"id": w._task_no, "title": title[:40], "priority": priority,
            "owner": a.name, "done": False, "by": a.name}
    w.tasks.append(task)
    w.last_task = task
    w._task_no += 1
    _say(a, f"할 일 추가: {task['title']} ({priority})")
    return ToolResult(True, f"할 일 #{task['id']} '{task['title']}' 추가했어요. ({priority})", task)


@tool("list_tasks", "업무", "업무 보드의 할 일 목록을 본다",
      [Param("only_open", "bool", "안 끝난 것만", False, True)],
      triggers=(r"(?:할 ?일|태스크|업무)\s*(?:목록|리스트|뭐|보여|알려|있)", r"^\s*(?:할 ?일|태스크)\??\s*$", r"list tasks"),
      usage="할 일 목록 보여줘")
def t_list_tasks(w: World, a, only_open=True, **_):
    items = [t for t in w.tasks if (not only_open) or not t["done"]]
    if not items:
        return ToolResult(True, "할 일이 하나도 없어요. 깔끔하네요!")
    txt = " / ".join(f"#{t['id']} {t['title']}({t['priority']}{', 완료' if t['done'] else ''})"
                     for t in items[:6])
    _say(a, f"할 일 {len(items)}개: {txt[:70]}", 9)
    return ToolResult(True, f"할 일 {len(items)}개 — {txt}", {"count": len(items)})


@tool("complete_task", "업무", "할 일을 완료 처리한다",
      [Param("task", "str", "할 일 번호 또는 제목", True)],
      triggers=(r"(할 일|태스크|업무)\s*(?P<task>\d+|[\w가-힣]+)?\s*(완료|끝냈|다 했|done)",),
      usage="2번 할 일 완료")
def t_complete_task(w: World, a, task=None, **_):
    t = _find_task(w, task)
    if not t:
        return ToolResult(False, "완료할 할 일이 없어요.")
    t["done"] = True
    _say(a, f"'{t['title']}' 완료! ✅")
    return ToolResult(True, f"할 일 #{t['id']} '{t['title']}' 완료 처리했어요.", t)


@tool("assign_task", "업무", "할 일을 다른 직원에게 배정한다",
      [Param("task", "str", "할 일", True), Param("agent", "str", "담당자", True)],
      triggers=(r"(?:할 ?일|태스크|업무)\s*(?P<task>\d+)?.*?(?P<agent>[\w가-힣]{1,8})(?:에게|한테).*(?:맡|배정|할당|assign)",
                r"(?:맡겨|배정해|할당해)\s*$"),
      usage="1번 할 일을 하늘에게 맡겨")
def t_assign_task(w: World, a, task=None, agent=None, **_):
    t = _find_task(w, task)
    tgt = _ag(w, agent, a)
    if not t or not tgt:
        return ToolResult(False, "할 일이나 담당자를 찾지 못했어요.")
    t["owner"] = tgt.name
    _say(tgt, f"'{t['title']}' 제가 맡을게요!")
    return ToolResult(True, f"할 일 #{t['id']} → {tgt.name} 배정 완료.", t)


@tool("set_priority", "업무", "할 일의 우선순위를 바꾼다",
      [Param("task", "str", "할 일", True),
       Param("priority", "enum", "우선순위", True, "높음", PRIORITIES)],
      triggers=(r"(우선순위|중요도)\s*(을|를)?\s*(?P<priority>낮음|보통|높음|긴급)",),
      usage="이 할 일 우선순위 긴급으로")
def t_set_priority(w: World, a, task=None, priority="높음", **_):
    t = _find_task(w, task)
    if not t:
        return ToolResult(False, "해당 할 일이 없어요.")
    t["priority"] = priority
    return ToolResult(True, f"할 일 #{t['id']} 우선순위 → {priority}.", t)


@tool("delete_task", "업무", "할 일을 보드에서 지운다",
      [Param("task", "str", "할 일", True)],
      triggers=(r"(할 일|태스크)\s*(?P<task>\d+|[\w가-힣]+)?\s*(삭제|지워|없애)",),
      usage="3번 할 일 지워")
def t_delete_task(w: World, a, task=None, **_):
    t = _find_task(w, task)
    if not t:
        return ToolResult(False, "지울 할 일이 없어요.")
    w.tasks.remove(t)
    return ToolResult(True, f"할 일 #{t['id']} '{t['title']}' 삭제했어요.")


@tool("start_focus", "업무", "집중 모드(뽀모도로)를 시작한다",
      [Param("minutes", "int", "집중 시간(분)", False, 25)],
      triggers=(r"(?P<minutes>\d+)\s*분\s*(?:동안\s*)?집중",
                r"집중\s*(?:모드)?\s*(?:시작|시작해|해|들어가|on)",
                r"뽀모도로\s*(?:시작|켜|on)?", r"\bfocus\b"),
      usage="25분 집중 시작")
def t_start_focus(w: World, a, minutes=25, **_):
    minutes = max(1, min(180, int(minutes)))
    w.focus[a.idx] = {"until": time.time() + minutes * 60, "minutes": minutes,
                      "started": _now(), "who": a.name}
    _walk_to(w, a, a.home, "work")
    _say(a, f"{minutes}분 집중 시작! 🔥")
    return ToolResult(True, f"{a.name}이(가) {minutes}분 집중 모드에 들어갔어요.")


@tool("stop_focus", "업무", "집중 모드를 끝낸다",
      triggers=(r"집중\s*(끝|종료|그만|해제)", r"stop focus"),
      usage="집중 끝내")
def t_stop_focus(w: World, a, **_):
    if a.idx not in w.focus:
        return ToolResult(False, "지금은 집중 모드가 아니에요.")
    f = w.focus.pop(a.idx)
    _say(a, f"집중 {f['minutes']}분 종료. 수고했어요!")
    return ToolResult(True, f"{a.name}의 집중 모드를 종료했어요.")


@tool("log_work", "업무", "작업 시간을 기록한다",
      [Param("minutes", "int", "걸린 시간(분)", True),
       Param("what", "str", "무슨 일이었는지", False)],
      triggers=(r"(?:작업|업무)\s*기록", r"(?P<minutes>\d+)\s*분\s*(?:동안\s*)?(?:작업|일)?\s*(?:기록|로그|했)",),
      usage="30분 로그인 작업 기록해")
def t_log_work(w: World, a, minutes=30, what="", **_):
    minutes = max(1, min(600, int(minutes)))
    what = re.sub(r"^\s*\d+\s*분\s*(동안)?\s*", "", what or "").strip()
    what = what or "일반 작업"
    w.worklog.append({"agent": a.name, "minutes": minutes, "what": what[:40], "at": _now()})
    total = sum(x["minutes"] for x in w.worklog)
    return ToolResult(True, f"{what} {minutes}분 기록. 누적 {total}분.", {"total": total})


@tool("write_note", "업무", "메모를 남긴다",
      [Param("text", "str", "메모 내용", True)],
      triggers=(r"(?:메모|노트)\s*(?:로|을|를|:)?\s*.{0,30}(?:해|남겨|써|쓰고|추가|저장)", r"\bwrite (a )?note\b"),
      usage="'내일 배포 준비' 메모해")
def t_write_note(w: World, a, text="", **_):
    text = (text or "").strip() or "메모"
    note = {"id": len(w.notes) + 1, "text": text[:80], "by": a.name, "at": _now()}
    w.notes.append(note)
    _say(a, f"메모 저장 📝 {text[:26]}")
    return ToolResult(True, f"메모 #{note['id']} 저장: “{note['text']}”", note)


@tool("read_notes", "업무", "최근 메모를 읽는다",
      triggers=(r"(?:메모|노트)\s*(?:읽|보여|뭐|목록)", r"(?:읽어봐|읽어줘)\s*$", r"\bread notes\b"),
      usage="메모 보여줘")
def t_read_notes(w: World, a, **_):
    if not w.notes:
        return ToolResult(True, "메모가 아직 없어요.")
    txt = " / ".join(f"#{n['id']} {n['text']}" for n in w.notes[-5:])
    _say(a, f"메모 {len(w.notes)}개: {txt[:70]}", 9)
    return ToolResult(True, f"메모 {len(w.notes)}개 — {txt}")


@tool("search_notes", "업무", "메모에서 키워드를 검색한다",
      [Param("query", "str", "검색어", True)],
      triggers=(r"메모\s*(에서|중에서)\s*(?P<query>[\w가-힣]+)", r"search notes"),
      usage="메모에서 배포 찾아")
def t_search_notes(w: World, a, query="", **_):
    q = (query or "").lower()
    hits = [n for n in w.notes if q and q in n["text"].lower()]
    if not hits:
        return ToolResult(True, f"'{query}' 가 들어간 메모는 없어요.")
    txt = " / ".join(f"#{n['id']} {n['text']}" for n in hits[:5])
    return ToolResult(True, f"'{query}' 검색 결과 {len(hits)}건 — {txt}")


# ==========================================================================
# 4) 회의 (5)
# ==========================================================================
@tool("book_meeting", "회의", "회의를 예약한다",
      [Param("topic", "str", "회의 주제", True),
       Param("at", "str", "시작 시각 (예: 15:00)", False, "15:00"),
       Param("minutes", "int", "길이(분)", False, 30)],
      triggers=(r"회의\s*(잡|예약|추가|소집)", r"(?P<at>\d{1,2})\s*시\s*(에)?\s*회의", r"book (a )?meeting"),
      usage="15시에 '스프린트 계획' 회의 잡아")
def t_book_meeting(w: World, a, topic="", at="15:00", minutes=30, **_):
    topic = topic or "정기 회의"
    m = {"id": w._meeting_no, "topic": topic[:40], "at": at, "minutes": int(minutes),
         "by": a.name, "joined": []}
    w.meetings.append(m)
    w._meeting_no += 1
    _say(a, f"회의 예약: {at} '{m['topic']}' 📅")
    return ToolResult(True, f"회의 #{m['id']} '{m['topic']}' {at} ({minutes}분) 예약했어요.", m)


@tool("list_meetings", "회의", "예약된 회의 목록을 본다",
      triggers=(r"회의\s*(?:목록|일정|뭐|보여|알려|있)", r"^\s*회의\??\s*$", r"list meetings"),
      usage="회의 일정 보여줘")
def t_list_meetings(w: World, a, **_):
    if not w.meetings:
        return ToolResult(True, "예약된 회의가 없어요.")
    txt = " / ".join(f"#{m['id']} {m['at']} {m['topic']}({len(m['joined'])}명)" for m in w.meetings[:6])
    _say(a, f"회의 {len(w.meetings)}건: {txt[:70]}", 9)
    return ToolResult(True, f"회의 {len(w.meetings)}건 — {txt}")


@tool("cancel_meeting", "회의", "회의를 취소한다",
      [Param("meeting", "str", "회의 번호/주제", False)],
      triggers=(r"회의\s*(?P<meeting>\d+)?\s*(취소|삭제|없애)",),
      usage="2번 회의 취소")
def t_cancel_meeting(w: World, a, meeting=None, **_):
    if not w.meetings:
        return ToolResult(False, "취소할 회의가 없어요.")
    m = None
    s = str(meeting or "")
    for x in w.meetings:
        if s.isdigit() and x["id"] == int(s):
            m = x
        elif s and s.lower() in x["topic"].lower():
            m = x
    m = m or w.meetings[-1]
    w.meetings.remove(m)
    return ToolResult(True, f"회의 #{m['id']} '{m['topic']}' 취소했어요.")


@tool("join_meeting", "회의", "회의에 참석한다 (회의실로 이동)",
      [Param("meeting", "str", "회의 번호/주제", False)],
      triggers=(r"회의\s*(?P<meeting>\d+)?\s*(참석|들어가|참여|join)", r"(?:참석|참여)\s*(?:할게|해|해줘)?\s*$"),
      usage="회의 참석해")
def t_join_meeting(w: World, a, meeting=None, **_):
    if not w.meetings:
        return ToolResult(False, "참석할 회의가 없어요.")
    m = w.meetings[-1]
    s = str(meeting or "")
    for x in w.meetings:
        if s.isdigit() and x["id"] == int(s):
            m = x
    if a.name not in m["joined"]:
        m["joined"].append(a.name)
    _walk_to(w, a, w.office.meeting_point(), "meeting")
    _say(a, f"'{m['topic']}' 회의 참석합니다 🙋")
    return ToolResult(True, f"{a.name}이(가) '{m['topic']}' 회의에 참석했어요. ({len(m['joined'])}명)")


@tool("write_minutes", "회의", "회의록을 남긴다",
      [Param("text", "str", "회의 내용", True)],
      triggers=(r"회의록.*(써|작성|남겨|정리|기록)", r"\bminutes\b"),
      usage="회의록 'API 스키마 확정' 작성해")
def t_write_minutes(w: World, a, text="", **_):
    text = (text or "").strip() or "회의 내용 정리"
    rec = {"topic": w.meetings[-1]["topic"] if w.meetings else "회의",
           "text": text[:80], "by": a.name, "at": _now()}
    w.minutes.append(rec)
    _say(a, f"회의록 저장 📋 {text[:24]}")
    return ToolResult(True, f"회의록 저장: “{rec['text']}”", rec)


# ==========================================================================
# 5) 개발 (11)
# ==========================================================================
@tool("run_build", "개발", "빌드를 돌린다 (성공/실패와 테스트 수 반환)",
      triggers=(r"빌드\s*(돌|해|실행|시작|한번|해봐)", r"build"),
      usage="빌드 돌려봐")
def t_run_build(w: World, a, **_):
    w._build_no += 1
    ok = w._rng.random() > 0.22
    tests = w._rng.randint(38, 64)
    fail = 0 if ok else w._rng.randint(1, 3)
    b = {"no": w._build_no, "ok": ok, "tests": tests, "fail": fail, "at": _now(), "by": a.name}
    w.builds.append(b)
    if len(w.builds) > 40:
        del w.builds[:20]
    if ok:
        _say(a, f"빌드 #{b['no']} 성공! 테스트 {tests}개 통과 ✅")
        return ToolResult(True, f"빌드 #{b['no']} 성공 — 테스트 {tests}개 전부 통과했어요.", b)
    _say(a, f"빌드 #{b['no']} 실패... 테스트 {fail}개 깨짐 😵")
    return ToolResult(False, f"빌드 #{b['no']} 실패 — 테스트 {fail}개가 실패했어요. 로그 확인이 필요해요.", b)


@tool("run_tests", "개발", "테스트 스위트를 실행한다",
      triggers=(r"테스트\s*(돌|해|실행|시작)", r"run tests"),
      usage="테스트 돌려")
def t_run_tests(w: World, a, **_):
    total = w._rng.randint(60, 120)
    fail = w._rng.choice([0, 0, 0, 1, 2])
    if fail:
        _say(a, f"테스트 {total}개 중 {fail}개 실패 😖")
        return ToolResult(False, f"테스트 {total}개 중 {fail}개 실패했어요.", {"total": total, "fail": fail})
    _say(a, f"테스트 {total}개 전부 통과 ✅")
    return ToolResult(True, f"테스트 {total}개 모두 통과했어요.", {"total": total, "fail": 0})


@tool("check_ci", "개발", "CI 상태를 확인한다",
      triggers=(r"CI\s*(상태|확인|어때|봐)", r"check ci"),
      usage="CI 상태 어때")
def t_check_ci(w: World, a, **_):
    if not w.builds:
        return ToolResult(True, "아직 빌드 기록이 없어요.")
    b = w.builds[-1]
    state = "초록불" if b["ok"] else "빨간불"
    _say(a, f"CI {state} · 빌드 #{b['no']}", 6)
    return ToolResult(True, f"CI {state} — 빌드 #{b['no']} ({b['at']}, {b['by']}).", b)


@tool("deploy", "개발", "배포한다 (빌드가 실패 상태면 거부)",
      [Param("env", "enum", "배포 환경", False, "prod", ("dev", "stage", "prod"))],
      triggers=(r"배포\s*(해|하자|시작|진행|좀)", r"deploy"),
      usage="배포해")
def t_deploy(w: World, a, env="prod", **_):
    if w.builds and not w.builds[-1]["ok"]:
        _say(a, "빌드가 빨간불이라 배포는 못 해요 🚫")
        return ToolResult(False, f"마지막 빌드(#{w.builds[-1]['no']})가 실패라 배포를 막았어요.")
    ver = w.server["version"]
    patch = int(ver.split(".")[-1]) + 1
    w.server["version"] = ".".join(ver.split(".")[:2] + [str(patch)])
    w.server["up"] = True
    _say(a, f"{env} 배포 완료 · v{w.server['version']} 🚀")
    return ToolResult(True, f"{env} 환경에 v{w.server['version']} 배포 완료했어요.",
                      {"version": w.server["version"], "env": env})


@tool("open_pr", "개발", "PR을 올린다",
      [Param("title", "str", "PR 제목", False)],
      triggers=(r"PR\s*(?:를\s*)?(올려|올리|열어|만들|생성|보내|띄워)", r"\bopen (a )?pr\b"),
      usage="PR 올려")
def t_open_pr(w: World, a, title="", **_):
    title = title or f"{a.name}의 변경사항"
    pr = {"id": w._pr_no, "title": title[:40], "by": a.name, "status": "리뷰 대기"}
    w.prs.append(pr)
    w._pr_no += 1
    _say(a, f"PR #{pr['id']} 올렸어요 📮")
    return ToolResult(True, f"PR #{pr['id']} '{pr['title']}' 생성했어요.", pr)


@tool("review_pr", "개발", "PR을 리뷰하고 승인한다",
      [Param("pr", "str", "PR 번호", False)],
      triggers=(r"(?:PR\s*(?P<pr>\d+)?\s*)?(리뷰|승인)(?:까지|도|해|해줘|좀|하고)?", r"\breview pr\b"),
      usage="PR 리뷰해")
def t_review_pr(w: World, a, pr=None, **_):
    if not w.prs:
        return ToolResult(False, "리뷰할 PR이 없어요.")
    p = w.prs[-1]
    if str(pr or "").isdigit():
        for x in w.prs:
            if x["id"] == int(pr):
                p = x
    p["status"] = "승인됨"
    p["reviewer"] = a.name
    _say(a, f"PR #{p['id']} 승인 ✅ (LGTM)")
    return ToolResult(True, f"PR #{p['id']} '{p['title']}' 승인했어요.", p)


@tool("merge_pr", "개발", "승인된 PR을 머지한다",
      [Param("pr", "str", "PR 번호", False)],
      triggers=(r"PR\s*(?P<pr>\d+)?\s*(머지|합쳐|합치|merge)",),
      usage="PR 머지해")
def t_merge_pr(w: World, a, pr=None, **_):
    if not w.prs:
        return ToolResult(False, "머지할 PR이 없어요.")
    p = w.prs[-1]
    if str(pr or "").isdigit():
        for x in w.prs:
            if x["id"] == int(pr):
                p = x
    if p["status"] != "승인됨":
        return ToolResult(False, f"PR #{p['id']} 가 아직 승인되지 않았어요. 리뷰부터 필요해요.")
    p["status"] = "머지"
    _say(a, f"PR #{p['id']} 머지 완료 🎉")
    return ToolResult(True, f"PR #{p['id']} '{p['title']}' 머지했어요.", p)


@tool("restart_server", "개발", "서버를 재시작한다",
      triggers=(r"서버\s*(재시작|리부트|껔다|다시)", r"restart server"),
      usage="서버 재시작해")
def t_restart_server(w: World, a, **_):
    w.server["up"] = True
    w.server["restarts"] += 1
    w.server["load"] = 8
    _say(a, "서버 재시작 완료 🔄")
    return ToolResult(True, f"서버를 재시작했어요. (누적 {w.server['restarts']}회)", dict(w.server))


@tool("check_server", "개발", "서버 상태/부하를 확인한다",
      triggers=(r"서버\s*(상태|부하|어때|확인|봐)", r"server status"),
      usage="서버 상태 어때")
def t_check_server(w: World, a, **_):
    if not w.server["up"]:
        _say(a, "서버가 내려가 있어요! 😱", 7)
        return ToolResult(False, "서버가 다운 상태예요.")
    msg = f"서버 정상 · 부하 {w.server['load']}% · v{w.server['version']}"
    _say(a, msg, 6)
    return ToolResult(True, msg, dict(w.server))


@tool("create_ticket", "개발", "버그/이슈 티켓을 만든다",
      [Param("title", "str", "티켓 제목", True),
       Param("priority", "enum", "우선순위", False, "보통", PRIORITIES)],
      triggers=(r"(티켓|이슈|버그)\s*(만들|생성|등록|올려)",),
      usage="'로그인 500 에러' 티켓 만들어")
def t_create_ticket(w: World, a, title="", priority="보통", **_):
    title = title or "새 이슈"
    tk = {"id": w._ticket_no, "title": title[:50], "priority": priority,
          "status": "열림", "by": a.name}
    w.tickets.append(tk)
    w._ticket_no += 1
    _say(a, f"티켓 #{tk['id']} 생성 🎫 {tk['title'][:18]}")
    return ToolResult(True, f"티켓 #{tk['id']} '{tk['title']}' 생성했어요. ({priority})", tk)


@tool("close_ticket", "개발", "티켓을 닫는다",
      [Param("ticket", "str", "티켓 번호/제목", False)],
      triggers=(r"티켓\s*(?P<ticket>\d+)?\s*(닫|해결|완료)", r"(?:닫아|닫아줘|해결했어|해결해)\s*$"),
      usage="티켓 닫아")
def t_close_ticket(w: World, a, ticket=None, **_):
    open_t = [t for t in w.tickets if t["status"] == "열림"]
    if not open_t:
        return ToolResult(False, "닫을 티켓이 없어요.")
    tk = open_t[-1]
    s = str(ticket or "")
    for x in open_t:
        if s.isdigit() and x["id"] == int(s):
            tk = x
    tk["status"] = "닫힘"
    _say(a, f"티켓 #{tk['id']} 닫았어요 ✅")
    return ToolResult(True, f"티켓 #{tk['id']} '{tk['title']}' 닫았어요.", tk)


# ==========================================================================
# 6) 휴식 (5)
# ==========================================================================
@tool("brew_coffee", "휴식", "커피를 내려 커피 잔량을 채운다",
      triggers=(r"커피\s*(내려|내리|끓여|뽑아|채워)", r"brew coffee"),
      usage="커피 내려줘")
def t_brew_coffee(w: World, a, **_):
    before = w.coffee_level
    w.coffee_level = 100
    _walk_to(w, a, w.office.coffee_point(), "coffee")
    _say(a, "새 커피 내렸어요 ☕ (100%)", 6)
    return ToolResult(True, f"커피를 새로 내렸어요. 잔량 {before}% → 100%.", {"level": 100})


@tool("drink_coffee", "휴식", "커피를 한 잔 마신다",
      triggers=(r"커피\s*(?:한\s*)?(?:잔)?\s*(?:마셔|마시|마실래|마실|마시고|뽑아)", r"(?:한\s*잔|마셔|마시고)\s*(?:할래|해|마셔)?\s*$", r"\bdrink coffee\b"),
      usage="커피 한 잔 마실래")
def t_drink_coffee(w: World, a, **_):
    if w.coffee_level < 10:
        return ToolResult(False, "커피가 다 떨어졌어요. 먼저 내려야 해요.")
    w.coffee_level = max(0, w.coffee_level - 12)
    a.mood = "신남"
    _say(a, f"커피 한 잔 ☕ (남은 양 {w.coffee_level}%)", 6)
    return ToolResult(True, f"{a.name}이(가) 커피를 마셨어요. 남은 잔량 {w.coffee_level}%.",
                      {"level": w.coffee_level})


@tool("take_break", "휴식", "잠깐 쉰다 (상태: 멍때리기)",
      [Param("minutes", "int", "쉬는 시간(분)", False, 10)],
      triggers=(r"(쉬어|휴식|브레이크|break)\s*(?P<minutes>\d+)?\s*분?",),
      usage="10분 쉬어")
def t_take_break(w: World, a, minutes=10, **_):
    a.state = "idle"
    a.timer = max(3.0, min(60.0, float(minutes) * 2))
    a.path = []
    _say(a, f"{minutes}분 쉬는 중... 😌", 8)
    return ToolResult(True, f"{a.name}이(가) {minutes}분 휴식에 들어갔어요.")


@tool("stretch", "휴식", "스트레칭을 한다",
      triggers=(r"스트레칭|기지개|허리\s*(펴|아파)", r"stretch"),
      usage="스트레칭 해")
def t_stretch(w: World, a, **_):
    a.mood = "평온"
    _say(a, "기지개 쭉~ 🧘", 6)
    return ToolResult(True, f"{a.name}이(가) 스트레칭으로 몸을 풀었어요.")


@tool("water_plant", "휴식", "화분에 물을 준다",
      triggers=(r"화분\s*(물|물줘)|물\s*(줘|주기)", r"water (the )?plant"),
      usage="화분에 물 줘")
def t_water_plant(w: World, a, **_):
    w.plant_water = w.t
    _say(a, "화분에 물 줬어요 🌱", 6)
    return ToolResult(True, "화분에 물을 줬어요. 잎이 반짝여요.")


# ==========================================================================
# 7) 정보 (5)
# ==========================================================================
@tool("get_time", "정보", "현재 시각과 요일을 알려준다",
      triggers=(r"(지금|현재)?\s*몇\s*시|시간\s*(알려|뭐)|what time",),
      usage="지금 몇 시야")
def t_get_time(w: World, a, **_):
    now = datetime.datetime.now()
    days = "월화수목금토일"[now.weekday()]
    msg = f"지금 {now:%H:%M} ({days}요일) 이에요."
    _say(a, msg, 5)
    return ToolResult(True, msg, {"h": now.hour, "m": now.minute})


@tool("office_stats", "정보", "사무실 전체 현황을 요약한다",
      triggers=(r"(사무실|오피스)\s*(현황|상태|통계|요약)", r"office (stats|status)"),
      usage="사무실 현황 알려줘")
def t_office_stats(w: World, a, **_):
    s = w.stats()
    msg = (f"직원 {s['직원']}명 · 열린 업무 {s['열린 업무']}개 · 회의 {s['회의']}건 · "
           f"빌드 {s['빌드']}회 · 서버 {s['서버']} · 커피 {s['커피']}%")
    _say(a, msg[:78], 9)
    return ToolResult(True, msg, s)


@tool("list_agents", "정보", "사무실 직원 목록을 본다",
      triggers=(r"(직원|팀원|동료)\s*(목록|누구|보여|리스트)", r"list agents"),
      usage="직원 목록 보여줘")
def t_list_agents(w: World, a, **_):
    msg = " / ".join(f"{x.name}({x.role})" for x in w.agents)
    _say(a, f"{len(w.agents)}명: {msg[:66]}", 9)
    return ToolResult(True, f"{len(w.agents)}명 — {msg}", {"count": len(w.agents)})


@tool("agent_info", "정보", "특정 직원의 상태와 기분을 알려준다",
      [Param("agent", "str", "직원 이름", False)],
      triggers=(r"(?P<agent>[\w가-힣]+)\s*(은|는|이)\s*(뭐|뭐해|상태|어때)",),
      usage="서연이는 뭐 해")
def t_agent_info(w: World, a, agent=None, **_):
    tgt = _ag(w, agent, a)
    if tgt is None:
        return ToolResult(False, "직원을 찾지 못했어요.")
    mood = getattr(tgt, "mood", "평온")
    msg = f"{tgt.name}({tgt.role}) · {tgt.state_label()} · 기분 {mood}"
    _say(a, msg, 7)
    return ToolResult(True, msg, {"name": tgt.name, "mood": mood})


_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
        ast.Div: operator.truediv, ast.Pow: operator.pow, ast.Mod: operator.mod,
        ast.FloorDiv: operator.floordiv, ast.USub: operator.neg, ast.UAdd: operator.pos}


def _safe_eval(expr: str) -> float:
    def ev(node):
        if isinstance(node, ast.Num):
            return node.n
        if isinstance(node, ast.Constant):
            if isinstance(node.value, (int, float)):
                return node.value
            raise ValueError("숫자만")
        if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
            return _OPS[type(node.op)](ev(node.left), ev(node.right))
        if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
            return _OPS[type(node.op)](ev(node.operand))
        raise ValueError("지원하지 않는 식")
    return ev(ast.parse(expr, mode="eval").body)


@tool("calc", "정보", "간단한 계산을 한다 (사칙연산/괄호/퍼센트)",
      [Param("expr", "str", "계산식", True)],
      triggers=(r"(?:계산|얼마|몇이야)\s*(?P<expr>[0-9\.\+\-\*/%() ]+)",
                r"([0-9\.\+\-\*/%() ]{3,})\s*(?:계산|은|는|이야|해줘)",
                r"\b(?:calculate|calc)\b"),
      usage="(1200*3)/4 계산해")
def t_calc(w: World, a, expr="", **_):
    e = (expr or "").replace("x", "*").replace("×", "*").replace("÷", "/").strip()
    if not e:
        return ToolResult(False, "계산할 식을 못 찾았어요.")
    try:
        v = _safe_eval(e)
    except Exception:
        return ToolResult(False, f"'{e}' 는 계산할 수 없는 식이에요.")
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    msg = f"{e} = {v}"
    _say(a, msg, 6)
    return ToolResult(True, msg, {"value": v})


# ==========================================================================
# 자연어 → 도구 계획 (모델이 없어도 동작하는 규칙 엔진)
# ==========================================================================
_NUM = re.compile(r"(\d+(?:\.\d+)?)")
_TIME = re.compile(r"(\d{1,2})\s*(?:시|:)\s*(\d{2})?")


_TAIL_VERBS = (r"(?:추가|등록|만들어|만들고|생성|해줘|해|줘|좀|부탁해|이라고|라고|로|"
               r"잡고|잡아|참석해|참석|닫아|쓰고|써|읽어봐|읽어|내리고|내려|마셔|마시고|"
               r"올리고|올려|리뷰까지|리뷰|까지|하고|하고서|한\s*잔)\s*$")


def _strip_triggers(text: str, w: "World" | None = None) -> str:
    t = text
    for _ in range(4):
        before = t
        for pat in (r"^(할 ?일|태스크|업무)\s*(로|을|를|:)?\s*",
                    _TAIL_VERBS,
                    r"^(메모|노트|기록)\s*(로|을|를|:)?\s*",
                    r"^(?:회의록|회의|공지|말해|외쳐|라고|이라고)\s*"):
            t = re.sub(pat, "", t).strip()
        if t == before:
            break
    if w is not None:
        for a in w.agents:
            if a.name and a.name in t:
                t = t.replace(a.name, " ")
        t = re.sub(r"(에게|한테|님|씨|이|가|은|는|을|를)\s*", " ", t)
        t = re.sub(r"\s*(칭찬해줘|칭찬해|칭찬|공지해|공지|말해줘|라고 말해)\s*", " ", t)
    t = re.sub(r"\s+", " ", t).strip(" '\"“”‘’[](){}.,!?")
    if t.lower() in _JUNK or t.lower().replace(" ", "") in _JUNK:
        return ""
    return t[:60]


def _arg_for(tl: Tool, param: Param, text: str, match: re.Match | None, w: World, caller) -> Any:
    name = param.name
    md = match.groupdict() if match else {}
    if name in md and md[name]:
        return md[name]
    if name in ("agent", "who"):
        for a in w.agents:
            if a.name and a.name in text:
                return a.name
        return None
    if name == "mood":
        for m in MOODS:
            if m in text:
                return m
    if name == "priority":
        for p in PRIORITIES:
            if p in text:
                return p
    if name in ("minutes", "n", "count", "level"):
        m = _NUM.search(text)
        return int(float(m.group(1))) if m else param.default
    if name in ("x", "y", "id", "pr", "ticket", "task", "meeting"):
        m = _NUM.search(text)
        return m.group(1) if m else param.default
    if name == "at":
        m = _TIME.search(text)
        if m:
            return f"{int(m.group(1)):02d}:{m.group(2) or '00'}"
        return param.default
    if name == "expr":
        m = re.search(r"[\d\.\+\-\*/\(\) ]{3,}", text)
        return m.group(0).strip() if m else param.default
    if name == "direction":
        for d in ("위", "아래", "왼쪽", "오른쪽"):
            if d in text:
                return d
        return param.default
    if name in ("text", "title", "topic", "what", "question", "query", "content", "note", "message"):
        q = re.search(r"['\"“”‘’](.+?)['\"“”‘’]", text)
        if q:
            return q.group(1)
        if name == "question":
            q2 = re.search(r"(?:물어|질문)\s*(?:봐|해|:)?\s*(.+)", text)
            if q2:
                return q2.group(1).strip(" '\"")
        return _strip_triggers(text, w) or param.default
    return param.default


def plan(text: str, w: World, caller=None, limit: int = 3) -> list[tuple[Tool, dict]]:
    """문장에서 실행할 도구를 뽑아낸다. (도구, 인자) 목록을 최대 limit 개까지."""
    if not text:
        return []
    low = text.lower()
    scored: list[tuple[int, Tool, re.Match | None]] = []
    for tl in TOOLS.values():
        best = None
        for pat in tl.triggers:
            m = re.search(pat, text, re.IGNORECASE)
            if m:
                best = m
                break
        if best is not None:
            score = len(best.group(0)) * 2 + len(tl.triggers)
            if tl.name == "say" and re.search(r"[\"'“”‘’]", text):
                score += 40          # 인용문이 있으면 "말하기"가 우선
            scored.append((score, tl, best))
    if not scored:
        return []
    top = max(scored, key=lambda x: x[0])
    if top[1].name == "say" and re.search(r"[\"'“”‘’]", text):
        tl, m = top[1], top[2]
        args = {}
        for prm in tl.params:
            v = _arg_for(tl, prm, text, m, w, caller)
            if v is not None:
                args[prm.name] = v
        return [(tl, args)]
    scored.sort(key=lambda x: (_STAGE.get(x[1].name, 5), -x[0]))
    out: list[tuple[Tool, dict]] = []
    used: set[str] = set()
    for _score, tl, m in scored:
        if tl.name in used:
            continue
        # 한 문장에 여러 도구가 걸릴 때: '대화'류는 뒤로 밀어 중복 방지
        if out and tl.cat == "대화" and any(t.cat == "대화" for t, _ in out):
            continue
        used.add(tl.name)
        args = {}
        for p in tl.params:
            v = _arg_for(tl, p, text, m, w, caller)
            if v is not None:
                args[p.name] = v
        out.append((tl, args))
        if len(out) >= limit:
            break
    return out


# --------------------------------------------------------------------------
# 기본 인자 (패널에서 "지금 실행" 할 때)
# --------------------------------------------------------------------------
_FALLBACK_TEXT = {
    "text": "잠깐 다들 수고했어요!",
    "question": "지금 뭐 하고 있어요?",
    "title": "새 업무",
    "topic": "정기 회의",
    "what": "일반 작업",
    "query": "배포",
    "expr": "12*8",
    "content": "메모",
    "note": "메모",
    "message": "안녕하세요",
    "task": "1",
    "meeting": "1",
    "ticket": "1",
    "pr": "1",
}


def default_args(tl: Tool, w: "World" | None = None, caller=None) -> dict:
    """필수 인자를 문맥에서 채워 UI에서 바로 실행할 수 있게 한다."""
    out: dict = {}
    for p in tl.params:
        if p.default is not None:
            out[p.name] = p.default
            continue
        if p.name in ("agent", "who"):
            others = [a for a in (w.agents if w else []) if a is not caller]
            out[p.name] = others[0].name if others else getattr(caller, "name", "")
        elif p.name in ("x", "y"):
            out[p.name] = 12 if p.name == "x" else 8
        elif p.name in ("minutes", "n", "count", "level"):
            out[p.name] = 10
        elif p.name == "mood":
            out[p.name] = "신남"
        elif p.name == "priority":
            out[p.name] = "높음"
        elif p.name == "env":
            out[p.name] = "stage"
        elif p.name == "only_open":
            out[p.name] = True
        elif p.name == "at":
            out[p.name] = "15:00"
        else:
            out[p.name] = _FALLBACK_TEXT.get(p.name, "값")
    return out


# --------------------------------------------------------------------------
# 프롬프트용 카탈로그
# --------------------------------------------------------------------------
def catalog(short: bool = True) -> str:
    lines = []
    for cat in CATS:
        items = [t for t in TOOLS.values() if t.cat == cat]
        if not items:
            continue
        lines.append(f"[{cat}]")
        for t in items:
            if short:
                lines.append(f"- {t.name}: {t.desc}")
            else:
                ps = ", ".join(p.label() for p in t.params) or "인자 없음"
                lines.append(f"- {t.name}({ps}): {t.desc}")
    return "\n".join(lines)


def by_name(name: str) -> Tool | None:
    return TOOLS.get(name)


def count() -> int:
    return len(TOOLS)


def grouped() -> dict[str, list[Tool]]:
    return {c: [t for t in TOOLS.values() if t.cat == c] for c in CATS}


if __name__ == "__main__":
    print(f"도구 {count()}개")
    for c, items in grouped().items():
        print(f"\n[{c}] {len(items)}개")
        for t in items:
            print("  ", t.signature(), "-", t.desc)


# --------------------------------------------------------------------------
# 병렬 실행
# --------------------------------------------------------------------------
def run_parallel(w: "World", caller, calls: list[tuple], max_workers: int = 4) -> list:
    """(도구, 인자) 목록을 동시에 실행한다. 결과 순서는 입력 순서를 유지한다."""
    from concurrent.futures import ThreadPoolExecutor
    if not calls:
        return []
    if len(calls) == 1:
        tl, kw = calls[0]
        return [w.call(caller, tl.name, kw)]
    out: list = [None] * len(calls)

    def _one(i, tl, kw):
        try:
            out[i] = w.call(caller, tl.name, kw)
        except Exception as e:                                  # noqa: BLE001
            out[i] = ToolResult(False, f"{tl.name} 실행 실패: {e}")

    with ThreadPoolExecutor(max_workers=max(1, min(max_workers, len(calls)))) as ex:
        for i, (tl, kw) in enumerate(calls):
            ex.submit(_one, i, tl, kw)
    return [c for c in out if c is not None]


# 개발 도구 40개 등록 (파일/코드/웹/실행/깃/팀/미리보기/유틸)
try:
    import team  # noqa: F401,E402  (직업별 배정 도구 등록)
except Exception as _e:                                        # noqa: BLE001
    print(f"[tools] team 로드 실패: {_e}")

try:
    import dev_tools  # noqa: F401,E402  (도구 등록 목적)
except Exception as _e:                                        # noqa: BLE001
    print(f"[tools] dev_tools 로드 실패: {_e}")

# --------------------------------------------------------------------------
# 안드로이드 앱(Termux/앱 저장소)에서도 동작하는 도구 표시
# --------------------------------------------------------------------------
MOBILE_TOOLS = {
    "file_read", "file_write", "file_append", "file_list", "file_mkdir", "file_delete",
    "file_info", "run_command", "run_python", "pip_install", "run_pytest", "env_info",
    "git_status", "git_diff", "git_commit", "preview_html", "preview_file",
}
for _n in MOBILE_TOOLS:
    if _n in TOOLS:
        TOOLS[_n].mobile = True
