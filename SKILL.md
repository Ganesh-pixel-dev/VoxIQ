---
name: voxiq
description: Interview practice by voice, run entirely on the user's computer. Writes interview questions from the user's résumé (and an optional job description), then checks a recorded spoken answer for pace, filler words, STAR structure, job-description coverage and length, with the evidence for each, and compares it with the previous attempt at the same question. Use when the user wants to practise for an interview, get feedback on a recorded answer, or see whether a second attempt improved. Needs Python 3.10+; Ollama is optional.
---

# VoxIQ: interview practice by voice

VoxIQ turns a résumé into interview questions and gives feedback on spoken answers. Speech-to-text (faster-whisper) and question writing (Ollama) run on this computer. Nothing the user says or uploads leaves the machine.

Run every command from the folder that contains this file.

## Setup (once)

1. Check Python: `python --version` must be 3.10 or newer.
2. Create the environment and install:
   - Windows: `python -m venv .venv` then `.venv\Scripts\python -m pip install -r requirements.txt`
   - macOS / Linux: `python3 -m venv .venv` then `.venv/bin/python -m pip install -r requirements.txt`
3. Optional, for questions written by a model and for rewrites: install Ollama from https://ollama.com, then run `ollama pull qwen2.5:1.5b`. Without it, questions come from templates and are labelled that way.
4. Run `python -m voxiq status` (with the venv's python) and tell the user what is missing, if anything.

Below, `python` means the venv's python: `.venv\Scripts\python` on Windows, `.venv/bin/python` elsewhere.

The first `analyze` downloads the Whisper `small.en` model (about 500 MB) and is slow once. Tell the user before running it. With an NVIDIA GPU on Windows, `pip install -r requirements-gpu.txt` makes it faster; on a machine without a GPU set `VOXIQ_WHISPER_DEVICE=cpu`.

## Workflow

1. **Questions.** Ask for the résumé path (PDF, DOCX or TXT) and, if they have one, the job description. Save a pasted job description to `job.txt`.
   `python -m voxiq questions resume.pdf --jd job.txt`
   Show the questions and let the user pick one. Each question says whether the model or a template wrote it.

2. **Record.** You cannot record the microphone yourself. Offer two ways:
   - The user records on their phone or with a voice recorder app and gives you the file path (wav, mp3, m4a, ogg, webm, flac).
   - Or start the web page with `python -m voxiq serve` (run it in the background), and the user records at http://127.0.0.1:8000. It shows the same feedback there.
   Answers must be 5 seconds to 5 minutes. One to two minutes is the aim.

3. **Feedback.**
   `python -m voxiq analyze answer.m4a --question "<the exact question>" --jd job.txt`
   Use the exact same question text each time: attempts at the same question are compared automatically.

4. **Rewrite (needs Ollama).**
   `python -m voxiq rewrite <attempt id>` (the id is printed at the end of `analyze`).

5. **Try again.** The user records the same question again and you run `analyze` again. The output then includes a comparison with the previous attempt.

Add `--json` to `questions`, `analyze` or `rewrite` if you need the raw data. Exit code 2 means a problem the user can fix; the message says what it is.

## How to present the results

- **There is no overall score.** Do not make one up, average the checks, give a percentage or a "readiness" rating. Report each check with its status, its reason and the evidence lines.
- Say that the ranges (for example 120 to 160 words per minute) are the VoxIQ author's choices from common coaching advice, not measured standards.
- The transcript comes from Whisper. It can differ from what was said and sometimes leaves out an "um", so the filler count can be a little low.
- A rewrite is a suggestion written by a small local model. Tell the user to keep what is true and say it in their own words. Never present it as their answer.
- Lead with the one or two things that would most improve the next attempt, using the evidence (for example the sentence that is missing a Result).

## Job data tools (optional)

If you have job-listing tools available (for example Indeed or Google Jobs through Agensi), use them **only when the user asks you to find a job post**. These calls leave the computer and may cost money: say so and get a yes first. Save the job description text to a file and pass it with `--jd`.

Never send the résumé, recordings, transcripts or feedback to any outside tool or service.

## Troubleshooting

- `Ollama is not reachable`: start it with `ollama serve`, or carry on with template questions.
- Errors that mention CUDA, cuBLAS or cuDNN: run with `VOXIQ_WHISPER_DEVICE=cpu`.
- `I could not hear any speech`: check the recording plays and the microphone was not muted.
- Results are stored in `data/` next to this file (`VOXIQ_DATA_DIR` changes that). Deleting the folder removes all attempts.
