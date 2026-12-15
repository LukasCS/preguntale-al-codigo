"""Checks the browser page in docs/ (the engine in Pyodide) against the same engine in Python with the real packages.

    python tools/check_pages.py                      serve docs/ here and check it
    python tools/check_pages.py --url https://...    check the published page
    python tools/check_pages.py --shots DIR          also save a picture of the page

Before serving, the package preguntale/ and web/pyodide_shims.py are copied into docs/py/, so the page runs the files
of this repository. The index the page loads is docs/index/ (built by scripts/build_index.py from the law version
2026-07-23). Every question of eval/preguntas.jsonl, plus a few more, is asked on the page and in Python; the answers
(quoted paragraph, citation, the three articles and their scores) must be the same.
"""
from __future__ import annotations

import argparse
import functools
import http.server
import json
import shutil
import sys
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
EXTRA = ["¿Cuántas horas extra puedo trabajar?", "¿Me pueden despedir estando embarazada?", "sueldo", "xyz qwerty", "a"]


def copy_code() -> None:
    target = ROOT / "docs" / "py"
    (target / "preguntale").mkdir(parents=True, exist_ok=True)
    for f in ("__init__.py", "engine.py", "expand.py", "parse.py"):
        shutil.copyfile(ROOT / "preguntale" / f, target / "preguntale" / f)
    shutil.copyfile(ROOT / "web" / "pyodide_shims.py", target / "pyodide_shims.py")


def serve() -> tuple[str, http.server.ThreadingHTTPServer]:
    copy_code()
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(ROOT / "docs"))
    handler.log_message = lambda *a: None
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{server.server_address[1]}/", server


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url")
    parser.add_argument("--shots", type=Path)
    parser.add_argument("--channel", default=None)
    args = parser.parse_args()
    if args.url:
        copy_code()
    url, server = (args.url, None) if args.url else serve()
    from preguntale.engine import Codigo

    codigo = Codigo(ROOT / "docs" / "index")
    questions = [json.loads(line)["pregunta"] for line in (ROOT / "eval" / "preguntas.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    questions += EXTRA
    failures = []

    def check(ok: bool, what: str) -> None:
        print(("ok   " if ok else "FAIL ") + what)
        if not ok:
            failures.append(what)

    with sync_playwright() as p:
        browser = p.chromium.launch(channel=args.channel) if args.channel else p.chromium.launch()
        page = browser.new_page(viewport={"width": 1000, "height": 900})
        errors = []
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: errors.append(str(e)))
        response = page.goto(url)
        check(response is not None and response.status == 200, f"page answers 200 ({url})")
        page.wait_for_function("window.pqReady === true", timeout=240_000)
        print("     " + page.inner_text("#status"))
        same = 0
        for q in questions:
            got = page.evaluate("q => window.preguntar(q)", q)
            got.pop("ms", None)
            want = json.loads(json.dumps(codigo.answer(q), ensure_ascii=False))
            if got == want:
                same += 1
            else:
                print(f"     differs: {q!r}: page {[f['articulo'] for f in got.get('fuentes', [])]} "
                      f"python {[f['articulo'] for f in want.get('fuentes', [])]}")
        check(same == len(questions), f"{same} of {len(questions)} questions answered the same as Python with LlamaIndex and PyStemmer")
        page.fill("#q", "¿Cuántos días de vacaciones me corresponden?")
        page.click("#ask")
        page.wait_for_selector(".cita")
        cita = page.inner_text(".cita")
        check(cita == "Código del Trabajo, Art. 67" or cita.endswith(" 67"), "the vacation question typed on the page gives Art. 67: " + cita)
        if args.shots:
            args.shots.mkdir(parents=True, exist_ok=True)
            page.evaluate("document.querySelector('.warn').scrollIntoView()")
            page.screenshot(path=str(args.shots / "page.png"), full_page=False)
        check(not errors, "no console errors" + ("" if not errors else ": " + " | ".join(errors[:3])))
        browser.close()
    if server:
        server.shutdown()
    print(f"{len(failures)} failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
