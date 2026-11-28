"""SQL recorder used by the guard tests.

It attaches to a SQLAlchemy engine and keeps every statement the engine executes,
which is how the delivered test proves that the raw event table is never read.

Two independent views are collected on purpose. The structural view comes from
SQLAlchemy itself: for a Core construct the engine hands over the clause element,
and find_tables reports the tables it selects from without looking at any text.
The textual view is only a fallback for statements sent as raw SQL, and it runs
after comments and string literals have been removed, so a table name that only
appears as data can never be counted as a reference, and a real reference can
never hide behind one.
"""
from __future__ import annotations

import re
from typing import Any

from sqlalchemy import Engine, event
from sqlalchemy.sql.util import find_tables

TABLE_KEYWORDS = r"(?:from|join|into|update|table)"

TABLE_PATTERN = re.compile(
    TABLE_KEYWORDS + r"\s+[\"\[]?([A-Za-z_][A-Za-z0-9_.]*)[\"\]]?",
    re.IGNORECASE,
)

LINE_COMMENT = re.compile(r"--[^\n]*")
BLOCK_COMMENT = re.compile(r"/\*.*?\*/", re.DOTALL)
SINGLE_QUOTED = re.compile(r"'(?:''|[^'])*'")
DOLLAR_QUOTED = re.compile(r"\$([A-Za-z_]*)\$.*?\$\1\$", re.DOTALL)


def strip_comments_and_literals(statement: str) -> str:
    """The statement with comments and string literals replaced by NULL.

    Anything a caller could embed as data is dropped first, so the scan below sees
    only statement structure. Double-quoted text is kept on purpose: in SQL that is
    an identifier, and an identifier is exactly what the scan is looking for.
    """
    text = BLOCK_COMMENT.sub(" ", statement)
    text = LINE_COMMENT.sub(" ", text)
    text = DOLLAR_QUOTED.sub(" NULL ", text)
    text = SINGLE_QUOTED.sub(" NULL ", text)
    return text


def tables_in(statement: str) -> set[str]:
    """Every table name the statement references, unquoted and unqualified."""
    found: set[str] = set()
    for match in TABLE_PATTERN.finditer(strip_comments_and_literals(statement)):
        name = match.group(1).strip('"[]').lower()
        if name in {"select", "values", "lateral"}:
            continue
        found.add(name.split(".")[-1])
    return found


def structural_tables(clause: Any) -> set[str]:
    """The tables of a Core construct, as reported by SQLAlchemy itself."""
    if clause is None:
        return set()
    try:
        tables = find_tables(clause)
    except Exception:  # an exotic construct simply contributes nothing
        return set()
    names: set[str] = set()
    for table in tables:
        name = getattr(table, "name", None)
        if name:
            names.add(str(name).lower())
    return names


class SqlRecorder:
    """Collects every statement an engine runs, both as text and as structure."""

    def __init__(self) -> None:
        self.statements: list[str] = []
        self.structural: set[str] = set()
        self._cursor_handler = None
        self._execute_handler = None

    def attach(self, engine: Engine) -> "SqlRecorder":
        def cursor_handler(conn, cursor, statement, parameters, context, executemany):  # noqa: ANN001
            self.statements.append(statement)

        def execute_handler(conn, clauseelement, multiparams, params, execution_options):  # noqa: ANN001
            self.structural |= structural_tables(clauseelement)

        self._cursor_handler = cursor_handler
        self._execute_handler = execute_handler
        event.listen(engine, "before_cursor_execute", cursor_handler)
        event.listen(engine, "before_execute", execute_handler)
        return self

    def detach(self, engine: Engine) -> None:
        if self._cursor_handler is not None:
            event.remove(engine, "before_cursor_execute", self._cursor_handler)
            self._cursor_handler = None
        if self._execute_handler is not None:
            event.remove(engine, "before_execute", self._execute_handler)
            self._execute_handler = None

    def reset(self) -> None:
        self.statements.clear()
        self.structural.clear()

    @property
    def table_text(self) -> set[str]:
        found: set[str] = set()
        for statement in self.statements:
            found |= tables_in(statement)
        return found

    @property
    def tables(self) -> set[str]:
        """Structural and textual references merged; either view can prove a read."""
        return self.structural | self.table_text
