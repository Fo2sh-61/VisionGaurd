"""Developer access (spec 032).

The developer console runs only on the owner's PC (`engine/tools/dev_console.py`)
and is never installed on a box. A box carries no developer page and no
developer account: it only obeys `/developer/*` commands signed by the
developer key file kept on that PC (`signing.py`), and writes each one to its
developer log before it runs (`store.py`).

Box side: `signing`, `store`, and `api/developer.py`.
PC side: `signing` (to sign), `client` (box list, reaching a box).
"""
