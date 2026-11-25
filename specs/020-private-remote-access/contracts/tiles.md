# Contract: `GET /cameras/tiles`

One call returns the latest picture and overlay of every visible tile, so a screen of tiles
costs one relay call per refresh instead of two per tile (R9.4). Works on the LAN too, but
only the apps' relay mode uses it.

```
GET /cameras/tiles?ids=cam-a,cam-b&feature=<OVERLAY_FEATURE|omitted>&width=320&fps=2
```

Response `application/x-vg-tiles`:

```
JSON head ‖ "\n" ‖ jpeg(cam-a) ‖ jpeg(cam-b) …
head = { "cameras": [
  { "id": "cam-a", "bytes": 18234, "stale": false,
    "boxes": [ …same items as /cameras/{id}/detections… ], "people": 3 },
  { "id": "cam-b", "bytes": 0, "error": "no frames yet" } ] }
```

- Pictures: the same `snapshot_jpeg(quality=TILE_QUALITY, max_width=…)` the snapshot route
  uses; through the relay the width is capped at `remote.tile_width`.
- Overlay: the same rules as the detections route — the page's `feature`, face overlays only
  for administrators (rule 1), `boost=false` (a tile asks for boxes, not a faster camera).
- A camera with no picture: `bytes: 0` and an `error`; never left out, never a stand-in
  picture.
- Through the relay, one account gets at most one answer per `remote.tile_interval_s`; an
  early call waits its turn (ported `SnapshotPacer` behaviour), so a slow tile is never shown
  as a fault.
- At most 24 ids; more is a 422.
