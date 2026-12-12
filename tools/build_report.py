"""Build the submission PDF from docs/report/final-report.md.

    python tools/build_report.py --commit <40-char hash> --submitted "14 December 2026, 18:00"

Why a script rather than a hand-made document: three cover-page fields can only be known at build
time, and getting one of them wrong caps the report at 10/20.

* **the main report word count** - counted here from Sections 1 to 6 only, excluding the cover page,
  the contents, the references and the appendices, which is what the brief excludes;
* **the full final commit hash** - passed in, and checked to be 40 hex characters that this
  repository actually contains, so a typo cannot reach the cover page;
* **the submission date and time** - passed in.

It writes a print-ready HTML next to the Markdown. Open it and print to PDF (Ctrl+P, Save as PDF,
A4, default margins, background graphics on). If `wkhtmltopdf` or Chrome is on PATH the PDF is
produced directly.
"""
import argparse
import html
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "docs" / "report" / "final-report.md"
OUT_HTML = ROOT / "docs" / "report" / "final-report.html"
OUT_PDF = ROOT / "docs" / "report" / "final-report.pdf"

CSS = """
@page { size: A4; margin: 18mm 16mm; }
body { font-family: "Georgia", "Times New Roman", serif; font-size: 10.8pt; line-height: 1.45;
       color: #111; max-width: 170mm; margin: 0 auto; }
h1 { font-size: 17pt; margin: 0 0 4pt; }
h2 { font-size: 12.5pt; margin: 16pt 0 6pt; border-bottom: 1px solid #bbb; padding-bottom: 3pt;
     page-break-after: avoid; }
h3 { font-size: 11pt; margin: 12pt 0 4pt; page-break-after: avoid; }
p { margin: 0 0 7pt; text-align: justify; }
table { border-collapse: collapse; width: 100%; margin: 8pt 0 10pt; font-size: 9.4pt;
        page-break-inside: avoid; }
th, td { border: 1px solid #c8c8c8; padding: 3.5pt 5pt; text-align: left; vertical-align: top; }
th { background: #f2f2f2; }
code { font-family: "Consolas", monospace; font-size: 9.2pt; background: #f4f4f4;
       padding: 0 2px; }
blockquote { margin: 8pt 0; padding: 6pt 10pt; background: #f7f7f7; border-left: 3px solid #999;
             font-size: 9.8pt; }
.cover { page-break-after: always; }
.cover h1 { font-size: 20pt; text-align: center; margin-top: 30mm; }
.cover .sub { text-align: center; font-size: 12pt; color: #333; margin-bottom: 14mm; }
.contents { page-break-after: always; }
hr { border: none; border-top: 1px solid #ddd; margin: 12pt 0; }
"""


def word_count(markdown: str) -> int:
    """Sections 1 to 6 only: the brief excludes the cover page, contents, references, appendices."""
    body = markdown[markdown.index("## Report Section 1"):markdown.index("## References")]
    body = re.sub(r"```.*?```", " ", body, flags=re.DOTALL)
    return len(body.split())


def check_commit(commit: str) -> str:
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        sys.exit(f"error: {commit!r} is not a 40-character commit hash")
    try:
        subprocess.run(["git", "cat-file", "-e", f"{commit}^{{commit}}"], cwd=ROOT, check=True,
                       capture_output=True)
    except (subprocess.CalledProcessError, FileNotFoundError):
        sys.exit(f"error: this repository has no commit {commit}")
    return commit


def fill_cover(markdown: str, commit: str, submitted: str, words: int) -> str:
    markdown = markdown.replace("**[FINALISE]** DD December 2026, HH:MM, Asia/Tashkent", submitted)
    markdown = markdown.replace("**[FINALISE]** (excluding references and appendices)",
                                f"{words:,} (excluding references and appendices)")
    markdown = markdown.replace("**[FINALISE]** 40-character hash of the final commit", f"`{commit}`")
    markdown = markdown.replace("full final commit hash **[FINALISE]**", f"full final commit hash `{commit}`")
    # The draft banner is for the repository, not for the submitted document.
    markdown = re.sub(r"^> \*\*DRAFT.*?\n\n", "", markdown, flags=re.DOTALL | re.MULTILINE)
    left = [m for m in re.findall(r"\[FINALISE[^\]]*\]", markdown)]
    if left:
        print(f"  warning: {len(left)} unfilled placeholder(s) remain:")
        for m in left[:5]:
            print("   ", m[:90])
    return markdown


def md_to_html(md: str) -> str:
    """Enough Markdown for this document: headings, tables, lists, quotes, bold, code, links."""
    out, in_table, in_list = [], False, False

    def inline(s: str) -> str:
        s = html.escape(s)
        s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
        s = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", s)
        s = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<em>\1</em>", s)
        s = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2">\1</a>', s)
        return s

    paragraph: list[str] = []

    def flush():
        nonlocal paragraph
        if paragraph:
            out.append("<p>" + inline(" ".join(paragraph)) + "</p>")
            paragraph = []

    for raw in md.splitlines():
        line = raw.rstrip()
        if line.startswith("|"):
            flush()
            cells = [c.strip() for c in line.strip("|").split("|")]
            if set("".join(cells)) <= set("-: "):
                continue
            if not in_table:
                out.append("<table>")
                in_table = True
                out.append("<tr>" + "".join(f"<th>{inline(c)}</th>" for c in cells) + "</tr>")
                continue
            out.append("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in cells) + "</tr>")
            continue
        if in_table:
            out.append("</table>")
            in_table = False
        if not line.strip():
            flush()
            if in_list:
                out.append("</ul>")
                in_list = False
            continue
        if line.startswith("#"):
            flush()
            level = len(line) - len(line.lstrip("#"))
            out.append(f"<h{level}>{inline(line.lstrip('# '))}</h{level}>")
            continue
        if line.startswith("> "):
            flush()
            out.append(f"<blockquote>{inline(line[2:])}</blockquote>")
            continue
        if re.match(r"^[-*] ", line):
            flush()
            if not in_list:
                out.append("<ul>")
                in_list = True
            out.append(f"<li>{inline(line[2:])}</li>")
            continue
        if line.strip() == "---":
            flush()
            out.append("<hr>")
            continue
        paragraph.append(line.strip())
    flush()
    if in_table:
        out.append("</table>")
    if in_list:
        out.append("</ul>")
    return "\n".join(out)


BROWSERS = (
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
)


def _browser() -> str | None:
    """A Chromium that can print to PDF: Edge ships with Windows, so one is normally present."""
    for name in ("msedge", "chrome", "chromium", "google-chrome"):
        found = shutil.which(name) or shutil.which(f"{name}.exe")
        if found:
            return found
    return next((p for p in BROWSERS if Path(p).exists()), None)


def to_pdf(html_path: Path) -> bool:
    for name, args in (("wkhtmltopdf", ["--enable-local-file-access", str(html_path), str(OUT_PDF)]),
                       ("browser", [f"--print-to-pdf={OUT_PDF}", "--headless=new",
                                    "--disable-gpu", "--no-pdf-header-footer",
                                    html_path.as_uri()])):
        exe = _browser() if name == "browser" else (shutil.which(name) or shutil.which(f"{name}.exe"))
        if not exe:
            continue
        try:
            subprocess.run([exe, *args], check=True, capture_output=True, timeout=180)
            return True
        except Exception as e:                                   # noqa: BLE001 - report and move on
            print(f"  {name} could not build the PDF: {e}")
    return False


def main() -> int:
    # A Windows console is often cp1252, where printing this script's own help text raised
    # UnicodeEncodeError. This script is run once, under time pressure, on submission day: it must
    # not fail because of the console's code page.
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--commit", required=True, help="the full 40-character assessed commit hash")
    ap.add_argument("--submitted", required=True, help='e.g. "14 December 2026, 18:00, Asia/Tashkent"')
    args = ap.parse_args()

    md = SOURCE.read_text(encoding="utf-8")
    words = word_count(md)
    commit = check_commit(args.commit)
    md = fill_cover(md, commit, args.submitted, words)

    body = md_to_html(md)
    doc = (f"<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\">"
           f"<title>Competitive Price Intelligence for a Tashkent Flower Shop</title>"
           f"<style>{CSS}</style></head><body>{body}</body></html>")
    OUT_HTML.write_text(doc, encoding="utf-8")
    print(f"wrote {OUT_HTML.relative_to(ROOT)}")
    print(f"  word count (Sections 1-6): {words:,}")
    print(f"  commit on the cover page:  {commit}")
    print(f"  submitted:                 {args.submitted}")
    if to_pdf(OUT_HTML):
        print(f"wrote {OUT_PDF.relative_to(ROOT)}")
    else:
        print("no PDF converter found: open the HTML and print to PDF (A4, background graphics on)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
