"""The desk (BUILD 112): a place in a game's folder where another assistant reads what it is allowed to and hands in
findings, proposals and pictures. It proposes; it changes nothing. Nothing here names a game or an assistant: a game's
seats (who sits at its desk) are in the game's own folder, desk/seats.json.

    seats.py   which seats a game has; where the game's folder is (stdlib only: it runs in the connector's environment)
    reads.py   what a seat may read (may_read.json), the path guard, the read log
    store.py   the trays: asks, findings, proposals, pictures; their states; decisions; the activity log

This package imports nothing that approves, delivers or queues (tests/test_build112_desk.py checks every import).
"""
