"""What a draft's run looked up and rests on (assist/research.py; 24 Dec 2026): the Inbox shows it, and Ask SleePO starts from it."""


def up(con):
    from .. import research
    research.ensure_schema(con)
