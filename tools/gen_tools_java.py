#!/usr/bin/env python3
"""core/tools_extra.py 의 도구 표를 android/.../Tools.java 로 내보낸다(두 쪽이 같은 목록)."""
import json, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from core import tools_extra

out = pathlib.Path(__file__).resolve().parent.parent / "android/java/com/pixelagents/office/ToolsTable.java"
def j(s): return json.dumps(s, ensure_ascii=False)
rows = []
for t in tools_extra.TOOLS:
    args = ",".join("{%s,%s,%s}" % (j(a[0]), j(a[1]), j(a[2])) for a in t["args"])
    rows.append("        {%s, %s, %s, new String[][]{%s}}" % (j(t["name"]), j(t["desc"]), j(t["cmd"]), args))
src = """package com.pixelagents.office;

/** 자동 생성 파일 — tools/gen_tools_java.py (core/tools_extra.py 와 같은 표). 직접 고치지 마세요. */
final class ToolsTable {
    static final Object[][] ROWS = {
%s
    };
}
""" % ",\n".join(rows)
out.write_text(src, "utf-8")
print("ToolsTable.java:", len(tools_extra.TOOLS), "tools")
