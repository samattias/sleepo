"""A deleted Ask SleePO conversation can be put back for a day (assist/chat.py delete, restore; 23 Dec 2026):
chat_threads.deleted_at."""


def up(con):
    from .. import chat
    chat.ensure_schema(con)
