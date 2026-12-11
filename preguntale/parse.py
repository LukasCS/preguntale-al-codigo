"""Read the Codigo del Trabajo into a list of articles.

Two input formats are supported:

* the XML that LeyChile (Biblioteca del Congreso Nacional) serves for a norm
  (https://www.leychile.cl/Consulta/obtxml?opt=7&idNorma=207436), and
* plain text, for example the text of the PDF that bcn.cl offers for download.
  A PDF is turned into text with pypdf first.

Each article becomes a dict: id (normalized, e.g. "152 quater g"), label
(as printed, e.g. "Art. 152 quáter G"), text, and path (the titles above it).
"""
from __future__ import annotations

import re
import unicodedata
import xml.etree.ElementTree as ET
from pathlib import Path

SUFFIXES = (
    "bis|ter|qu[aá]ter|quinquies|sexies|septies|octies|nonies|novies|decies|"
    "undecies|duodecies|terdecies|quaterdecies"
)

# "Art. 1°.", "Artículo 40 bis.-", "Art. 152 quáter G.", "Art. 183-A.", "ARTICULO 3°"
HEADER = re.compile(
    r"^\s*(?P<label>(?:Art[íi]culo|ARTICULO|ART[ÍI]CULO|Art\.)\s*"
    r"(?P<num>\d+)(?:°|º)?"
    r"(?P<suf>\s*-\s*[A-Z]\b|\s+(?:" + SUFFIXES + r")\b(?:\s+[A-Z](?=\s*[.:\-]))?|\s+[A-Z](?=\s*\.))?"
    r"\s*(?:°|º)?)\s*(?:\.\s*-|\.-|\.|-|:)?",
    re.IGNORECASE,
)


def fold(text: str) -> str:
    """Lowercase and strip accents, for matching."""
    text = unicodedata.normalize("NFKD", text)
    return "".join(c for c in text if not unicodedata.combining(c)).lower()


def normalize_id(raw: str) -> str:
    """Turn any article reference into one comparable id.

    "Art. 152 quáter G" -> "152 quater g"; "183-A" -> "183-a"; "1°" -> "1".
    """
    s = fold(raw)
    s = re.sub(r"\bart(iculo|\.)?\s*", "", s)
    s = s.replace("°", "").replace("º", "")
    s = re.sub(r"\s*-\s*", "-", s)
    s = re.sub(r"[^0-9a-z\- ]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _header(text: str):
    m = HEADER.match(text)
    if not m:
        return None
    suf = m.group("suf") or ""
    raw_id = m.group("num") + " " + suf
    return normalize_id(raw_id), re.sub(r"\s+", " ", m.group("label")).strip(), m.end()


# LeyChile's text keeps the margin notes of the printed code (the law and article a passage comes from, such as
# "L. 18.620" or "Art. 1º Nº 25") in a column on the right: after a run of 6 or more spaces at the end of a line,
# or alone on an indented line. Inside the text itself spaces run 2 to 4 at most (measured on the whole code,
# 2026-12-11), so a run of 6 or more is never part of a sentence.
_NOTE_AFTER_TEXT = re.compile(r"(\S) {6,}\S.*$")
_NOTE_ALONE = re.compile(r"^ {12,}(?:L\.|Ley|LEY|Art\.|ART\.|N[º°o]|D\.?F\.?L|D\.?L\.|DL|DFL|letra|Inciso|inciso)\S*.*$")


def _drop_margin_notes(text: str) -> str:
    lines = []
    for line in text.split("\n"):
        if _NOTE_ALONE.match(line):
            continue
        lines.append(_NOTE_AFTER_TEXT.sub(r"\1", line))
    return "\n".join(lines)


def _clean(text: str) -> str:
    text = _drop_margin_notes(text.replace("\r", ""))
    text = re.sub(r"[ \t ]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n\n", text)
    return text.strip()


def parse_xml(path: Path) -> tuple[list[dict], dict]:
    """Parse LeyChile XML. Returns (articles, metadata)."""
    tree = ET.parse(path)
    root = tree.getroot()

    def local(tag: str) -> str:
        return tag.rsplit("}", 1)[-1]

    meta = {k: v for k, v in root.attrib.items()}
    for el in root.iter():
        if local(el.tag) == "TituloNorma" and el.text:
            meta["titulo"] = el.text.strip()
            break

    articles: list[dict] = []

    def walk(node, path: list[str], transitory: bool):
        for child in node:
            name = local(child.tag)
            if name == "EstructuraFuncional":
                tipo = child.attrib.get("tipoParte", "")
                texto_el = next((c for c in child if local(c.tag) == "Texto"), None)
                texto = (texto_el.text or "") if texto_el is not None else ""
                is_trans = transitory or "transitori" in fold(tipo)
                if fold(tipo).startswith("articulo"):
                    head = _header(texto)
                    if head:
                        art_id, label, _ = head
                        if is_trans:
                            art_id = "t" + art_id
                            label += " transitorio"
                        articles.append({
                            "id": art_id,
                            "label": label,
                            "text": _clean(texto),
                            "path": " > ".join(p for p in path if p),
                        })
                    walk(child, path, is_trans)
                else:
                    lines = [ln.strip() for ln in _clean(texto).split("\n") if ln.strip()]
                    # "LIBRO I" / "DEL CONTRATO INDIVIDUAL": number and name
                    label = " ".join(lines[:2]) if len(lines) > 1 and len(lines[0]) < 30 else (lines[0] if lines else "")
                    if not label:
                        for c in child.iter():
                            if local(c.tag) == "TituloParte" and c.text:
                                label = c.text.strip()
                                break
                    walk(child, path + [label[:160]], is_trans)
            else:
                walk(child, path, transitory)

    walk(root, [], False)
    return articles, meta


def parse_text(text: str) -> list[dict]:
    """Split plain text into articles by their headers."""
    articles: list[dict] = []
    current = None
    path_titles: dict[str, str] = {}
    transitory = False
    name_for = None  # heading level whose name is on the next line
    for line in text.replace("\r", "").split("\n"):
        stripped = line.strip()
        up = fold(stripped)
        if name_for and stripped:
            if not _header(stripped) and len(stripped) < 160:
                path_titles[name_for] += " " + stripped
                name_for = None
                continue
            name_for = None
        if re.match(r"^(libro|titulo|capitulo|parrafo)\b", up) and len(stripped) < 160:
            level = up.split()[0]
            path_titles[level] = stripped
            order = ["libro", "titulo", "capitulo", "parrafo"]
            for lower in order[order.index(level) + 1:]:
                path_titles.pop(lower, None)
            if len(stripped) < 30:
                name_for = level
            continue
        if "disposiciones transitorias" in up or up == "articulos transitorios":
            transitory = True
            path_titles = {"libro": stripped}
            continue
        head = _header(stripped)
        if head:
            art_id, label, end = head
            if transitory:
                art_id, label = "t" + art_id, label + " transitorio"
            if current:
                articles.append(current)
            current = {
                "id": art_id,
                "label": label,
                "text": stripped,
                "path": " > ".join(path_titles[k] for k in ("libro", "titulo", "capitulo", "parrafo") if k in path_titles),
            }
        elif current is not None:
            current["text"] += "\n" + line
    if current:
        articles.append(current)
    for a in articles:
        a["text"] = _clean(a["text"])
    return articles


def load(path: str | Path) -> tuple[list[dict], dict]:
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix == ".xml":
        return parse_xml(path)
    if suffix == ".pdf":
        from pypdf import PdfReader  # optional dependency, only for PDF input

        text = "\n".join(page.extract_text() or "" for page in PdfReader(str(path)).pages)
        return parse_text(text), {"fuente": path.name}
    return parse_text(path.read_text(encoding="utf-8")), {"fuente": path.name}


def dedupe(articles: list[dict]) -> list[dict]:
    """Keep the first article for each id; later repeats get a numbered id."""
    seen: dict[str, int] = {}
    out = []
    for a in articles:
        n = seen.get(a["id"], 0)
        seen[a["id"]] = n + 1
        if n:
            a = dict(a, id=f"{a['id']}#{n + 1}")
        out.append(a)
    return out
