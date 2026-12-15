from voxiq.jd import coverage, find_skills, requirements

JD = """We need a backend developer. Requirements: Python, Django, SQL, REST APIs,
Git and Docker. Good communication and teamwork."""


def test_requirements_pulled_from_jd():
    r = requirements(JD)
    for s in ["Python", "Django", "SQL", "Git", "Docker", "Communication", "Teamwork"]:
        assert s in r


def test_coverage_splits_mentioned_and_missing():
    sents = ["I built the backend in Django with a Postgres database.", "We used GitHub for reviews."]
    c = coverage(JD, sents)
    got = {m["skill"]: m["sentence"] for m in c["mentioned"]}
    assert got["Django"] == sents[0] and got["SQL"] == sents[0] and got["Git"] == sents[1]
    missing = [m["skill"] for m in c["missing"]]
    assert "Docker" in missing and "Python" in missing and "Django" not in missing


def test_spoken_variants_match():
    assert "SQL" in find_skills("I wrote queries in sequel")
    assert "Node.js" in find_skills("backend in node js")


def test_word_boundaries():
    assert "Java" not in find_skills("I like JavaScript")
    assert "Go" not in find_skills("let's go ahead")
    assert "C++" in find_skills("a parser in C++ and")


def test_fallback_to_repeated_keywords():
    r = requirements("We value kaizen. Kaizen drives our kitchen. Kitchen robots matter.")
    assert "kaizen" in r


def test_no_jd():
    c = coverage("", ["anything"])
    assert not c["has_jd"] and c["mentioned"] == []


def test_everyday_words_are_not_skills():
    # "rest", "spring", "express", "excel", "node", "react" are also plain English
    jd = "Python, REST APIs, Spring Boot, Express, Node.js, Excel, React"
    c = coverage(jd, ["I took the rest of the spring semester to express my ideas.",
                      "I excel at teamwork and I react quickly to a node failure."])
    assert c["mentioned"] == []


def test_ambiguous_skills_still_match_when_used_as_tech():
    found = find_skills("I built a rest api with express js on node js, used react hooks and Spring Boot. I know Excel.")
    for s in ["REST APIs", "Express", "Node.js", "React", "Spring", "Excel"]:
        assert s in found
    assert {"React", "Node.js", "REST APIs"} <= set(find_skills("Requirements: React, Node, REST"))


def test_reason_says_how_many_missing_were_left_out():
    from voxiq.scoring import jd_check
    many = [{"skill": s} for s in ["SQL", "Django", "REST APIs", "Git", "Docker", "Debugging", "Communication"]]
    cov = {"has_jd": True, "requirements": many + [{"skill": "Python"}], "mentioned": [{"skill": "Python"}], "missing": many}
    assert "Debugging and 1 more." in jd_check(cov)["reason"]
    few = {"has_jd": True, "requirements": many[:2], "mentioned": [], "missing": many[:2]}
    assert jd_check(few)["reason"].endswith("Not mentioned: SQL, Django.")
