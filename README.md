# Video Subtitler 影片字幕工具

Make **SRT subtitles and transcripts for your videos on your own computer**, then
optionally get a video with the subtitles burned in or as a switchable track.
Nothing is uploaded; it runs locally with [faster-whisper](https://github.com/SYSTRAN/faster-whisper).
Chinese comes out in Traditional characters.

在**自己的電腦上**把影片轉成 **SRT 字幕檔和逐字稿**，還可以選擇產生「字幕燒錄在畫面上」或「可切換字幕軌」的影片。影片不會上傳到任何地方，中文自動輸出繁體。

Three ways to use it:

| | For | How |
|---|---|---|
| **Online version** 網頁版（免安裝） | Anyone with Chrome or Edge on a computer. Nothing to install. | Open **<https://hazel25580911.github.io/video-subtitler/>** |
| **Desktop app** 本機網頁工具 | Long videos, best speed and accuracy, key-term prompt. | Install Python, double-click a start file |
| **Claude skill** Claude 技能 | [Claude Code](https://claude.com/claude-code) users. Also analyzes lectures into study notes. | Ask Claude |

---

## 1. Online version 網頁版（免安裝）

打開 **<https://hazel25580911.github.io/video-subtitler/>** 就能用，不用安裝任何東西。
語音辨識在**你自己電腦的瀏覽器裡**執行，影片不會上傳到任何地方。

1. **辨識**：把影片拖進頁面，選語言和模型，按「開始產生字幕」。
2. **調整字幕**：左邊看影片、右邊直接改聽錯的字，點時間可以跳到那一句。
   - **尋找與取代**：列出所有包含某個字的句子，只取代你勾選的（有時對、有時錯的字也能放心改）。
   - **常錯字對照表**：把「每次都聽錯」的字記下來（例如「公集 → 攻擊」），以後辨識完自動修正，記在瀏覽器裡。
   - 可以調整字幕大小和位置，影片上即時看到效果。
3. **下載**：燒錄好字幕的影片（字印在畫面上，任何播放器都看得到）、SRT 字幕檔、逐字稿。

需要知道的事：

- 請用電腦上的**新版 Chrome 或 Edge**。頁面上方顯示綠色「可以用顯示卡加速」時最快；不能加速的電腦只能用輕量模型，速度慢、準確度較低。
- 第一次使用會下載語音模型（高準確度約 560 MB），之後同一個瀏覽器會記住，不用再下載。
- 網頁版沒有「專有名詞提示」，標點也比較少；很長的影片（一小時以上）可能因為記憶體不夠而失敗。這些情況請用下面的本機網頁工具。

### Online version (English)

Open the link in a recent Chrome or Edge on a computer. Recognition (Whisper via
[transformers.js](https://github.com/huggingface/transformers.js), on the graphics card
through WebGPU when available) and burning (WebCodecs via [Mediabunny](https://mediabunny.dev))
run in your browser; nothing is uploaded. Drop a video, fix misheard words next to the video
(find and replace with per-line tick boxes, a saved list of common mishearings), then download
the burned-in video, the SRT and the transcript. The first run downloads the speech model
(~560 MB with WebGPU), cached by the browser afterwards. For very long videos, a key-term prompt
or the best speed, use the desktop app below. The page lives in [`web/`](web/).

---

## 2. Desktop app 本機網頁工具

### 安裝與啟動（Windows）

1. 安裝 **Python 3.9 以上**：到 <https://www.python.org/downloads/> 下載，安裝時**勾選「Add python.exe to PATH」**。
2. 下載這個工具：在本頁按綠色的 **Code → Download ZIP**，解壓縮到任何資料夾。
3. 雙擊 **`start-windows.bat`**。
   - 第一次會自動安裝需要的套件（約 5–10 分鐘，需要網路）。
   - 完成後瀏覽器會自動打開工具頁面。之後每次雙擊都會直接打開。
   - 使用時請不要關掉黑色的視窗；關掉它就會結束工具。

**macOS**：先安裝 Python，然後雙擊 `start-mac.command`。若出現「無法打開」，請在檔案上按右鍵 → 打開。
**Linux**：執行 `./start-linux.sh`。

### 使用方式

1. 把影片拖到頁面上（可以一次多部，影片或錄音檔都可以）。
2. 選擇影片說的語言。可以在「專有名詞提示」輸入課程名稱和專有名詞，能提高準確度。
3. 選擇字幕選項：
   - **SRT 字幕檔與逐字稿**：一定會產生。
   - **燒錄字幕到影片**：字幕印在畫面上，任何地方播放都看得到，但無法關閉，需要較長時間。可以選字體大小和位置。
   - **內嵌可切換的字幕軌**：幾秒鐘完成，播放器可以開關字幕；部分網站或社群平台不會顯示。
4. 按「開始轉換」，頁面會顯示進度和剩餘時間。完成後可以下載檔案、預覽字幕，或開啟存放資料夾。
5. 轉完後也可以再按「製作有字幕的影片」補做燒錄或字幕軌。

- 第一次轉檔會先下載語音辨識模型（約 1.6 GB，只需要一次）。
- 結果存放在使用者資料夾下的 `VideoSubtitler`。
- 中途關掉工具也沒關係：重新啟動後，未完成的工作會從中斷的地方繼續。

### Quick start (English)

1. Install **Python 3.9+** from <https://www.python.org/downloads/> (Windows: tick "Add python.exe to PATH").
2. Download this repository (**Code → Download ZIP**) and unzip it.
3. Double-click `start-windows.bat` (Windows) or `start-mac.command` (macOS), or run `./start-linux.sh`.
   The first run installs everything (5–10 minutes); then your browser opens the app.
4. Drop videos in, pick the language and subtitle options, press **Start**.

The first job downloads the speech model (~1.6 GB, once). Results go to `~/VideoSubtitler`.
Unfinished jobs resume after a restart. The app only listens on `127.0.0.1`, so other
devices cannot reach it.

### How long does it take?

Speech recognition is the slow part. On a typical laptop without an NVIDIA graphics card,
expect roughly **40–60 minutes per hour of video** with the default model. A computer with
an NVIDIA GPU (and CUDA installed) is several times faster and is used automatically.
Burning subtitles re-encodes the video and adds roughly 10–60% of the video length;
adding a switchable track takes seconds.

| Model | Download | Notes |
|---|---|---|
| large-v3-turbo | 1.6 GB | Default. Fast and accurate |
| large-v3 | 3.1 GB | Most accurate, about 2× slower |
| small | 0.5 GB | Fastest, noticeably less accurate |

---

## 3. Claude skill Claude 技能

For [Claude Code](https://claude.com/claude-code) (CLI or desktop app). Besides subtitles,
Claude can read lecture transcripts and write study notes: what the teacher stressed, exam
hints, examples not in the textbook, appended to your Word handouts if you like.

```
git clone https://github.com/hazel25580911/video-subtitler ~/.claude/skills/video-subtitler
pip install -r ~/.claude/skills/video-subtitler/requirements.txt
```

Then ask Claude, for example:

- 「幫 `D:\課程\影片` 裡的影片產生 srt 字幕」
- 「幫這些上課影片上字幕，並整理老師說會考的重點，加到我的 Word 講義最後面」
- "Make English subtitles for talk.mp4 and burn them into the video."

### Scripts

The skill and the web app share the scripts in `scripts/`; you can also run them directly:

```bash
S=~/.claude/skills/video-subtitler/scripts
python $S/transcribe.py videos/ --prompt "統計學上課內容，包含變異數分析、迴歸。"   # .srt + .txt next to each video
python $S/progress.py videos/.subtitle-work                                         # progress and ETA
python $S/subtitle_video.py lecture.mp4 lecture.srt --burn                          # or --embed
python $S/download_model.py                                                         # fetch a model, resumable
python $S/prepare_analysis.py videos/ --out videos/analysis                         # for note-taking
python $S/notes_to_docx.py notes.md handout.docx --replace-from "老師上課重點"
```

| Script | What it does |
|---|---|
| `transcribe.py` | Video/audio → `<name>.srt` + `<name>.txt`. Resumable, parallel workers, `--benchmark N`, `--check` |
| `subtitle_video.py` | Burn subtitles into the picture (`--burn`) or add a switchable track (`--embed`) |
| `progress.py` | Progress per file, overall %, ETA from the last 10 minutes |
| `download_model.py` | Downloads a model with resume and SHA-256 check |
| `prepare_analysis.py` | Per-minute condensed transcript + lines where the speaker flags exam points |
| `extract_frames.py` | One frame every N seconds, named by time |
| `notes_to_docx.py` | Markdown notes → Word, new file or appended to an existing one |

---

## Why convert to Traditional Chinese? 為什麼要繁簡轉換？

Whisper has a single "Chinese" setting and does not choose a script. Its training data is
mostly Simplified Chinese, so even with a Traditional-Chinese prompt some passages come out
in Simplified. Every line is therefore converted with [OpenCC](https://github.com/BYVoid/OpenCC)
(`s2tw`, Taiwan standard), and commas and question marks become full-width.

Whisper 的語言設定只有「中文」一種，不區分繁簡；訓練資料又以簡體為主，所以即使給了繁體提示，部分段落仍會輸出簡體。因此每一行都會再用 OpenCC 轉成台灣繁體。

## Accuracy

Speech recognition still makes mistakes with names and technical terms. Typing key terms
into the prompt helps a lot. The `.srt` is plain text: fix it in any editor or a subtitle
editor such as [Subtitle Edit](https://www.nikse.dk/subtitleedit), then use "Make a
subtitled video" again.

## Privacy

Everything runs on your computer. Only subtitle recordings you are allowed to use, and do
not share other people's material without permission.

## License

MIT. Whisper models are released by OpenAI under the MIT license; the CTranslate2
conversions are hosted on Hugging Face by their respective authors. The bundled ffmpeg
(via imageio-ffmpeg) is licensed under the GPL. The online version loads, from public
CDNs and unmodified, transformers.js (Apache-2.0), Mediabunny (MPL-2.0) and opencc-js
(MIT/Apache-2.0), and the ONNX conversions of Whisper published by onnx-community on Hugging Face.
