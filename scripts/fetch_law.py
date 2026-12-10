"""Download the Codigo del Trabajo from LeyChile (Biblioteca del Congreso Nacional).

Saves data/codigo_del_trabajo.xml and data/fuente.json (URL, download time,
version date stated by BCN, SHA-256 of the file).

    python scripts/fetch_law.py

If the download fails, open https://www.bcn.cl/leychile/navegar?idNorma=207436,
use its download button (XML or PDF) and pass that file to build_index.py.
"""
from __future__ import annotations

import hashlib
import json
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from preguntale.parse import parse_xml  # noqa: E402

ID_NORMA = 207436  # DFL 1 de 2002, texto refundido del Codigo del Trabajo
URL = f"https://www.leychile.cl/Consulta/obtxml?opt=7&idNorma={ID_NORMA}"


def main() -> int:
    out = ROOT / "data" / "codigo_del_trabajo.xml"
    out.parent.mkdir(exist_ok=True)
    req = urllib.request.Request(URL, headers={"User-Agent": "preguntale-al-codigo"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        body = resp.read()
    out.write_bytes(body)
    articles, meta = parse_xml(out)
    info = {
        "url": URL,
        "descargado": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "fechaVersion": meta.get("fechaVersion", ""),
        "titulo": meta.get("titulo", ""),
        "articulos": len(articles),
        "sha256": hashlib.sha256(body).hexdigest(),
    }
    (ROOT / "data" / "fuente.json").write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(info, ensure_ascii=False, indent=2))
    return 0 if articles else 1


if __name__ == "__main__":
    raise SystemExit(main())
