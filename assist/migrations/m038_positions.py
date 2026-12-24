"""Where people stand (assist/positions.py; DESIGN-DYNAMICS.md phase 2, 17 Dec 2026): positions people in the circle took
on the user's bets and topics, each with their own words and its source, and the sources already read."""


def up(con):
    from .. import positions
    positions.ensure_schema(con)
