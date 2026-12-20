"""Show subtitle progress and the estimated time left.

  python progress.py <work folder>          # refresh every 30 s (Ctrl+C to stop)
  python progress.py <work folder> --once   # print once and exit

The work folder is printed by transcribe.py when it starts (default <video folder>/.subtitle-work).
The estimate uses the speed of the last 10 minutes, so it adapts quickly.
"""
import argparse
import json
import os
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import fmt_dur, load_manifest  # noqa: E402


def part_seconds(part: Path) -> float:
    """End time of the last subtitle written so far."""
    last = 0.0
    try:
        for ln in part.read_text(encoding="utf-8").splitlines():
            try:
                last = json.loads(ln)["e"]
            except (ValueError, KeyError):
                pass
    except OSError:
        pass
    return last


def snapshot(man):
    rows, done_total, total = [], 0.0, 0.0
    for f in man["files"]:
        srt, part = Path(f["srt"]), Path(f["part"])
        dur = f["duration"] or 1
        if srt.exists() and not part.exists():
            d, state = dur, "done"
        elif part.exists():
            d = min(part_seconds(part), dur); state = f"{d * 100 / dur:.0f}%"
        else:
            d, state = 0, "waiting"
        rows.append((f["name"], state)); done_total += d; total += dur
    return rows, done_total, total


def render(man, hist):
    now = time.time()
    rows, done, total = snapshot(man)
    hist.append((now, done))
    hist[:] = [h for h in hist if now - h[0] <= 600]
    span = hist[-1][0] - hist[0][0]
    if span >= 90 and hist[-1][1] > hist[0][1]:
        rate = (hist[-1][1] - hist[0][1]) / span
    else:
        elapsed = now - man["started"]
        rate = done / elapsed if elapsed > 0 and done > 0 else 0
    lines = [f"Subtitle progress  ({datetime.now():%H:%M:%S}, model {man.get('model', '?')})", ""]
    w = max(len(n) for n, _ in rows)
    lines += [f"  {n:<{w}}  {s}" for n, s in rows]
    pct = done / total if total else 1
    bar = "#" * int(pct * 30) + "-" * (30 - int(pct * 30))
    lines.append("")
    if done >= total:
        lines.append(f"  [{bar}] 100%  all done")
    elif rate:
        remain = (total - done) / rate
        eta = datetime.now() + timedelta(seconds=remain)
        lines.append(f"  [{bar}] {pct:.0%}  about {fmt_dur(remain)} left, done around {eta:%H:%M}")
        lines.append(f"  speed {rate:.2f}x realtime (all workers)")
    else:
        lines.append(f"  [{bar}] {pct:.0%}  estimating...")
    return "\n".join(lines), done >= total


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("work", help="work folder printed by transcribe.py")
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--interval", type=int, default=30)
    a = ap.parse_args()
    man = load_manifest(Path(a.work))
    hist = []
    while True:
        text, finished = render(man, hist)
        if not a.once:
            os.system("cls" if os.name == "nt" else "clear")
        print(text, flush=True)
        if a.once or finished:
            break
        time.sleep(a.interval)


if __name__ == "__main__":
    main()
