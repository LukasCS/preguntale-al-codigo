"""Build the search index from the law file.

    python scripts/build_index.py [data/codigo_del_trabajo.xml] [index]

The file can be the LeyChile XML, a PDF from bcn.cl, or plain text.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from preguntale.engine import build  # noqa: E402
from preguntale.parse import dedupe, load  # noqa: E402


def main(argv: list[str]) -> int:
    src = Path(argv[1]) if len(argv) > 1 else ROOT / "data" / "codigo_del_trabajo.xml"
    out = Path(argv[2]) if len(argv) > 2 else ROOT / "index"
    t0 = time.perf_counter()
    articles, meta = load(src)
    articles = dedupe(articles)
    if not articles:
        print(f"No articles found in {src}")
        return 1
    meta["fuente"] = src.name
    build(articles, meta, out)
    print(f"{len(articles)} articles from {src.name} indexed in {time.perf_counter() - t0:.2f} s -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
