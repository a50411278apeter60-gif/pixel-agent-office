import io
p='tools.py'; s=io.open(p,encoding='utf-8').read()

# 1) 카테고리 확장
s = s.replace('CATS = ["이동", "대화", "업무", "회의", "개발", "휴식", "정보"]',
              'CATS = ["이동", "대화", "업무", "회의", "개발", "휴식", "정보",\n'
              '        "파일", "코드", "웹", "실행", "깃", "팀", "미리보기", "유틸"]')
s = s.replace('    "정보": "시각 · 현황 · 직원 · 계산",\n}',
              '    "정보": "시각 · 현황 · 직원 · 계산",\n'
              '    "파일": "실제 파일 읽기/쓰기/복사/삭제",\n'
              '    "코드": "문법 검사 · grep · TODO · 줄 수 · CSV/JSON",\n'
              '    "웹": "HTTP · 검색 · 헤드리스 브라우저 · 스크린샷",\n'
              '    "실행": "셸 명령 · 파이썬 실행 · pip · pytest",\n'
              '    "깃": "git status/diff/commit",\n'
              '    "팀": "업무 배정 · 업무량 · 직원 추가/직책 변경",\n'
              '    "미리보기": "HTML/이미지 바로 열기",\n'
              '    "유틸": "해시 · base64",\n}')

# 2) Tool 에 native 필드
s = s.replace('''    triggers: tuple = ()
    usage: str = ""

    def signature(self)''','''    triggers: tuple = ()
    usage: str = ""
    native: bool = False        # True = 데스크톱 앱 전용(웹/APK 미지원)

    def signature(self)''')

# 3) tool() 데코레이터에 native 인자
s = s.replace('''def tool(name: str, cat: str, desc: str, params: Iterable[Param] = (),
         triggers: Iterable[str] = (), usage: str = ""):
    def deco(fn):
        trig = (triggers,) if isinstance(triggers, str) else tuple(triggers)
        TOOLS[name] = Tool(name, cat, desc, list(params), fn, trig, usage)
        return fn
    return deco''','''def tool(name: str, cat: str, desc: str, params: Iterable[Param] = (),
         triggers: Iterable[str] = (), usage: str = "", native: bool = False):
    def deco(fn):
        trig = (triggers,) if isinstance(triggers, str) else tuple(triggers)
        TOOLS[name] = Tool(name, cat, desc, list(params), fn, trig, usage, native)
        return fn
    return deco''')
io.open(p,'w',encoding='utf-8').write(s)
print('core patched')
