"""Save one frame every N seconds from lecture videos, named by timestamp.

Useful for seeing which slide was on screen, or what the teacher circled,
at a moment the transcript points to. Only keyframes are decoded, so it is fast.

  python extract_frames.py lecture.mp4 --every 30 --out frames/
  -> frames/lecture/000m00s.jpg, 000m30s.jpg, 001m00s.jpg, ...
"""
import argparse
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import collect_media, ffmpeg_bin, safe_stem  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("inputs", nargs="+")
    ap.add_argument("--every", type=int, default=30, help="seconds between frames")
    ap.add_argument("--width", type=int, default=640)
    ap.add_argument("--out", help="output folder (default: <video folder>/frames)")
    a = ap.parse_args()
    for v in collect_media(a.inputs):
        dest = (Path(a.out) if a.out else v.parent / "frames") / safe_stem(v)
        dest.mkdir(parents=True, exist_ok=True)
        subprocess.run([ffmpeg_bin(), "-v", "error", "-y", "-skip_frame", "nokey", "-i", str(v),
                        "-vf", f"fps=1/{a.every},scale={a.width}:-1", "-fps_mode", "vfr",
                        "-q:v", "5", str(dest / "%05d.jpg")], check=True)
        n = 0
        for i, f in enumerate(sorted(dest.glob("[0-9][0-9][0-9][0-9][0-9].jpg"))):
            t = i * a.every
            f.replace(dest / f"{t // 60:03d}m{t % 60:02d}s.jpg"); n += 1
        print(f"{v.name}: {n} frames -> {dest}")


if __name__ == "__main__":
    main()
