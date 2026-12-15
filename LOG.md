# VoxIQ work log

Newest entry first. Each entry: date, what was done, test result, open items.

---

## 2026-12-14 (later) — Fixed the audit list

**Done**
- MATLAB is no longer a filler when it means the tool (contextual rule, caps, tool words around it).
- JD matching: rest, spring, express, node, excel, react, swift, rust, flask, angular only count when they look like tech.
- Résumé: PDF-wrapped lines rejoin their bullet; Experience section read (first title line per job, "Role at Company"); CI/CD, TCP/IP kept whole.
- Questions: up to two internships/jobs asked about; questions already written by the model are kept if Ollama stops part-way (UI says so).
- STAR: a sentence can count for several parts; overlapping cues count once.
- Whisper: CPU fallback when CUDA fails on the first run; any transcription error returns a readable message; prompt no longer contains "like/you know/basically/actually".
- Server: refuses unknown Host headers (DNS rebinding) and cross-site POSTs (`VOXIQ_ALLOWED_HOSTS`); SQLite access locked across threads.
- Compare: JD coverage not compared when the job description changed between attempts.
- Length now measured first word to last, like pace.
- Frontend: can't switch question while recording; recording is tied to the question it started on.
- Housekeeping: requirements split (run / gpu / dev / eval), `pyproject.toml` with ruff + pytest config, GitHub Actions CI (Ubuntu + Windows, Python 3.10 + 3.12), `_old/` removed (history at `88cd87b`), leftover TF env hack removed, FIXES.md/README/CLAUDE.md updated, Gmail PDF and own recordings git-ignored.
- Added `eval/my_voice.py` + README to measure WER and filler recall on your own voice.

**Tests:** 78 passed (was 61), `ruff check .` clean, `node --check frontend/app.js` ok. Live server smoke test: status, index, résumé questions OK; foreign Host and cross-site POST refused with 403.

**Not verified:** live Ollama question writing (Ollama was not running), real Whisper run (model not cached here), real browser recording, CI on GitHub (not pushed). Nothing committed.

**Still open:** LICENSE (your choice), accent/microphone measurement (needs your recordings), lock file.

## 2026-12-14 — Project audit, CLAUDE.md, agents

**Done**
- Read the full codebase (`voxiq/`, `frontend/`, `tests/`, docs).
- Added `CLAUDE.md`, this `LOG.md`, and three subagents in `.claude/agents/` (reviewer, tester, docs).
- Reviewed the Agensi.io outreach email (offer to list VoxIQ as a paid/free agent skill). No reply sent.

**Tests:** 61 passed (`pytest tests -q`, 3.7 s).

**Open flaws found (verified by running code unless marked "by reading")**

High
- [x] `matlab` is an "always" filler, so saying the tool MATLAB counts as a filler (`fillers_default.json`). Verified.
- [x] JD coverage false matches from common words: "rest", "spring", "express", "node", "excel", "swift", "security", "performance" (`skills.py`). "the rest of the spring semester to express my ideas" scored 3 of 4 requirements. Verified.
- [x] Résumé parser treats a wrapped PDF bullet line as a new project (e.g. "analysis and a CNN trained on 5000 images"). Verified.
- [ ] Not tested on Indian-accented English or a real microphone, which is the target user. Tool added (`eval/my_voice.py`); needs your recordings.

Medium
- [x] Experience/internship sections never produce questions; only the Projects section does (`resume.py`, `questions.py`). Verified.
- [x] Each sentence gets only one STAR label (Result > Task > Situation > Action), so "During the hackathon I wrote the parser" loses the Action. Verified.
- [x] Skills like "CI/CD" are split on "/" into "CI" and "CD". Verified.
- [x] If CUDA loads but fails on the first transcription (missing cuDNN/cuBLAS), there is no CPU fallback; user gets a bare 500 error (`transcribe.py`). By reading.
- [x] Any error other than `AudioError` during analysis returns an unexplained 500 (`app.py`). By reading.
- [x] One SQLite connection shared across FastAPI worker threads with no lock (`store.py`). By reading.
- [x] If Ollama drops mid-way through questions, the good LLM questions already written are thrown away and replaced by templates (`questions.py`). By reading.
- [x] Whisper prompt contains "like, you know, basically, actually"; it may push Whisper to write those words, inflating filler counts. Unmeasured.
- [x] Clicking "Practise" on another question while recording saves the recording under the new question (`frontend/app.js` `send`). By reading.

Low
- [ ] No LICENSE file in the repo (needed before selling or sharing).
- [x] `FIXES.md` says "no git repo, no commits", which is now false.
- [x] `requirements.txt` mixes runtime and dev deps, forces torch (~2 GB) even on CPU. (Split done; no lock file yet.)
- [x] No Host-header check: a DNS-rebinding web page could read local transcripts/recordings. Low risk for a local tool.
- [x] Length check counts silence at start/end; pace check does not (inconsistent).
- [x] Attempts are grouped by question text only, so answers with different JDs are compared together.
- [x] `config.py` still sets `USE_TF`/`USE_TORCH` for transformers, which is no longer used.
- [x] `_old/` (archived prototype + fake dataset) is still in the repo.
- [x] No CI, no linter, no `pyproject.toml`.

## 2026-12-14 (evening): UI review, AI-slop audit, redesign

**Sources for the audit.** UI checked by hand against the Impeccable rule list (pbakaus/impeccable, Apache-2.0); code checked against the code-slop skill rules (asyrafhussin/agent-skills, MIT). Running `npx impeccable detect` was blocked in this session, so its browser-only rules (overflow, contrast on the rendered page, load errors) were not run automatically.

**Backend, fixed**
- [x] Writing questions could block for up to 6 × 120 s. Now one 60 s budget for all calls (`VOXIQ_QUESTIONS_BUDGET`), each call gets only the time left, the rest become labelled templates.
- [x] An Ollama reply without `message.content` crashed `/api/questions` with a 500. Now reported as "unexpected shape" and handled like Ollama being down; timeouts say "took longer than N s".
- [x] `/api/status` contained test-only branches ("test" model names). The status check is now injected (`llm_status`).
- [x] Question sentences and the HR list were written out twice and had drifted. One copy each now.
- [x] `print()` in `transcribe.py` replaced by the `voxiq` logger; `16000` named `SAMPLE_RATE`; shared `normalise()` for question ids and JD comparison; `l` variables renamed and the E741 lint rule switched back on; the temporary-key deletion in `resume.py` removed.
- [x] Compare notes: all filler changes on one line instead of one line each.

**UI, fixed**
- [x] Redesign: cream paper + serif + monospace labels + all-caps + pills + side-stripe notices replaced by an answer-sheet look: white sheets on a cool desk, blue ink, one system sans-serif font, sentence-case labels, 6 px buttons, tinted notices without stripes, transcript on ruled lines with a red margin and fillers ringed in red pen. Light and dark checked in Edge at 1280 and 390 px, no horizontal scroll, no page errors.
- [x] Each question is now itself the button (no 11 identical "Practise" buttons); the list folds away after picking one ("Show all questions").
- [x] JD edited after writing questions: answers use the current text and a message says the questions were built from the old one.
- [x] Uploading while recording is refused; the upload button is disabled while recording.
- [x] Too-short recordings are caught in the browser; uploaded files are checked for length when the browser can read it.
- [x] Silent failures on delete and on loading attempts now show a message.
- [x] Two "Try again" buttons: now "Record another attempt" and "Ask for a rewrite again".
- [x] Recording shows "0:42 of 5:00" and warns in the last 30 seconds.
- [x] Whisper disclaimer shown once per screen; scrolling respects reduced motion; a suggested rewrite survives re-renders.
- [x] Copy: fewer "not X, Y" lines; "Every change went the right way" replaced by plain counts.

**Tests:** 86 passed (was 78), `ruff check .` clean, `node --check` ok. The UI was checked with the real app and fake Whisper/LLM (the test fakes), not with real models or a real microphone.

**Still open**
- [ ] Practice history across questions (which questions you practised, how many attempts). New feature, not started.
- [ ] `docs/screenshots/` show the old design; refresh with `tools/screenshots.py` once Whisper is downloaded.
- [ ] LICENSE, Indian-accent test, lock file (from the earlier list).

## 2026-12-14 (night): command line and agent skill

- Added `python -m voxiq` (`voxiq/cli.py`): `status`, `questions`, `analyze`, `rewrite`, `serve`, with `--json`. Plain-text output keeps the no-score rule and shows evidence; exit code 2 for problems the user can fix.
- Moved the "audio file to stored attempt" steps into `voxiq/pipeline.py`, used by the web app and the CLI, so there is one copy.
- Added `SKILL.md` (agent instructions; job-data tools only when the user asks, never send résumé or recordings out), `tools/make_skill_zip.py` (zip with SKILL.md at the root, 29 files, refuses data/.env/recordings), `LICENSE` (MIT), version 0.3.0.
- Tests: 93 passed (7 new CLI tests), ruff clean. The zip was unpacked in a clean folder and `status`, `questions` and the error path were run from there. Not run: `analyze` with the real Whisper model, `rewrite` with real Ollama, and the skill inside an actual agent.
- [x] LICENSE (MIT chosen; change it before listing if you want to keep all rights).
- [ ] Upload the zip to Agensi as a free listing and watch views/installs.

## 2026-12-15: skill tested as a buyer would

- Installed the zip into `~/.claude/skills/voxiq`, set it up by following `SKILL.md` only (fresh venv, `pip install -r requirements.txt`), pulled `qwen2.5:1.5b`. Claude Code listed the skill straight away.
- Ran with real models on this laptop (CPU, no CUDA libs): `analyze` on `samples/attempt1.wav` (6 min, mostly the Whisper download) and `attempt2.wav` (6 s, comparison correct), `questions` with Ollama (8 s, model and template questions labelled), `rewrite` (2 s).
- Fixed: the JD reason cut the missing list at 6 without saying so, now "... and 1 more". Hugging Face symlink/token warnings hidden and its telemetry off (`transcribe.py`).
- Fixed: the rewrite read the Hindi filler "matlab" as MATLAB, invented "I led a team" and wrote about "fillers". It now gets the transcript without fillers, no filler hint, and is told not to change the speaker's role. Two reruns stayed with what was said.
- Tests: 95 passed, ruff clean. Still not done: a real person's voice on a real mic, and the skill driven end to end by an agent in a fresh chat.
- [ ] "tested it on 40 photos" does not count as the JD skill "Testing" (word forms are not matched).
- [ ] Upload the zip to Agensi as a free listing and watch views/installs.
