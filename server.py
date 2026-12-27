#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""本地 LaTeX 在线编辑器：左编辑 / 右预览，调用本机 TeX Live 编译。

用法：
    python server.py            # 启动并自动打开浏览器
    python server.py --no-open  # 只启动服务
"""

import http.server
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.parse
import webbrowser

ROOT = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(ROOT, "static")
DOCS_DIR = os.path.join(ROOT, "docs")
MAIN_TEX = "main.tex"
TEX_BIN = r"D:\texlive\2026\bin\windows"

HOST = "127.0.0.1"
PORT = 8765
COMPILE_TIMEOUT = 180

_lock = threading.Lock()
_state = {
    "ok": None,
    "log": "",
    "errors": [],
    "seconds": 0.0,
    "version": 0,
    "finishedAt": None,
}


def _headers_for_pdf():
    return {"Cache-Control": "no-store, must-revalidate", "Pragma": "no-cache"}


def parse_errors(log_text):
    """从 LaTeX 日志中提取错误，返回 [{line, msg}]。"""
    errors = []
    lines = log_text.splitlines()
    for i, raw in enumerate(lines):
        line = raw.strip()
        # 形如 ./main.tex:42: Undefined control sequence.
        m = re.match(r"^(?:\.\/)?([\w./-]+\.tex):(\d+):\s*(.*)$", line)
        if m:
            errors.append({"line": int(m.group(2)), "msg": m.group(3).strip()})
            continue
        # 形如 ! Undefined control sequence.
        if line.startswith("! "):
            msg = line[2:].strip()
            # 往后找 l.NNN 定位行号
            lineno = None
            for j in range(i, min(i + 12, len(lines))):
                m2 = re.search(r"^l\.(\d+)", lines[j].strip())
                if m2:
                    lineno = int(m2.group(1))
                    break
            errors.append({"line": lineno, "msg": msg})
    # 去重
    seen, uniq = set(), []
    for e in errors:
        key = (e["line"], e["msg"])
        if key not in seen:
            seen.add(key)
            uniq.append(e)
    return uniq[:50]


def compile_doc():
    """编译 docs/main.tex，返回结果字典。"""
    if not os.path.isdir(DOCS_DIR):
        os.makedirs(DOCS_DIR, exist_ok=True)
    tex_path = os.path.join(DOCS_DIR, MAIN_TEX)
    pdf_path = os.path.join(DOCS_DIR, "main.pdf")
    log_path = os.path.join(DOCS_DIR, "main.log")

    env = os.environ.copy()
    env["PATH"] = TEX_BIN + os.pathsep + env.get("PATH", "")

    latexmk = os.path.join(TEX_BIN, "latexmk.exe")
    if not os.path.exists(latexmk):
        latexmk = "latexmk"

    cmd = [
        latexmk,
        "-xelatex",
        "-interaction=nonstopmode",
        "-halt-on-error",
        "-silent",
        "-outdir=" + DOCS_DIR,
        tex_path,
    ]

    started = time.time()
    try:
        proc = subprocess.run(
            cmd,
            cwd=DOCS_DIR,
            env=env,
            capture_output=True,
            timeout=COMPILE_TIMEOUT,
        )
        code = proc.returncode
        out = (proc.stdout or b"").decode("utf-8", "replace")
        err = (proc.stderr or b"").decode("utf-8", "replace")
        raw = (out + "\n" + err).strip()
    except subprocess.TimeoutExpired:
        code, raw = 1, "编译超时（超过 %d 秒）" % COMPILE_TIMEOUT
    except FileNotFoundError:
        code, raw = 1, "找不到 latexmk，请检查 TEX_BIN 配置：%s" % TEX_BIN

    seconds = round(time.time() - started, 2)

    log_text = ""
    if os.path.exists(log_path):
        with open(log_path, "r", encoding="utf-8", errors="replace") as f:
            log_text = f.read()

    errors = parse_errors(log_text) if code != 0 else []
    ok = code == 0 and os.path.exists(pdf_path)

    # 编译输出 + 日志尾部，便于排查
    tail = "\n".join(log_text.splitlines()[-80:]) if log_text else ""
    combined = (raw + "\n\n--- main.log (tail) ---\n" + tail).strip()
    if not combined:
        combined = "（无输出）"

    return {
        "ok": ok,
        "exitCode": code,
        "seconds": seconds,
        "errors": errors,
        "log": combined,
        "pdf": os.path.exists(pdf_path),
    }


class Handler(http.server.SimpleHTTPRequestHandler):
    server_version = "LaTeXWeb/1.0"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=STATIC_DIR, **kwargs)

    # ---------- 工具方法 ----------
    def _json(self, obj, status=200):
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _bytes(self, data, ctype, status=200, extra=None):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def _read_json_body(self):
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0:
            return {}
        raw = self.rfile.read(length).decode("utf-8", "replace")
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return {}

    # ---------- 路由 ----------
    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        query = urllib.parse.parse_qs(parsed.query)

        if path in ("/", "/index.html"):
            return self._serve_static("index.html", "text/html; charset=utf-8")

        if path == "/api/source":
            tex_path = os.path.join(DOCS_DIR, MAIN_TEX)
            content = ""
            if os.path.exists(tex_path):
                with open(tex_path, "r", encoding="utf-8", errors="replace") as f:
                    content = f.read()
            return self._json({"name": MAIN_TEX, "content": content})

        if path == "/api/state":
            pdf_path = os.path.join(DOCS_DIR, "main.pdf")
            info = dict(_state)
            info["pdf"] = os.path.exists(pdf_path)
            info["pdfSize"] = os.path.getsize(pdf_path) if info["pdf"] else 0
            return self._json(info)

        if path == "/pdf":
            pdf_path = os.path.join(DOCS_DIR, "main.pdf")
            if not os.path.exists(pdf_path):
                return self._json({"error": "尚未生成 PDF"}, 404)
            with open(pdf_path, "rb") as f:
                data = f.read()
            extra = _headers_for_pdf()
            if "download" in query:
                extra["Content-Disposition"] = "attachment; filename=\"main.pdf\""
            return self._bytes(data, "application/pdf", extra=extra)

        # 静态文件
        rel = path.lstrip("/")
        full = os.path.normpath(os.path.join(STATIC_DIR, rel))
        if not full.startswith(STATIC_DIR) or not os.path.isfile(full):
            return self._json({"error": "not found"}, 404)
        ctype = mimetypes_guess(full)
        with open(full, "rb") as f:
            return self._bytes(f.read(), ctype)

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        if path == "/api/save":
            body = self._read_json_body()
            content = body.get("content")
            if not isinstance(content, str):
                return self._json({"error": "缺少 content"}, 400)
            os.makedirs(DOCS_DIR, exist_ok=True)
            tex_path = os.path.join(DOCS_DIR, MAIN_TEX)
            with open(tex_path, "w", encoding="utf-8", newline="\n") as f:
                f.write(content)
            return self._json({"ok": True, "bytes": len(content.encode("utf-8"))})

        if path == "/api/compile":
            if not _lock.acquire(blocking=False):
                return self._json({"ok": False, "busy": True, "log": "已有编译任务在运行"}, 429)
            try:
                result = compile_doc()
                _state.update(result)
                _state["version"] = _state.get("version", 0) + 1
                _state["finishedAt"] = time.strftime("%H:%M:%S")
                return self._json(_state)
            finally:
                _lock.release()

        return self._json({"error": "not found"}, 404)

    def _serve_static(self, rel, ctype):
        full = os.path.join(STATIC_DIR, rel)
        if not os.path.isfile(full):
            return self._json({"error": "missing " + rel}, 404)
        with open(full, "rb") as f:
            self._bytes(f.read(), ctype)

    def log_message(self, fmt, *args):
        if "/api/" in (args[0] if args else ""):
            return
        sys.stderr.write("[http] " + (fmt % args) + "\n")


def mimetypes_guess(path):
    ext = os.path.splitext(path)[1].lower()
    return {
        ".html": "text/html; charset=utf-8",
        ".css": "text/css; charset=utf-8",
        ".js": "application/javascript; charset=utf-8",
        ".json": "application/json; charset=utf-8",
        ".svg": "image/svg+xml",
        ".png": "image/png",
        ".ico": "image/x-icon",
    }.get(ext, "application/octet-stream")


class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def main():
    open_browser = "--no-open" not in sys.argv
    if not os.path.isdir(DOCS_DIR):
        os.makedirs(DOCS_DIR, exist_ok=True)
    if not os.path.exists(os.path.join(TEX_BIN, "latexmk.exe")):
        print("[warn] TEX_BIN 下未找到 latexmk.exe：%s" % TEX_BIN)

    url = "http://%s:%d/" % (HOST, PORT)
    httpd = Server((HOST, PORT), Handler)
    print("LaTeX 在线编辑器已启动：%s" % url)
    print("文档目录：%s" % DOCS_DIR)
    print("按 Ctrl+C 停止。")
    if open_browser:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止。")
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
