"""One answer from audio file to stored attempt. Shared by the web app and the command line."""
import io
from pathlib import Path

import soundfile as sf

from . import scoring
from .compare import compare
from .store import Store, normalise
from .transcribe import SAMPLE_RATE

AUDIO_TYPES = {".wav", ".mp3", ".m4a", ".ogg", ".webm", ".mp4", ".flac", ".oga"}


def same_jd(x: str, y: str) -> bool:
    return normalise(x) == normalise(y)


def run_attempt(path, question: str, job_description: str, transcriber, store: Store, filler_cfg) -> dict:
    """Transcribe, check and store one answer, and compare it with the previous attempt at the same question.
    Raises transcribe.AudioError for audio the user should fix."""
    path = Path(path)
    transcript = transcriber.transcribe(str(path))
    result = scoring.analyse(transcript.words, transcript.duration, job_description, filler_cfg)
    if transcript.audio is not None:
        # browsers record WebM without a seek index, so I store WAV to make "click a filler to hear it" work
        buf = io.BytesIO()
        sf.write(buf, transcript.audio, SAMPLE_RATE, format="WAV", subtype="PCM_16")
        data, suffix = buf.getvalue(), ".wav"
    else:
        data, suffix = path.read_bytes(), path.suffix.lower()
    attempt = store.add(question, job_description, data, suffix, result)
    earlier = [a for a in store.for_question(attempt["question_id"]) if a["id"] != attempt["id"]]
    prev = earlier[-1] if earlier else None
    attempt["compare"] = compare(prev["result"], result, same_jd=same_jd(prev["job_description"], job_description)) if prev else None
    attempt["compared_with"] = prev["id"] if prev else None
    attempt["attempt_number"] = len(earlier) + 1
    return attempt
