"""Download a faster-whisper model with resume, stall detection and checksum verification.

  python download_model.py                 # large-v3-turbo (default, ~1.6 GB)
  python download_model.py large-v3        # most accurate, slower (~3 GB)
  python download_model.py --list

Files go to ~/.cache/video-subtitler/models/<name> (override with
VIDEO_SUBTITLER_MODELS). Interrupted or stalled downloads resume from where
they stopped; large files are checked against the published SHA-256.
Uses only the Python standard library.
"""
import argparse
import hashlib
import json
import socket
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import MODEL_REPOS, model_root  # noqa: E402

UA = {"User-Agent": "video-subtitler"}
NEEDED = ("config.json", "model.bin", "tokenizer.json", "vocabulary.json", "vocabulary.txt",
          "preprocessor_config.json")


def repo_files(repo):
    url = f"https://huggingface.co/api/models/{repo}?blobs=true"
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
        info = json.load(r)
    files = []
    for s in info.get("siblings", []):
        name = s["rfilename"]
        if name in NEEDED:
            lfs = s.get("lfs") or {}
            files.append((name, s.get("size") or lfs.get("size"), lfs.get("sha256")))
    return files


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fetch(url, dest: Path, size, tries=40, stall=30, on_bytes=None):
    tmp = dest.with_suffix(dest.suffix + ".partial")
    for attempt in range(1, tries + 1):
        have = tmp.stat().st_size if tmp.exists() else 0
        if size and have >= size:
            break
        req = urllib.request.Request(url, headers={**UA, "Range": f"bytes={have}-"} if have else UA)
        try:
            with urllib.request.urlopen(req, timeout=stall) as r:
                mode = "ab" if have and r.status == 206 else "wb"
                if mode == "wb":
                    have = 0
                with open(tmp, mode) as f:
                    t0, got = time.time(), 0
                    while True:
                        chunk = r.read(1 << 20)
                        if not chunk:
                            break
                        f.write(chunk); got += len(chunk)
                        if on_bytes:
                            on_bytes(len(chunk))
                        elif size and time.time() - t0 > 2:
                            print(f"\r  {dest.name}: {(have + got) / 1e6:,.0f} / {size / 1e6:,.0f} MB "
                                  f"({got / (time.time() - t0) / 1e6:.1f} MB/s)   ", end="", flush=True)
            if not size:
                break
        except (urllib.error.URLError, socket.timeout, ConnectionError, TimeoutError) as e:
            print(f"\n  stalled or failed ({e}); resuming (attempt {attempt}/{tries})", flush=True)
            time.sleep(3)
    if not on_bytes:
        print()
    tmp.replace(dest)


def ensure_model(name="large-v3-turbo", on_progress=None):
    """Download `name` if needed and return its folder. on_progress(done_bytes, total_bytes)."""
    repo = MODEL_REPOS.get(name, name)
    dest = model_root() / name.replace("/", "--")
    if (dest / "model.bin").exists() and (dest / "config.json").exists() and not any(dest.glob("*.partial")):
        return dest
    dest.mkdir(parents=True, exist_ok=True)
    files = repo_files(repo)
    total = sum(f[1] or 0 for f in files)
    done = [sum((dest / n).stat().st_size for n, sz, _ in files if (dest / n).exists() and (dest / n).stat().st_size == sz)]

    def bump(n):
        done[0] += n
        if on_progress:
            on_progress(done[0], total)
    for name_, size, digest in files:
        target = dest / name_
        if target.exists() and (not size or target.stat().st_size == size):
            continue
        part = target.with_suffix(target.suffix + ".partial")
        if part.exists():
            bump(part.stat().st_size)
        fetch(f"https://huggingface.co/{repo}/resolve/main/{name_}", target, size, on_bytes=bump)
        if digest and sha256(target) != digest:
            target.unlink()
            raise RuntimeError(f"checksum mismatch for {name_}; try again")
    return dest


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("name", nargs="?", default="large-v3-turbo")
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args()
    if a.list:
        for k, v in MODEL_REPOS.items():
            print(f"{k:16} {v}")
        return
    repo = MODEL_REPOS.get(a.name, a.name)
    dest = model_root() / a.name.replace("/", "--")
    dest.mkdir(parents=True, exist_ok=True)
    print(f"[model] {repo} -> {dest}")
    for name, size, digest in repo_files(repo):
        target = dest / name
        if target.exists() and (not size or target.stat().st_size == size):
            print(f"  {name}: already present")
            continue
        fetch(f"https://huggingface.co/{repo}/resolve/main/{name}", target, size)
        if digest:
            got = sha256(target)
            if got != digest:
                target.unlink()
                sys.exit(f"[error] checksum mismatch for {name}; run again to re-download")
            print(f"  {name}: checksum ok")
    print(f"[ready] use --model {a.name}")


if __name__ == "__main__":
    main()
