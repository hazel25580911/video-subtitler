"""Make SRT subtitles and timestamped transcripts for videos with faster-whisper.

For every video it writes, by default next to the video:
  <video name>.srt   subtitles; players (VLC, PotPlayer, mpv...) load it automatically
  <video name>.txt   transcript, one "[mm:ss] text" line per subtitle, for reading and analysis

Runs fully on the local machine. Resumable: re-running picks up where an
interrupted run stopped. Can split the files across several worker processes.

Examples
  python transcribe.py videos/
  python transcribe.py a.mp4 b.mp4 --out subs/ --prompt "統計學上課內容，包含變異數分析、迴歸。"
  python transcribe.py --check
  python transcribe.py lecture.mp4 --benchmark 60
"""
import argparse
import json
import multiprocessing as mp
import os
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (collect_media, ffmpeg_bin, fmt_dur, fmt_ts,  # noqa: E402
                    media_duration, resolve_model, safe_stem)

DEFAULT_PROMPT = {
    "zh": "以下是繁體中文的講解內容。",
    "en": "The following is a university lecture.",
}
# languages written without spaces between words
NO_SPACE = {"zh", "ja", "yue", "th", "lo", "my", "km", "bo"}
BREAK_AFTER = set("，。！？；：、,.!?;:")


# ---------------------------------------------------------------- setup

def check_env():
    ok = True
    for tool in ("ffmpeg",):
        try:
            ffmpeg_bin(tool)
            print(f"[ok] {tool}")
        except SystemExit as e:
            print(e); ok = False
    for mod in ("faster_whisper", "opencc", "docx"):
        try:
            __import__(mod)
            print(f"[ok] python module {mod}")
        except ImportError:
            req = mod == "faster_whisper"
            print(f"[{'error' if req else 'warn'}] python module {mod} missing "
                  f"({'required' if req else 'optional'})")
            ok = ok and not req
    print(f"[info] CPU threads: {os.cpu_count()}")
    try:
        import ctranslate2
        print(f"[info] CUDA devices: {ctranslate2.get_cuda_device_count()}")
    except Exception:
        pass
    return ok


def extract_audio(src: Path, wav: Path, start: float = 0, length: float = 0):
    wav.parent.mkdir(parents=True, exist_ok=True)
    cmd = [ffmpeg_bin(), "-v", "error", "-y"]
    if start:
        cmd += ["-ss", f"{start:.2f}"]
    if length:
        cmd += ["-t", str(length)]
    cmd += ["-i", str(src), "-vn", "-ac", "1", "-ar", "16000", str(wav)]
    subprocess.run(cmd, check=True)


def make_converter(enabled: bool):
    """Whisper writes Chinese in either script; convert to Traditional (Taiwan) with OpenCC."""
    if not enabled:
        return lambda s: s
    try:
        import opencc
        cc = opencc.OpenCC("s2tw")
        table = str.maketrans({",": "，", "?": "？", "!": "！"})
        return lambda t: cc.convert(t).translate(table)
    except Exception:
        print("[warn] opencc not installed; keeping text as recognized")
        return lambda s: s


def load_model(model: str, device: str, threads: int):
    from faster_whisper import WhisperModel
    compute = "int8" if device == "cpu" else "float16"
    return WhisperModel(resolve_model(model), device=device, compute_type=compute, cpu_threads=threads)


# ---------------------------------------------------------------- subtitles

def make_cues(segments, max_chars, joiner, max_gap=0.8):
    """Split whisper segments into subtitle-sized cues using word timestamps.

    Yields (start, end, text). A cue ends at punctuation once it is half full,
    at max_chars, at a pause longer than max_gap, or at the end of a segment.
    A leftover of a few characters (e.g. a lone "呢？") joins the cue before it.
    """
    pending = None
    for cue in _raw_cues(segments, max_chars, joiner, max_gap):
        tiny = len(cue[2].strip("，。！？、,.!? ")) <= 2 if joiner == "" else len(cue[2].split()) <= 1
        if pending and tiny and cue[0] - pending[1] < max_gap:
            pending = (pending[0], cue[1], pending[2] + (joiner if joiner else "") + cue[2])
            continue
        if pending:
            yield pending
        pending = cue
    if pending:
        yield pending


def _raw_cues(segments, max_chars, joiner, max_gap):
    for seg in segments:
        words = seg.words or []
        if not words:
            if seg.text.strip():
                yield seg.start, seg.end, seg.text.strip()
            continue
        cur, start, end = [], None, None

        def flush():
            text = (joiner.join(w.strip() for w in cur) if joiner == " " else "".join(cur)).strip()
            return (start, end, text) if text else None

        def ends_clause(word):
            t = word.strip()
            return bool(t) and t[-1] in BREAK_AFTER

        slack = max(3, max_chars // 6)  # how far a line may run past max_chars to reach punctuation
        for i, w in enumerate(words):
            if cur and w.start - end > max_gap:
                c = flush()
                if c: yield c
                cur = []
            if not cur:
                start = w.start
            cur.append(w.word)
            end = w.end
            length = len("".join(cur).strip())
            if ends_clause(w.word) and length >= max_chars // 2:
                cut = True
            elif length >= max_chars:
                # stretch a little if a clause ends within the next few characters
                ahead, cut = length, True
                for nxt in words[i + 1:]:
                    ahead += len(nxt.word.strip())
                    if ahead > max_chars + slack:
                        break
                    if ends_clause(nxt.word):
                        cut = False
                        break
            else:
                cut = False
            if cut:
                c = flush()
                if c: yield c
                cur = []
        if cur:
            c = flush()
            if c: yield c


def clean_cue(text, language):
    text = " ".join(text.split())
    if language in NO_SPACE:
        text = text.rstrip("，。、,.")  # subtitles drop trailing commas/periods
    return text


def srt_time(sec: float) -> str:
    ms = int(round(max(sec, 0) * 1000))
    return f"{ms // 3600000:02d}:{ms % 3600000 // 60000:02d}:{ms % 60000 // 1000:02d},{ms % 1000:03d}"


def write_outputs(cues, srt_path: Path, txt_path: Path, min_dur=0.7):
    cues = sorted(cues, key=lambda c: c["s"])
    blocks, lines = [], []
    for i, c in enumerate(cues):
        s, e = c["s"], max(c["e"], c["s"] + min_dur)
        if i + 1 < len(cues):
            e = min(e, cues[i + 1]["s"] - 0.01)  # never overlap the next cue
        e = max(e, s + 0.2)
        blocks.append(f"{i + 1}\n{srt_time(s)} --> {srt_time(e)}\n{c['t']}\n")
        lines.append(f"{fmt_ts(s)} {c['t']}")
    srt_path.parent.mkdir(parents=True, exist_ok=True)
    srt_path.write_text("\n".join(blocks), encoding="utf-8")
    txt_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


# ---------------------------------------------------------------- transcription

def load_wav(path):
    """16 kHz mono 16-bit WAV (as written by extract_audio) -> float32 samples.

    Reading it here avoids faster-whisper's PyAV decoder, whose API changes between versions.
    """
    import wave
    import numpy as np
    with wave.open(str(path), "rb") as w:
        if w.getsampwidth() != 2 or w.getnchannels() != 1:
            return str(path)  # unexpected format: let faster-whisper decode it
        data = w.readframes(w.getnframes())
    return np.frombuffer(data, dtype=np.int16).astype(np.float32) / 32768.0


def run_whisper(m, wav, language, prompt, beam=1):
    if prompt is None:
        prompt = DEFAULT_PROMPT.get(language)
    segs, _ = m.transcribe(load_wav(wav), language=language, beam_size=beam,
                           vad_filter=True, initial_prompt=prompt or None, word_timestamps=True)
    return segs


class Cancelled(Exception):
    pass


def read_part(part: Path):
    cues = []
    if part.exists():
        for ln in part.read_text(encoding="utf-8").splitlines():
            try:
                cues.append(json.loads(ln))
            except json.JSONDecodeError:
                pass  # a line cut off by an interruption
    return cues


def subtitle_file(m, src, srt, txt, part, wav, *, language="zh", prompt=None, max_chars=0, beam=1,
                  convert=None, on_progress=None, should_stop=None, log=print):
    """Transcribe one media file into srt + txt. Resumes from `part` if it exists.

    on_progress(seconds_done) is called after each subtitle; should_stop() -> True raises Cancelled.
    Returns the number of subtitles.
    """
    src, srt, txt, part, wav = map(Path, (src, srt, txt, part, wav))
    convert = convert or (lambda t: t)
    max_chars = max_chars or (18 if language in NO_SPACE else 42)
    # resume: drop the last cue (it may be incomplete) and restart from its start time
    cues = read_part(part)
    offset = cues.pop()["s"] if cues else 0.0
    part.parent.mkdir(parents=True, exist_ok=True)
    part.write_text("".join(json.dumps(c, ensure_ascii=False) + "\n" for c in cues), encoding="utf-8")

    if not wav.exists():
        extract_audio(src, wav)
    src_wav = wav
    if offset:
        src_wav = wav.with_name(wav.stem + "_rest.wav")
        extract_audio(wav, src_wav, offset)
        log(f"[resume] {src.name} from {fmt_ts(offset)}")
    if on_progress:
        on_progress(offset)

    joiner = "" if language in NO_SPACE else " "
    with open(part, "a", encoding="utf-8") as f:
        for s_, e_, text in make_cues(run_whisper(m, src_wav, language, prompt, beam), max_chars, joiner):
            if should_stop and should_stop():
                raise Cancelled()
            text = clean_cue(convert(text), language)
            if not text:
                continue
            c = {"s": round(s_ + offset, 2), "e": round(e_ + offset, 2), "t": text}
            cues.append(c)
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
            f.flush()
            if on_progress:
                on_progress(c["e"])
    write_outputs(cues, srt, txt)
    part.unlink()
    if src_wav != wav and src_wav.exists():
        src_wav.unlink()
    return len(cues)


def transcribe_one(m, item, args, convert):
    srt = Path(item["srt"])
    if srt.exists() and not args.overwrite:
        print(f"[skip] {item['name']} (subtitles already exist; --overwrite to redo)", flush=True)
        return
    t0 = time.time()
    n = subtitle_file(m, item["src"], srt, item["txt"], item["part"], item["wav"],
                      language=args.language, prompt=args.prompt, max_chars=args.max_chars,
                      beam=args.beam, convert=convert, log=lambda x: print(x, flush=True))
    print(f"[done] {item['name']} -> {srt.name} ({n} subtitles, {fmt_dur(time.time() - t0)})", flush=True)


def worker(items, args, threads):
    m = load_model(args.model, args.device, threads)
    convert = make_converter(args.traditional)
    for it in items:
        transcribe_one(m, it, args, convert)


def split_balanced(items, jobs):
    buckets, loads = [[] for _ in range(jobs)], [0.0] * jobs
    for it in sorted(items, key=lambda x: -x["duration"]):
        k = loads.index(min(loads))
        buckets[k].append(it); loads[k] += it["duration"]
    return [b for b in buckets if b]


def benchmark(src: Path, seconds: int, args):
    work = Path(args.work); work.mkdir(parents=True, exist_ok=True)
    clip = work / "benchmark.wav"
    dur = media_duration(src)
    start = min(max(dur / 3, 0), max(dur - seconds, 0))
    extract_audio(src, clip, start, seconds)
    threads = args.threads or os.cpu_count()
    m = load_model(args.model, args.device, threads)
    convert = make_converter(args.traditional)
    joiner = "" if args.language in NO_SPACE else " "
    t0 = time.time()
    for s, e, text in make_cues(run_whisper(m, clip, args.language, args.prompt, args.beam), args.max_chars, joiner):
        print(f"{srt_time(s + start)} --> {srt_time(e + start)}  {clean_cue(convert(text), args.language)}")
    took = time.time() - t0
    print(f"\n[benchmark] {seconds}s of audio took {took:.0f}s -> {seconds / took:.2f}x realtime "
          f"(one process, {threads} threads)")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("inputs", nargs="*", help="video/audio files or folders")
    ap.add_argument("--out", help="folder for .srt and .txt (default: next to each video)")
    ap.add_argument("--work", help="scratch folder for audio and progress (default: <first video folder>/.subtitle-work)")
    ap.add_argument("--model", default="large-v3-turbo", help="large-v3-turbo (default), large-v3, medium, small, or a model folder")
    ap.add_argument("--language", default="zh", help="spoken language code, e.g. zh, en, ja")
    ap.add_argument("--prompt", help="initial prompt: topic and key terms improve accuracy")
    ap.add_argument("--max-chars", type=int, default=0, help="max characters per subtitle (default 18 for zh/ja, 42 otherwise)")
    ap.add_argument("--jobs", type=int, default=0, help="worker processes (default: auto)")
    ap.add_argument("--threads", type=int, default=0, help="CPU threads per worker (default: cpu_count / jobs)")
    ap.add_argument("--device", default="cpu", help="cpu or cuda")
    ap.add_argument("--beam", type=int, default=1, help="beam size (1 = fastest)")
    ap.add_argument("--overwrite", action="store_true", help="redo videos that already have subtitles")
    ap.add_argument("--no-traditional", dest="traditional", action="store_false",
                    help="keep Chinese as recognized (default converts to Traditional Chinese, Taiwan)")
    ap.add_argument("--check", action="store_true", help="check the environment and exit")
    ap.add_argument("--benchmark", type=int, metavar="SECONDS", help="time a clip of the first input and exit")
    args = ap.parse_args()
    if args.language != "zh":
        args.traditional = False
    args.max_chars = args.max_chars or (18 if args.language in NO_SPACE else 42)

    if args.check:
        sys.exit(0 if check_env() else 1)
    files = collect_media(args.inputs)
    if not files:
        ap.error("no media files given")
    work = Path(args.work) if args.work else files[0].parent / ".subtitle-work"
    work.mkdir(parents=True, exist_ok=True)
    args.work = str(work)

    if args.benchmark:
        benchmark(files[0], args.benchmark, args)
        return

    items = []
    for f in files:
        dest = Path(args.out) if args.out else f.parent
        items.append({"name": f.name, "src": str(f), "duration": media_duration(f),
                      "wav": str(work / f"{safe_stem(f)}.wav"),
                      "part": str(work / f"{safe_stem(f)}.cues.jsonl"),
                      "srt": str(dest / f"{f.stem}.srt"), "txt": str(dest / f"{f.stem}.txt")})
    cpus = os.cpu_count() or 4
    jobs = args.jobs or (1 if args.device != "cpu" else max(1, min(len(items), cpus // 6, 3)))
    threads = args.threads or max(1, cpus // jobs)
    buckets = split_balanced(items, jobs)

    manifest = {"started": time.time(), "model": args.model,
                "files": [{k: it[k] for k in ("name", "duration", "srt", "part")} for it in items]}
    (work / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    total = sum(it["duration"] for it in items)
    print(f"[start] {len(items)} file(s), {fmt_dur(total)} of media, {len(buckets)} worker(s) x {threads} threads, "
          f"model {args.model}", flush=True)
    print(f"[info] progress: python \"{Path(__file__).with_name('progress.py')}\" \"{work}\"", flush=True)

    if len(buckets) == 1:
        worker(buckets[0], args, threads)
    else:
        procs = [mp.Process(target=worker, args=(b, args, threads)) for b in buckets]
        for p in procs: p.start()
        for p in procs: p.join()
        bad = [p.exitcode for p in procs if p.exitcode]
        if bad:
            sys.exit(f"[error] a worker failed (exit codes {bad}); re-run the same command to resume")
    done = [it for it in items if Path(it["srt"]).exists()]
    print(f"[finished] {len(done)}/{len(items)} videos have subtitles", flush=True)
    for it in done:
        print(f"  {it['srt']}")


if __name__ == "__main__":
    main()
