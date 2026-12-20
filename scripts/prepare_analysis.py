"""Prepare transcripts for reading and analysis.

For each transcript it writes, into <out>:
  <name>_by_minute.txt   one paragraph per minute, "[12] ..." (about half the size, easier to read)
  <name>_emphasis.txt    lines where the speaker flags exam-relevant or important points

  python prepare_analysis.py videos/ --out videos/analysis      # reads the .txt transcripts
  python prepare_analysis.py t.txt --keywords "期末,考試,重點"
"""
import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import TS_RE  # noqa: E402

# phrases teachers use to flag what matters (Chinese and English)
DEFAULT_KEYWORDS = [
    "考試", "會考", "期末", "期中", "考題", "考卷", "題庫", "申論", "出題", "考出來", "不會考",
    "重要", "重點", "注意", "記得", "記下來", "寫下來", "背起來", "要背", "一定要", "打星", "星星",
    "畫線", "底線", "圈起來", "拍起來", "課本沒有", "補充", "常常考", "最喜歡考",
    "exam", "test", "quiz", "important", "remember", "write this down", "key point",
]


def by_minute(lines):
    out, cur, buf = [], None, []
    for ln in lines:
        m = TS_RE.match(ln.strip())
        if not m:
            continue
        minute = int(m.group(1))
        if minute != cur:
            if buf:
                out.append(f"[{cur}] " + "".join(buf))
            cur, buf = minute, []
        text = m.group(3).strip().rstrip("，。,.")
        if text:
            buf.append(text + "，")
    if buf:
        out.append(f"[{cur}] " + "".join(buf))
    return out


def emphasis(lines, keywords, context=1):
    pat = re.compile("|".join(re.escape(k) for k in keywords), re.IGNORECASE)
    hits, n = [], len(lines)
    for i, ln in enumerate(lines):
        if pat.search(ln):
            lo, hi = max(0, i - context), min(n, i + context + 1)
            hits.append(" / ".join(l.strip() for l in lines[lo:hi]))
    return hits


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("inputs", nargs="+", help="transcript files or folders")
    ap.add_argument("--out", help="output folder (default: <input folder>/analysis)")
    ap.add_argument("--keywords", help="comma-separated keywords to add to the default list")
    a = ap.parse_args()
    files = []
    for i in a.inputs:
        p = Path(i)
        files += sorted(p.glob("*.txt")) if p.is_dir() else [p]
    # only timestamped transcripts made by transcribe.py
    files = [f for f in files if TS_RE.match((f.read_text(encoding="utf-8", errors="ignore").splitlines() or [""])[0].strip())]
    if not files:
        sys.exit("no transcripts found")
    kws = DEFAULT_KEYWORDS + ([k.strip() for k in a.keywords.split(",") if k.strip()] if a.keywords else [])
    out = Path(a.out) if a.out else files[0].parent / "analysis"
    out.mkdir(parents=True, exist_ok=True)
    for f in files:
        lines = f.read_text(encoding="utf-8").splitlines()
        name = f.stem
        bm = by_minute(lines)
        (out / f"{name}_by_minute.txt").write_text("\n".join(bm), encoding="utf-8")
        hits = emphasis(lines, kws)
        (out / f"{name}_emphasis.txt").write_text("\n".join(hits), encoding="utf-8")
        print(f"{f.name}: {len(bm)} minutes, {len(hits)} emphasis lines -> {out}")


if __name__ == "__main__":
    main()
