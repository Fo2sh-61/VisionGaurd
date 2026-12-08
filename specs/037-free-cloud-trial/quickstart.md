# Quickstart — proving the trial works

0. **Before anything real:** nursery's written consent for the trial. No real footage leaves until then (P37-FR-014).
1. **Box only, no network:** `python -m pytest engine -k cloud` — mosaic packs 30 → 4, guard stops sweeps at limit minus reserve and resets at 10:00 Cairo, outbox keeps order and drops stale sweeps, notes carry no person fields.
2. **Gate G1:** open AI Studio → rate limits for our project; enter the real numbers in Settings → Cloud trial. Without them the stage stays `waiting_for_limits`.
3. **Corridor camera only:** switch on; within 10 min a note appears with the AI badge; unplug the internet 15 min → stage says `cloud_unreachable`, edge alerts unaffected; plug back → held alert frames arrive in order.
4. **Quota:** set the limit to 5 in dev → after 5 calls the page says "Cloud description paused: free quota used. Back at 10:00."
5. **Cloud:** ask "what happened at the entrance this morning?" → answer cites note times only.
6. **Nursery, 5 days:** check SC-001…SC-006.
