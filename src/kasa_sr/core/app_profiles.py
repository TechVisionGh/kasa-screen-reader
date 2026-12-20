"""Per-program settings (NVDA's configuration profiles, JAWS's application settings): what to use while a
program is in front. Profiles saved before 0.55.34 hold only rate and punctuation; the rest then stays yours."""
from __future__ import annotations

from typing import Dict, Optional

EXTRAS = ("volume", "voice", "echo_characters", "echo_words", "audio_ducking_mode")


def extras_to_apply(profile: Optional[dict], base: Dict[str, object]) -> Dict[str, object]:
    """The volume, voice, echo and ducking to use: the profile's where it has them, your own otherwise."""
    out = dict(base)
    if profile:
        for key in EXTRAS:
            if key in profile:
                out[key] = profile[key]
    return out
