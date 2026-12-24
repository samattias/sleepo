"""Which setup a conversation's Claude session was made with, and what that session has cost so far (assist/chat.py turn, stream;
24 Dec 2026): chat_threads.session_setup, session_cost. A session of an older setup goes on in a new one."""


def up(con):
    from .. import chat
    chat.ensure_schema(con)
