import pytest

from voxiq import llm
from voxiq.questions import generate
from voxiq.resume import ResumeError, extract_text, parse

RESUME = """Ganesh Bera
ganesh@example.com

PROJECTS
Drishti AI | Python, OpenCV
- Detects edited photos with error level analysis.
Mnemo - note search
- BM25 search over my own notes.

SKILLS
Languages: Python, JavaScript, C++
Tools: Git, Django

EDUCATION
BSc Computer Science
"""


def test_parse_finds_projects_skills_and_numbers_lines():
    r = parse(RESUME)
    assert [p["name"] for p in r.projects] == ["Drishti AI", "Mnemo"]
    assert r.projects[0]["line"] == 4 and r.lines[3]["text"].startswith("Drishti AI")
    assert r.skills == ["Python", "JavaScript", "C++", "Git", "Django"]


def test_txt_extract_and_bad_types():
    assert "Drishti" in extract_text(RESUME.encode(), "cv.txt")
    with pytest.raises(ResumeError):
        extract_text(b"x", "cv.exe")
    with pytest.raises(ResumeError):
        extract_text(b"not a pdf", "cv.pdf")


def test_docx_roundtrip(tmp_path):
    import docx
    d = docx.Document()
    for line in RESUME.splitlines():
        d.add_paragraph(line)
    p = tmp_path / "cv.docx"
    d.save(p)
    assert parse(extract_text(p.read_bytes(), "cv.docx")).projects[0]["name"] == "Drishti AI"


def test_too_little_text():
    with pytest.raises(ResumeError):
        parse("hello")


def test_llm_gets_one_project_at_a_time_and_source_line_is_the_projects_own():
    r = parse(RESUME)
    seen = []

    def fake(system, user, **_):
        seen.append(user)
        if user.startswith("Drishti"):
            return {"question": "You list Drishti AI. How did you measure its accuracy?"}
        return {"question": "How did you test the ranking?"}

    out = generate(r, "Python Django Docker", ask=fake)
    assert out["source"] == "llm"
    assert "Mnemo" not in seen[0] and "BM25" in seen[1] and "Detects edited photos" in seen[0]
    first, second = out["questions"][:2]
    assert first["source_line"] == 4 and first["source_text"].startswith("Drishti AI") and first["origin"] == "llm"
    assert second["question"].startswith("On Mnemo:") and second["source_line"] == 6
    gap = out["questions"][2]
    assert gap["kind"] == "jd" and "Docker" in gap["question"] and gap["origin"] == "template"
    assert len(out["hr"]) >= 5 and out["hr"][0]["kind"] == "hr"


def test_unusable_llm_answer_for_one_project_uses_a_labelled_template():
    out = generate(parse(RESUME), "", ask=lambda s, u, **_: {"oops": 1})
    assert out["source"] == "template"
    assert all(q["origin"] == "template" for q in out["questions"])


def test_fallback_templates_when_llm_down():
    def down(system, user, **_):
        raise llm.LLMUnavailable("Ollama is not reachable")

    out = generate(parse(RESUME), "We need Python and Docker", ask=down)
    assert out["source"] == "template" and "not reachable" in out["note"]
    assert all(q["origin"] == "template" for q in out["questions"])
    texts = " ".join(q["question"] for q in out["questions"])
    assert "Drishti AI" in texts and "Docker" in texts


PDF_LIKE = """Ganesh Bera
ganesh@example.com
PROJECTS
Drishti AI | Python
- Built a detector that finds edited photos using error level
analysis and a CNN trained on 5000 images
- Reached high accuracy on a held out test set that
We Collected Ourselves From Many Different Phone Cameras
Mnemo
- Note search
SKILLS
Python, CI/CD, HTML/CSS, TCP/IP
EXPERIENCE
Software Intern | Acme Corp
Bangalore, India
June 2024 - Aug 2024
- Built dashboards in React
"""


def test_wrapped_pdf_lines_join_their_bullet_and_are_not_projects():
    r = parse(PDF_LIKE)
    assert [p["name"] for p in r.projects] == ["Drishti AI", "Mnemo"]
    bullet = next(line["text"] for line in r.lines if line["text"].startswith("- Built a detector"))
    assert bullet.endswith("trained on 5000 images")
    assert r.lines[1]["text"] == "ganesh@example.com"   # header lines are not joined


def test_slash_skills_kept_together_only_when_they_are_one_skill():
    assert parse(PDF_LIKE).skills == ["Python", "CI/CD", "HTML", "CSS", "TCP/IP"]


def test_experience_entries_are_read_and_asked_about():
    r = parse(PDF_LIKE)
    assert [e["name"] for e in r.experience] == ["Software Intern at Acme Corp"]
    seen = []

    def fake(system, user, **_):
        seen.append(user)
        return {"question": "What did the dashboards measure?"}

    out = generate(r, "", ask=fake)
    assert any("Built dashboards" in u for u in seen)
    assert any(q["question"].startswith("On Software Intern at Acme Corp:") for q in out["questions"])


def test_llm_questions_are_kept_when_the_model_stops_part_way():
    calls = []

    def flaky(system, user, **_):
        calls.append(user)
        if len(calls) > 1:
            raise llm.LLMUnavailable("Ollama is not reachable")
        return {"question": "You list Drishti AI. How did you measure its accuracy?"}

    out = generate(parse(RESUME), "", ask=flaky)
    assert out["source"] == "llm" and "not reachable" in out["note"]
    assert out["questions"][0]["origin"] == "llm"
    assert out["questions"][1]["origin"] == "template" and "Mnemo" in out["questions"][1]["question"]
    assert len(calls) == 2   # stops calling a model that is down


def test_question_writing_stops_calling_a_slow_model_after_the_budget():
    now = [0.0]
    timeouts = []

    def slow(system, user, timeout):
        timeouts.append(round(timeout))
        now[0] += 25   # each answer takes 25 s
        return {"question": "How did you measure how well it worked?"}

    out = generate(parse(PDF_LIKE), "", ask=slow, budget=60, clock=lambda: now[0])
    assert timeouts == [60, 35, 10]   # each call only gets the time that is left
    origins = [q["origin"] for q in out["questions"] if q["kind"] == "resume"]
    assert origins == ["llm", "llm", "llm"] and out["source"] == "llm" and not out["note"]


def test_budget_runs_out_mid_way_and_the_rest_are_labelled_templates():
    now = [0.0]

    def slow(system, user, timeout):
        now[0] += 40
        return {"question": "How did you measure how well it worked?"}

    out = generate(parse(PDF_LIKE), "", ask=slow, budget=60, clock=lambda: now[0])
    resume_qs = [q for q in out["questions"] if q["kind"] == "resume"]
    assert [q["origin"] for q in resume_qs] == ["llm", "llm", "template"]
    assert "too slow" in out["note"]
