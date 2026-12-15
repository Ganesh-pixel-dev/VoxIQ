# VoxIQ — instructions for Claude

Local interview-practice tool. The user uploads a résumé, optionally pastes a job description (JD), answers questions **out loud**, and gets a checklist (pace, fillers, STAR, JD coverage, length) with evidence. A second attempt at the same question is compared to the first. Everything runs on the user's machine. Target users: Indian students preparing for campus placements.

## Hard product rules (do not break)

- **No overall score, grade or "readiness" number.** Ever. Each check shows status, reason, threshold and evidence. The old random-forest score was removed on purpose (see `FIXES.md`; old code in git history at `88cd87b`).
- **Nothing leaves the machine.** No cloud APIs, no telemetry, no CDNs in the frontend. LLM = local Ollama, speech = local faster-whisper.
- **Honest claims only.** Do not state accuracy you have not measured. Thresholds are labelled "my choice from coaching advice". LLM output is labelled as a suggestion/template.
- **Frontend inserts text with `textContent` / the `h()` helper only** — never `innerHTML` (résumés and transcripts are untrusted).
- Dependencies must be MIT/BSD/Apache. No GPL/AGPL.

## Stack and layout

- Python 3.10+, FastAPI + uvicorn, SQLite, faster-whisper (`small.en`), Ollama (`qwen2.5:1.5b`), pypdf, python-docx.
- Requirements: `requirements.txt` (run), `-gpu` (adds torch for CUDA on Windows), `-dev` (pytest, ruff), `-eval` (WER, screenshots). Tool config in `pyproject.toml`; CI in `.github/workflows/tests.yml`.
- The server only answers to hosts in `VOXIQ_ALLOWED_HOSTS` and refuses cross-site POSTs (middleware in `app.py`). Keep that.
- Frontend: plain HTML/CSS/JS in `frontend/` (no build step, no framework). Design: an answer sheet (white sheet, blue ink, ruled transcript with a red margin, fillers ringed in red), one system sans-serif font, no monospace labels, no all-caps, no pills or side stripes. Keep it that way; see the slop audit in `LOG.md`.
- `voxiq/app.py` — routes; heavy parts (transcriber, LLM) are **injected** so tests use fakes.
- `voxiq/pipeline.py` — one answer from audio file to stored attempt; used by both `app.py` and `cli.py`. Change the flow there, not in each caller.
- `voxiq/cli.py` (`python -m voxiq ...`) — command line for terminals and AI agents. `SKILL.md` is the agent instructions; `tools/make_skill_zip.py` builds the Agensi zip into `dist/` (git-ignored). Keep `SKILL.md` in step with the CLI, and keep its "no overall score" and "job data tools only when asked" rules.
- Analysis pipeline: `transcribe.py` → `fillers.py` → `scoring.py` (sentences, 5 checks) using `star.py`, `jd.py` + `skills.py` → `compare.py`.
- LLM features: `questions.py` (one call per project, source line set by code), `suggest.py` (rewrite + follow-up), `llm.py` (Ollama client).
- Storage: `store.py` → `data/voxiq.db` + `data/audio/<id>.wav` (git-ignored).
- Config: `config.py`, all env vars in `.env.example`. Thresholds live in `config.py`.
- `eval/` WER scripts, `tools/screenshots.py` Playwright screenshots, `eval/my_voice.py` accuracy on your own recordings, `samples/` synthetic TTS answers.

## Commands (Windows, from repo root)

```bash
.venv/Scripts/python main.py                 # app at http://127.0.0.1:8000
.venv/Scripts/python -m pytest tests -q      # 93 tests, no models needed, ~3 s
.venv/Scripts/python -m ruff check .         # lint, must pass (CI runs both)
ollama pull qwen2.5:1.5b                     # needed for LLM questions/rewrites
```

CPU-only machine: `VOXIQ_WHISPER_DEVICE=cpu`.

## How to work here

- Run tests and `ruff check .` before and after every change. New logic in `fillers`, `star`, `jd`, `resume`, `compare` gets a test with a real example sentence, including a **non-match** case (false positives matter as much as misses).
- Never load Whisper or call Ollama in tests — use the fakes in `tests/test_app.py`.
- Keep files small and plain. No new frameworks, no new heavy dependencies without asking.
- If a change alters behaviour a user sees, update `README.md` (checks table / Limits) in the same change.
- Do not commit or push unless the user asks. Branch off `main` first.
- Known open flaws are tracked in `LOG.md` — check it before starting, and tick items off there when fixed.

## Team (roles and thinking level)

This is a solo project of ~1,500 lines, so the "team" is a set of hats, plus three subagents in `.claude/agents/` for the jobs worth handing off. Main session does the building.

| Role | Who | Model / effort | When |
|---|---|---|---|
| Lead / builder | main Claude session | default model, medium effort; high for design changes | all feature work and fixes |
| Reviewer | `voxiq-reviewer` agent | Opus, high | before any commit touching `voxiq/` or `frontend/app.js` |
| QA / tester | `voxiq-tester` agent | Sonnet, medium | after changes: runs tests, probes edge cases with real sentences |
| Docs & honesty keeper | `voxiq-docs` agent | Sonnet, low | after a feature lands: keeps README, FIXES.md and LOG.md truthful |

Thinking guidance: use high effort for anything touching scoring rules, STAR/filler heuristics, or privacy/security; low effort for copy, CSS and docs.

## Session log

At the end of each working session, append a dated entry to `LOG.md`: what changed, tests result, what is still open.
