"""Command line for VoxIQ, so an AI agent (or you, in a terminal) can use it without the web page.

    python -m voxiq status
    python -m voxiq questions resume.pdf --jd job.txt
    python -m voxiq analyze answer.m4a --question "Tell me about Drishti AI." --jd job.txt
    python -m voxiq rewrite 7
    python -m voxiq serve

Same rules as the web app: everything runs on this computer, and there is no overall score.
Add --json to questions, analyze or rewrite for machine-readable output.
"""
import argparse
import json
import sys
from pathlib import Path

from . import config, llm, questions, suggest
from .fillers import load_config
from .pipeline import AUDIO_TYPES, run_attempt
from .resume import ResumeError, extract_text, parse
from .store import Store
from .transcribe import AudioError

STATUS_LABEL = {"met": "within range", "close": "close", "miss": "outside range", "skipped": "not checked"}


class UserError(Exception):
    """Something the person can fix: a missing file, a wrong format, a model that is not running."""


def _jd(args) -> str:
    if args.jd and args.jd_text:
        raise UserError("Give the job description as --jd FILE or --jd-text TEXT, not both.")
    if args.jd:
        p = Path(args.jd)
        if not p.is_file():
            raise UserError(f"No job description file at {p}.")
        try:
            text = extract_text(p.read_bytes(), p.name) if p.suffix.lower() in (".pdf", ".docx") else p.read_text(encoding="utf-8", errors="replace")
        except ResumeError as e:
            raise UserError(f"Could not read the job description file {p.name}. Save it as .txt and try again.") from e
    else:
        text = args.jd_text or ""
    if len(text) > config.MAX_JD_CHARS:
        raise UserError(f"The job description is longer than {config.MAX_JD_CHARS} characters.")
    return text


def _clock(seconds: float) -> str:
    s = int(seconds)
    return f"{s // 60}:{s % 60:02d}"


# ---- text output -------------------------------------------------------------------------------

def _questions_text(out: dict) -> list:
    lines = []
    if out["source"] == "llm":
        lines.append(f"Résumé questions written by {out['model']} on this computer. Skip any that miss the point.")
        if out["note"]:
            lines.append(f"The model stopped part-way ({out['note']}), so some are built from templates.")
    elif out["source"] == "template":
        lines.append(f"Résumé questions are built from templates ({out['note']}).")
    groups = [("From your résumé", [q for q in out["questions"] if q["kind"] == "resume"]),
              ("From the job description", [q for q in out["questions"] if q["kind"] == "jd"]),
              ("Common HR questions", out["hr"])]
    n = 0
    for title, qs in groups:
        if not qs:
            continue
        lines += ["", title]
        for q in qs:
            n += 1
            lines.append(f"  {n}. {q['question']}")
            origin = {"llm": "written by the model", "template": "template"}.get(q["origin"])
            where = f'résumé line {q["source_line"]}: "{q["source_text"]}"' if q["source_text"] else ""
            meta = ", ".join(x for x in (origin, where) if x)
            if meta:
                lines.append(f"     ({meta})")
    return lines


def _evidence(c: dict) -> list:
    ev = c["evidence"]
    if c["key"] == "fillers":
        return [f'{_clock(i["start"])}  "{i["label"]}" in "{i["context"]}"' for i in ev["items"]]
    if c["key"] == "star":
        out = []
        for name, p in ev["parts"].items():
            if p["present"]:
                out += [f'{name}: "{s["text"]}" (matched "{s["cue"]}")' for s in p["sentences"]]
            else:
                out.append(f"{name}: missing. {p['explain']}")
        return out
    if c["key"] == "jd" and ev.get("has_jd"):
        out = [f'Mentioned {m["skill"]}: "{m["sentence"]}"' for m in ev["mentioned"]]
        if ev["missing"]:
            out.append("Not mentioned: " + ", ".join(m["skill"] for m in ev["missing"]))
        return out
    return []


def _attempt_text(a: dict) -> list:
    r = a["result"]
    lines = [f"Attempt {a['attempt_number']} at: {a['question']}", f"Recording: {r['duration']} seconds", "",
             "Checklist (no overall score; each line says what was measured and the range used)"]
    for c in r["checks"]:
        value = f": {c['value']} {c['unit']}".rstrip() if c["value"] is not None else ""
        lines.append(f"- {c['title']}{value} [{STATUS_LABEL[c['status']]}]")
        lines.append(f"    {c['reason']}")
        lines.append(f"    How it is checked: {c['threshold']}")
        lines += [f"    {e}" for e in _evidence(c)]
    cmp = a.get("compare")
    if cmp:
        lines += ["", f"Compared with your previous attempt (attempt {a['attempt_number'] - 1})"]
        for row in cmp["rows"]:
            change = {"better": "better", "worse": "worse", "same": "no change"}[row["verdict"]]
            lines.append(f"- {row['label']}: {row['before']} -> {row['after']} ({change})")
        lines += [f"  {n}" for n in cmp["notes"]]
    marked, run = [], []
    for w in r["words"] + [{"t": "", "f": False}]:   # sentinel flushes a filler at the very end
        if w.get("f"):
            run.append(w["t"])
            continue
        if run:
            marked.append("[" + " ".join(run) + "]")
            run = []
        if w["t"]:
            marked.append(w["t"])
    lines += ["", "Transcript (fillers in [brackets]; Whisper can differ from what was said and sometimes drops an \"um\")",
              "  " + " ".join(marked), "",
              f"Attempt id {a['id']}. For a suggested rewrite: python -m voxiq rewrite {a['id']}"]
    return lines


def _rewrite_text(r: dict) -> list:
    lines = [f"Weakest spot: {r['weakest']}", "", r["suggestion"], "", r["label"]]
    if r.get("follow_up"):
        lines += ["", f"A follow-up an interviewer might ask: {r['follow_up']}"]
    return lines


# ---- commands ----------------------------------------------------------------------------------

def _status(args, deps) -> dict:
    s = deps["llm_status"]()
    return {"lines": [
        f"Speech model: {config.WHISPER_MODEL} (device setting: {config.WHISPER_DEVICE}; downloads about 500 MB on first use)",
        f"Question model: {s['model']} " + ("ready" if s["up"] and s["model_ready"]
                                             else f"not pulled, run: ollama pull {s['model']}" if s["up"]
                                             else "not reachable; questions will come from templates and rewrites will not work"),
        f"Data folder: {deps['data_dir']}",
    ], "json": {"llm": s, "whisper_model": config.WHISPER_MODEL, "data_dir": str(deps["data_dir"])}}


def _questions(args, deps) -> dict:
    p = Path(args.resume)
    if not p.is_file():
        raise UserError(f"No résumé file at {p}.")
    if p.stat().st_size > config.MAX_RESUME_MB * 1024 * 1024:
        raise UserError(f"The résumé is larger than {config.MAX_RESUME_MB} MB.")
    try:
        parsed = parse(extract_text(p.read_bytes(), p.name))
    except ResumeError as e:
        raise UserError(str(e)) from e
    out = questions.generate(parsed, _jd(args), ask=deps["ask_json"])
    return {"lines": _questions_text(out), "json": out}


def _analyze(args, deps) -> dict:
    p = Path(args.audio)
    question = (args.question or "").strip()
    if not question or len(question) > 500:
        raise UserError("Give the question that was answered with --question (up to 500 characters).")
    if not p.is_file():
        raise UserError(f"No audio file at {p}.")
    if p.suffix.lower() not in AUDIO_TYPES:
        raise UserError("Audio must be one of: " + ", ".join(sorted(AUDIO_TYPES)) + ".")
    if p.stat().st_size > config.MAX_AUDIO_MB * 1024 * 1024:
        raise UserError(f"The audio file is larger than {config.MAX_AUDIO_MB} MB.")
    jd_text = _jd(args)
    try:
        attempt = run_attempt(p, question, jd_text, deps["transcriber"](), deps["store"](), load_config(config.FILLERS_FILE))
    except AudioError as e:
        raise UserError(str(e)) from e
    return {"lines": _attempt_text(attempt), "json": attempt}


def _rewrite(args, deps) -> dict:
    a = deps["store"]().get(args.attempt_id)
    if not a:
        raise UserError(f"No attempt with id {args.attempt_id}.")
    try:
        r = suggest.rewrite(a["question"], a["result"], ask=deps["ask_text"])
    except llm.LLMUnavailable as e:
        raise UserError(str(e)) from e
    return {"lines": _rewrite_text(r), "json": r}


def _serve(args, deps) -> dict:
    import uvicorn

    from .app import create_app
    print(f"VoxIQ is running at http://127.0.0.1:{args.port} (record with the microphone there). Press Ctrl+C to stop.")
    uvicorn.run(create_app(data_dir=deps["data_dir"]), host="127.0.0.1", port=args.port, log_level="warning")
    return {"lines": [], "json": {}}


def _parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="python -m voxiq", description="Practise interview answers out loud, on this computer.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status", help="check that the speech and question models are set up")

    def jd_args(p):
        p.add_argument("--jd", metavar="FILE", help="job description as a .txt, .pdf or .docx file")
        p.add_argument("--jd-text", metavar="TEXT", help="job description as text")

    q = sub.add_parser("questions", help="write interview questions from a résumé")
    q.add_argument("resume", help="résumé as .pdf, .docx or .txt")
    jd_args(q)
    a = sub.add_parser("analyze", help="check a recorded answer and compare it with the previous attempt")
    a.add_argument("audio", help="recording (" + ", ".join(sorted(AUDIO_TYPES)) + ")")
    a.add_argument("--question", required=True, help="the question that was answered")
    jd_args(a)
    r = sub.add_parser("rewrite", help="suggest a rewrite of an analysed answer (needs Ollama)")
    r.add_argument("attempt_id", type=int)
    s = sub.add_parser("serve", help="open the web page, which can record from the microphone")
    s.add_argument("--port", type=int, default=8000)
    for p in (q, a, r):
        p.add_argument("--json", action="store_true", help="print JSON instead of text")
    return ap


COMMANDS = {"status": _status, "questions": _questions, "analyze": _analyze, "rewrite": _rewrite, "serve": _serve}


def main(argv=None, *, transcriber=None, ask_json=None, ask_text=None, llm_status=None, data_dir=None, out=None, err=None) -> int:
    out, err = out or sys.stdout, err or sys.stderr
    for stream in (out, err):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")   # Windows pipes default to cp1252, which garbles "résumé"
    args = _parser().parse_args(argv)
    data_dir = Path(data_dir or config.DATA_DIR)
    store = []

    def get_store():
        if not store:
            store.append(Store(data_dir))
        return store[0]

    def get_transcriber():
        if transcriber is not None:
            return transcriber
        from .transcribe import Transcriber
        return Transcriber()

    deps = {"ask_json": ask_json or llm.chat_json, "ask_text": ask_text or llm.chat, "llm_status": llm_status or llm.available,
            "transcriber": get_transcriber, "store": get_store, "data_dir": data_dir}
    try:
        res = COMMANDS[args.cmd](args, deps)
    except UserError as e:
        print(f"voxiq: {e}", file=err)
        return 2
    if getattr(args, "json", False):
        print(json.dumps(res["json"], ensure_ascii=False, indent=2), file=out)
    else:
        print("\n".join(res["lines"]), file=out)
    return 0
