"""Plain text of the saved G5 documentation pages (protocol §5.2, 2026-12-08 amendment).

python -I scripts/v3_g5_docs_text.py faults/v3/G5_search_raw/docs/*.html
writes a .txt beside each .html; the screening reads the .txt.
"""
import sys, re, html
from pathlib import Path
from html.parser import HTMLParser
class P(HTMLParser):
    def __init__(s): super().__init__(); s.out=[]; s.skip=0
    def handle_starttag(s,t,a):
        if t in ("script","style","nav","header","footer","svg"): s.skip+=1
        if t in ("p","li","tr","h1","h2","h3","h4","pre","br","div"): s.out.append("\n")
        if t in ("td","th"): s.out.append(" | ")
    def handle_endtag(s,t):
        if t in ("script","style","nav","header","footer","svg"): s.skip=max(0,s.skip-1)
    def handle_data(s,d):
        if not s.skip: s.out.append(d)
for f in sys.argv[1:]:
    p=P(); p.feed(Path(f).read_text(encoding="utf-8",errors="replace"))
    t=re.sub(r"[ \t]+"," ","".join(p.out)); t=re.sub(r"\n\s*\n+","\n",t)
    Path(f).with_suffix(".txt").write_text(t,encoding="utf-8")
    print(f, len(t))
