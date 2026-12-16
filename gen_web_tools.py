#!/usr/bin/env python3
"""gen_web_tools.py -- 파이썬 도구 정의를 웹(JS)용 메타데이터로 변환한다."""
import json
import re

import tools

def js_pattern(p: str) -> str:
    p = re.sub(r"\(\?P<[A-Za-z_][A-Za-z0-9_]*>", "(", p)
    return p

meta = []
for t in tools.TOOLS.values():
    if getattr(t, "native", False) and not getattr(t, "mobile", False):
        continue          # 브라우저 단독으로는 불가능한 도구는 웹에서 제외
    meta.append({
        "n": t.name,
        "c": t.cat,
        "d": t.desc,
        "p": [[p.name, p.type, p.desc, bool(p.required),
               p.default, list(p.choices)] for p in t.params],
        "tr": [js_pattern(x) for x in t.triggers],
        "u": t.usage,
        "m": bool(getattr(t, "mobile", False)),
    })

out = ("/* 자동 생성: gen_web_tools.py (tools.py 와 항상 동일) */\n"
       "const TOOL_CATS=" + json.dumps([c for c in tools.CATS
            if any((not getattr(t, "native", False)) and t.cat == c for t in tools.TOOLS.values())],
            ensure_ascii=False) + ";\n"
       "const TOOL_META=" + json.dumps(meta, ensure_ascii=False, indent=0).replace("\n", "") + ";\n")
open("web/tools_meta.js", "w", encoding="utf-8").write(out)
print("web/tools_meta.js:", len(meta), "tools,", len(out), "bytes")
