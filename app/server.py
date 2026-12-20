"""Video Subtitler - a local web app.

Drop videos into the page; it makes SRT subtitles and a transcript on this
computer, and optionally a video with burned-in or switchable subtitles.

  python app/server.py              # opens http://127.0.0.1:8765 in the browser
  python app/server.py --port 9000 --no-browser --output D:/Subtitles

Only listens on 127.0.0.1, so other devices on the network cannot reach it.
"""
import argparse
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import uuid
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "scripts"))

from fastapi import FastAPI, File, Form, HTTPException, UploadFile  # noqa: E402
from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse  # noqa: E402

import common  # noqa: E402
import download_model  # noqa: E402
import subtitle_video  # noqa: E402
import transcribe  # noqa: E402

VERSION = "1.0.0"
MODELS = {  # name -> approximate download size in MB
    "large-v3-turbo": 1600,
    "large-v3": 3100,
    "small": 480,
}
LANGUAGES = ["zh", "en", "ja", "ko", "yue", "fr", "de", "es", "it", "pt", "ru", "vi", "th", "id"]

app = FastAPI(title="Video Subtitler", version=VERSION)
STATE_LOCK = threading.RLock()
JOBS: dict = {}
QUEUE: list = []          # job ids waiting for the worker
WAKE = threading.Event()
MODEL_STATE = {"name": None, "status": "idle", "done": 0, "total": 0, "error": None}
OUTPUT: Path = Path.home() / "VideoSubtitler"
DEVICE = {"device": "cpu", "compute": "int8", "gpu": False}


# ---------------------------------------------------------------- persistence

def jobs_file() -> Path:
    return OUTPUT / "jobs.json"


def save_jobs():
    with STATE_LOCK:
        data = [{k: v for k, v in j.items() if not k.startswith("_")} for j in JOBS.values()]
    tmp = jobs_file().with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, jobs_file())


def load_jobs():
    if not jobs_file().exists():
        return
    try:
        data = json.loads(jobs_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    for j in data:
        if not Path(j.get("dir", "")).exists():
            continue
        if j["status"] in ("queued", "running"):
            j["status"], j["stage"] = "queued", "waiting"   # resume after a restart
            QUEUE.append(j["id"])
        JOBS[j["id"]] = j


# ---------------------------------------------------------------- jobs

def safe_name(name: str) -> str:
    name = Path(name).name
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip(" .")
    return name or "video.mp4"


def new_job(filename: str, opts: dict) -> dict:
    jid = time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:4]
    stem = Path(safe_name(filename)).stem[:60]
    d = OUTPUT / f"{jid[:15]}_{stem}"
    d.mkdir(parents=True, exist_ok=True)
    return {"id": jid, "name": safe_name(filename), "dir": str(d), "created": time.time(),
            "status": "uploading", "stage": "uploading", "progress": 0.0, "eta": None,
            "error": None, "duration": 0, "opts": opts, "files": {}, "count": 0, "todo": []}


def update(job, **kw):
    with STATE_LOCK:
        job.update(kw)


def list_files(job):
    d = Path(job["dir"])
    src = d / job["name"]
    out = {}
    for kind, p in (("srt", d / f"{src.stem}.srt"), ("txt", d / f"{src.stem}.txt"),
                    ("burned", d / f"{src.stem}_subtitled.mp4"), ("soft", d / f"{src.stem}_soft{soft_ext(src)}")):
        if p.exists():
            out[kind] = {"name": p.name, "size": p.stat().st_size}
    return out


def soft_ext(src: Path) -> str:
    return src.suffix if src.suffix.lower() in (".mp4", ".mkv", ".mov", ".m4v") else ".mkv"


class Eta:
    """Remaining-time estimate from the progress rate of the last few minutes."""

    def __init__(self, window=300):
        self.hist, self.window = [], window

    def __call__(self, frac):
        now = time.time()
        self.hist.append((now, frac))
        self.hist = [h for h in self.hist if now - h[0] <= self.window]
        t0, f0 = self.hist[0]
        if now - t0 < 15 or frac <= f0:
            return None
        return (1 - frac) * (now - t0) / (frac - f0)


# ---------------------------------------------------------------- worker

_models: dict = {}


def get_model(name: str):
    if name in _models:
        return _models[name]
    local = common.resolve_model(name)
    if not Path(local).is_dir():
        with STATE_LOCK:
            MODEL_STATE.update(name=name, status="downloading", done=0, total=MODELS.get(name, 0) * 1_000_000, error=None)

        def prog(done, total):
            MODEL_STATE.update(done=done, total=total)
        try:
            local = str(download_model.ensure_model(name, prog))
        except Exception as e:
            MODEL_STATE.update(status="error", error=str(e))
            raise RuntimeError(f"model download failed: {e}")
    MODEL_STATE.update(name=name, status="loading", error=None)
    threads = os.cpu_count() or 4
    try:
        from faster_whisper import WhisperModel
        m = WhisperModel(local, device=DEVICE["device"], compute_type=DEVICE["compute"], cpu_threads=threads)
    except Exception:
        if DEVICE["device"] == "cpu":
            raise
        DEVICE.update(device="cpu", compute="int8", gpu=False)   # GPU libraries missing: fall back
        from faster_whisper import WhisperModel
        m = WhisperModel(local, device="cpu", compute_type="int8", cpu_threads=threads)
    _models.clear()
    _models[name] = m
    MODEL_STATE.update(status="ready")
    return m


def run_job(job):
    d = Path(job["dir"]); src = d / job["name"]; o = job["opts"]
    stop = lambda: job.get("_cancel", False)  # noqa: E731
    srt, txt = d / f"{src.stem}.srt", d / f"{src.stem}.txt"
    if not job["duration"]:
        update(job, duration=common.media_duration(src))

    if not srt.exists():
        update(job, stage="model", progress=0.0, eta=None)
        m = get_model(o["model"])
        update(job, stage="audio")
        eta = Eta()
        dur = job["duration"] or 1

        def prog(sec):
            f = min(sec / dur, 0.999)
            update(job, stage="transcribing", progress=f, eta=eta(f))
        n = transcribe.subtitle_file(
            m, src, srt, txt, d / ".work" / "cues.jsonl", d / ".work" / "audio.wav",
            language=o["language"], prompt=o.get("prompt") or None, max_chars=o.get("max_chars") or 0,
            convert=transcribe.make_converter(o["language"] == "zh" and o.get("traditional", True)),
            on_progress=prog, should_stop=stop, log=lambda x: None)
        update(job, count=n, files=list_files(job))
        shutil.rmtree(d / ".work", ignore_errors=True)

    while job["todo"]:
        what = job["todo"][0]
        eta = Eta(120)

        def vprog(f):
            update(job, progress=f, eta=eta(f))
        update(job, stage=what, progress=0.0, eta=None)
        try:
            if what == "burn":
                subtitle_video.burn(src, srt, d / f"{src.stem}_subtitled.mp4", size=o.get("size", 24),
                                    position=o.get("position", "bottom"), on_progress=vprog, should_stop=stop)
            elif what == "embed":
                subtitle_video.embed(src, srt, d / f"{src.stem}_soft{soft_ext(src)}", language=o["language"],
                                     on_progress=vprog, should_stop=stop)
        except InterruptedError:
            raise transcribe.Cancelled()
        with STATE_LOCK:
            job["todo"].pop(0)
        update(job, files=list_files(job))


def worker_loop():
    while True:
        WAKE.wait(2)
        WAKE.clear()
        while True:
            with STATE_LOCK:
                jid = QUEUE.pop(0) if QUEUE else None
            if not jid:
                break
            job = JOBS.get(jid)
            if not job or job["status"] != "queued":
                continue
            update(job, status="running", error=None, _cancel=False)
            save_jobs()
            try:
                run_job(job)
                update(job, status="done", stage="done", progress=1.0, eta=None, files=list_files(job))
            except transcribe.Cancelled:
                update(job, status="cancelled", stage="cancelled", eta=None)
            except Exception as e:  # keep the worker alive, show the error on the card
                update(job, status="error", stage="error", eta=None, error=str(e)[-600:])
            save_jobs()


# ---------------------------------------------------------------- API

@app.get("/", response_class=HTMLResponse)
def index():
    return (ROOT / "static" / "index.html").read_text(encoding="utf-8")


@app.get("/api/status")
def status():
    with STATE_LOCK:
        jobs = sorted(({k: v for k, v in j.items() if not k.startswith("_")} for j in JOBS.values()),
                      key=lambda j: j["created"], reverse=True)
        return {"version": VERSION, "jobs": jobs, "model": dict(MODEL_STATE), "output": str(OUTPUT),
                "device": DEVICE["device"], "cpus": os.cpu_count(),
                "models": [{"name": k, "mb": v, "ready": Path(common.resolve_model(k)).is_dir()} for k, v in MODELS.items()],
                "languages": LANGUAGES}


def _opts(language, prompt, model, burn, embed, size, position, max_chars):
    if language not in LANGUAGES:
        raise HTTPException(400, "unsupported language")
    if model not in MODELS:
        raise HTTPException(400, "unknown model")
    return {"language": language, "prompt": (prompt or "").strip()[:500], "model": model,
            "burn": bool(burn), "embed": bool(embed), "size": max(12, min(int(size), 72)),
            "position": position if position in ("bottom", "top", "middle") else "bottom",
            "max_chars": max(0, min(int(max_chars), 60))}


@app.post("/api/jobs")
async def create_jobs(files: list[UploadFile] = File(...), language: str = Form("zh"), prompt: str = Form(""),
                      model: str = Form("large-v3-turbo"), burn: bool = Form(False), embed: bool = Form(False),
                      size: int = Form(24), position: str = Form("bottom"), max_chars: int = Form(0)):
    opts = _opts(language, prompt, model, burn, embed, size, position, max_chars)
    made = []
    for up in files:
        ext = Path(up.filename or "").suffix.lower()
        if ext not in common.MEDIA_EXT:
            raise HTTPException(400, f"not a video or audio file: {up.filename}")
        job = new_job(up.filename, opts)
        job["todo"] = [k for k in ("burn", "embed") if opts[k]]
        with STATE_LOCK:
            JOBS[job["id"]] = job
        dest = Path(job["dir"]) / job["name"]
        with open(dest, "wb") as f:
            while chunk := await up.read(8 << 20):
                f.write(chunk)
        if job["todo"] and not common.has_video(dest):
            job["todo"] = []   # audio only: nothing to put subtitles on
        update(job, status="queued", stage="waiting")
        with STATE_LOCK:
            QUEUE.append(job["id"])
        made.append(job["id"])
    save_jobs()
    WAKE.set()
    return {"created": made}


def _job(jid):
    job = JOBS.get(jid)
    if not job:
        raise HTTPException(404, "no such job")
    return job


@app.post("/api/jobs/{jid}/cancel")
def cancel(jid: str):
    job = _job(jid)
    with STATE_LOCK:
        if job["status"] == "queued":
            if jid in QUEUE:
                QUEUE.remove(jid)
            job.update(status="cancelled", stage="cancelled")
        elif job["status"] == "running":
            job["_cancel"] = True
    save_jobs()
    return {"ok": True}


@app.post("/api/jobs/{jid}/retry")
def retry(jid: str):
    job = _job(jid)
    with STATE_LOCK:
        if job["status"] in ("cancelled", "error"):
            job.update(status="queued", stage="waiting", error=None)
            QUEUE.append(jid)
    save_jobs(); WAKE.set()
    return {"ok": True}


@app.post("/api/jobs/{jid}/video")
def add_video(jid: str, burn: bool = Form(False), embed: bool = Form(False), size: int = Form(24),
              position: str = Form("bottom")):
    """After the subtitles exist, also make a subtitled video."""
    job = _job(jid)
    if job["status"] == "running":
        raise HTTPException(409, "job is running")
    with STATE_LOCK:
        job["opts"].update(size=max(12, min(int(size), 72)),
                           position=position if position in ("bottom", "top", "middle") else "bottom")
        job["todo"] = [k for k, v in (("burn", burn), ("embed", embed)) if v]
        if job["todo"]:
            job.update(status="queued", stage="waiting", error=None)
            QUEUE.append(jid)
    save_jobs(); WAKE.set()
    return {"ok": True}


@app.delete("/api/jobs/{jid}")
def remove(jid: str, delete_files: bool = False):
    job = _job(jid)
    if job["status"] == "running":
        raise HTTPException(409, "cancel it first")
    with STATE_LOCK:
        JOBS.pop(jid, None)
        if jid in QUEUE:
            QUEUE.remove(jid)
    if delete_files:
        d = Path(job["dir"]).resolve()
        if d.parent == OUTPUT.resolve():   # only ever delete our own job folders
            shutil.rmtree(d, ignore_errors=True)
    save_jobs()
    return {"ok": True}


@app.get("/api/jobs/{jid}/file/{kind}")
def get_file(jid: str, kind: str, inline: bool = False):
    job = _job(jid)
    d = Path(job["dir"])
    if kind == "source":
        p = d / job["name"]
    else:
        info = list_files(job).get(kind)
        if not info:
            raise HTTPException(404, "not ready")
        p = d / info["name"]
    if not p.exists():
        raise HTTPException(404, "missing")
    return FileResponse(p, filename=None if inline else p.name)


@app.get("/api/jobs/{jid}/vtt")
def get_vtt(jid: str):
    job = _job(jid)
    info = list_files(job).get("srt")
    if not info:
        raise HTTPException(404, "not ready")
    srt = (Path(job["dir"]) / info["name"]).read_text(encoding="utf-8")
    body = re.sub(r"(\d\d:\d\d:\d\d),(\d\d\d)", r"\1.\2", srt)
    return PlainTextResponse("WEBVTT\n\n" + body, media_type="text/vtt")


@app.post("/api/jobs/{jid}/open")
def open_folder(jid: str):
    d = _job(jid)["dir"]
    if sys.platform.startswith("win"):
        os.startfile(d)  # noqa: S606 - local app, opens the job folder in Explorer
    elif sys.platform == "darwin":
        subprocess.Popen(["open", d])
    else:
        subprocess.Popen(["xdg-open", d])
    return {"ok": True}


# ---------------------------------------------------------------- startup

def free_port(start):
    for port in range(start, start + 50):
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    raise SystemExit("no free port")


def detect_device():
    try:
        import ctranslate2
        if ctranslate2.get_cuda_device_count() > 0:
            DEVICE.update(device="cuda", compute="float16", gpu=True)
    except Exception:
        pass


def main():
    global OUTPUT
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--output", help="where results are saved (default: ~/VideoSubtitler)")
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args()
    OUTPUT = Path(a.output).expanduser() if a.output else Path.home() / "VideoSubtitler"
    OUTPUT.mkdir(parents=True, exist_ok=True)
    detect_device()
    load_jobs()
    threading.Thread(target=worker_loop, daemon=True).start()
    WAKE.set()
    port = free_port(a.port)
    url = f"http://127.0.0.1:{port}"
    print(f"\n  Video Subtitler {VERSION}\n  Open {url} in your browser (close this window to quit).\n"
          f"  Results are saved in {OUTPUT}\n", flush=True)
    if not a.no_browser:
        threading.Timer(1.2, lambda: webbrowser.open(url)).start()
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    main()
