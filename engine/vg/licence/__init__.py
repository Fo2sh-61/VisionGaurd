"""Free and Pro licence (spec 028). See :mod:`vg.licence.state`."""

from vg.licence.state import (
    EXPIRING_DAYS, FREE_FEATURES, FREE_PLACES, GRACE_DAYS, Attempt, Licence,
    LicenceStore, Snapshot, open_licence, state_on,
)

__all__ = [
    "EXPIRING_DAYS", "FREE_FEATURES", "FREE_PLACES", "GRACE_DAYS", "Attempt",
    "Licence", "LicenceStore", "Snapshot", "open_licence", "state_on",
]
