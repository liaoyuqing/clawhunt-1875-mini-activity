"""MC-006 acceptance: no raw event table is read while the panel executes."""
from __future__ import annotations

from sqlalchemy import select, text

from app.models import RawEvent
from app.sqlwatch import SqlRecorder, tables_in

RAW = "s3_trk_event_raw"
ALLOWED = {
    "s2_crm_contact",
    "s2_crm_event_registration",
    "s2_crm_interaction",
    "s2_crm_member_company",
    "trk_daily_summary",
    "trk_hall_daily",
    "trk_page_daily",
    "mem_site",
}


def _record(client, app, params):
    recorder = SqlRecorder().attach(app.state.engine)
    try:
        client.get("/api/dash/mini-activity", params=params)
    finally:
        recorder.detach(app.state.engine)
    return recorder


def test_no_raw_table_is_touched(reader, app):
    recorder = _record(reader, app, {"site_id": "S-1001", "period": "7d"})
    assert recorder.statements, "no SQL was recorded, the assertion would be vacuous"
    assert RAW not in recorder.tables
    assert all(RAW not in statement.lower() for statement in recorder.statements)


def test_raw_table_absent_even_with_schema_prefix(reader, app):
    recorder = _record(reader, app, {"site_id": "S-1001", "period": "90d"})
    for statement in recorder.statements:
        lowered = statement.lower()
        assert "event_raw" not in lowered
        assert "public." + RAW not in lowered
        assert '"' + RAW + '"' not in lowered


def test_daily_summary_and_crm_tables_are_really_used(reader, app):
    """Positive side of the guard: the allowed tables must appear, or the panel is empty."""
    recorder = _record(reader, app, {"site_id": "S-1001", "period": "30d"})
    assert "trk_daily_summary" in recorder.tables
    assert "trk_page_daily" in recorder.tables
    assert "trk_hall_daily" in recorder.tables
    assert "s2_crm_interaction" in recorder.tables
    assert "s2_crm_member_company" in recorder.tables


def test_only_whitelisted_tables_are_read(reader, app):
    recorder = _record(reader, app, {"site_id": "S-1001", "period": "30d"})
    unexpected = recorder.tables - ALLOWED
    assert unexpected == set() or unexpected.issubset({"sqlite_master", "sqlite_sequence"})


def test_statement_count_is_bounded(reader, app):
    """No per-company query: the panel runs a fixed number of statements."""
    recorder = _record(reader, app, {"site_id": "S-1001", "period": "30d"})
    assert 6 <= len(recorder.statements) <= 14, len(recorder.statements)
    # One statement per block, not one per company: no company code appears in any
    # statement text on either backend.
    for statement in recorder.statements:
        assert "C-00" not in statement


def test_recorder_proves_it_can_catch_the_raw_table(app):
    """Reverse control: the same recorder does see the raw table when it is queried."""
    recorder = SqlRecorder().attach(app.state.engine)
    try:
        session = app.state.session_factory()
        session.execute(text("SELECT count(*) FROM " + RAW))
        session.close()
    finally:
        recorder.detach(app.state.engine)
    assert RAW in recorder.tables


def test_static_guard_source_never_queries_the_raw_table():
    """A static net: no live string literal in app/ names the raw table.

    Docstrings are skipped on purpose - they exist to document the rule - while any
    other literal, including one inside an f-string, is reported.
    """
    import ast
    import os

    base = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app")
    skipped = {"models.py"}
    scanned = []
    offenders = []
    for folder, _, names in os.walk(base):
        for name in sorted(names):
            if not name.endswith(".py") or name in skipped:
                continue
            path = os.path.join(folder, name)
            scanned.append(os.path.relpath(path, base).replace(os.sep, "/"))
            with open(path, encoding="utf-8") as handle:
                tree = ast.parse(handle.read(), filename=path)
            docstrings = set()
            for node in ast.walk(tree):
                if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                    body = getattr(node, "body", [])
                    if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant):
                        docstrings.add(id(body[0].value))
            for node in ast.walk(tree):
                if isinstance(node, ast.Constant) and isinstance(node.value, str):
                    if id(node) in docstrings:
                        continue
                    if RAW in node.value:
                        offenders.append("%s:%d literal" % (name, node.lineno))
    assert scanned, "the guard scanned no file"
    assert "stubs/trk_stub.py" in scanned
    assert offenders == [], offenders


def test_tables_in_helper_handles_quoted_and_aliased_names():
    assert tables_in('SELECT * FROM "s3_trk_event_raw"') == {RAW}
    assert tables_in("SELECT count(*) FROM public.s3_trk_event_raw r") == {RAW}
    assert tables_in("SELECT * FROM trk_daily_summary JOIN s2_crm_contact ON 1=1") == {
        "trk_daily_summary",
        "s2_crm_contact",
    }


def test_structural_view_catches_a_core_select_on_the_raw_table(app):
    """Reverse control for the structural view.

    The panel itself never builds such a construct, so the recorder is fed one by
    hand: SQLAlchemy reports the selected table without any text being scanned,
    which proves the structural half of the guard is not a no-op.
    """
    recorder = SqlRecorder().attach(app.state.engine)
    try:
        session = app.state.session_factory()
        session.execute(select(RawEvent.id).limit(1))
        session.close()
    finally:
        recorder.detach(app.state.engine)
    assert RAW in recorder.structural
    assert RAW in recorder.tables


def test_text_that_only_mentions_the_raw_table_is_not_counted():
    """A literal or a comment is data, not a reference."""
    assert tables_in("SELECT 'from s3_trk_event_raw' AS note FROM trk_daily_summary") == {
        "trk_daily_summary"
    }
    assert tables_in("-- joined with s3_trk_event_raw earlier") == set()
    assert tables_in("/* s3_trk_event_raw */ SELECT 1") == set()
    assert tables_in("SELECT * FROM trk_daily_summary WHERE route = 'x from s3_trk_event_raw'") == {
        "trk_daily_summary"
    }


def test_bound_parameters_carry_no_table_name(reader, app):
    """The values a request sends are bound, never concatenated into the statement."""
    recorder = _record(reader, app, {"site_id": "S-1001", "period": "30d"})
    for statement in recorder.statements:
        assert "S-1001" not in statement
