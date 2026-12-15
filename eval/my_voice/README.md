# Measure VoxIQ on your own voice

The WER numbers in the main README are for clean American read speech. This folder lets you check
how VoxIQ does on **your** accent, **your** microphone and **real** answers.

1. Record 5 to 10 answers on the laptop you will practise with (the app's recordings in `data/audio/` work too).
   Put them here as `name.wav` (or .m4a, .mp3, .webm).
2. For each one, write exactly what you said into `name.txt`, **including every um, uh, like, matlab, na**.
   Listen back and be strict; this is the answer key.
3. Run: `.venv/Scripts/python eval/my_voice.py`

It prints, per file and in total: word error rate, and how many of your real fillers VoxIQ found
(recall) and how many it flagged that were not fillers (false alarms). Your recordings stay in this
folder and are git-ignored.
