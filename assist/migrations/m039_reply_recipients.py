"""The reply being worked on keeps who it goes to besides the thread's own people: a forward's recipients, or the names added
to Cc (assist/reply_working.py; review of 23 Dec 2026: only the text was kept, so a forward came back without its recipients)."""


def up(con):
    from .. import reply_working
    reply_working.ensure_schema(con)
