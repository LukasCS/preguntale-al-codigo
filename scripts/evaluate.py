"""Measure retrieval accuracy on eval/preguntas.jsonl.

For each question the eval file gives the article that answers it and a few
words that article must contain. Step 1 checks those words against the indexed
text, so a wrong label (or an article that moved) is reported instead of
being counted as a retrieval miss. Step 2 counts how often the expected
article is the first result (top 1) or among the first three (top 3), with and
without the everyday-words table in preguntale/expand.py.

    python scripts/evaluate.py [index] [--write-readme]
"""
from __future__ import annotations

import json
import re
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from preguntale.engine import Codigo  # noqa: E402
from preguntale.parse import fold, normalize_id  # noqa: E402


def run(index_dir: Path) -> dict:
    codigo = Codigo(index_dir)
    items = [json.loads(l) for l in (ROOT / "eval" / "preguntas.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    valid, bad = [], []
    for it in items:
        art = codigo.articles.get(normalize_id(it["articulo"]))
        if art and fold(it["debe_contener"]) in fold(art["text"]):
            valid.append(it)
        else:
            bad.append({**it, "motivo": "no existe" if not art else "no contiene las palabras"})

    result = {"preguntas": len(items), "validas": len(valid), "etiquetas_malas": bad, "fuente": codigo.meta}
    for name, use in (("con_tabla", True), ("sin_tabla", False)):
        top1 = top3 = 0
        times, misses = [], []
        for it in valid:
            want = normalize_id(it["articulo"])
            t0 = time.perf_counter()
            got = [i for i, _ in codigo.search(it["pregunta"], k=3, use_expansion=use)]
            times.append((time.perf_counter() - t0) * 1000)
            top1 += bool(got) and got[0] == want
            top3 += want in got
            if want not in got[:1]:
                misses.append({"pregunta": it["pregunta"], "esperado": want, "obtenido": got})
        n = max(len(valid), 1)
        result[name] = {
            "top1": top1, "top3": top3, "n": len(valid),
            "top1_pct": round(100 * top1 / n, 1), "top3_pct": round(100 * top3 / n, 1),
            "ms_mediana": round(statistics.median(times), 2) if times else None,
            "fallos_top1": misses,
        }
    return result


def readme_block(r: dict) -> str:
    a, b = r["con_tabla"], r["sin_tabla"]
    src = r["fuente"]
    lines = [
        f"Measured on {r['validas']} questions whose expected article was confirmed in the indexed text "
        f"({r['preguntas']} in the file; {len(r['etiquetas_malas'])} set aside, listed by `scripts/evaluate.py`).",
        f"Law text: {src.get('titulo', '')} {src.get('fuente', '')}, version date {src.get('fechaVersion', 'not stated')}.",
        "",
        "| Retrieval | Correct article first (top 1) | Correct article in first 3 (top 3) | Median time per question |",
        "|---|---|---|---|",
        f"| BM25 + everyday-words table | {a['top1']}/{a['n']} ({a['top1_pct']}%) | {a['top3']}/{a['n']} ({a['top3_pct']}%) | {a['ms_mediana']} ms |",
        f"| BM25 only | {b['top1']}/{b['n']} ({b['top1_pct']}%) | {b['top3']}/{b['n']} ({b['top3_pct']}%) | {b['ms_mediana']} ms |",
    ]
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    args = [a for a in argv[1:] if not a.startswith("--")]
    index_dir = Path(args[0]) if args else ROOT / "index"
    r = run(index_dir)
    print(json.dumps({k: v for k, v in r.items() if k != "fuente"}, ensure_ascii=False, indent=1))
    print(readme_block(r))
    if "--write-readme" in argv:
        readme = ROOT / "README.md"
        text = readme.read_text(encoding="utf-8")
        new = re.sub(r"(<!-- eval:start -->\n).*?(\n<!-- eval:end -->)",
                     lambda m: m.group(1) + readme_block(r) + m.group(2), text, flags=re.S)
        readme.write_text(new, encoding="utf-8")
        print("README.md updated")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
