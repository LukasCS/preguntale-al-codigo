"""Runs the app the way the README says, on the real law, and checks it.

    python tools/see_it_run.py

In Docker (python:3.13-slim, limited to 4 CPUs) on a copy of the project: pip install -r requirements.txt,
`python check.py` on the test files, `scripts/fetch_law.py` (the Código del Trabajo from LeyChile),
`scripts/build_index.py`, `scripts/evaluate.py` (the accuracy table the README asks for), then the web app on
127.0.0.1:13088. In Chrome: an example button, and a question typed the way a worker would ask it, each answered
with the cited article; the vacation question must cite Art. 67 as in the README.

The law file stays in the container; nothing is written into the project. Needs Docker, Playwright and Chrome.
Exit code 1 when a check fails.
"""
import pathlib
import re
import subprocess
import sys
import time
import urllib.request

from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
LIVE = "preguntale-see-it-run"
PORT = 13088
results = []


def check(name, good, detail=""):
    results.append(bool(good))
    print(("ok   " if good else "FAIL ") + name, detail, flush=True)


def logs():
    return subprocess.run(["docker", "logs", LIVE], capture_output=True, timeout=60).stdout.decode("utf-8", "replace")


def main():
    subprocess.run(["docker", "rm", "-f", LIVE], capture_output=True, timeout=60)
    script = ("mkdir /w && cd /src && tar --exclude=./.venv --exclude=./index -cf - . | tar --no-same-owner -xf - -C /w && cd /w"
              " && pip install -q -r requirements.txt 2>&1 | tail -2; python --version"
              " && echo '== check' && python check.py; echo \"check exit $?\";"
              " echo '== fetch' && python scripts/fetch_law.py; echo \"fetch exit $?\";"
              " echo '== index' && python scripts/build_index.py; echo \"index exit $?\";"
              " echo '== evaluate' && python scripts/evaluate.py; echo \"evaluate exit $?\";"
              " echo '== serving'; exec python -c \"import app; from pathlib import Path;"
              f" app.serve(Path('index'), 8000, '0.0.0.0').serve_forever()\"")
    started = subprocess.run(["docker", "run", "-d", "--name", LIVE, "--cpus=4", "-p", f"127.0.0.1:{PORT}:8000", "-v", f"{ROOT}:/src:ro",
                              "-v", "preguntale-pip:/root/.cache/pip", "python:3.13-slim", "bash", "-c", script], capture_output=True, timeout=300)
    if started.returncode:
        check("the app starts in Docker", False, started.stderr.decode(errors="replace")[-300:])
        return 1
    base = f"http://127.0.0.1:{PORT}"
    try:
        up = False
        for _ in range(1800):
            try:
                up = urllib.request.urlopen(base + "/api/info", timeout=2).status == 200
                break
            except OSError:
                if subprocess.run(["docker", "inspect", "-f", "{{.State.Running}}", LIVE], capture_output=True, timeout=30).stdout.strip() != b"true":
                    break
                time.sleep(1)
        said = logs()
        print("     " + (re.search(r"Python \S+", said) or re.search(r"$", said)).group(0))
        check("python check.py passes on the test files", "check exit 0" in said, "" if "check exit 0" in said else said[-1500:])
        fetched = said[said.find("== fetch"):said.find("fetch exit")]
        check("scripts/fetch_law.py downloads the Código del Trabajo from LeyChile", "fetch exit 0" in said, " ".join(fetched.split())[:300])
        check("scripts/build_index.py builds the index", "index exit 0" in said, " ".join(said[said.find("== index"):said.find("index exit")].split())[:300])
        table = re.findall(r"^(?:Measured on|Law text:|\|).*$", said, re.M)
        check("scripts/evaluate.py measures the accuracy", "evaluate exit 0" in said and len(table) >= 4, "")
        for line in table:
            print("     " + line)
        check("the web app answers on the real law", up)
        if not up:
            print(said[-2000:])
            return 1

        problems = []
        with sync_playwright() as p:
            browser = p.chromium.launch(channel="chrome", headless=True)
            page = browser.new_page(viewport={"width": 1000, "height": 1000})
            page.on("pageerror", lambda e: problems.append(str(e)))
            page.goto(base + "/")
            page.wait_for_function("document.getElementById('ver').textContent.length > 0")
            version = page.inner_text("#ver")
            page.locator("#ej button").first.click()
            page.wait_for_selector("#out .cita")
            example = page.locator("#ej button").first.inner_text()
            check("an example question is answered with an article", "Art" in page.locator("#out .cita").first.inner_text(),
                  f"{example!r}: {page.locator('#out .cita').first.inner_text()}; {version}")
            page.fill("#q", "¿Cuántos días de vacaciones me corresponden?")
            page.press("#q", "Enter")
            page.wait_for_function("document.querySelector('#out .cita') && !document.getElementById('out').textContent.includes('Buscando')")
            page.wait_for_timeout(300)
            cita = page.locator("#out .cita").first.inner_text()
            check("the vacation question cites Art. 67, as in the README", re.search(r"Art\.?\s*67\b", cita) is not None, cita)
            answer = page.locator("#out .resp").first.inner_text()
            check("the answer is the article's text without LeyChile's margin notes", "18.620" not in answer and "PRIMERO" not in answer
                  and "quince días" in " ".join(answer.split()), " ".join(answer.split())[:160])
            page.screenshot(path=ROOT / "docs" / "vacaciones.png")
            check("no script errors", not problems, "; ".join(problems))
            browser.close()
    finally:
        subprocess.run(["docker", "rm", "-f", LIVE], capture_output=True, timeout=60)
    print(sum(results), "of", len(results))
    return 0 if all(results) else 1


if __name__ == "__main__":
    (ROOT / "docs").mkdir(exist_ok=True)
    sys.exit(main())
