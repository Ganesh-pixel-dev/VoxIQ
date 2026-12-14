"""Word error rate and filler accuracy on your own recordings in eval/my_voice/ (see the README there).

Fillers are compared by label counts (how many "um", "like", ... in your reference vs. what VoxIQ
found), not by position, so it is a quick check, not a full evaluation.
"""
import pathlib
import re
import sys
from collections import Counter

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import jiwer  # noqa: E402

from voxiq.fillers import detect, load_config, words_from_text  # noqa: E402
from voxiq.transcribe import Transcriber  # noqa: E402

FOLDER = pathlib.Path(__file__).parent / "my_voice"
AUDIO = (".wav", ".m4a", ".mp3", ".webm", ".ogg", ".flac")


def norm(s: str) -> str:
    return " ".join(re.sub(r"[^a-z' ]", " ", s.lower()).split())


def main():
    pairs = [(a, a.with_suffix(".txt")) for a in sorted(FOLDER.iterdir()) if a.suffix.lower() in AUDIO]
    pairs = [(a, t) for a, t in pairs if t.exists()]
    if not pairs:
        print(f"No recordings with a matching .txt in {FOLDER}. See the README there.")
        return
    cfg, t = load_config(), Transcriber()
    refs, hyps = [], []
    found_total, true_total, hit_total = 0, 0, 0
    for audio, txt in pairs:
        reference = txt.read_text(encoding="utf-8")
        out = t.transcribe(str(audio))
        hyp = " ".join(w.text for w in out.words)
        refs.append(norm(reference))
        hyps.append(norm(hyp))
        want = Counter(f.label for f in detect(words_from_text(reference), cfg))
        got = Counter(f.label for f in detect(out.words, cfg))
        hit = sum((want & got).values())
        found_total, true_total, hit_total = found_total + sum(got.values()), true_total + sum(want.values()), hit_total + hit
        print(f"{audio.name}: WER {jiwer.wer(refs[-1], hyps[-1]):.1%}, fillers you said {sum(want.values())}, "
              f"found {sum(got.values())}, matched {hit}")
    print(f"\nAll {len(pairs)} files: WER {jiwer.wer(refs, hyps):.1%}")
    if true_total:
        print(f"Fillers: found {hit_total} of the {true_total} you said ({hit_total / true_total:.0%} recall), "
              f"{found_total - hit_total} flagged that were not in your reference")
    print(f"Whisper model: {t.model_name} on {t.device}")


if __name__ == "__main__":
    main()
