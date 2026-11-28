"""SQL recorder used by the guard tests.

It attaches to a SQLAlchemy engine and keeps every statement the engine executes,
which is how the delivered test proves that the raw event table is never read.
"""
from __future__ import annotations

import re

from sqlalchemy import Engine, event

TABLE_PATTERN = re.compile(
    r"(?:from|join|into|update)\s+[\"\[]?([a-zA-Z_][a-zA-Z0-9_.]*)[\"\]]?", re.IGNORECASE
)


def tables_in(statement: str) -> set[str]:
    """Every table name mentioned after from/join/into/update, unquoted and unqualified."""
    found = set()
    for match in TABLE_PATTERN.finditer(statement):
        name = match.group(1).strip('"[]').lower()
        found.add(name.split(".")[-1])
    return found


class SqlRecorder:
    def __init__(self) -> None:
        self.statements: list[str] = []
        self._handler = None

    def attach(self, engine: Engine) -> "SqlRecorder":
        def handler(conn, cursor, statement, parameters, context, executemany):  # noqa: ANN001
            self.statements.append(statement)

        self._handler = handler
        event.listen(engine, "before_cursor_execute", handler)
        return self

    def detach(self, engine: Engine) -> None:
        if self._handler is not None:
            event.remove(engine, "before_cursor_execute", self._handler)
            self._handler = None

    def reset(self) -> None:
        self.statements.clear()

    @property
    def tables(self) -> set[str]:
        found: set[str] = set()
        for statement in self.statements:
            found |= tables_in(statement)
        return found
