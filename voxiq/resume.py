"""Read a resume (PDF, DOCX or TXT) into numbered lines and pull out project names and skills."""
import io
import re
from dataclasses import dataclass, field

BULLETS = "•●▪◦-*·–"
SECTIONS = {
    "projects": ("project", "projects", "academic projects", "personal projects", "key projects"),
    "experience": ("experience", "work experience", "internship", "internships", "employment", "professional experience"),
    "skills": ("skills", "technical skills", "key skills", "tech stack", "technologies"),
    "education": ("education", "academics", "qualifications"),
    "other": ("summary", "objective", "profile", "achievements", "certifications", "awards", "interests", "languages", "about"),
}


class ResumeError(ValueError):
    pass


# Skills that contain a slash and must not be split on it.
KEEP_SLASH = {"ci/cd", "tcp/ip", "a/b testing", "pl/sql", "i/o", "ui/ux", "ux/ui", "b2b/b2c"}
MONTHS = r"(jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*"
DATE_LINE = re.compile(rf"^[\W\d]*(({MONTHS}|\d{{4}}|present|current|till date)[\s,./\-–—to]*)+$", re.I)


@dataclass
class Resume:
    lines: list  # [{"n": 1, "text": "...", "section": "projects", "heading": False, "bulleted": False}]
    projects: list = field(default_factory=list)   # [{"name": ..., "line": n}]
    skills: list = field(default_factory=list)
    experience: list = field(default_factory=list)  # internships and jobs, same shape as projects


def extract_text(data: bytes, filename: str) -> str:
    name = filename.lower()
    try:
        if name.endswith(".pdf"):
            from pypdf import PdfReader
            reader = PdfReader(io.BytesIO(data))
            return "\n".join((p.extract_text() or "") for p in reader.pages)
        if name.endswith(".docx"):
            import docx
            d = docx.Document(io.BytesIO(data))
            parts = [p.text for p in d.paragraphs]
            for t in d.tables:
                for row in t.rows:
                    parts.append(" | ".join(c.text for c in row.cells))
            return "\n".join(parts)
        if name.endswith(".txt"):
            return data.decode("utf-8", errors="replace")
    except Exception as e:
        raise ResumeError(
            f"Could not read this file as a resume ({type(e).__name__}). Export it again or upload it as .txt."
        ) from e
    raise ResumeError("Resume must be a .pdf, .docx or .txt file.")


def _heading(line: str):
    if len(line) > 40:
        return None
    key = re.sub(r"[^a-z ]", "", line.lower()).strip()
    for section, names in SECTIONS.items():
        if key in names:
            return section
    return None


def _is_bullet(text: str) -> bool:
    return text[:1] in BULLETS


def _project_name(text: str) -> str:
    name = re.split(r"\s[|–—-]\s|:\s|\(|\s{2,}", text, maxsplit=1)[0]
    return name.strip(" " + BULLETS)


def _has_separator(text: str) -> bool:
    return bool(re.search(r"\s[|–—-]\s|\||:\s|\(", text))


def _is_continuation(text: str, prev: dict | None) -> bool:
    """PDFs break long bullets into several lines. Is `text` the rest of the line before it?"""
    if prev is None or prev["heading"] or prev["section"] == "header" or _is_bullet(text) or _heading(text):
        return False
    if re.search(r"@|https?:|www\.|\.(com|in|io|org|dev)\b", text):
        return False
    if prev["text"].rstrip().endswith((".", "!", "?", ":")):
        return False
    if text[:1].islower():
        return True
    # a long line with no separator right after an unfinished bullet is a wrapped bullet, not a project title
    return prev.get("bulleted", False) and not _has_separator(text) and len(text.split()) > 6


def _split_skills(body: str) -> list:
    out = []
    for piece in re.split(r"[,;|]", body):
        piece = piece.strip(" " + BULLETS)
        out += [piece] if piece.lower() in KEEP_SLASH else [x.strip(" " + BULLETS) for x in piece.split("/")]
    return [x for x in out if 1 < len(x) <= 30]


def _entries(lines: list, section: str) -> list:
    """Title lines in a section. Projects: every short non-bullet line. Experience: only the first
    non-bullet line of each block, because a job is usually title, company, city and dates on separate lines."""
    out, in_block = [], False
    for line in lines:
        if line["section"] != section or line["heading"]:
            continue
        if line["bulleted"]:
            in_block = False
            continue
        if DATE_LINE.match(line["text"]) or len(line["text"].split()) > 14:
            continue
        if section == "experience":
            if in_block:
                continue
            in_block = True
            # "Software Intern | Acme Corp | Jun 2024" -> "Software Intern at Acme Corp"
            parts = [x.strip(" " + BULLETS) for x in re.split(r"\s[|–—-]\s|\|", line["text"])]
            parts = [x for x in parts if x and not DATE_LINE.match(x)]
            name = " at ".join(parts[:2])
        else:
            name = _project_name(line["text"])
        if 2 <= len(name) <= 60:
            out.append({"name": name, "line": line["n"]})
    return out


def parse(text: str) -> Resume:
    lines, section = [], "header"
    for raw in text.splitlines():
        t = raw.strip()
        if not t:
            continue
        h = _heading(t)
        if h:
            section = h
        prev = lines[-1] if lines else None
        if not h and _is_continuation(t, prev):
            prev["text"] = prev["text"] + " " + t
            continue
        lines.append({"n": len(lines) + 1, "text": t, "section": section, "heading": bool(h),
                      "bulleted": _is_bullet(t)})
    if len([line for line in lines if not line["heading"]]) < 3:
        raise ResumeError("I could not find enough text in this file. Scanned images are not supported (no OCR).")

    projects, experience = _entries(lines, "projects"), _entries(lines, "experience")
    skills = []
    for line in lines:
        if line["section"] == "skills" and not line["heading"]:
            skills += _split_skills(line["text"].split(":", 1)[-1])
    seen, uniq = set(), []
    for s in skills:
        if s.lower() not in seen:
            seen.add(s.lower())
            uniq.append(s)
    return Resume(lines=lines, projects=projects, skills=uniq, experience=experience)
