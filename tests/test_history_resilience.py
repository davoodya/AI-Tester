"""The GUI must survive a damaged, locked, or unwritable history database.

These were real startup crashes: a pre-existing ``history`` table with a
different shape, a file that is not a SQLite database at all, and a path that
cannot be created. ``CREATE TABLE IF NOT EXISTS`` only guards a *missing*
table, so all of these raised out of ``HistoryStore.rows()`` and killed the
window before it was shown.
"""

import sqlite3
from pathlib import Path

import pytest


@pytest.fixture
def app():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def test_rows_survives_a_legacy_or_partial_schema(tmp_path: Path) -> None:
    from ai_tester.history import HistoryStore

    db = tmp_path / "history.db"
    connection = sqlite3.connect(db)
    connection.execute("CREATE TABLE history (id INTEGER PRIMARY KEY)")
    connection.execute("INSERT INTO history (id) VALUES (1)")
    connection.commit()
    connection.close()

    store = HistoryStore(db)
    assert store.rows() == []
    assert store.latest_request() is None
    assert store.replay_request(1) is None
    assert store.delete(1) is False
    assert store.document(1) is None


def test_rows_survives_a_file_that_is_not_a_database(tmp_path: Path) -> None:
    from ai_tester.history import HistoryStore

    db = tmp_path / "history.db"
    db.write_bytes(b"this is definitely not sqlite" * 200)

    store = HistoryStore(db)
    assert store.rows() == []
    assert store.latest_request() is None
    assert store.replay_request(1) is None


def test_rows_survives_an_uncreatable_path(tmp_path: Path) -> None:
    from ai_tester.history import HistoryStore

    # A path whose parent is an existing *file* can never be a directory.
    blocker = tmp_path / "blocker"
    blocker.write_text("not a directory", encoding="utf-8")
    store = HistoryStore(blocker / "sub" / "history.db")

    assert store.rows() == []
    assert store.latest_request() is None


def test_rows_skips_individual_malformed_rows(tmp_path: Path) -> None:
    from ai_tester.engine import Result, TestRequest
    from ai_tester.history import HistoryStore

    db = tmp_path / "history.db"
    store = HistoryStore(db)
    request = TestRequest("openai", "https://x/v1", "k", "m", "hi")
    good = store.save_run(request, [Result("m", 0, "ok", 1.0, 1, 1, True)])[0]

    # Corrupt one row's JSON payload; the good row must still come back.
    with sqlite3.connect(db) as connection:
        connection.execute(
            "UPDATE history SET messages_json = 'not-json' WHERE id = ?", (good,)
        )
        connection.execute(
            "INSERT INTO history (id, created_at, compatibility, base_url, api_key,"
            " model, message, messages_json, stream, timeout_seconds, proxy,"
            " temperature, max_tokens, top_p, system_prompt, reasoning_effort,"
            " message_index, response_text, latency_ms, input_tokens, output_tokens,"
            " usage_reported, status, error, error_kind, http_status,"
            " error_explanation, raw_error_body, warning)"
            " VALUES (9999, '2020-01-01', 'openai', 'https://y/v1', 'k', 'm', 'hi',"
            " '[]', 0, 60, NULL, 0.3, 10, NULL, NULL, NULL, 0, 'body', 1.0,"
            " 1, 1, 1, 'ok', NULL, NULL, NULL, NULL, NULL, NULL)"
        )

    rows = store.rows()
    assert [row.id for row in rows] == [9999], "the malformed row should be skipped"


def test_gui_starts_with_a_damaged_history_database(app, tmp_path: Path) -> None:
    from ai_tester.gui import _create_window_class

    db = tmp_path / "history.db"
    connection = sqlite3.connect(db)
    connection.execute("CREATE TABLE history (id INTEGER PRIMARY KEY)")
    connection.commit()
    connection.close()

    window = _create_window_class(history_path=str(db))()
    window.show()
    try:
        app.processEvents()
        assert window.history_table.rowCount() == 0
        # Every pane must still be reachable.
        for index in range(4):
            window.navbar.setCurrentIndex(index)
            app.processEvents()
    finally:
        window.close()
        app.processEvents()


def test_gui_starts_when_database_is_locked_by_another_process(app, tmp_path: Path) -> None:
    from ai_tester.gui import _create_window_class

    db = tmp_path / "history.db"
    blocker = sqlite3.connect(db, isolation_level="IMMEDIATE")
    blocker.execute("CREATE TABLE history (id INTEGER PRIMARY KEY)")
    blocker.commit()
    try:
        window = _create_window_class(history_path=str(db))()
        window.show()
        try:
            app.processEvents()
            assert window.history_table.rowCount() == 0
        finally:
            window.close()
            app.processEvents()
    finally:
        blocker.close()


def test_completed_run_survives_a_failed_history_save(app, tmp_path: Path) -> None:
    """Results must still render even if persistence fails."""
    from ai_tester.engine import Result, TestRequest
    from ai_tester.gui import _create_window_class

    db = tmp_path / "history.db"
    window = _create_window_class(history_path=str(db))()
    window.show()
    try:
        request = TestRequest("openai", "https://x/v1", "k", "m", "hi")
        results = [Result("m", 0, "the answer", 12.0, 3, 4, True)]

        def boom(*_args, **_kwargs):
            raise sqlite3.OperationalError("database is locked")

        window.history_store.save_run = boom
        window._last_request = request
        window._complete(results)
        app.processEvents()

        assert "the answer" in window.results.toPlainText()
        assert "could not be saved" in window.status.text()
        assert "Finished: 1 result(s)" in window.status.text()
    finally:
        window.close()
        app.processEvents()
