"""Local ASR (HyperFrames `transcribe`, whisper) adapter.

Normalizes a transcript word list into the canonical format. Used only to time
a user-recorded narration for captions: the words come from the speaker, the
timings from local transcription. Pure function: no network, no generation.

Accepted shapes::

    [{"text": "...", "start": 0.09, "end": 0.62, "id": "w0"}, ...]
    {"words": [...same...]}
"""

from __future__ import annotations

from typing import Dict, Optional

from ..schema import TimingError
from . import elevenlabs

PROVIDER = "whisper-local"


def normalize(response, audio_duration_ms: Optional[int] = None) -> Dict:
    if isinstance(response, list):
        response = {"words": response}
    if not isinstance(response, dict) or not isinstance(response.get("words"), list):
        raise TimingError("whisper: transcript must be a word list")
    doc = elevenlabs.normalize({"words": response["words"]}, audio_duration_ms=audio_duration_ms)
    doc["provider"] = PROVIDER
    return doc
