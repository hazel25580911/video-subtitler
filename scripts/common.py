"""Shared helpers for video-subtitler scripts."""
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

MEDIA_EXT = {".mp4", ".mkv", ".mov", ".avi", ".webm", ".m4v", ".flv", ".wmv",
             ".mp3", ".m4a", ".wav", ".aac", ".flac", ".ogg", ".opus", ".wma"}

# short name -> Hugging Face repo with a CTranslate2 (faster-whisper) model
MODEL_REPOS = {
    "large-v3-turbo": "mobiuslabsgmbh/faster-whisper-large-v3-turbo",
    "large-v3": "Systran/faster-whisper-large-v3",
    "medium": "Systran/faster-whisper-medium",
    "small": "Systran/faster-whisper-small",
    "base": "Systran/faster-whisper-base",
}

TS_RE = re.compile(r"^\[(\d+):(\d{2})\]\s?(.*)$")


def model_root() -> Path:
    env = os.environ.get("VIDEO_SUBTITLER_MODELS")
    return Path(env) if env else Path.home() / ".cache" / "video-subtitler" / "models"


def resolve_model(name: str) -> str:
    """Return a local model directory if we have one, else the name (faster-whisper downloads it)."""
    p = Path(name)
    if p.is_dir():
        return str(p)
    local = model_root() / name
    if (local / "model.bin").exists():
        return str(local)
    return name


def ffmpeg_bin(tool: str = "ffmpeg") -> str:
    """ffmpeg from PATH, else the copy bundled with the imageio-ffmpeg package.

    ffprobe is optional: callers fall back to parsing `ffmpeg -i`.
    """
    found = shutil.which(tool)
    if found:
        return found
    if tool == "ffmpeg":
        try:
            import imageio_ffmpeg
            return imageio_ffmpeg.get_ffmpeg_exe()
        except Exception:
            pass
        sys.exit("[error] ffmpeg not found. Install ffmpeg, or: pip install imageio-ffmpeg")
    raise FileNotFoundError(tool)


def media_duration(path: Path) -> float:
    try:
        out = subprocess.run(
            [ffmpeg_bin("ffprobe"), "-v", "error", "-show_entries", "format=duration",
             "-of", "csv=p=0", str(path)],
            capture_output=True, text=True, check=True).stdout.strip()
        return float(out) if out else 0.0
    except (FileNotFoundError, ValueError, subprocess.CalledProcessError):
        err = subprocess.run([ffmpeg_bin(), "-hide_banner", "-i", str(path)],
                             capture_output=True, text=True, errors="ignore").stderr
        m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", err)
        return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3)) if m else 0.0


def has_video(path: Path) -> bool:
    err = subprocess.run([ffmpeg_bin(), "-hide_banner", "-i", str(path)],
                         capture_output=True, text=True, errors="ignore").stderr
    return bool(re.search(r"Stream #\S+.*: Video: (?!mjpeg|png)", err))


def collect_media(inputs) -> list:
    files = []
    for item in inputs:
        p = Path(item)
        if p.is_dir():
            files += sorted(f for f in p.iterdir() if f.suffix.lower() in MEDIA_EXT)
        elif p.is_file():
            files.append(p)
        else:
            print(f"[warn] not found: {item}")
    seen, uniq = set(), []
    for f in files:
        r = f.resolve()
        if r not in seen:
            seen.add(r)
            uniq.append(r)
    return uniq


def safe_stem(path: Path) -> str:
    return re.sub(r"[^\w\-]+", "_", path.stem).strip("_") or "media"


def fmt_ts(sec: float) -> str:
    s = int(sec)
    return f"[{s // 60:02d}:{s % 60:02d}]"


def last_timestamp(path: Path) -> int:
    """Seconds of the last [mm:ss] line in a transcript file (0 if none)."""
    if not path.exists():
        return 0
    last = 0
    with open(path, encoding="utf-8") as f:
        for ln in f:
            m = TS_RE.match(ln.strip())
            if m:
                last = int(m.group(1)) * 60 + int(m.group(2))
    return last


def load_manifest(work: Path) -> dict:
    with open(work / "manifest.json", encoding="utf-8") as f:
        return json.load(f)


def fmt_dur(sec: float) -> str:
    sec = int(max(sec, 0))
    return f"{sec // 3600}h {sec % 3600 // 60:02d}m"
