"""The free cloud trial (spec 037): one-line scene descriptions from Gemini.

The box packs up to nine cameras into one picture every ten minutes
(`mosaic`), asks Gemini what is going on in each room (`describe`), and keeps
the answers as notes (`vg.events.cloud_notes`). Three frames behind an alert
the box already raised go the same way. A quota guard (`guard`) counts every
call on the provider's own day; an outbox (`outbox`) holds work while the
internet is down; one daemon thread (`uploader`) runs it all.

Two rules hold everywhere in this package:

* **No blur** (owner decision, 8 Dec 2026). Frames are sent as they are.
* **A description is never an identity.** No note carries a person, track or
  face id, the prompt forbids names, ages and identities, and a note that
  names an enrolled person anyway is dropped (`named_person`).

Off by default, and it refuses sweeps until real limits are entered, so a box
with this code sends nothing until somebody switches it on and enters them.
"""
