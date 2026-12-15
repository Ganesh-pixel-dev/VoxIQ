import io
import json

from test_app import RESUME, FakeTranscriber, llm_down, llm_off

from voxiq.cli import main


def run(tmp_path, *argv, transcriber=None, ask_text=llm_down):
    out, err = io.StringIO(), io.StringIO()
    code = main(list(argv), transcriber=transcriber or FakeTranscriber(), ask_json=llm_down, ask_text=ask_text,
                llm_status=llm_off, data_dir=tmp_path / "data", out=out, err=err)
    return code, out.getvalue(), err.getvalue()


def audio(tmp_path, name="answer.wav"):
    p = tmp_path / name
    p.write_bytes(b"RIFFfake")
    return str(p)


def test_analyze_prints_a_checklist_with_evidence_and_no_score(tmp_path):
    code, out, _ = run(tmp_path, "analyze", audio(tmp_path), "--question", "Tell me about Drishti AI.", "--jd-text", "Python, Django, Docker")
    assert code == 0
    assert "no overall score" in out and "score:" not in out.lower()
    assert "- Filler words: 5 fillers [outside range]" in out
    assert "[Um,]" in out and "[kind of]" in out and "Not mentioned: Django, Docker" in out
    assert "python -m voxiq rewrite 1" in out


def test_second_answer_is_compared_with_the_first(tmp_path):
    t = FakeTranscriber()
    run(tmp_path, "analyze", audio(tmp_path), "--question", "Tell me about Drishti AI.", transcriber=t)
    code, out, _ = run(tmp_path, "analyze", audio(tmp_path), "--question", "tell me about  Drishti AI.", transcriber=t)
    assert code == 0 and "Attempt 2 at:" in out
    assert "Compared with your previous attempt (attempt 1)" in out and "- Filler count: 5 -> 0 (better)" in out


def test_analyze_json_is_the_same_data_the_web_app_gets(tmp_path):
    code, out, _ = run(tmp_path, "analyze", audio(tmp_path), "--question", "Q?", "--json")
    body = json.loads(out)
    assert code == 0 and body["attempt_number"] == 1 and body["compare"] is None
    assert [c["key"] for c in body["result"]["checks"]] == ["pace", "fillers", "star", "jd", "length"]
    assert "score" not in body["result"]


def test_mistakes_the_user_can_fix_are_explained_not_crashed(tmp_path):
    code, _, err = run(tmp_path, "analyze", str(tmp_path / "missing.wav"), "--question", "Q?")
    assert code == 2 and "No audio file" in err
    code, _, err = run(tmp_path, "analyze", audio(tmp_path, "notes.exe"), "--question", "Q?")
    assert code == 2 and "Audio must be one of" in err
    code, _, err = run(tmp_path, "analyze", audio(tmp_path), "--question", "Q?", "--jd", "a.txt", "--jd-text", "b")
    assert code == 2 and "not both" in err
    code, _, err = run(tmp_path, "rewrite", "42")
    assert code == 2 and "No attempt with id 42" in err


def test_questions_fall_back_to_labelled_templates_when_ollama_is_off(tmp_path):
    cv = tmp_path / "cv.txt"
    cv.write_bytes(RESUME)
    jd = tmp_path / "jd.txt"
    jd.write_text("We need Python and Docker", encoding="utf-8")
    code, out, _ = run(tmp_path, "questions", str(cv), "--jd", str(jd))
    assert code == 0 and "built from templates" in out
    assert "Drishti AI" in out and "Common HR questions" in out and "(template, résumé line 4" in out


def test_rewrite_needs_ollama_and_says_so(tmp_path):
    run(tmp_path, "analyze", audio(tmp_path), "--question", "Q?")
    code, _, err = run(tmp_path, "rewrite", "1")
    assert code == 2 and "Ollama" in err
    code, out, _ = run(tmp_path, "rewrite", "1", ask_text=lambda s, u: "A rewrite. [add: the result]")
    assert code == 0 and "A rewrite. [add: the result]" in out and "not your words" in out


def test_status_says_what_is_missing(tmp_path):
    code, out, _ = run(tmp_path, "status")
    assert code == 0 and "not reachable" in out and "small.en" in out
