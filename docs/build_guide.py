"""Build GUIDE.pdf, the plain-language guide to this project.

  uv run --no-project --with reportlab python docs/build_guide.py GUIDE.pdf

Needs Arial (macOS or Windows fonts folder).
"""

import pathlib
import sys
from xml.sax.saxutils import escape as esc

from reportlab.graphics.shapes import Drawing, Line, Polygon, Rect, String
from reportlab.lib import colors
from reportlab.lib.fonts import addMapping
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    CondPageBreak, KeepTogether, ListFlowable, ListItem, Paragraph, Preformatted, SimpleDocTemplate, Spacer, Table, TableStyle,
)

OUT = sys.argv[1] if len(sys.argv) > 1 else "GUIDE.pdf"

FONT_CHOICES = {
    "Sans": ["/System/Library/Fonts/Supplemental/Arial.ttf", r"C:\Windows\Fonts\arial.ttf"],
    "Sans-Bold": ["/System/Library/Fonts/Supplemental/Arial Bold.ttf", r"C:\Windows\Fonts\arialbd.ttf"],
    "Sans-Italic": ["/System/Library/Fonts/Supplemental/Arial Italic.ttf", r"C:\Windows\Fonts\ariali.ttf"],
    "Mono": ["/System/Library/Fonts/Supplemental/Andale Mono.ttf", r"C:\Windows\Fonts\consola.ttf"],
}
for name, paths in FONT_CHOICES.items():
    path = next((p for p in paths if pathlib.Path(p).is_file()), None)
    if path is None:
        sys.exit(f"Font for {name} not found; looked in {paths}")
    pdfmetrics.registerFont(TTFont(name, path))
addMapping("Sans", 0, 0, "Sans"); addMapping("Sans", 1, 0, "Sans-Bold"); addMapping("Sans", 0, 1, "Sans-Italic")
addMapping("Mono", 0, 0, "Mono"); addMapping("Mono", 1, 0, "Mono")

INK = colors.HexColor("#1f2933")
QUIET = colors.HexColor("#52606d")
ACCENT = colors.HexColor("#0f5f66")
RULE = colors.HexColor("#d9e2ec")
CODE_BG = colors.HexColor("#f3f5f7")
HEAD_BG = colors.HexColor("#e8f0f1")

body = ParagraphStyle("body", fontName="Sans", fontSize=10.5, leading=15, textColor=INK, spaceAfter=7)
small = ParagraphStyle("small", parent=body, fontSize=9, leading=12.5, spaceAfter=0)
cell = ParagraphStyle("cell", parent=body, fontSize=9.5, leading=13, spaceAfter=0)
cellb = ParagraphStyle("cellb", parent=cell, fontName="Sans-Bold")
h1 = ParagraphStyle("h1", parent=body, fontName="Sans-Bold", fontSize=24, leading=29, spaceAfter=4)
sub = ParagraphStyle("sub", parent=body, fontSize=12, leading=16, textColor=QUIET, spaceAfter=2)
h2 = ParagraphStyle("h2", parent=body, fontName="Sans-Bold", fontSize=15, leading=19, textColor=ACCENT,
                    spaceBefore=14, spaceAfter=6)
h3 = ParagraphStyle("h3", parent=body, fontName="Sans-Bold", fontSize=11, leading=15, spaceBefore=6, spaceAfter=3,
                    keepWithNext=1)
code = ParagraphStyle("code", fontName="Mono", fontSize=8.2, leading=11.5, textColor=INK)


def P(text, style=body):
    return Paragraph(text, style)


def H2(title, need=45 * mm):
    """Section heading; starts a new page only when less than `need` is left."""
    return [CondPageBreak(need), P(title, h2)]


def group(*items):
    return KeepTogether(list(items))


def C(text):
    """Inline code."""
    return f'<font name="Mono" size="8.8">{esc(text)}</font>'


def codeblock(text):
    t = Table([[Preformatted(text, code)]], colWidths=[None])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), CODE_BG), ("BOX", (0, 0), (-1, -1), 0.5, RULE),
        ("LEFTPADDING", (0, 0), (-1, -1), 8), ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    t.spaceAfter = 8
    return t


def table(rows, widths):
    data = [[P(c, cellb if r == 0 else cell) for c in row] for r, row in enumerate(rows)]
    t = Table(data, colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -1), 0.5, RULE),
        ("BACKGROUND", (0, 0), (-1, 0), HEAD_BG),
        ("LEFTPADDING", (0, 0), (-1, -1), 6), ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    return t


def bullets(items):
    return ListFlowable([ListItem(P(i), leftIndent=12, value="•") for i in items], bulletType="bullet", start="•",
                        leftIndent=12, bulletFontName="Sans", bulletFontSize=9)


def numbered(items):
    return ListFlowable([ListItem(P(i), leftIndent=16) for i in items], bulletType="1", leftIndent=16,
                        bulletFontName="Sans-Bold", bulletFontSize=10, bulletColor=ACCENT)


def pipeline_diagram(width):
    steps = [
        ("STEP 1", "Read the PDF", "pdftotext"),
        ("STEP 2", "Text to numbers", "bge-small model"),
        ("STEP 3", "Find best pages", "top 3 pages"),
        ("STEP 4", "Ask the model", "Qwen3-4B model"),
        ("STEP 5", "Save a record", "runs/*.json"),
    ]
    n, gap, bh = len(steps), 18, 62
    bw = (width - gap * (n - 1)) / n
    h = bh + 44
    d = Drawing(width, h)
    y0 = 22
    d.add(String(0, h - 12, "Your question goes in", fontName="Sans-Bold", fontSize=8.5, fillColor=QUIET))
    end = "An answer with page numbers comes out"
    d.add(String(width - stringWidth(end, "Sans-Bold", 8.5), 6, end, fontName="Sans-Bold", fontSize=8.5, fillColor=QUIET))
    for i, (tag, name, detail) in enumerate(steps):
        x = i * (bw + gap)
        main = i == 3
        d.add(Rect(x, y0, bw, bh, rx=6, ry=6, strokeColor=ACCENT, strokeWidth=1.6 if main else 1,
                   fillColor=HEAD_BG if main else colors.white))
        cx = x + bw / 2
        for text, font, size, dy, col in ((tag, "Sans-Bold", 7, 46, ACCENT), (name, "Sans-Bold", 8.6, 28, INK),
                                          (detail, "Sans", 7.6, 12, QUIET)):
            d.add(String(cx - stringWidth(text, font, size) / 2, y0 + dy, text, fontName=font, fontSize=size, fillColor=col))
        if i < n - 1:
            ax0, ax1, ay = x + bw + 2, x + bw + gap - 2, y0 + bh / 2
            d.add(Line(ax0, ay, ax1 - 5, ay, strokeColor=QUIET, strokeWidth=1))
            d.add(Polygon([ax1, ay, ax1 - 6, ay + 3.5, ax1 - 6, ay - 3.5], fillColor=QUIET, strokeColor=QUIET))
    return d


def footer(canvas, doc):
    canvas.saveState()
    canvas.setFont("Sans", 8)
    canvas.setFillColor(QUIET)
    canvas.drawString(20 * mm, 12 * mm, "usdm-rag: a simple guide")
    canvas.drawRightString(A4[0] - 20 * mm, 12 * mm, f"Page {doc.page}")
    canvas.restoreState()


doc = SimpleDocTemplate(OUT, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=18 * mm,
                        bottomMargin=20 * mm, title="usdm-rag: a simple guide",
                        subject="What the project does, how it works, each file, and how to run it on a Mac or Windows")
W = A4[0] - 40 * mm
s = []

s += [P("usdm-rag: a simple guide", h1),
      P("What the project does, how it works, what each file is for, and how to run it on a Mac or Windows", sub),
      P("17 December 2026", ParagraphStyle("date", parent=small, textColor=QUIET)), Spacer(1, 10)]

# 1
s += [P("1. What this project does", h2),
      P("usdm-rag answers questions about a clinical trial protocol. You type a question. The program finds the "
        "protocol pages most likely to hold the answer, gives those pages to a small AI model running on your computer, "
        "and prints the answer with page numbers. Every run is saved to a file, so you can check exactly what the "
        "model saw. It runs on a Mac with Apple silicon or on a Windows PC."),
      P("<b>Why it exists.</b> A clinical trial protocol is a long PDF, often 100 to 400 pages, that describes a study: "
        "its goals, who can join, and what happens at each visit. USDM 4.0 is a standard data format from CDISC for the "
        "same information, so that computers can use it. Converting a protocol into USDM means finding the right passage "
        "for every field. This project is that finding step."),
      P("<b>Everything runs on your own computer</b> with free, open models. Nothing is sent to an online AI service, "
        "and there is nothing to pay for."),
      P("Words used in this guide", h3),
      table([
          ["Word", "Meaning"],
          ["Protocol", "The document that describes a clinical trial. The sample here is protocol H2Q-MC-LZZT(c), a public "
                       "study of a skin-patch drug (xanomeline) for Alzheimer's disease."],
          ["USDM 4.0", "Unified Study Definitions Model, version 4.0, released in June 2025. A standard way to store a "
                       "protocol's content as structured data (JSON)."],
          ["RAG", "Retrieval-augmented generation. First retrieve the text that matters, then let an AI model write an "
                  "answer from only that text."],
          ["Embedding", "A list of numbers that captures the meaning of some text. Texts with similar meaning get similar "
                        "numbers. This is how the program finds relevant pages."],
          ["Chunk", "One piece of the document that can be found and handed to the model. Here, one chunk is one protocol page."],
          ["Schedule of Events", "The table in the protocol that shows which test is done at which visit. In the sample "
                                 "it is on protocol pages 53 and 54."],
          ["Backend", "The program that runs the AI model. On a Mac that is MLX (from Apple); on Windows it is the free "
                      "Ollama app. Both run the same model."],
      ], [32 * mm, W - 32 * mm])]

# 2
s += [group(P("2. How it works", h2),
      P("Each question goes through five steps, all inside one file, " + C("rag.py") + "."),
      pipeline_diagram(W), Spacer(1, 8)),
      numbered([
          "<b>Read the PDF.</b> The tool " + C("pdftotext") + " pulls the text out of " + C("data/cdiscpilot01.pdf") +
          ". That file is a 492-page study report; only the 97 pages of the protocol are kept, because they carry the "
          "protocol's name at the top. Each page becomes one chunk, labelled with the page number printed at its bottom.",
          "<b>Turn text into numbers.</b> The embedding model bge-small-en-v1.5 reads each page in 180-word windows (it "
          "can only read about 512 tokens at a time) and turns each window into numbers. The question is turned into "
          "numbers the same way.",
          "<b>Find the best pages.</b> The question's numbers are compared with every window's numbers. The score runs "
          "from about 0 (unrelated) to 1 (same meaning). A page's score is its best window's score, and the 3 "
          "highest-scoring pages are picked.",
          "<b>Ask the AI model.</b> The 3 pages and the question go to Qwen3-4B-Instruct, a small open model. On a Mac it "
          "runs through Apple's MLX library; on Windows it runs in the Ollama app. It is told to use only those pages, to "
          "cite page numbers like [p. 12], and to say so if the answer is not there. It always picks the most likely next "
          "word, so the same question gives the same answer every time.",
          "<b>Save a record.</b> A JSON file in " + C("runs/") + " stores the question, the pages found with their scores, "
          "what was sent to the model, and the answer.",
      ])]

# 3
s += [*H2("3. What each file does"),
      table([
          ["File or folder", "What it is", "Do you change it?"],
          [C("rag.py"), "The whole program, 335 lines of Python. All five steps live here.",
           "Only to change settings or use another PDF."],
          [C("README.md"), "Short setup notes for Mac and Windows.", "No."],
          [C("GUIDE.pdf"), "This guide.", "No."],
          [C("pyproject.toml"), "Lists the libraries the project needs. MLX is listed for Apple-silicon Macs only.", "No."],
          [C("uv.lock"), "The exact library versions for every operating system. Made by uv.", "No."],
          [C(".python-version"), "Tells uv to use Python 3.13.", "No."],
          [C("data/cdiscpilot01.pdf"), "The input: the public CDISC pilot study report. Its Appendix 1 is the protocol.",
           "Replace it to use another protocol (section 10)."],
          [C("tools/"), "Windows only: where you extract Poppler, which provides pdftotext. Holds a short README.txt.",
           "Add Poppler here on Windows."],
          [C("runs/"), "One JSON file per question asked. The file name holds the date, time, mode and question.",
           "No. Delete old runs any time."],
          [C("runs/ollama-check/"), "Four of the same questions answered through Ollama, to check the Windows path.", "No."],
          [C("docs/build_guide.py"), "Rebuilds this guide.", "Only if you edit the guide."],
          [C(".venv/"), "The Python environment. Made by uv the first time you run the program. Not in the zip.", "No."],
          [C("__pycache__/"), "Python's speed-up cache.", "No. Safe to delete."],
      ], [46 * mm, W - 46 * mm - 38 * mm, 38 * mm]),
      Spacer(1, 8),
      P("Outside the project folder, the models are stored where their programs keep downloads:"),
      table([
          ["Where", "What", "Size"],
          ["Mac: " + C("~/.cache/huggingface/"), "Qwen3-4B for MLX. Downloaded on the first run.", "about 2.1 GB"],
          ["Windows: the " + C(".ollama") + " folder in your user folder", "Qwen3-4B for Ollama, from " + C("ollama pull") + ".",
           "about 2.5 GB"],
          ["Both: a temporary folder named " + C("fastembed_cache"), "bge-small-en-v1.5, the embedding model. The system "
           "may clear it; it then downloads again by itself.", "about 64 MB"],
      ], [58 * mm, W - 58 * mm - 24 * mm, 24 * mm]),
      P("Inside rag.py", h3),
      table([
          ["Part", "What it does"],
          ["Settings at the top", C("PDF") + ", " + C("EMBED_MODEL") + ", " + C("MLX_MODEL") + ", " + C("OLLAMA_MODEL") +
           ", " + C("OLLAMA_URL") + ", " + C("TOP_K") + ", " + C("WINDOW_WORDS") + ", " + C("PROTOCOL_MARKERS") +
           ": file paths, model names and numbers you may want to change."],
          [C("find_pdftotext()"), "Finds pdftotext: the " + C("PDFTOTEXT") + " setting, then the system PATH, then the "
                                  + C("tools") + " folder."],
          [C("pdf_pages()"), "Runs pdftotext and splits its output into pages. It asks for UTF-8 text with Unix line "
                             "endings, so the text is identical on Mac and Windows."],
          [C("protocol_chunks()"), "Keeps only protocol pages and labels each with its printed page number. It can swap in "
                                   "layout or grid text for chosen pages."],
          [C("soa_grid()"), "Rebuilds a Schedule of Events page as plain lines such as \"ADAS-Cog: Visit 3 (Week 0): X\". "
                            "It decides which visit each X belongs to by where the X sits on the page."],
          [C("windows()"), "Cuts a page into overlapping 180-word windows."],
          [C("retrieve()"), "Turns the windows and the question into numbers and picks the top pages."],
          [C("default_backend()"), "Picks MLX on an Apple-silicon Mac and Ollama everywhere else."],
          [C("build_messages()"), "Puts the instruction, the pages and the question together."],
          [C("generate_mlx()"), "Runs Qwen3-4B with MLX on a Mac."],
          [C("generate_ollama()"), "Sends the messages to the Ollama app and sizes its context window to fit the pages."],
          [C("ask()"), "Runs one question from start to end and saves the JSON record."],
          [C("main()"), "Reads the command-line options."],
      ], [42 * mm, W - 42 * mm])]

# 4 Mac
sample = ("Q: What are the primary objectives of the study?\n"
          "  p.  7 (reading-order, 0.665)  2. Objectives 2.1. Primary Objectives ...\n"
          "  p. 29 (reading-order, 0.637)  In addition to the efficacy measures ...\n"
          "  p.  8 (reading-order, 0.610)  3. Investigational Plan 3.1. Summary ...\n"
          "A: The primary objectives of the study are:\n"
          "1. To determine if there is a statistically significant relationship ...\n"
          "2. To document the safety profile of the xanomeline TTS. [p. 7]\n"
          "-> runs/20261216-172037-rag-what-are-the-primary-objectives-of-the-s.json (33.8 s)")
s += [*H2("4. Run it on a Mac"),
      P("What you need", h3),
      bullets([
          "A Mac with Apple silicon (M1 or newer). On an Intel Mac, follow the Windows steps for Ollama instead.",
          "8 GB of memory is enough. About 3 GB of free disk space for the models.",
          "Internet for the first run, to install libraries and download the models.",
          "Homebrew, to install two command-line tools.",
      ]),
      group(P("Step 1. Install two tools (one time)", h3), codeblock("brew install uv poppler"),
            P(C("uv") + " installs Python and the libraries. " + C("poppler") + " provides " + C("pdftotext") + ".")),
      group(P("Step 2. Open the project folder", h3), codeblock("unzip usdm-rag.zip\ncd usdm-rag")),
      group(P("Step 3. Ask a question", h3), codeblock('uv run rag.py ask "What are the primary objectives of the study?"')),
      P("The first run installs Python 3.13 and the libraries, and downloads the two models (about 2.2 GB), so it takes "
        "several minutes. After that, a question takes about 20 to 40 seconds."),
      P("What you will see", h3),
      codeblock(sample),
      bullets([
          "Lines starting with <b>p.</b> are the pages found: page number, text form, score, and the start of the page.",
          "<b>A:</b> is the answer.",
          "The last line is the saved record and how long the run took.",
      ])]

# 5 Windows
s += [*H2("5. Run it on Windows"),
      P("What you need", h3),
      bullets([
          "Windows 10 or 11 on a typical Intel or AMD PC (64-bit, x64).",
          "8 GB of memory. About 3 GB of free disk space for the models.",
          "Internet for the setup and the first run.",
      ]),
      group(P("Step 1. Install uv", h3),
            P("Open PowerShell (press Start, type PowerShell, press Enter) and run:"),
            codeblock("winget install --id=astral-sh.uv -e")),
      P("If winget is not available, use the installer script instead:"),
      codeblock('powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"'),
      P("Then close PowerShell and open it again, so it can find uv."),
      group(P("Step 2. Install Ollama and the model", h3),
      P("Download OllamaSetup.exe from ollama.com/download/windows and run it. Ollama then runs in the background. "
        "Download the model once (about 2.5 GB):"),
      codeblock("ollama pull qwen3:4b-instruct-2507-q4_K_M")),
      P("Step 3. Unzip the project", h3),
      P("Right-click " + C("usdm-rag.zip") + " and choose Extract All. Windows may put a folder inside a folder "
        "(" + C("usdm-rag\\usdm-rag") + "); the right one is the folder that contains " + C("rag.py") + "."),
      P("Step 4. Add Poppler, which provides pdftotext", h3),
      P("Download the latest " + C("Release-*.zip") + " from github.com/oschwartz10612/poppler-windows/releases. "
        "Right-click it, choose Extract All, and pick the project's " + C("tools") + " folder. The program finds "
        + C("pdftotext.exe") + " there by itself, so you do not need to change any settings. If you use Scoop, "
        + C("scoop install main/poppler") + " works too."),
      group(P("Step 5. Ask a question", h3),
      P("In PowerShell, go to the folder that contains " + C("rag.py") + " (your path may differ) and run:"),
      codeblock('cd $HOME\\Downloads\\usdm-rag\\usdm-rag\nuv run rag.py ask "What are the primary objectives of the study?"')),
      P("The first run installs Python 3.13 and the libraries and downloads the embedding model, so it takes a few "
        "minutes. On Windows the program uses Ollama by itself. The output looks like the example in section 4. The "
        "wording of answers can differ slightly from the records in " + C("runs/") + ", which were made on a Mac with "
        "MLX; the search step is the same. A PC without a supported graphics card answers more slowly than the 22 to "
        "40 seconds measured on the Mac.")]

# 6 Options
s += [*H2("6. Options and experiments"),
      P("Add these after the question to change what the program does. They work the same on Mac and Windows."),
      table([
          ["Option", "What it does"],
          [C("--k 6"), "Use the top 6 pages instead of 3."],
          [C("--watch 53 54"), "Also print where these pages ranked in the search."],
          [C("--pages 53 54"), "Skip the search and give the model exactly these pages."],
          [C("--layout-pages 53 54"), "Give these pages with their column layout kept."],
          [C("--grid-pages 53 54"), "Give these Schedule of Events pages rebuilt as one line per activity."],
          [C("--backend ollama"), "Choose the backend: " + C("mlx") + " (Mac only) or " + C("ollama") + ". Without it, "
                                  "the program picks MLX on an Apple-silicon Mac and Ollama elsewhere."],
      ], [50 * mm, W - 50 * mm]),
      Spacer(1, 6),
      P("Repeat the experiments from the write-up", h3),
      P("These seven commands produce the seven records in " + C("runs/") + ". Run them from the project folder."),
      group(P("On a Mac, in Terminal:"),
      codeblock('ask() { uv run rag.py ask "$@"; }\n'
                'Q="At which visits is the ADAS-Cog administered?"\n'
                'ask "What are the primary objectives of the study?"\n'
                'ask "$Q" --watch 27 53 54\n'
                'ask "$Q" --k 6 --watch 27 53 54\n'
                'ask "$Q" --pages 53 54\n'
                'ask "$Q" --pages 53 54 --layout-pages 53 54\n'
                'ask "$Q" --pages 53 54 --grid-pages 53 54\n'
                'ask "$Q" --grid-pages 53 54 --watch 27 53 54')),
      group(P("On Windows, in PowerShell:"),
      codeblock('$Q = "At which visits is the ADAS-Cog administered?"\n'
                'uv run rag.py ask "What are the primary objectives of the study?"\n'
                'uv run rag.py ask $Q --watch 27 53 54\n'
                'uv run rag.py ask $Q --k 6 --watch 27 53 54\n'
                'uv run rag.py ask $Q --pages 53 54\n'
                'uv run rag.py ask $Q --pages 53 54 --layout-pages 53 54\n'
                'uv run rag.py ask $Q --pages 53 54 --grid-pages 53 54\n'
                'uv run rag.py ask $Q --grid-pages 53 54 --watch 27 53 54'))]

# 7 Records
s += [KeepTogether([
    P("7. Reading a run record", h2),
    P("Open any file in " + C("runs/") + " with a text editor. Each one holds these fields:"),
    table([
        ["Field", "What it holds"],
        [C("time"), "When the run happened."],
        [C("question"), "What you asked."],
        [C("config"), "The PDF, the models, the backend, the type of computer, how many pages were used, and the options."],
        [C("retrieved"), "The pages the model saw: rank, protocol page, PDF page, text form, score and the full text."],
        [C("rank_of_pages"), "Where the " + C("--watch") + " pages ranked. Empty if you did not use it."],
        [C("messages"), "What was sent to the model: the instruction, then the pages and the question."],
        [C("prompt"), "MLX only: the exact text after the model's chat template. Empty with Ollama."],
        [C("generation"), "Ollama only: the context window size and the prompt length in tokens."],
        [C("answer"), "The model's answer."],
        [C("seconds"), "How long the run took."],
    ], [34 * mm, W - 34 * mm]),
    Spacer(1, 6),
    P("The seven records in " + C("runs/") + " were made before the Windows version, so they have " + C("prompt") +
      " but no " + C("messages") + ", " + C("generation") + " or backend fields.", small),
])]

# 8 Results
s += [*H2("8. What the tests showed"),
      bullets([
          "<b>Question 1</b>, \"What are the primary objectives of the study?\": the right page (p. 7) came first and the "
          "answer was correct. One flaw: it copied \"D=.05\", a text-extraction error. The protocol means α&nbsp;=&nbsp;.05.",
          "<b>Question 2</b>, \"At which visits is the ADAS-Cog administered?\": the 3 pages found describe the test but "
          "not when it happens, so the answer was only \"at each efficacy visit\". The real answer is in the Schedule of "
          "Events table on pages 53 and 54.",
          "Giving the model the right pages as plain text did not help: it listed wrong visits. Only the rebuilt grid "
          "(" + C("--grid-pages") + ") gave the right answer: Visits 3, 8, 10 and 12, Early Termination and Retrieval, "
          "plus a practice-only run at Visit 1.",
          "<b>Still not fixed:</b> for this question, the search step does not pick the table pages. The write-up "
          "describes the next experiment.",
          "<b>The Windows path</b> (Ollama) was checked on 17 December 2026 with four of the same questions. The same "
          "pages were found and the answers matched in substance. The records are in " + C("runs/ollama-check/") + ".",
      ])]

# 9 Problems
s += [KeepTogether([
    P("9. Common problems", h2),
    table([
        ["What you see", "What to do"],
        ["pdftotext (part of Poppler) was not found", "Mac: " + C("brew install poppler") + ". Windows: extract Poppler "
                                                      "into the " + C("tools") + " folder (section 5, step 4)."],
        ["uv is not recognized (Windows)", "Close PowerShell and open it again after installing uv."],
        ["Cannot reach Ollama at http://localhost:11434", "Start the Ollama app, or run " + C("ollama serve") + "."],
        ["Ollama does not have the model yet", "Run the " + C("ollama pull") + " command it prints."],
        ["The mlx backend needs a Mac with Apple silicon", "Leave out " + C("--backend mlx") + "; the program then uses Ollama."],
        ["No protocol pages found", "The PDF is not the sample study. See section 10."],
        ["The first run seems stuck", "It is installing libraries and downloading models. Wait for it to finish."],
        ["The embedding model downloads again", "The system cleared its temporary folder. This is normal."],
    ], [66 * mm, W - 66 * mm]),
])]

# 10 Another protocol
s += [KeepTogether([
    P("10. Using a different protocol", h2),
    numbered([
        "Put the PDF in " + C("data/") + " and change " + C("PDF") + " at the top of " + C("rag.py") + ".",
        "Change " + C("PROTOCOL_MARKERS") + " to text printed at the top of every page of your protocol. Here it is "
        "\"H2Q-MC-LZZT(c)\" and \"Clinical Study Protocol\". It decides which pages count as protocol pages.",
        "Check " + C("PAGE_FOOTER") + ". It reads the printed page number from \"Document Page N\". If your protocol "
        "prints \"Page N of M\", change the pattern.",
        C("soa_grid()") + " expects a schedule table with VISIT and WEEK header rows. Other table layouts need changes.",
        "If the PDF is a scan (pictures of pages with no text layer), pdftotext finds nothing. It needs OCR first.",
    ]),
])]

doc.build(s, onFirstPage=footer, onLaterPages=footer)
print("wrote", OUT)
