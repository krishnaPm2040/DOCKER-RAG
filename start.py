"""
start.py - runs the whole chatbot from start to end, in order:

  1. wait for Ollama and pull the two models if they are missing
  2. python clean_pdfs.py            (only new or changed PDFs are cleaned again)
  3. python app.py --strategy=...    (the database is built only if the documents changed)
  4. python -m streamlit run streamlit_app.py

Every step that has nothing to do finishes in seconds, so starting again is cheap.
eval.py is NOT run here: run it by hand, e.g.  docker compose exec chatbot python eval.py --bm25-pages

Settings (environment variables, all optional):
  OLLAMA_HOST       where Ollama runs                  default http://localhost:11434
  STRATEGIES        databases to build, comma-separated default recursive  (e.g. recursive,fixed,semantic)
  SKIP_CLEAN=1      do not run clean_pdfs.py
  PULL_MODELS=0     do not pull missing models (just stop with a message)
  WAIT_OLLAMA_SEC   how long to wait for Ollama          default 300
  PORT              Streamlit port                       default 8501

Works the same without Docker:  python start.py
"""

import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

MODELS = ("qwen3:8b", "nomic-embed-text")
OLLAMA = os.environ.get("OLLAMA_HOST", "http://localhost:11434")
if not OLLAMA.startswith("http"):
    OLLAMA = "http://" + OLLAMA
OLLAMA = OLLAMA.rstrip("/")


def say(text):
    print(f"\n[start] {text}", flush=True)


def missing_models(names):
    """The models of MODELS that are not in Ollama's list ('nomic-embed-text' = 'nomic-embed-text:latest')."""
    return [m for m in MODELS if not any(n == m or n.startswith(m + ":") for n in names)]


def ollama_models():
    with urllib.request.urlopen(f"{OLLAMA}/api/tags", timeout=10) as r:
        return [m["name"] for m in json.load(r).get("models", [])]


def wait_for_ollama():
    wait = int(os.environ.get("WAIT_OLLAMA_SEC", "300"))
    say(f"Step 1/4: waiting for Ollama at {OLLAMA} (up to {wait} s)")
    end = time.time() + wait
    while True:
        try:
            return ollama_models()
        except Exception as e:                       # not up yet
            if time.time() > end:
                sys.exit(f"[start] Ollama is not reachable at {OLLAMA}: {e}\n"
                         f"        Start Ollama on the PC (or the ollama service), then start again.")
            time.sleep(5)


def pull(model):
    say(f"Pulling {model} (first time only, several GB)...")
    req = urllib.request.Request(f"{OLLAMA}/api/pull", data=json.dumps({"name": model}).encode(),
                                 headers={"Content-Type": "application/json"})
    last = ""
    with urllib.request.urlopen(req, timeout=None) as r:
        for line in r:                               # one JSON status line at a time
            msg = json.loads(line) if line.strip() else {}
            if msg.get("error"):
                sys.exit(f"[start] Could not pull {model}: {msg['error']}")
            status = msg.get("status", "")
            if status and status != last:            # "pulling manifest", "verifying", "success"
                print(f"        {status}", flush=True)
                last = status


def check_models(names):
    missing = missing_models(names)
    if not missing:
        print(f"        Ollama is running with {', '.join(MODELS)}", flush=True)
        return
    if os.environ.get("PULL_MODELS", "1") == "0":
        sys.exit(f"[start] Missing models: {', '.join(missing)}. Run: ollama pull {' / ollama pull '.join(missing)}")
    for m in missing:
        pull(m)


def run(step, args):
    say(f"{step}: python {' '.join(args)}")
    done = subprocess.run([sys.executable, *args])
    if done.returncode != 0:
        sys.exit(f"[start] {step} failed (exit code {done.returncode}). See the lines above.")


def main():
    check_models(wait_for_ollama())

    pdfs = list(Path("raw_pdfs").glob("*.pdf"))
    if os.environ.get("SKIP_CLEAN") == "1":
        say("Step 2/4: clean_pdfs.py skipped (SKIP_CLEAN=1)")
    elif pdfs:
        run("Step 2/4", ["clean_pdfs.py"])
    elif list(Path("output/json").glob("*.json")):
        say("Step 2/4: no PDFs in raw_pdfs/, using the cleaned JSON already in output/json/")
    else:
        sys.exit("[start] No PDFs in raw_pdfs/ and no JSON in output/json/: put the PDFs in raw_pdfs/.")

    for strategy in [s.strip() for s in os.environ.get("STRATEGIES", "recursive").split(",") if s.strip()]:
        run(f"Step 3/4 ({strategy})", ["app.py", f"--strategy={strategy}"])

    port = os.environ.get("PORT", "8501")
    say(f"Step 4/4: the chat is starting - open http://localhost:{port}")
    args = [sys.executable, "-m", "streamlit", "run", "streamlit_app.py",
            "--server.address=0.0.0.0", f"--server.port={port}", "--server.headless=true"]
    os.execv(sys.executable, args)                   # Streamlit takes over this process


if __name__ == "__main__":
    main()
