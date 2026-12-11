"""Headless check: parse, index, answer through the HTTP API.

    python check.py

1. Parses the synthetic test files (XML and text) and checks both give the
   same articles.
2. Builds an index from the synthetic XML, starts the web server on a free
   port, asks questions through /api/preguntar and checks the cited article.
3. If data/ holds the real law file, builds its index and runs the evaluation.
Exits with 0 only if every check passes.
"""
from __future__ import annotations

import json
import socket
import sys
import tempfile
import threading
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from app import serve  # noqa: E402
from preguntale.engine import build  # noqa: E402
from preguntale.parse import load  # noqa: E402

FIX = ROOT / "tests" / "fixtures"
failures = []


def check(name: str, ok: bool, detail: str = ""):
    print(("PASS " if ok else "FAIL ") + name + (f"  ({detail})" if detail else ""))
    if not ok:
        failures.append(name)


def free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


xml_arts, meta = load(FIX / "sintetico.xml")
txt_arts, _ = load(FIX / "sintetico.txt")
check("XML parse finds 4 articles", len(xml_arts) == 4, str([a["id"] for a in xml_arts]))
check("XML and text give the same ids", [a["id"] for a in xml_arts] == [a["id"] for a in txt_arts])
check("article ids normalized", [a["id"] for a in xml_arts] == ["1", "2 bis", "3-a", "t1"])
check("version date read", meta.get("fechaVersion") == "2000-01-01")
art1 = xml_arts[0]["text"]
check("margin notes (law and article references in the right column) are not part of the article text",
      not any(n in art1 for n in ("99.999", "PRIMERO", "Nº 1")) and art1.endswith("días hábiles."), art1)

with tempfile.TemporaryDirectory() as tmp:
    build(xml_arts, meta, tmp)
    port = free_port()
    srv = serve(Path(tmp), port)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{port}"

    def ask(q: str) -> dict:
        with urllib.request.urlopen(base + "/api/preguntar?q=" + urllib.parse.quote(q), timeout=10) as r:
            return json.loads(r.read())

    page = urllib.request.urlopen(base + "/", timeout=10).read().decode()
    check("page served", "Pregúntale al Código" in page and "no es asesoría legal" in page)
    for q, want in [("¿Cuántos días de vacaciones tengo?", "1"),
                    ("¿Cuántas horas semanales dura la jornada?", "2 bis"),
                    ("¿Cómo me avisan el despido?", "3-a")]:
        r = ask(q)
        got = r["fuentes"][0]["id"] if r["fuentes"] else None
        check(f"API answers {q!r} with article {want}", got == want, f"got {got}, cita {r.get('cita')}")
    r = ask("¿Cuántas horas semanales dura la jornada?")
    check("best paragraph chosen inside the article", "horas semanales" in (r["respuesta"] or ""), r["respuesta"])
    r = ask("xyzzy qwerty")
    check("unknown words give no answer", r["respuesta"] is None)
    srv.shutdown()

real = [p for p in (ROOT / "data").glob("codigo_del_trabajo.*")] if (ROOT / "data").exists() else []
if real:
    sys.argv = ["build_index.py", str(real[0]), str(ROOT / "index")]
    from scripts.build_index import main as build_main
    from scripts.evaluate import run
    check("real law file indexed", build_main(sys.argv) == 0)
    res = run(ROOT / "index")
    a = res["con_tabla"]
    check("evaluation ran on the real text", a["n"] > 0, f"top1 {a['top1']}/{a['n']}, top3 {a['top3']}/{a['n']}")
else:
    print("SKIP real-law evaluation: no data/codigo_del_trabajo.* file (run scripts/fetch_law.py)")

print("\nall checks passed" if not failures else f"\n{len(failures)} check(s) failed")
sys.exit(1 if failures else 0)
