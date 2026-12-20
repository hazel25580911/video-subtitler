"""Put subtitles into a video: burn them into the picture, or add a switchable track.

  python subtitle_video.py lecture.mp4 lecture.srt --burn            # lecture_subtitled.mp4
  python subtitle_video.py lecture.mp4 lecture.srt --embed           # lecture_soft.mp4 (fast, no re-encode)
  python subtitle_video.py lecture.mp4 lecture.srt --burn --size 28 --position top

Burning re-encodes the video (slow, roughly 0.3-1x the video length on a laptop CPU)
and the subtitles can no longer be turned off. Embedding takes seconds; players such
as VLC, PotPlayer and mpv can switch the track on and off, but some websites and
social apps ignore it.
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ffmpeg_bin, media_duration  # noqa: E402

FONT_BY_OS = {"nt": "Microsoft JhengHei", "darwin": "PingFang TC", "posix": "Noto Sans CJK TC"}
LANG3 = {"zh": "chi", "en": "eng", "ja": "jpn", "ko": "kor", "fr": "fre", "de": "ger", "es": "spa"}


def default_font():
    if sys.platform == "darwin":
        return FONT_BY_OS["darwin"]
    return FONT_BY_OS.get(os.name, "Arial")


def _run(cmd, cwd=None, duration=0.0, on_progress=None, should_stop=None):
    """Run ffmpeg, report progress (0-1) from its -progress output, allow cancelling."""
    cmd = cmd[:1] + ["-hide_banner", "-nostats", "-progress", "pipe:1"] + cmd[1:]
    p = subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         text=True, errors="ignore")
    tail = []

    def read_err():
        for ln in p.stderr:
            tail.append(ln); del tail[:-30]
    import threading
    threading.Thread(target=read_err, daemon=True).start()
    for ln in p.stdout:
        if should_stop and should_stop():
            p.kill(); p.wait()
            raise InterruptedError("cancelled")
        m = re.match(r"out_time_(?:us|ms)=(\d+)", ln)
        if m and duration and on_progress:
            on_progress(min(int(m.group(1)) / 1e6 / duration, 1.0))
    if p.wait() != 0:
        raise RuntimeError("ffmpeg failed:\n" + "".join(tail[-12:]))


def burn(video, srt, out, size=24, position="bottom", font=None, crf=20, preset="veryfast",
         on_progress=None, should_stop=None):
    """Re-encode `video` with `srt` drawn on the picture."""
    video, srt, out = Path(video).resolve(), Path(srt).resolve(), Path(out).resolve()
    # force_style on SRT uses legacy SSA alignment numbers: 2 bottom, 6 top, 10 middle (centered)
    align = {"bottom": 2, "top": 6, "middle": 10}.get(position, 2)
    style = (f"FontName={font or default_font()},FontSize={size},PrimaryColour=&H00FFFFFF,"
             f"OutlineColour=&H00000000,BorderStyle=1,Outline=2,Shadow=0,Alignment={align},MarginV=24")
    # libass filter paths are awkward to escape on Windows: work in a temp dir with a plain name
    with tempfile.TemporaryDirectory() as tmp:
        shutil.copyfile(srt, Path(tmp) / "subs.srt")
        vf = f"subtitles=subs.srt:charenc=UTF-8:force_style='{style}'"
        if os.name == "nt":
            vf += ":fontsdir='C\\:/Windows/Fonts'"
        cmd = [ffmpeg_bin(), "-y", "-i", str(video), "-vf", vf, "-c:v", "libx264", "-crf", str(crf),
               "-preset", preset, "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart", str(out)]
        _run(cmd, cwd=tmp, duration=media_duration(video), on_progress=on_progress, should_stop=should_stop)
    return out


def embed(video, srt, out, language="zh", on_progress=None, should_stop=None):
    """Add `srt` as a subtitle track without re-encoding (mp4/mov: mov_text, otherwise mkv)."""
    video, srt, out = Path(video).resolve(), Path(srt).resolve(), Path(out).resolve()
    codec = "mov_text" if out.suffix.lower() in (".mp4", ".m4v", ".mov") else "srt"
    cmd = [ffmpeg_bin(), "-y", "-i", str(video), "-sub_charenc", "UTF-8", "-i", str(srt),
           "-map", "0:v?", "-map", "0:a?", "-map", "1:0", "-c:v", "copy", "-c:a", "copy",
           "-c:s", codec, "-metadata:s:s:0", f"language={LANG3.get(language, 'und')}",
           "-disposition:s:0", "default", str(out)]
    _run(cmd, duration=media_duration(video), on_progress=on_progress, should_stop=should_stop)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video"); ap.add_argument("srt")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--burn", action="store_true", help="draw subtitles onto the picture (re-encodes)")
    g.add_argument("--embed", action="store_true", help="add a switchable subtitle track (fast)")
    ap.add_argument("--out", help="output file")
    ap.add_argument("--size", type=int, default=24, help="font size for --burn (default 24)")
    ap.add_argument("--position", choices=["bottom", "top", "middle"], default="bottom")
    ap.add_argument("--font", help=f"font for --burn (default {default_font()})")
    ap.add_argument("--language", default="zh", help="subtitle language tag for --embed")
    a = ap.parse_args()
    v = Path(a.video)
    ext = v.suffix if v.suffix.lower() in (".mp4", ".mkv", ".mov", ".m4v") else ".mkv"
    if a.burn:
        out = Path(a.out) if a.out else v.with_name(f"{v.stem}_subtitled.mp4")
        burn(v, a.srt, out, a.size, a.position, a.font,
             on_progress=lambda f: print(f"\r  {f:.0%}", end="", flush=True))
    else:
        out = Path(a.out) if a.out else v.with_name(f"{v.stem}_soft{ext}")
        embed(v, a.srt, out, a.language)
    print(f"\n[saved] {out}")


if __name__ == "__main__":
    main()
