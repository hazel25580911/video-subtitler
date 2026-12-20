# Analysis guide: from transcript to study notes

Input: the `<name>.txt` transcripts that `transcribe.py` writes next to each video
(one `[mm:ss] text` line per subtitle), condensed by `prepare_analysis.py`.

The goal is notes a student can study from in an evening: what the teacher said
matters, how they explained it, and how that changes the answers the student would
write. Accuracy beats coverage - every claim must trace to a minute in the transcript.

## 1. Read the whole transcript

- Use the `*_by_minute.txt` files: one line per minute, `[34] ...`. Read them all, in
  chunks of about 15-20 minutes, and take working notes as you go (topic, minute,
  example, emphasis). Long lectures do not fit in one read; keep a running notes file
  per lecture so nothing is lost between chunks.
- `*_emphasis.txt` lists lines with flag words (考試, 會考, 期末, 重點, 記下來, 寫下來,
  打星, 圈起來, 課本沒有, exam, important, remember...). Use it to make sure you saw
  every flagged spot, not as a substitute for reading.
- If the user has slides or a textbook outline, skim it first so you can name each
  section the teacher is on and spot what is extra.
- When a passage is unclear, look at the frame for that minute
  (`extract_frames.py`) - the slide often settles it.

## 2. What to capture

| Kind | Examples of cues | How to write it |
|---|---|---|
| Exam hints | "這題一定會考", "期末考應該會考到", "我常常考", "題庫裡有", "上次考過" | ★ + minute + the teacher's words, quoted short |
| Explicit instructions | "寫下來", "圈起來", "打星星", "畫底線", "拍照" | ★, state exactly what to write down |
| Things NOT tested | "不會考", "了解就好" | list them plainly; students care |
| Teacher's own examples | stories, local cases, students' past projects | keep the example concrete, it is what helps recall |
| Corrections to the book | "課本沒講清楚", "作者沒寫", "跟課本不一樣" | flag clearly, the teacher's version wins on their exam |
| Definitions in the teacher's words | "我的定義是...", mnemonics ("三句話") | quote or paraphrase closely |
| Comparisons / distinctions | "A 不等於 B", "最容易搞混" | a two-column table works well |
| Skipped content | "這次不講", "自己看" | note it so the student knows to self-study |

Skip greetings, logistics, jokes and repetition unless they carry content.

## 3. Structure per lecture (or per chapter)

```
# 老師上課重點補充（上課影片整理）
> 資料來源：<video files, length>. 【】= minute in the video; (2) = second video. ★ = teacher flagged for the exam.

## （一）老師提示的考試重點
- ★【19】... (most important section: every exam hint in one place)

## （二）<topic> : 老師的說明與例子
- point【minute】
| table | for | comparisons |

## （…）<more topics in lecture order>

## （最後）與參考答案對照：需要注意的地方
- 第 n 題：what to add or change, based on the teacher.
```

Rules:
- Minute marks on every bullet: `【34】` or a range `【34–36】`. With two videos for one
  chapter, prefix the second: `(2)【5】`.
- Keep the teacher's distinctive phrases short and in quotes ("那可不一定").
- Fix speech-recognition errors from context (e.g. 變相 -> 變項, 外照度 -> 外效度), but
  never fill gaps with textbook content the teacher did not say. If you add textbook
  context, label it.
- Bullets of one to three sentences. Tables for anything with 3+ parallel items.
- Write in the user's language and the course's terminology (match the handout's
  translations of terms).

## 4. Compare with the user's materials

If the user has reference answers, a question bank or summary notes:
- For each question, say whether the teacher's explanation agrees, adds something, or
  differs. Name the question number.
- Where the teacher's definition differs from the handout, say which one to use on the
  teacher's exam (the teacher's) and why.
- Point out handout questions the teacher's examples answer directly.

## 5. Check before delivering

- Every ★ item has a minute mark and comes from the transcript.
- Numbers, names and study examples are spelled consistently.
- If appended to Word, render it and look at the new pages.
