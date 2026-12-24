"""One pull of 16 Nov 2026 named the calendar "outlook.calendar", which made a source nothing ever filled: Sources then said
Outlook was not connected (review of 23 Dec 2026). Its pull goes to the calendar; ingest now reads the name as the calendar."""


def up(con):
    if con.execute("SELECT 1 FROM items WHERE source_id='outlook.calendar' LIMIT 1").fetchone():
        return   # it holds something: leave it
    if con.execute("SELECT 1 FROM sources WHERE id='calendar'").fetchone():
        con.execute("UPDATE pulls SET source_id='calendar' WHERE source_id='outlook.calendar'")
        con.execute("DELETE FROM sources WHERE id='outlook.calendar'")
