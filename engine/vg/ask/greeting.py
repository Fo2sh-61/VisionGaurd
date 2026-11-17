"""Is this whole message only a greeting? Asked only when the model is down.

When the model is up it answers small talk itself, in its own words
(`AskOutcome.CHAT`). When it is down — loading, crashed, being tried again —
"hello" used to get "Ask is temporarily unavailable (...)", which reads like
the system is broken to somebody who only said hello (owner, 17 Nov 2026).
This module lets the store answer a greeting kindly instead, without a model.

Deliberately narrow: the WHOLE message must be greeting words, so "hi, who
came late today?" is a question and still gets the honest "unavailable".
A miss costs one plain sentence; a false hit would hide a real question.
English, Egyptian Arabic and Franco-Arabic.
"""

from __future__ import annotations

import re

from vg.ask.mask import normalise

#: Phrases, written as `normalise()` leaves them (alef forms folded, taa
#: marbuta to haa, alef maqsura to yaa, no diacritics, casefolded).
_PHRASES = (
    # English
    "hello", "hi", "hey", "hiya", "yo", "good morning", "good afternoon",
    "good evening", "morning", "evening", "how are you", "how r u",
    "how are you doing", "how is it going", "hows it going", "whats up",
    "sup", "thanks", "thank you", "thanks a lot", "thank you so much", "thx",
    "ok thanks", "okay thanks",
    # Franco-Arabic
    "salam", "salam alaikum", "salam aleikum", "salamo alaikum",
    "assalamu alaikum", "el salam alaikum", "ahlan", "ahlan wa sahlan",
    "ahleen", "marhaba", "ezayak", "ezayek", "ezay", "ezzayak", "3amel eh",
    "3amla eh", "amel eh", "sabah el kheir", "sabah el khir", "sabah elkheir",
    "masa el kheir", "masa el khir", "shokran", "shukran", "merci",
    # Egyptian / Arabic
    "السلام عليكم", "سلام عليكم", "السلام عليكم ورحمه الله",
    "السلام عليكم ورحمه الله وبركاته", "سلام", "اهلا", "اهلا وسهلا",
    "اهلين", "مرحبا", "هاي", "هلو", "ازيك", "ازيكم", "ازاي", "عامل ايه",
    "عامله ايه", "اخبارك ايه", "صباح الخير", "صباح النور", "مساء الخير",
    "مسا الخير", "مساء النور", "شكرا", "شكرا جزيلا", "متشكر", "ميرسي",
)

#: Words that may sit around a greeting without making it a question:
#: "hi there", "يا باشا", "hello VisionGuard".
_FILLER = (
    "there", "all", "everyone", "again", "visionguard", "vision guard",
    "ask", "bot", "friend", "ya", "يا", "باشا", "يا باشا", "حبيبي", "يا حبيبي",
    "ya basha", "ya habibi", "و", "and",
)

_PIECE = "|".join(sorted((re.escape(p) for p in (*_PHRASES, *_FILLER)),
                         key=len, reverse=True))
_WHOLE = re.compile(rf"(?:{_PIECE})(?: (?:{_PIECE}))*")
_GREETING_ONLY = re.compile(rf"(?:{'|'.join(re.escape(p) for p in _FILLER)})"
                            rf"(?: (?:{'|'.join(re.escape(p) for p in _FILLER)}))*")

#: Longer than this is a sentence with a greeting in it, not a greeting.
MAX_WORDS = 8


def is_greeting(text: str) -> bool:
    """True when every word of `text` is a greeting or harmless filler."""
    folded = normalise(text)
    # Punctuation and emoji out ("hi!!", "شكرا 🙏", "how are you?"); the
    # apostrophe goes without a space, so "what's up" is "whats up".
    folded = folded.replace("'", "").replace("’", "")
    words = re.findall(r"[\w؀-ۿ]+", folded)
    if not words or len(words) > MAX_WORDS:
        return False
    joined = " ".join(words)
    # Filler alone ("ya", "and") is not a greeting.
    return bool(_WHOLE.fullmatch(joined)) and not _GREETING_ONLY.fullmatch(joined)
