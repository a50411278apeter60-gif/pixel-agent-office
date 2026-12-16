#!/usr/bin/env python3
"""build_web.py -- index.src.html + tools_meta.js + tools.js → 단일 파일 index.html"""
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(HERE, "web")


def read(name: str) -> str:
    with open(os.path.join(WEB, name), encoding="utf-8") as f:
        return f.read()


def build() -> str:
    src = read("index.src.html")
    meta = read("tools_meta.js")
    code = read("tools.js")
    out = src.replace("/*__TOOLS_META__*/", meta).replace("/*__TOOLS_CODE__*/", code)
    dst = os.path.join(WEB, "index.html")
    with open(dst, "w", encoding="utf-8") as f:
        f.write(out)
    # 안드로이드 앱 자산도 같이 갱신
    assets = os.path.join(HERE, "android", "assets")
    if os.path.isdir(assets):
        shutil.copyfile(dst, os.path.join(assets, "index.html"))
    return dst


if __name__ == "__main__":
    path = build()
    print("built:", path, os.path.getsize(path), "bytes")
