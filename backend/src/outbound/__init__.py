"""Outbound calling for Rakshak.

Day 5 was inbound: a frightened person dialled the helpline and Rakshak
answered. Day 6 inverts it. The district issues a warning and Rakshak dials the
households on the register before the water arrives.

Modules:
    alerts    the hazard catalogue and the household record
    optout    the do-not-call register, checked before every dial
    outcomes  what happened on the call, and whether to try again
    dialer    the CLI that places the calls
"""
