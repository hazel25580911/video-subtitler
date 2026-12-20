# video-subtitler

A Claude skill that makes **SRT subtitles for your videos on your own computer**, with
Chinese in Traditional characters, and can then turn lecture recordings into **study
notes**: what the teacher stressed, exam hints, examples that are not in the textbook.

在**自己的電腦上**幫影片產生 **SRT 字幕檔**（中文自動轉為繁體），還可以把上課影片整理成**讀書筆記**：老師強調的重點、考試提示、課本以外的例子，也能直接加到你的 Word 講義最後面。

- Runs locally with [faster-whisper](https://github.com/SYSTRAN/faster-whisper). Your videos are never uploaded; the only download is the speech model, once.
- Subtitle lines are kept short and end at punctuation where possible, with word-level timing.
- The `.srt` is saved next to the video with the same name, so VLC, PotPlayer and mpv load it automatically.
- Resumable: stop it anytime, run the same command again, it continues.
- Progress screen with an ETA.

## What it produces

`lecture.srt`

```
12
00:12:05,320 --> 00:12:07,900
我們來看迴歸分析的第二個假設

13
00:12:08,040 --> 00:12:10,610
殘差要是常態分配
```

`lecture.txt` (for reading and analysis)

```
[12:05] 我們來看迴歸分析的第二個假設
[12:08] 殘差要是常態分配
```

Optional study notes:

```
## （一）老師提示的考試重點
- ★【12】迴歸的殘差常態假設：老師說「期末考很常出」，要寫下來。
- ★【27–29】老師補充課本沒有的例子：用房價預測說明多元共線性。
```

### Why convert to Traditional Chinese?

Whisper has a single "Chinese" setting and does not choose a script. Its training data is
mostly Simplified Chinese, so even with a Traditional-Chinese prompt some passages come out
in Simplified. The skill therefore converts every line with
[OpenCC](https://github.com/BYVoid/OpenCC) (`s2tw`, Taiwan standard) and switches commas
and question marks to full-width. Use `--no-traditional` to keep the text as recognized.

## Install

1. **Python 3.9+** and **ffmpeg** (with ffprobe) on your PATH.
   - Windows: `winget install Gyan.FFmpeg`
   - macOS: `brew install ffmpeg`
   - Linux: `sudo apt install ffmpeg`
2. Python packages:
   ```
   pip install -r requirements.txt
   ```
3. Put this folder in your skills folder:
   - Claude Code (all projects): `~/.claude/skills/video-subtitler/`
   - Claude Code (one project): `<project>/.claude/skills/video-subtitler/`
   ```
   git clone https://github.com/hazel25580911/video-subtitler ~/.claude/skills/video-subtitler
   ```
   The scripts need to run on your own machine, so Claude Code (CLI or desktop app) is the best fit.
4. Check: `python ~/.claude/skills/video-subtitler/scripts/transcribe.py --check`

## Use with Claude

Just ask, for example:

- 「幫 `D:\課程\影片` 裡的影片產生 srt 字幕」
- 「幫這些上課影片上字幕，並整理老師說會考的重點，加到我的 Word 講義最後面」
- "Make English subtitles for talk.mp4."

Claude checks your setup, asks before downloading the model (~1.6 GB), estimates the time,
runs the job in the background, and tells you where the subtitles are.

## Use the scripts directly

```bash
S=~/.claude/skills/video-subtitler/scripts

python $S/download_model.py                          # large-v3-turbo, ~1.6 GB, resumable
python $S/transcribe.py lecture.mp4 --benchmark 60   # sample subtitles + speed estimate
python $S/transcribe.py videos/ --prompt "統計學上課內容，包含變異數分析、迴歸。"
python $S/progress.py videos/.subtitle-work          # live progress and ETA (another terminal)
python $S/prepare_analysis.py videos/ --out videos/analysis
python $S/extract_frames.py lecture.mp4 --every 30
python $S/notes_to_docx.py notes.md handout.docx --replace-from "老師上課重點"
```

| Script | What it does |
|---|---|
| `transcribe.py` | Video/audio → `<name>.srt` + `<name>.txt`. Options: `--out`, `--model`, `--language`, `--prompt`, `--max-chars`, `--jobs`, `--device cuda`, `--overwrite`, `--no-traditional`, `--check`, `--benchmark N` |
| `progress.py` | Progress per file, overall %, ETA from the last 10 minutes |
| `download_model.py` | Downloads a model with resume and SHA-256 check (`--list` for choices) |
| `prepare_analysis.py` | Per-minute condensed text + lines where the speaker flags exam points |
| `extract_frames.py` | One frame every N seconds, named by time, to see the slide at a moment |
| `notes_to_docx.py` | Markdown notes → Word, new file or appended to an existing one |

## Speed and accuracy

- `large-v3-turbo` (default) is about twice as fast as `large-v3` with similar accuracy.
- On a 6-core laptop CPU, expect very roughly 1–1.5× realtime per worker; several workers
  run in parallel. An NVIDIA GPU (`--device cuda`, needs CUDA libraries) is much faster.
- A `--prompt` with the topic and key terms noticeably reduces mis-heard jargon.
- Speech recognition still makes mistakes with names and technical terms. The `.srt` is
  plain text; fix it in any editor or in a subtitle editor such as Subtitle Edit.

## Privacy

Everything runs on your machine. Subtitles, transcripts and notes stay in the folders you
choose. Only subtitle or transcribe recordings you are allowed to, and do not share someone
else's material without permission.

## License

MIT. Whisper models are released by OpenAI under the MIT license; the CTranslate2
conversions are hosted on Hugging Face by their respective authors.
