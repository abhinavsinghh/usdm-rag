"""RAG over a clinical protocol PDF: cited evidence for USDM 4.0 fields.

Runs on free local models, on macOS (Apple silicon) and Windows:
  embeddings  BAAI/bge-small-en-v1.5 (fastembed, ONNX, CPU)
  generator   Qwen3-4B-Instruct-2507, 4-bit
              backend "mlx": MLX on Apple silicon (default on a Mac)
              backend "ollama": the Ollama app, any OS (default elsewhere)

Usage:
  uv run rag.py ask "At which visits is the ADAS-Cog administered?"
  uv run rag.py ask "..." --layout-pages 53 54   # those pages keep their column layout
  uv run rag.py ask "..." --pages 53 54          # skip retrieval, use these pages
  uv run rag.py ask "..." --grid-pages 53 54     # rebuild schedule pages as activity -> visit lines
  uv run rag.py ask "..." --backend ollama       # pick the generator backend
Every run writes a JSON log to runs/.
"""

from __future__ import annotations

import argparse
import datetime as dt
import importlib.util
import json
import os
import pathlib
import platform
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parent
PDF = ROOT / "data" / "cdiscpilot01.pdf"
RUNS = ROOT / "runs"
EMBED_MODEL = "BAAI/bge-small-en-v1.5"
BGE_QUERY_PREFIX = "Represent this sentence for searching relevant passages: "
MLX_MODEL = "mlx-community/Qwen3-4B-Instruct-2507-4bit"
OLLAMA_MODEL = "qwen3:4b-instruct-2507-q4_K_M"
OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434")
MAX_TOKENS = 500
TOP_K = 3
WINDOW_WORDS, STRIDE_WORDS = 180, 120  # bge-small reads at most 512 tokens

# The study report bundles the protocol as an appendix; its pages carry this running header.
PROTOCOL_MARKERS = ("H2Q-MC-LZZT(c)", "Clinical Study Protocol")
PAGE_FOOTER = re.compile(r"Document Page (\d+)")

SYSTEM_PROMPT = (
    "You answer questions about a clinical trial protocol using only the protocol pages provided. "
    "Cite the page number after each fact, like [p. 12]. "
    "If the pages do not contain the answer, say that they do not."
)


POPPLER_HELP = (
    "pdftotext (part of Poppler) was not found.\n"
    "  macOS:   brew install poppler\n"
    "  Windows: download the latest Release zip from https://github.com/oschwartz10612/poppler-windows/releases,\n"
    "           extract it anywhere inside this project's tools folder, and run again.\n"
    "           (Scoop users: scoop install main/poppler)\n"
    "  Or set the PDFTOTEXT environment variable to the full path of pdftotext."
)


def find_pdftotext() -> str:
    """PDFTOTEXT env var, then PATH, then a Poppler release extracted under tools/ (the Windows route)."""
    candidates = [os.environ.get("PDFTOTEXT"), shutil.which("pdftotext")]
    candidates += [str(p) for p in sorted(ROOT.glob("tools/**/bin/pdftotext*"))]
    for candidate in candidates:
        if candidate and pathlib.Path(candidate).is_file():
            return candidate
    sys.exit(POPPLER_HELP)


def pdf_pages(pdf: pathlib.Path, layout: bool) -> list[str]:
    # UTF-8 and Unix line endings on every OS, so page text is identical on macOS and Windows.
    cmd = [find_pdftotext(), "-enc", "UTF-8", "-eol", "unix", *(["-layout"] if layout else []), str(pdf), "-"]
    try:
        result = subprocess.run(cmd, capture_output=True, check=True)
    except subprocess.CalledProcessError as err:
        sys.exit(f"pdftotext failed on {pdf}:\n{err.stderr.decode('utf-8', 'replace').strip()}")
    return result.stdout.decode("utf-8", "replace").split("\f")


MARK = re.compile(r"^(X[a-z]?|P)$")


def soa_grid(layout_text: str, page: int) -> str:
    """Rebuild a schedule-of-events page as one line per activity, naming the visit of every mark.

    Each mark is assigned to the VISIT header column nearest to it by character position in the
    layout-preserved text. Lines that start lowercase or with "(" continue the previous activity's name.
    """
    lines = layout_text.split("\n")
    visit_i = next((i for i, l in enumerate(lines) if l.strip().startswith("VISIT")), None)
    week_i = next((i for i, l in enumerate(lines) if "WEEK" in l), None)
    if visit_i is None or week_i is None:
        return layout_text
    spans = lambda line: [(m.start(), m.end(), m.group()) for m in re.finditer(r"\S+", line)]
    visits = [(s, e, t) for s, e, t in spans(lines[visit_i]) if t != "VISIT"]
    weeks = [(s, e, t) for s, e, t in spans(lines[week_i]) if t not in ("WEEK", "ACTIVITY")]
    centre = lambda s, e: (s + e) / 2
    nearest = lambda pos, cols: min(cols, key=lambda c: abs(centre(c[0], c[1]) - pos))
    week_of = {}
    for s, e, v in visits:
        w = nearest(centre(s, e), weeks) if weeks else None
        week_of[v] = w[2] if w and abs(centre(w[0], w[1]) - centre(s, e)) <= 4 else None
    first_col = visits[0][0] - 3

    rows, legend = [], []
    for line in lines[week_i + 1 :]:
        stripped = line.strip()
        if not stripped or PAGE_FOOTER.search(line) or "Copyright" in line:
            continue
        if stripped.startswith(("Abbreviations", "X = ", "Xa = ", "Xb = ", "P = ")) or legend:
            legend.append(stripped)
            continue
        label = " ".join(t for s, e, t in spans(line) if s < first_col)
        marks = [(centre(s, e), t) for s, e, t in spans(line) if s >= first_col and MARK.match(t)]
        if rows and not marks and (label[:1].islower() or label.startswith("(")):
            rows[-1]["activity"] += " " + label
            continue
        cells = []
        for pos, mark in marks:
            v = nearest(pos, visits)[2]
            cells.append(f"Visit {v}" + (f" (Week {week_of[v]})" if week_of.get(v) else "") + f": {mark}")
        rows.append({"activity": label, "cells": cells})

    out = [f"Schedule of Events, protocol page {page}. One line per activity; each entry is the visit and its mark."]
    out += [f"{r['activity']}: " + ("; ".join(r["cells"]) if r["cells"] else "no marks on this page") for r in rows]
    out += ["Legend: " + " ".join(legend)] if legend else []
    return "\n".join(out)


def protocol_chunks(pdf: pathlib.Path, layout_pages: set[int], grid_pages: set[int] = frozenset()) -> list[dict]:
    """One chunk per protocol page, keyed by the page number printed in its footer."""
    reading_order = pdf_pages(pdf, layout=False)
    layout = pdf_pages(pdf, layout=True) if (layout_pages or grid_pages) else []
    chunks = []
    for i, text in enumerate(reading_order):
        if not all(m in text for m in PROTOCOL_MARKERS):
            continue
        footer = PAGE_FOOTER.search(text)
        if not footer:
            continue
        page = int(footer.group(1))
        if page in grid_pages:
            mode, body = "grid", soa_grid(layout[i], page)
        elif page in layout_pages:
            mode, body = "layout", layout[i]
        else:
            mode, body = "reading-order", text
        body = re.sub(r"\n\s*\n+", "\n", body).strip()
        chunks.append({"page": page, "pdf_page": i + 1, "mode": mode, "text": body})
    if not chunks:
        sys.exit(f"No protocol pages found in {pdf}")
    return chunks


def windows(text: str) -> list[str]:
    words = text.split()
    starts = range(0, max(len(words) - WINDOW_WORDS, 0) + 1, STRIDE_WORDS)
    out = [" ".join(words[s : s + WINDOW_WORDS]) for s in starts]
    if len(words) > WINDOW_WORDS and (len(words) - WINDOW_WORDS) % STRIDE_WORDS:
        out.append(" ".join(words[-WINDOW_WORDS:]))
    return out or [text]


def retrieve(question: str, chunks: list[dict], k: int) -> tuple[list[dict], dict[int, int]]:
    """Score each page by its best-matching window; return whole pages so citations stay page-level."""
    from fastembed import TextEmbedding

    embedder = TextEmbedding(EMBED_MODEL)
    owners, texts = [], []
    for idx, chunk in enumerate(chunks):
        for w in windows(chunk["text"]):
            owners.append(idx)
            texts.append(w)
    doc_vecs = np.array(list(embedder.embed(texts)))
    q_vec = np.array(list(embedder.embed([BGE_QUERY_PREFIX + question])))[0]
    sims = doc_vecs @ q_vec / (np.linalg.norm(doc_vecs, axis=1) * np.linalg.norm(q_vec))
    best: dict[int, float] = {}
    for owner, sim in zip(owners, sims):
        best[owner] = max(best.get(owner, -1.0), float(sim))
    ranked = sorted(best, key=best.get, reverse=True)
    ranks = {chunks[i]["page"]: r + 1 for r, i in enumerate(ranked)}
    hits = [{**chunks[i], "score": round(best[i], 4), "rank": r + 1} for r, i in enumerate(ranked[:k])]
    return hits, ranks


def default_backend() -> str:
    on_apple_silicon = sys.platform == "darwin" and platform.machine() == "arm64"
    return "mlx" if on_apple_silicon and importlib.util.find_spec("mlx_lm") else "ollama"


def build_messages(question: str, pages: list[dict]) -> list[dict]:
    context = "\n\n".join(f"[Page {p['page']}]\n{p['text']}" for p in pages)
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": f"Protocol pages:\n\n{context}\n\nQuestion: {question}"},
    ]


def generate_mlx(messages: list[dict]) -> tuple[str, dict]:
    if importlib.util.find_spec("mlx_lm") is None:
        sys.exit("The mlx backend needs a Mac with Apple silicon. Use --backend ollama on other computers.")
    from mlx_lm import generate as mlx_generate, load
    from mlx_lm.sample_utils import make_sampler

    model, tokenizer = load(MLX_MODEL)
    prompt = tokenizer.apply_chat_template(messages, add_generation_prompt=True, tokenize=False)
    answer = mlx_generate(model, tokenizer, prompt=prompt, max_tokens=MAX_TOKENS, sampler=make_sampler(temp=0.0))
    return answer.strip(), {"model": MLX_MODEL, "prompt": prompt}


def generate_ollama(messages: list[dict]) -> tuple[str, dict]:
    # Ollama silently drops the start of a prompt longer than num_ctx, so size the window to the prompt:
    # about 3 characters per token is a safe overestimate for English.
    est_tokens = sum(len(m["content"]) for m in messages) // 3 + MAX_TOKENS
    num_ctx = min(32768, max(4096, -(-est_tokens // 2048) * 2048))
    body = {
        "model": OLLAMA_MODEL,
        "messages": messages,
        "stream": False,
        "options": {"temperature": 0, "seed": 0, "num_predict": MAX_TOKENS, "num_ctx": num_ctx},
    }
    request = urllib.request.Request(
        f"{OLLAMA_URL}/api/chat", data=json.dumps(body).encode("utf-8"), headers={"Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(request, timeout=900) as response:
            data = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        detail = err.read().decode("utf-8", "replace")
        if err.code == 404 or "not found" in detail.lower():
            sys.exit(f"Ollama does not have the model yet. Run:\n  ollama pull {OLLAMA_MODEL}")
        sys.exit(f"Ollama returned HTTP {err.code}: {detail}")
    except urllib.error.URLError as err:
        sys.exit(f"Cannot reach Ollama at {OLLAMA_URL} ({err.reason}).\nStart the Ollama app, or run: ollama serve")
    stats = {"model": OLLAMA_MODEL, "num_ctx": num_ctx, "prompt_tokens": data.get("prompt_eval_count")}
    if stats["prompt_tokens"] and stats["prompt_tokens"] >= num_ctx - MAX_TOKENS:
        print(f"Warning: the prompt may have been cut to fit {num_ctx} tokens.", file=sys.stderr)
    return data["message"]["content"].strip(), stats


def generate(question: str, pages: list[dict], backend: str) -> tuple[list[dict], str, dict]:
    messages = build_messages(question, pages)
    answer, info = generate_mlx(messages) if backend == "mlx" else generate_ollama(messages)
    return messages, answer, info


def ask(args: argparse.Namespace) -> None:
    # A Windows console or redirect may not be UTF-8; never crash on a character it cannot show.
    sys.stdout.reconfigure(errors="replace")
    started = time.time()
    chunks = protocol_chunks(PDF, set(args.layout_pages), set(args.grid_pages))
    if args.pages:
        by_page = {c["page"]: c for c in chunks}
        missing = [p for p in args.pages if p not in by_page]
        if missing:
            sys.exit(f"Pages not in the protocol: {missing}")
        hits, ranks = [{**by_page[p], "score": None, "rank": None} for p in args.pages], {}
    else:
        hits, ranks = retrieve(args.question, chunks, args.k)
    backend = args.backend or default_backend()
    messages, answer, info = generate(args.question, hits, backend)

    log = {
        "time": dt.datetime.now().isoformat(timespec="seconds"),
        "question": args.question,
        "config": {
            "pdf": PDF.name,
            "protocol_pages": len(chunks),
            "embed_model": EMBED_MODEL,
            "backend": backend,
            "llm": info["model"],
            "platform": f"{platform.system()} {platform.machine()}",
            "top_k": args.k,
            "retrieval": "fixed pages" if args.pages else "dense, best window per page",
            "layout_pages": args.layout_pages,
            "grid_pages": args.grid_pages,
        },
        "retrieved": [{k: h[k] for k in ("rank", "page", "pdf_page", "mode", "score", "text")} for h in hits],
        "rank_of_pages": {str(p): ranks.get(p) for p in args.watch} if ranks else {},
        "messages": messages,
        "prompt": info.get("prompt"),
        "generation": {k: v for k, v in info.items() if k not in ("model", "prompt")},
        "answer": answer,
        "seconds": round(time.time() - started, 1),
    }
    RUNS.mkdir(exist_ok=True)
    slug = re.sub(r"[^a-z0-9]+", "-", args.question.lower()).strip("-")[:40]
    tag = "fixed" if args.pages else "rag"
    if args.layout_pages:
        tag += "-layout"
    if args.grid_pages:
        tag += "-grid"
    if backend != "mlx":
        tag += f"-{backend}"
    path = RUNS / f"{dt.datetime.now():%Y%m%d-%H%M%S}-{tag}-{slug}.json"
    path.write_text(json.dumps(log, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"Q: {args.question}")
    for h in hits:
        score = f"{h['score']:.3f}" if h["score"] is not None else "fixed"
        print(f"  p.{h['page']:>3} ({h['mode']}, {score})  {' '.join(h['text'].split())[:110]}")
    if log["rank_of_pages"]:
        print(f"  rank of watched pages: {log['rank_of_pages']}")
    shown = path.relative_to(ROOT) if path.is_relative_to(ROOT) else path
    print(f"A: {answer}\n-> {shown} ({log['seconds']} s)")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("ask", help="answer one question and log the run")
    a.add_argument("question")
    a.add_argument("--k", type=int, default=TOP_K)
    a.add_argument("--pages", type=int, nargs="+", default=[], help="skip retrieval and use these protocol pages")
    a.add_argument("--layout-pages", type=int, nargs="+", default=[], help="give these pages in layout-preserved text")
    a.add_argument("--grid-pages", type=int, nargs="+", default=[], help="rebuild these schedule pages as one line per activity")
    a.add_argument("--watch", type=int, nargs="+", default=[], help="report where these pages rank")
    a.add_argument("--backend", choices=["mlx", "ollama"], help="generator backend (default: mlx on Apple silicon, else ollama)")
    a.set_defaults(func=ask)
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
