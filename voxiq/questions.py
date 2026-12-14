"""Interview questions grounded in the resume and the job description.

An LLM (Ollama) writes them from the numbered resume lines and must say which line each one
came from. Lines that don't exist are dropped, so a question can't cite something that isn't there.
If the LLM is down or too slow, I fall back to templates built from the project names and skills, labelled as such.
"""
import time

from . import config, llm
from . import jd as jdmod
from .resume import Resume

HR_QUESTIONS = [
    "Tell me about yourself.",
    "Why do you want this role?",
    "Tell me about a time you worked in a team and something went wrong.",
    "What is your biggest weakness, and what are you doing about it?",
    "Describe a time you had to learn something quickly.",
    "Where do you see yourself in three years?",
]

SYSTEM = (
    "You write one interview question for a student preparing for campus placements. "
    "You get a project or an internship from their resume. Ask about a decision, a measurement, a bug or a trade-off, "
    "using only details written in that text. Name the project or role. Do not ask what it is. "
    "Do not invent problems the text does not mention. "
    "Example of the style: 'You built a spam detector with Naive Bayes. How did you check it worked on emails it had not seen?' "
    'Reply as JSON: {"question": "..."}.'
)


def hr_questions() -> list:
    return [{"question": t, "source_line": 0, "source_text": "", "kind": "hr", "origin": "standard"} for t in HR_QUESTIONS]


def _role_question(name: str) -> str:
    return f"In your role as {name}, what did you personally own, and how did you know it worked?"


def _gap_question(req: str) -> str:
    return f"The role asks for {req}, which I don't see on your resume. Have you worked with it, or how would you get up to speed?"


def _line_with(resume: Resume, term: str) -> int:
    return next((line["n"] for line in resume.lines if not line["heading"] and term.lower() in line["text"].lower()), 0)


def _items(resume: Resume, limit: int = 6) -> list:
    """Projects first, but keep room for up to two internships or jobs."""
    exp = resume.experience[:2] if resume.projects else resume.experience
    return (resume.projects[:limit - len(exp)] + exp)[:limit]


def _template(item: dict, resume: Resume) -> dict:
    text = _role_question(item["name"]) if item in resume.experience else f"You list {item['name']}. How did you check that it worked?"
    return {"question": text, "source_line": item["line"], "kind": "resume", "origin": "template"}


def _fallback(resume: Resume, jd_text: str, count: int) -> list:
    qs = []
    for p in resume.projects:
        qs.append({"question": f"You list {p['name']}. What problem did it solve, and what was your part in it?", "source_line": p["line"], "kind": "resume"})
        qs.append({"question": f"What was the hardest bug or decision in {p['name']}, and how did you handle it?", "source_line": p["line"], "kind": "resume"})
    for e in resume.experience:
        qs.append({"question": _role_question(e["name"]), "source_line": e["line"], "kind": "resume"})
    for req in jdmod.requirements(jd_text)[:6]:
        line = _line_with(resume, req)
        if line:
            qs.append({"question": f"The role asks for {req}. Tell me about something you built or fixed using it.", "source_line": line, "kind": "jd"})
        else:
            qs.append({"question": _gap_question(req), "source_line": 0, "kind": "jd"})
    for s in resume.skills[:3]:
        qs.append({"question": f"You list {s} as a skill. Where have you actually used it?", "source_line": _line_with(resume, s), "kind": "resume"})
    # interleave so projects and requirements both show up in a short list
    jd_qs = [q for q in qs if q["kind"] == "jd"]
    rest = [q for q in qs if q["kind"] != "jd"]
    mixed = []
    while (jd_qs or rest) and len(mixed) < count:
        for bucket in (rest, jd_qs):
            if bucket and len(mixed) < count:
                mixed.append(bucket.pop(0))
    return mixed


def _block(resume: Resume, item: dict) -> str:
    """The item's own line plus the lines under it, up to the next project, job or heading."""
    starts = {p["line"] for p in resume.projects + resume.experience}
    out = []
    for line in resume.lines:
        if line["n"] < item["line"]:
            continue
        if line["n"] > item["line"] and (line["heading"] or line["n"] in starts):
            break
        out.append(line["text"])
    return "\n".join(out)


def _jd_gap_questions(resume: Resume, jd_text: str, limit: int = 2) -> list:
    gaps = [req for req in jdmod.requirements(jd_text) if not _line_with(resume, req)][:limit]
    return [{"question": _gap_question(req), "source_line": 0, "kind": "jd", "origin": "template"} for req in gaps]


def generate(resume: Resume, jd_text: str, count: int = 8, ask=llm.chat_json,
             budget: float | None = None, clock=time.monotonic) -> dict:
    """One LLM call per project or job, so each question can only draw on that item's own lines.
    All calls together get `budget` seconds; whatever is left after that uses templates."""
    deadline = clock() + (budget if budget is not None else config.QUESTIONS_BUDGET)
    qs, note = [], ""
    for p in _items(resume):
        left = deadline - clock()
        if not note and left < 1:
            note = "The model was too slow"
        if note:  # the model went down or ran out of time part-way: keep what it wrote, use templates for the rest
            qs.append(_template(p, resume))
            continue
        try:
            raw = ask(SYSTEM, _block(resume, p), timeout=left)
            text = raw.get("question", "").strip() if isinstance(raw, dict) else ""
        except llm.LLMUnavailable as e:
            note = str(e)
            qs.append(_template(p, resume))
            continue
        if len(text) >= 15 and text.endswith("?"):
            if p["name"].lower() not in text.lower():
                text = f"On {p['name']}: {text}"
            qs.append({"question": text, "source_line": p["line"], "kind": "resume", "origin": "llm"})
        else:
            qs.append(_template(p, resume))
    if not any(q["origin"] == "llm" for q in qs):
        qs = _fallback(resume, jd_text, count)
        for q in qs:
            q["origin"] = "template"
    else:
        qs = (qs + _jd_gap_questions(resume, jd_text))[:count]
    line_text = {line["n"]: line["text"] for line in resume.lines}
    for q in qs:
        q["source_text"] = line_text.get(q["source_line"], "")
    source = "llm" if any(q["origin"] == "llm" for q in qs) else "template"
    if source == "template" and not note:
        note = "The model did not give usable questions, so these are built from templates."
    return {"source": source, "note": note, "model": config.LLM_MODEL if source == "llm" else None,
            "questions": qs, "hr": hr_questions()}
