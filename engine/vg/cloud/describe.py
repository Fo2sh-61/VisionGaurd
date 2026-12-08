"""Ask Gemini what is going on in a room. Never who is in it.

The call is the one Ask already makes (`ask/parser.py::CloudParser`):
`google-genai`'s `client.interactions.create` with a JSON schema, so the model
cannot answer in prose. Two shapes:

* a **sweep**: one mosaic at media resolution `medium`, answered as
  `{"rooms": [{"tile": 1-9, "text": "..."}]}`;
* an **alert**: up to three frames at `high`, answered as `{"text": "..."}`.
  The main model or the second Gemini pool - the last overflow model
  (Gemma) never describes an alert (P37-FR-008).

What comes back is checked before it becomes a note, because "the AI said so"
is not a reason to show something (rule 4):

* a tile marked offline is never described, whatever the model wrote;
* a tile the model skipped gets `no_answer`, an unreadable answer `bad_answer`;
* a text that contains an enrolled person's name is dropped with
  `named_person` (P37-FR-006). The prompt already forbids names; this is the
  check that does not trust the prompt.

Every call has a 10 second timeout and `store=False`. A provider failure is a
`DescribeFailed` with a short reason (`timeout`, `busy`, `refused`, `offline`,
`error`), never a raw exception, never a key.
"""

from __future__ import annotations

import base64
import json
import logging
import re
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from typing import Any

from vg.cloud.mosaic import Mosaic

log = logging.getLogger(__name__)

TIMEOUT_S = 10.0
MAX_WORDS = 60          # the prompt asks for 25; twice that is not a description

SWEEP_RESOLUTION = "medium"
ALERT_RESOLUTION = "high"

RULES = (
    "Describe activity and scene only: what is happening, roughly how many "
    "children and adults, where they are in the room. "
    "Never name anyone. Never guess anyone's identity, age, ethnicity, religion "
    "or health. Never read out names on tags, badges or clothing. "
    "If the room is empty, say it is empty. Plain words, no speculation."
)

SWEEP_SCHEMA = {
    "type": "object",
    "properties": {
        "rooms": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "tile": {"type": "integer", "minimum": 1, "maximum": 9},
                    "text": {"type": "string"},
                },
                "required": ["tile", "text"],
            },
        },
    },
    "required": ["rooms"],
}

ALERT_SCHEMA = {
    "type": "object",
    "properties": {"text": {"type": "string"}},
    "required": ["text"],
}

_AGE = re.compile(r"\b\d{1,2}\s*-?\s*(year|yr|month)s?\s*-?\s*old\b|\baged?\s+\d", re.I)


class DescribeFailed(Exception):
    """The provider could not be asked or did not answer. `reason` is one word."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class TileNote:
    camera_id: str
    text: str | None
    reason: str | None


@dataclass
class Answer:
    model: str
    notes: list[TileNote] = field(default_factory=list)
    tokens: int = 0


def sweep_prompt(mosaic: Mosaic) -> str:
    online = ", ".join(str(t.number) for t in mosaic.online) or "none"
    offline = ", ".join(str(t.number) for t in mosaic.tiles if t.offline) or "none"
    return (
        "This picture is made of up to nine camera views from a children's nursery. "
        "Each view has its number in its top-left corner. "
        f"For each of these views write one sentence of at most 25 words: {online}. "
        f"Do not describe views marked OFFLINE ({offline}) or views with no number. "
        f"{RULES}"
    )


def alert_prompt(count: int) -> str:
    return (
        f"These {count} pictures are consecutive frames from one camera in a "
        "children's nursery, taken when the camera raised an alert. "
        "In one sentence of at most 25 words, say what is happening. "
        f"{RULES}"
    )


def _reason(exc: Exception) -> str:
    from vg.ask.parser import _reason as ask_reason      # one vocabulary for both

    return ask_reason(exc)


def _default_client(api_key: str):
    try:
        from google import genai
    except ImportError as exc:                               # pragma: no cover
        raise DescribeFailed("error") from exc
    return genai.Client(api_key=api_key)


class Describer:
    """One Gemini client, used for sweeps and alert frames."""

    #: Pictures leave the site, unblurred (owner decision, 8 Dec 2026).
    leaves_site = True

    def __init__(self, model: str, api_key: str,
                 names: Callable[[], Iterable[str]] = lambda: (),
                 client_factory: Callable[[str], Any] = _default_client,
                 timeout_s: float = TIMEOUT_S) -> None:
        self.model = model
        self._api_key = api_key
        self._names = names
        self._client_factory = client_factory
        self._timeout = timeout_s

    # -- the call ---------------------------------------------------------

    def _ask(self, model: str, prompt: str, images: Sequence[bytes], resolution: str,
             schema: dict) -> tuple[Any, int]:
        content: list[dict] = [{"type": "text", "text": prompt}]
        for jpeg in images:
            content.append({"type": "image", "mime_type": "image/jpeg",
                            "resolution": resolution,
                            "data": base64.b64encode(jpeg).decode("ascii")})
        try:
            client = self._client_factory(self._api_key)
            reply = client.interactions.create(
                model=model,
                input=content,
                response_format={"type": "text", "mime_type": "application/json",
                                 "schema": schema},
                store=False,
                timeout=self._timeout,
            )
        except DescribeFailed:
            raise
        except Exception as exc:                             # noqa: BLE001
            # Same reasoning as CloudParser: every provider failure is the same
            # answer to an operator, differing only in the reason.
            raise DescribeFailed(_reason(exc)) from exc
        total = getattr(getattr(reply, "usage", None), "total_tokens", None)
        tokens = total if isinstance(total, int) and total >= 0 else 0
        text = getattr(reply, "output_text", None)
        try:
            return json.loads(text) if isinstance(text, str) else None, tokens
        except ValueError:
            return None, tokens

    # -- checks -----------------------------------------------------------

    def _named(self, text: str) -> bool:
        """True if `text` contains an enrolled person's name, whole words, any case.

        The full name, and each part of it three letters or longer: "Sara is
        at the table" names Sara Ali. A short or common word that happens to
        be part of a name will drop an innocent note - that is the safe side."""
        try:
            names = list(self._names() or ())
        except Exception:                                    # noqa: BLE001
            log.exception("cloud: enrolled names could not be read; dropping the note")
            return True
        lowered = text.lower()
        for name in names:
            name = (name or "").strip().lower()
            if not name:
                continue
            parts = [name] + [p for p in re.split(r"\s+", name) if len(p) >= 3]
            for part in parts:
                if re.search(r"(?<!\w)" + re.escape(part) + r"(?!\w)", lowered):
                    return True
        return False

    def _check(self, camera_id: str, text: Any) -> TileNote:
        if not isinstance(text, str):
            return TileNote(camera_id, None, "bad_answer")
        clean = " ".join(text.split())
        if not clean:
            return TileNote(camera_id, None, "no_answer")
        if len(clean.split()) > MAX_WORDS or _AGE.search(clean):
            return TileNote(camera_id, None, "bad_answer")
        if self._named(clean):
            return TileNote(camera_id, None, "named_person")
        return TileNote(camera_id, clean, None)

    # -- the two shapes ---------------------------------------------------

    def sweep(self, mosaic: Mosaic, model: str | None = None) -> Answer:
        """One note per tile, in tile order. Raises `DescribeFailed`."""
        model = model or self.model
        data, tokens = self._ask(model, sweep_prompt(mosaic), [mosaic.jpeg],
                                 SWEEP_RESOLUTION, SWEEP_SCHEMA)
        said: dict[int, Any] = {}
        readable = isinstance(data, dict) and isinstance(data.get("rooms"), list)
        if readable:
            for room in data["rooms"]:
                if isinstance(room, dict) and isinstance(room.get("tile"), int):
                    said.setdefault(room["tile"], room.get("text"))
        notes = []
        for tile in mosaic.tiles:
            if tile.offline:
                notes.append(TileNote(tile.camera_id, None, "camera_offline"))
            elif not readable:
                notes.append(TileNote(tile.camera_id, None, "bad_answer"))
            elif tile.number not in said:
                notes.append(TileNote(tile.camera_id, None, "no_answer"))
            else:
                notes.append(self._check(tile.camera_id, said[tile.number]))
        return Answer(model, notes, tokens)

    def alert(self, camera_id: str, frames: Sequence[bytes],
              model: str | None = None) -> Answer:
        """One note for up to three frames. Raises `DescribeFailed`.

        `model` is the main one or the second Gemini pool; which models may
        describe an alert is the guard's decision (never the last overflow)."""
        model = model or self.model
        frames = list(frames)[:3]
        if not frames:
            return Answer(model, [TileNote(camera_id, None, "camera_offline")])
        data, tokens = self._ask(model, alert_prompt(len(frames)), frames,
                                 ALERT_RESOLUTION, ALERT_SCHEMA)
        text = data.get("text") if isinstance(data, dict) else None
        note = self._check(camera_id, text) if isinstance(data, dict) else \
            TileNote(camera_id, None, "bad_answer")
        return Answer(model, [note], tokens)
