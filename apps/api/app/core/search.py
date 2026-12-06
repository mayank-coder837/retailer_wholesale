"""Search text for ``ILIKE``: a person's typing is matched as text, never as a pattern.

The database drivers already send every value as a bound parameter, so typed text can never become SQL.
But inside a ``LIKE`` pattern ``%`` and ``_`` still mean "anything", so a search for ``100%`` would
match everything and a few hundred ``%`` could make the database work needlessly hard. This turns them
into plain characters.
"""

ESCAPE = "\\"
MAX_TERM = 100


def contains(term: str) -> str:
    """``%term%`` with the term's own ``%``, ``_`` and ``\\`` made literal; use with ``escape=ESCAPE``."""
    term = term.strip()[:MAX_TERM]
    for special in (ESCAPE, "%", "_"):
        term = term.replace(special, ESCAPE + special)
    return f"%{term}%"
