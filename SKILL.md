---
name: video-subtitler
description: Make SRT subtitle files for videos on the user's own computer (faster-whisper, nothing uploaded), with Chinese output in Traditional characters, plus a timestamped transcript; then, if wanted, analyze lecture transcripts into study notes - what the teacher stressed, exam hints, examples not in the textbook - and append them to Word handouts. Use when the user wants subtitles or captions for a video, an .srt file, a video transcribed, or a recorded lecture summarized or mined for exam points, e.g. "幫影片上字幕", "產生 srt", "轉成逐字稿", "整理老師上課重點", "add subtitles to this video".
---

# Video subtitler

Two phases: **subtitles** (local speech recognition, slow, runs in the background)
and, optionally, **analysis** (you read the transcripts and write notes). Scripts live
in `scripts/` next to this file; call them by full path. Run Python with `-I` when it
reads user-supplied files.

Reply in the user's language. Before starting, tell the user the plan in a few lines
and ask only what you cannot decide yourself (see "Ask first").

## Ask first

- Which videos or folder. Subtitles go next to each video with the same name
  (`lecture.mp4` -> `lecture.srt`) so players load them automatically; ask only if
  they want another folder (`--out`).
- Spoken language (default `zh`). Chinese is converted to Traditional (Taiwan);
  `--no-traditional` keeps it as recognized.
- Whether they also want the content analyzed (for example, exam points from a
  lecture), and whether existing handouts (Word, slides, question bank) should be used.
- Model download (~1.6 GB, once) needs their OK - it is a download from Hugging Face.

## Phase 1 - Subtitles

1. **Check the environment**: `python scripts/transcribe.py --check`.
   Needs `faster-whisper`, and ffmpeg on PATH or the `imageio-ffmpeg` package (which bundles it). If missing, point the user to
   README.md's install section; installing software is their call.
2. **Model**: default `large-v3-turbo`. With the user's OK, fetch it with
   `python scripts/download_model.py` (resumes on stalls, verifies SHA-256). Without
   this step faster-whisper downloads it itself, but that download can stall with no
   resume. `large-v3` is a little more accurate and about 2x slower.
3. **Write a prompt** for accuracy: topic plus 10-20 key terms (from slides, the video
   title or the user), in the spoken language, written in Traditional characters for
   Chinese, e.g. `--prompt "統計學上課內容，包含變異數分析、迴歸、效果量。"`.
   This fixes most mis-heard names and jargon.
4. **Estimate time first** on a long batch: `python scripts/transcribe.py <video> --benchmark 60 --prompt "..."`
   prints sample subtitles and the realtime factor. Rough CPU numbers: a 6-core laptop
   runs turbo at about 1-1.5x realtime per worker; an NVIDIA GPU (`--device cuda`) is
   many times faster. Show the user the sample so they can judge quality early.
5. **Run in the background** (it takes a long time):
   `python scripts/transcribe.py <videos or folder> --prompt "..."`
   `--jobs` defaults to about one worker per 6 CPU threads (max 3). Re-running the same
   command resumes an interrupted run; videos that already have an `.srt` are skipped
   (`--overwrite` redoes them). `--max-chars` sets the subtitle line length (default
   18 for Chinese/Japanese, 42 otherwise).
6. **Progress**: the start message prints the command, e.g.
   `python scripts/progress.py <video folder>/.subtitle-work`, for the user to run in a
   terminal (refreshes every 30 s, ETA from the last 10 minutes). Use `--once` for a
   single reading yourself. If the ETA grows, explain that speech-dense parts are
   slower, not that it went backwards.
7. **Output per video**: `<name>.srt` (subtitles) and `<name>.txt` (`[mm:ss] text`, one
   line per subtitle). The `.subtitle-work` folder only holds audio and progress
   files; offer to delete it afterwards (ask first).

8. **Subtitles in the video** (only if the user wants it):
   - `python scripts/subtitle_video.py <video> <srt> --embed` adds a switchable track in
     seconds (`<name>_soft.mp4`); players can turn it on and off, some websites ignore it.
   - `python scripts/subtitle_video.py <video> <srt> --burn [--size 24] [--position bottom|top|middle]`
     draws them onto the picture (`<name>_subtitled.mp4`); visible everywhere, cannot be
     turned off, re-encodes the video (slow). Run it in the background for long videos.

Optional: `python scripts/extract_frames.py <video> --every 30` saves a frame every 30 s
named by time (`012m30s.jpg`), useful to see the slide on screen at a given moment.

If the user would rather click than talk, the repository also has a local web app:
double-click `start-windows.bat` / `start-mac.command`, or run `python app/server.py`
(see README.md). It does subtitles and the two video options, not the analysis.

## Phase 2 - Analysis (when asked)

Read `references/analysis-guide.md` before writing notes. In short:

1. `python -I scripts/prepare_analysis.py <folder with the .txt files> --out <folder>/analysis`
   writes, per transcript, `*_by_minute.txt` (one paragraph per minute, about half the
   size) and `*_emphasis.txt` (lines with 考試/重點/記下來/exam/important...).
2. Read every `*_by_minute.txt` in full, in chunks. Do not rely on the emphasis file
   alone; it only tells you where to look harder.
3. Write notes per video with the structure in the guide: exam hints (with ★ and
   minute marks), topic-by-topic points and the speaker's own examples, and a
   comparison with the user's handouts or reference answers.
4. Mark every point with its minute, e.g. `【34–36】`, so the user can check the video.
   Fix mis-heard words from context, but do not invent content that was not said.

Output:
- New notes: write Markdown, then
  `python scripts/notes_to_docx.py notes.md out.docx --title "..."` for Word.
- Append to an existing Word handout (back it up first):
  `python scripts/notes_to_docx.py notes.md handout.docx --replace-from "老師上課重點"`.
  `--replace-from` removes a previous run's section so re-running does not duplicate it.
  Render the result (Word or LibreOffice to PDF) and look at the new pages before
  delivering.

## Tell the user at the end

- Where the `.srt` (and notes) are, and that a player picks the subtitles up when
  the file sits next to the video with the same name (VLC, PotPlayer, mpv; for YouTube,
  upload the `.srt` under Subtitles).
- That subtitles come from speech recognition: names and jargon can be wrong. The
  `.srt` is plain text and can be corrected in any editor or a subtitle editor such as
  Subtitle Edit.
- Anything not covered (a file that failed, a part with no speech).
