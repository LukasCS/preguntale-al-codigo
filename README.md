# Pregúntale al Código

**See it: https://lukascs.github.io/preguntale-al-codigo/** (runs in your browser: this repository's Python code and
its index of the 737 articles run in the tab with Pyodide. No server. `tools/check_pages.py` asks the 49 test
questions and 5 more there and in Python, and requires the same answers.)

![The browser page answering the vacation question with Art. 67](docs/page.png)

Ask a question about Chile's labor code (Código del Trabajo) in everyday Spanish and get back the article that answers it, quoted word for word with its number.

> Esto no es asesoría legal. The app shows the text of the law as of the version date below. For a real case, ask the Dirección del Trabajo or a lawyer.

```
¿Cuántos días de vacaciones me corresponden?
-> Código del Trabajo, Art. 67  (the paragraph that matches, then the full article)
```

## How it works

1. `scripts/fetch_law.py` downloads the code from LeyChile, the official service of the Biblioteca del Congreso Nacional (`idNorma=207436`), and records the version date BCN states for it.
2. `preguntale/parse.py` splits the text into one record per article (number, section path, text). It reads LeyChile XML, a PDF from bcn.cl, or plain text. Article numbers like `40 bis`, `152 quáter G` and `183-A` are kept as written and normalized for matching.
3. `preguntale/engine.py` makes one LlamaIndex `TextNode` per article and indexes them with LlamaIndex's `BM25Retriever` and a Spanish stemmer.
4. `preguntale/expand.py` adds the code's own word next to common everyday words before searching (vacaciones -> feriado, sueldo -> remuneración, horas extra -> horas extraordinarias; about 40 entries in all).
5. The answer is the top article's own text. The paragraph of that article that best matches the question is shown first, the full article under it, and two more candidate articles below.

### Why BM25 and no language model

- Every answer is the law's own wording with its article number, so nothing is paraphrased or made up.
- Nothing is downloaded at run time and nothing is paid for: no API, no embedding model, no LLM. It runs on a plain CPU.
- The legal vocabulary is narrow and repeated, which suits word matching. The weak spot is everyday words the code does not use, which is what the table in `expand.py` is for. The evaluation below reports results with and without that table.

## Accuracy

`eval/preguntas.jsonl` holds questions written the way a worker would ask them, each with the article that answers it and a few words that article must contain. `scripts/evaluate.py` first checks those words against the indexed text (so a wrong label is reported, not counted as a miss), then measures how often the expected article comes first (top 1) or within the first three (top 3).

<!-- eval:start -->
Measured on 43 questions whose expected article was confirmed in the indexed text (49 in the file; 6 set aside, listed by `scripts/evaluate.py`).
Law text: FIJA EL TEXTO REFUNDIDO, COORDINADO Y SISTEMATIZADO DEL CODIGO DEL TRABAJO codigo_del_trabajo.xml, version date 2026-07-23.

| Retrieval | Correct article first (top 1) | Correct article in first 3 (top 3) | Median time per question |
|---|---|---|---|
| BM25 + everyday-words table | 19/43 (44.2%) | 28/43 (65.1%) | 0.36 ms |
| BM25 only | 12/43 (27.9%) | 22/43 (51.2%) | 0.26 ms |
<!-- eval:end -->

Measured on a laptop on 2026-12-11 with the law as downloaded from LeyChile that day (737 articles). In plain words:
the right article comes first a bit less than one time in two, and is among the three shown about two times in three.
Six of the 49 questions were set aside because the words their label expects were not found in that article of the
downloaded text; their labels need checking. `python tools/see_it_run.py` repeats all of it in Docker and then asks
the page in Chrome (9 of 9, the vacation question answered with Art. 67).

The first run on the real law showed a parsing bug: LeyChile's text keeps the printed code's margin notes (the law
and article a passage comes from, such as `L. 18.620` or `Art. 1º Nº 25`) in a right-hand column, and they ended up
inside the quoted article, line by line. `preguntale/parse.py` now drops them: they stand after a run of 6 or more
spaces, while the text itself never has more than 4 in a row. With the notes out of the index, the "with table" row
went from 17 to 19 questions right first (27 to 28 in the first three).

![The vacation question answered with Art. 67](docs/vacaciones.png)

The everyday-words table was written alongside the questions, so the "with table" row may be higher than it would be on questions nobody has seen.

## Run it

```bash
python -m venv .venv
. .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python scripts/fetch_law.py     # downloads data/codigo_del_trabajo.xml
python scripts/build_index.py   # builds index/
python app.py                   # http://127.0.0.1:8000
```

If the download fails, open https://www.bcn.cl/leychile/navegar?idNorma=207436, download the XML or PDF, and run `python scripts/build_index.py path/to/file`.

API: `GET /api/preguntar?q=...` returns JSON with `respuesta`, `cita` and the three `fuentes`.

## Check

```bash
python check.py
```

Parses the test files in XML and text form and checks they agree, builds an index, starts the server on a free port, asks questions through the API and checks the cited article. If the real law file is in `data/`, it also builds its index and runs the evaluation. The test files in `tests/fixtures/` are made-up text in the shape of a LeyChile export, not the law.

## Layout

| Path | What it does |
|---|---|
| `preguntale/parse.py` | Reads XML, PDF or text into articles |
| `preguntale/expand.py` | Adds the code's words to everyday questions |
| `preguntale/engine.py` | Builds and loads the BM25 index, picks the answer paragraph |
| `app.py`, `web/index.html` | Web page and JSON API (standard library server) |
| `scripts/` | Download, index, evaluate |
| `eval/preguntas.jsonl` | Questions with expected articles |
| `check.py` | Headless end-to-end check |

## License

MIT for the code. The law text is not covered by copyright in Chile (Ley 17.336, art. 11).
