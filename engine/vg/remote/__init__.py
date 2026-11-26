"""Remote access through a relay (spec 020).

`channel` seals and opens what crosses the relay, `gateway` is the small
listener the relay forwards to. The rest of the engine knows only one fact
about a remote request: `request.state.vg_remote` is true.
"""
