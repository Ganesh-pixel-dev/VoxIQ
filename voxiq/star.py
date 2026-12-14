"""STAR structure: label each sentence Situation, Task, Action or Result, then say which parts are present.

I first tried a zero-shot NLI model (DistilBERT-MNLI, what the old version used). On a handful of
test sentences it called almost everything "action", including "Um, so yeah that is about it", so
I replaced it with cue phrases. Each label now comes with the cue that triggered it, which
makes it checkable. The cues are English patterns I wrote; they miss answers that don't use them.
"""
import re
from dataclasses import dataclass

PARTS = ("Situation", "Task", "Action", "Result")
EXPLAIN = {
    "Situation": "The background: where, when, what the project or team was.",
    "Task": "Your responsibility or the goal you had to reach.",
    "Action": "What you personally did.",
    "Result": "What happened because of it, ideally with something checkable.",
}

_RULES = [
    ("Result", r"\bas a result\b|\bresult(ed|ing)? in\b|\bthe (result|outcome)\b|\bended up\b|\bin the end\b|\bfinally\b|"
               r"\b(reduced|increased|improved|dropped|cut|saved|boosted|raised|lowered|doubled)\b|\bwent from\b|\bfrom \d[\w.,%]* to \d|"
               r"\d\s?%|\bpercent\b|\b(was|got|were) (selected|approved|accepted|appreciated|adopted)\b|\bwon\b|\bhelped (us|the team|them)\b"),
    ("Task", r"\bmy (job|role|task|responsibility|goal)\b|\bi (was|got) (asked|responsible|supposed|assigned|tasked|expected)\b|"
             r"\b(had|needed|have) to\b|\bthe (goal|aim|objective|target) was\b|\bi wanted to\b|\bwe needed\b|\bi decided to\b"),
    ("Situation", r"\b(last|this) (year|semester|summer|month)\b|\bin my (\w+ )?(year|semester|internship|class)\b|\bat (college|my college|university|work|my internship)\b|"
                  r"\bduring\b|\bwhen i was\b|\bback then\b|\bour (team|project|class|college)\b|\bwe were (working|building|doing)\b|"
                  r"\b(kept|was|were|used to) (crashing|failing|slow|breaking|broken|missing)\b|\bthe problem was\b|\bthe issue was\b|\bthere was a\b"),
    ("Action", r"\b(i|we) (just |then |also |first |next |personally |quickly |really )?(\w+ed|built|wrote|used|made|chose|ran|set|did|took|began|led|taught|learnt|"
               r"found|put|split|sent|got|came|gave|kept|read|drew|tried)\b"),
]
RULES = [(part, re.compile(rx, re.I)) for part, rx in _RULES]


def label_parts(sentence: str) -> list:
    """Every part a sentence shows, as [(part, cue)], in rule order (Result, Task, Situation, Action).

    One sentence can carry several parts ("During the hackathon I wrote the parser" is Situation and
    Action). A cue that overlaps a cue already taken is skipped, so "I wanted to" is Task only, not
    also Action through "wanted".
    """
    out, taken = [], []
    for part, rx in RULES:
        for m in rx.finditer(sentence):
            if any(m.start() < b and a < m.end() for a, b in taken):
                continue
            out.append((part, m.group(0).strip()))
            taken.append(m.span())
            break
    return out


def label_sentence(sentence: str):
    """Return (part, cue) for the first matching rule, or (None, '')."""
    found = label_parts(sentence)
    return found[0] if found else (None, "")


@dataclass
class Labelled:
    index: int
    text: str
    part: str | None
    cue: str
    all: list


def label_all(sentences: list) -> list:
    out = []
    for i, s in enumerate(sentences):
        found = label_parts(s)
        part, cue = found[0] if found else (None, "")
        out.append(Labelled(i, s, part, cue, found))
    return out


def summarise(sentences: list) -> dict:
    labelled = label_all(sentences)
    parts = {}
    for p in PARTS:
        ev = [(lab, cue) for lab in labelled for part, cue in lab.all if part == p]
        parts[p] = {
            "present": bool(ev),
            "explain": EXPLAIN[p],
            "sentences": [{"index": lab.index, "text": lab.text, "cue": cue} for lab, cue in ev],
        }
    missing = [p for p in PARTS if not parts[p]["present"]]
    return {
        "parts": parts,
        "missing": missing,
        "present_count": len(PARTS) - len(missing),
        "labels": [{"index": lab.index, "part": lab.part, "cue": lab.cue, "parts": [p for p, _ in lab.all]} for lab in labelled],
    }
