"""Facts with time (review of 14 Dec 2026, DESIGN-MEMORY-REVIEW.md 4.3): the claims table (assist/claims.py), filled with
what is held today: people's work facts and each bet's latest status."""


def up(con):
    from .. import claims
    claims.ensure_schema(con)
    claims.backfill(con, log=lambda *_: None)
