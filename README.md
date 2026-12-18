# usdm-rag

Question answering over a clinical protocol PDF, with every answer citing protocol pages. It is the evidence step for filling a USDM 4.0 study definition.

`GUIDE.pdf` explains the project in plain language: how it works, what each file does, and how to run it on a Mac or on Windows.

Everything runs locally on free models from Hugging Face:

| Stage | Tool |
| --- | --- |
| Text | `pdftotext` (Poppler), one chunk per protocol page |
| Embeddings | `BAAI/bge-small-en-v1.5` via fastembed (ONNX, CPU) |
| Retrieval | cosine similarity, page scored by its best 180-word window, top 3 pages |
| Generator | Qwen3-4B-Instruct-2507, 4-bit, greedy decoding |

The generator has two backends. Both run the same model:

| Backend | Where | Model |
| --- | --- | --- |
| `mlx` (default on Apple silicon) | macOS on M1 or newer | `mlx-community/Qwen3-4B-Instruct-2507-4bit` |
| `ollama` (default elsewhere) | Windows, Linux, or any Mac | `qwen3:4b-instruct-2507-q4_K_M` in the Ollama app |

## Sample data

`data/cdiscpilot01.pdf` is the public CDISC SDTM/ADaM pilot study report. Its Appendix 1 holds protocol H2Q-MC-LZZT(c), "Safety and Efficacy of the Xanomeline Transdermal Therapeutic System (TTS) in Patients with Mild to Moderate Alzheimer's Disease". The pipeline indexes only the protocol pages (97 pages, identified by the protocol's running header).

Source: [cdisc-org/sdtm-adam-pilot-project](https://github.com/cdisc-org/sdtm-adam-pilot-project), `updated-pilot-submission-package/900172/m5/53-clin-stud-rep/535-rep-effic-safety-stud/5351-stud-rep-contr/cdiscpilot01/cdiscpilot01.pdf`.

## Run on a Mac (Apple silicon)

```sh
brew install uv poppler
cd usdm-rag
uv run rag.py ask "What are the primary objectives of the study?"
```

`uv run` installs Python 3.13 and the libraries on first use. The first question also downloads the two models (about 2.2 GB).

## Run on Windows (10 or 11, x64)

In PowerShell:

```powershell
winget install --id=astral-sh.uv -e
```

Then:

1. Install Ollama from https://ollama.com/download/windows (OllamaSetup.exe) and download the model:
   ```powershell
   ollama pull qwen3:4b-instruct-2507-q4_K_M
   ```
2. Download the latest `Release-*.zip` from https://github.com/oschwartz10612/poppler-windows/releases and extract it anywhere inside the project's `tools` folder. `rag.py` finds `pdftotext.exe` there by itself. Scoop users can run `scoop install main/poppler` instead.
3. Open a new PowerShell window in the project folder and ask a question:
   ```powershell
   uv run rag.py ask "What are the primary objectives of the study?"
   ```

The Ollama app must be running (it starts with Windows after install).

## Options

```sh
uv run rag.py ask "At which visits is the ADAS-Cog administered?" --watch 53 54
uv run rag.py ask "At which visits is the ADAS-Cog administered?" --pages 53 54 --layout-pages 53 54
uv run rag.py ask "At which visits is the ADAS-Cog administered?" --pages 53 54 --grid-pages 53 54
uv run rag.py ask "What are the primary objectives of the study?" --backend ollama
```

`--pages` skips retrieval and hands the model fixed protocol pages. `--layout-pages` keeps those pages' column layout. `--grid-pages` rebuilds schedule pages as one line per activity, assigning each mark to the nearest visit column. `--backend` picks `mlx` or `ollama`. `OLLAMA_URL` changes the Ollama address (default `http://localhost:11434`), and `PDFTOTEXT` points to a `pdftotext` executable that is not on PATH.

Each run writes the question, retrieved pages, scores, messages sent to the model and the answer to `runs/*.json`.

## Run logs

- `runs/*.json`: the seven runs behind the write-up, made with the `mlx` backend on 2026-12-16.
- `runs/ollama-check/`: four of the same questions through the `ollama` backend on 2026-12-17. Retrieval is identical. The answers match in substance; Ollama cites the page after each item where MLX cited once at the end.
