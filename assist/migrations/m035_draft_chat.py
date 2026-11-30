"""The conversation behind a draft (Sam, 26 Nov 2026: Revise and Write new "create a chat in the assistant, although without
showing it"): chat_threads.draft_of names the draft a conversation belongs to, chat_turns.via_json marks the questions and
answers made under the draft rather than in the chat (assist/draft_chat.py)."""


def up(con):
    from .. import chat
    chat.ensure_schema(con)
