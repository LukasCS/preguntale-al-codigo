"""Index and answer.

Each article of the code is one LlamaIndex TextNode. Retrieval is BM25
(LlamaIndex BM25Retriever, backed by bm25s) with a Spanish stemmer. No
embedding model and no LLM are used, so nothing is downloaded and a question
is answered on a laptop CPU in milliseconds.

The answer is the article's own text. The paragraph of the top article that
best matches the question is shown first, and the article is always cited.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import bm25s
import Stemmer
from llama_index.core.schema import TextNode
from llama_index.retrievers.bm25 import BM25Retriever

from .expand import expand
from .parse import fold

STEMMER = Stemmer.Stemmer("spanish")
TOP_K = 3


def to_nodes(articles: list[dict]) -> list[TextNode]:
    nodes = []
    for a in articles:
        nodes.append(
            TextNode(
                id_=a["id"],
                # the section path is indexed too: titles like "Del feriado anual"
                # carry words the article itself may not repeat
                # accents are removed so "vacación" and "vacacion" match;
                # the original text is shown from articulos.json
                text=fold((a["path"] + "\n" if a.get("path") else "") + a["text"]),
                metadata={"id": a["id"], "label": a["label"], "path": a.get("path", "")},
                excluded_embed_metadata_keys=["id", "label", "path"],
                excluded_llm_metadata_keys=["id", "label", "path"],
            )
        )
    return nodes


def build(articles: list[dict], meta: dict, out_dir: str | Path) -> None:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    nodes = to_nodes(articles)
    retriever = BM25Retriever.from_defaults(
        nodes=nodes, similarity_top_k=TOP_K, stemmer=STEMMER, language="spanish"
    )
    retriever.persist(str(out / "bm25"))
    (out / "articulos.json").write_text(
        json.dumps({"meta": meta, "articulos": articles}, ensure_ascii=False, indent=1),
        encoding="utf-8",
    )


class Codigo:
    def __init__(self, index_dir: str | Path):
        index_dir = Path(index_dir)
        data = json.loads((index_dir / "articulos.json").read_text(encoding="utf-8"))
        self.meta = data["meta"]
        self.articles = {a["id"]: a for a in data["articulos"]}
        # built by hand rather than with from_persist_dir, because that does not
        # restore the Spanish stemmer and would stem questions as English
        bm25 = bm25s.BM25.load(str(index_dir / "bm25"), load_corpus=True)
        self.retriever = BM25Retriever(
            existing_bm25=bm25, stemmer=STEMMER, language="spanish", similarity_top_k=TOP_K
        )

    def search(self, question: str, k: int = TOP_K, use_expansion: bool = True) -> list[tuple[str, float]]:
        query = fold(expand(question) if use_expansion else question)
        self.retriever.similarity_top_k = k
        hits = self.retriever.retrieve(query)
        return [(h.node.metadata["id"], float(h.score or 0.0)) for h in hits if (h.score or 0) > 0]

    def best_paragraph(self, article_text: str, question: str) -> str:
        paras = [p.strip() for p in re.split(r"\n\s*\n|\n(?=\s*(?:[a-z]\)|\d+\.?\s*[-.)]))", article_text) if p.strip()]
        if len(paras) <= 1:
            return article_text
        tokens = bm25s.tokenize([fold(p) for p in paras], stopwords="es", stemmer=STEMMER, show_progress=False)
        model = bm25s.BM25()
        model.index(tokens, show_progress=False)
        q = bm25s.tokenize([fold(expand(question))], stopwords="es", stemmer=STEMMER, show_progress=False)
        if not q.vocab:
            return paras[0]
        docs, scores = model.retrieve(q, k=1, show_progress=False)
        return paras[int(docs[0][0])] if scores[0][0] > 0 else paras[0]

    def answer(self, question: str) -> dict:
        hits = self.search(question)
        if not hits:
            return {"pregunta": question, "respuesta": None, "fuentes": []}
        sources = []
        for art_id, score in hits:
            a = self.articles[art_id]
            sources.append({"id": art_id, "articulo": a["label"], "seccion": a.get("path", ""),
                            "texto": a["text"], "puntaje": round(score, 3)})
        top = sources[0]
        return {
            "pregunta": question,
            "respuesta": self.best_paragraph(top["texto"], question),
            "cita": f"Código del Trabajo, {top['articulo']}",
            "fuentes": sources,
            "version": self.meta.get("fechaVersion") or self.meta.get("version", ""),
        }
