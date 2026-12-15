"""Stand-ins that let preguntale/engine.py run unchanged inside the browser (Pyodide, docs/index.html).

engine.py imports three things that cannot be installed in Pyodide:
- `Stemmer` (PyStemmer, a C extension): replaced by `snowballstemmer`, the pure-Python build of the same Snowball
  stemmers (version 2.2.0, the Snowball release that PyStemmer 2.2.0.3 wraps).
- `llama_index.core.schema.TextNode`: only used to build the index, which is built on a computer, not in the page.
- `llama_index.retrievers.bm25.BM25Retriever`: the part used to answer is `_retrieve`, copied below from
  llama-index-retrievers-bm25 0.9.0 (llama_index/retrievers/bm25/base.py). The node it returns carries only the
  metadata that engine.py reads.

tools/check_pages.py asks every question of eval/preguntas.jsonl on the page and in Python with the real packages, and
requires the same answers, articles and scores.
"""
import sys
import types

import bm25s
import snowballstemmer


class _Stemmer:
    def __init__(self, language: str):
        self._s = snowballstemmer.stemmer(language)

    def stemWords(self, words):  # noqa: N802 (the PyStemmer name)
        return self._s.stemWords(list(words))

    def stemWord(self, word):  # noqa: N802
        return self._s.stemWord(word)


stemmer_module = types.ModuleType("Stemmer")
stemmer_module.Stemmer = _Stemmer


class TextNode:  # pragma: no cover - not used when answering
    def __init__(self, **kwargs):
        self.__dict__.update(kwargs)


class _Node:
    def __init__(self, metadata: dict):
        self.metadata = metadata


class _Hit:
    def __init__(self, node, score):
        self.node = node
        self.score = score


class BM25Retriever:
    def __init__(self, existing_bm25=None, stemmer=None, language="en", similarity_top_k=10, **_):
        self.bm25 = existing_bm25
        self.corpus = existing_bm25.corpus
        self.stemmer = stemmer
        self.similarity_top_k = similarity_top_k
        self.token_pattern = r"(?u)\b\w\w+\b"   # the default of BM25Retriever 0.9.0

    def retrieve(self, query: str):
        # Copied from BM25Retriever._retrieve (llama-index-retrievers-bm25 0.9.0).
        tokenized_query = bm25s.tokenize(query, stemmer=self.stemmer, token_pattern=self.token_pattern, show_progress=False)
        indexes, scores = self.bm25.retrieve(tokenized_query, k=self.similarity_top_k, show_progress=False)
        out = []
        for idx, score in zip(indexes[0], scores[0]):
            node_dict = idx if isinstance(idx, dict) else self.corpus[int(idx)]
            out.append(_Hit(_Node({k: node_dict[k] for k in ("id", "label", "path") if k in node_dict}), float(score)))
        return out


def install() -> None:
    sys.modules["Stemmer"] = stemmer_module
    for name in ("llama_index", "llama_index.core", "llama_index.retrievers"):
        sys.modules[name] = types.ModuleType(name)
    schema = types.ModuleType("llama_index.core.schema")
    schema.TextNode = TextNode
    sys.modules["llama_index.core.schema"] = schema
    bm25 = types.ModuleType("llama_index.retrievers.bm25")
    bm25.BM25Retriever = BM25Retriever
    sys.modules["llama_index.retrievers.bm25"] = bm25
