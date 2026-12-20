#!/usr/bin/env python3
"""exe 진입점 — 서버를 띄우고 작은 제어 창에서 '오피스 열기 / 종료'를 제공한다.

PyInstaller(onefile, windowed)로 묶여도 동작하도록:
 · 서버는 별도 스레드의 asyncio 루프에서 실행
 · 브라우저가 기본값, 제어 창(tkinter)은 닫으면 앱 종료
 · --selftest : 서버가 실제로 뜨고 API가 응답하는지 확인하고 종료(CI 검증용)
"""
from __future__ import annotations

import argparse
import asyncio
import os
import socket
import sys
import threading
import time
import urllib.request
import webbrowser

PORT = 8738

# Windows 콘솔(cp949/cp1252)에서 한글 print 가 UnicodeEncodeError 로 서버를 죽이는 것을 막는다
os.environ.setdefault("PYTHONUTF8", "1")
os.environ.setdefault("PYTHONIOENCODING", "utf-8")
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
    except Exception:
        pass


def _wait_port(port: int, timeout: float = 20.0) -> bool:
    end = time.time() + timeout
    while time.time() < end:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(0.4)
            if s.connect_ex(("127.0.0.1", port)) == 0:
                return True
        time.sleep(0.2)
    return False


def _port_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.4)
        return s.connect_ex(("127.0.0.1", port)) != 0


def _run_server(port: int, stop: threading.Event) -> None:
    """server.build_app()을 그대로 써서 aiohttp 앱을 띄운다."""
    import server as srv  # noqa: WPS433  (경로 패치는 server 모듈이 처리)

    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    async def main() -> None:
        app = srv.build_app()
        app.on_startup.append(srv.on_startup)

        async def _quit(_request):
            stop.set()
            return srv.web.json_response({"ok": True})

        app.router.add_post("/api/quit", _quit)
        runner = srv.web.AppRunner(app)
        await runner.setup()
        site = srv.web.TCPSite(runner, "127.0.0.1", port)
        await site.start()
        try:
            while not stop.is_set():
                await asyncio.sleep(0.4)
        finally:
            await runner.cleanup()

    try:
        loop.run_until_complete(main())
    except BaseException as exc:  # 서버가 죽어도 창은 남겨 원인을 볼 수 있게
        import traceback
        detail = traceback.format_exc()
        _log("서버 오류: %s: %s\n%s" % (type(exc).__name__, exc, detail))
        print("SERVER ERROR %s: %s\n%s" % (type(exc).__name__, exc, detail), flush=True)
    finally:
        loop.close()


def _log(msg: str) -> None:
    try:
        root = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        path = os.path.join(root, "PixelAgentOffice")
        os.makedirs(path, exist_ok=True)
        with open(os.path.join(path, "exe.log"), "a", encoding="utf-8") as f:
            f.write("%s %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), msg))
    except Exception:
        pass


def _selftest(port: int) -> int:
    stop = threading.Event()
    t = threading.Thread(target=_run_server, args=(port, stop), daemon=True)
    t.start()
    if not _wait_port(port):
        _log("selftest 실패: 포트가 열리지 않음")
        print("SELFTEST FAIL: port not open", flush=True)
        return 1
    ok = True
    for path in ("/api/agents", "/api/tools", "/api/layout", "/api/chat/jobs"):
        try:
            with urllib.request.urlopen("http://127.0.0.1:%d%s" % (port, path), timeout=15) as r:
                body = r.read(400).decode("utf-8", "replace")
                print("SELFTEST %s %d %s" % (path, r.status, body[:60].replace("\n", " ")), flush=True)
                if r.status != 200:
                    ok = False
        except Exception as exc:
            print("SELFTEST %s ERROR %s" % (path, exc), flush=True)
            ok = False
    stop.set()
    time.sleep(0.6)
    print("SELFTEST " + ("OK" if ok else "FAIL"), flush=True)
    return 0 if ok else 1


def _control_window(url: str, stop: threading.Event) -> None:
    """작은 제어 창. 닫으면 앱이 종료된다."""
    import tkinter as tk

    root = tk.Tk()
    root.title("Pixel Agent Office")
    root.geometry("360x150")
    root.resizable(False, False)
    root.configure(bg="#1b1b1f")

    tk.Label(root, text="Pixel Agent Office", fg="#ffe9a8", bg="#1b1b1f",
             font=("Malgun Gothic", 13, "bold")).pack(pady=(14, 2))
    tk.Label(root, text="AI 직원 오피스가 127.0.0.1:%d 에서 실행 중입니다" % PORT,
             fg="#c8c8d0", bg="#1b1b1f", font=("Malgun Gothic", 9)).pack()

    row = tk.Frame(root, bg="#1b1b1f")
    row.pack(pady=14)

    def open_office() -> None:
        webbrowser.open(url)

    def quit_app() -> None:
        stop.set()
        try:
            urllib.request.urlopen(
                urllib.request.Request("http://127.0.0.1:%d/api/quit" % PORT, method="POST"), timeout=3)
        except Exception:
            pass
        root.destroy()

    tk.Button(row, text="오피스 열기", command=open_office, width=12,
              bg="#7a5f14", fg="#fff", relief="flat").pack(side="left", padx=6)
    tk.Button(row, text="종료", command=quit_app, width=8,
              bg="#3a3a44", fg="#fff", relief="flat").pack(side="left", padx=6)

    root.protocol("WM_DELETE_WINDOW", quit_app)
    root.mainloop()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=PORT)
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--headless", action="store_true", help="제어 창 없이 서버만 실행")
    args = ap.parse_args()

    if args.selftest:
        return _selftest(args.port)

    if not _port_free(args.port):
        _log("포트 %d 가 이미 사용 중" % args.port)
        url = "http://127.0.0.1:%d/" % args.port
        if not args.no_browser:
            webbrowser.open(url)
        return 0

    stop = threading.Event()
    threading.Thread(target=_run_server, args=(args.port, stop), daemon=True).start()
    if not _wait_port(args.port):
        _log("서버 시작 실패")
        return 1

    url = "http://127.0.0.1:%d/" % args.port
    if not args.no_browser:
        webbrowser.open(url)

    if args.headless:
        try:
            while not stop.is_set():
                time.sleep(0.5)
        except KeyboardInterrupt:
            stop.set()
        return 0

    try:
        _control_window(url, stop)
    except Exception as exc:
        _log("제어 창 실패(%s) — 브라우저만 사용" % exc)
        try:
            while not stop.is_set():
                time.sleep(0.5)
        except KeyboardInterrupt:
            stop.set()
    return 0


if __name__ == "__main__":
    sys.exit(main())
