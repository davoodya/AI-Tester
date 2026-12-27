"""SQLite persistence for AI Tester runs and exact replay requests."""

from __future__ import annotations

import json
import os
import sqlite3
import stat
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .engine import Result, TestRequest, parse_items


@dataclass(frozen=True)
class HistoryRow:
    """One persisted turn result and the request snapshot used to produce it."""

    id: int
    created_at: str
    request: TestRequest
    result: Result


class HistoryStore:
    """Small SQLite store; the database intentionally contains replayable API keys."""

    def __init__(self, path: str | os.PathLike[str] = "ai-tester.db") -> None:
        self.path = Path(path)

    def _connect(self) -> sqlite3.Connection:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        os.chmod(self.path, stat.S_IRUSR | stat.S_IWUSR)
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                compatibility TEXT NOT NULL,
                base_url TEXT NOT NULL,
                api_key TEXT NOT NULL,
                model TEXT NOT NULL,
                message TEXT NOT NULL,
                messages_json TEXT NOT NULL,
                stream INTEGER NOT NULL,
                timeout_seconds INTEGER NOT NULL,
                proxy TEXT,
                temperature REAL NOT NULL,
                max_tokens INTEGER NOT NULL,
                top_p REAL,
                system_prompt TEXT,
                reasoning_effort TEXT,
                message_index INTEGER NOT NULL,
                response_text TEXT NOT NULL,
                latency_ms REAL NOT NULL,
                input_tokens INTEGER,
                output_tokens INTEGER,
                usage_reported INTEGER NOT NULL,
                status TEXT NOT NULL,
                error TEXT,
                error_kind TEXT,
                http_status INTEGER,
                error_explanation TEXT,
                raw_error_body TEXT,
                warning TEXT
            );
            CREATE INDEX IF NOT EXISTS history_created_at_idx
                ON history (created_at DESC, id DESC);
            """
        )
        return connection

    def _read_connection(self) -> sqlite3.Connection | None:
        """Open the store for reading, tolerating a damaged database.

        A GUI must never die because its history file is corrupt, locked by
        another process, or written by an incompatible version. ``CREATE TABLE
        IF NOT EXISTS`` only guards a *missing* table, so a pre-existing table
        with a different shape still raises on the subsequent query. Callers use
        this to degrade to an empty history instead of crashing at startup.
        """
        try:
            return self._connect()
        except (sqlite3.Error, OSError):
            return None

    @staticmethod
    def _request_values(request: TestRequest) -> tuple[Any, ...]:
        return (
            request.compatibility,
            request.base_url,
            request.api_key,
            request.model,
            request.message,
            json.dumps(request.messages, ensure_ascii=False, separators=(",", ":")),
            int(request.stream),
            request.timeout_seconds,
            request.proxy,
            request.temperature,
            request.max_tokens,
            request.top_p,
            request.system_prompt,
            request.reasoning_effort,
        )

    def save_run(self, request: TestRequest, results: list[Result]) -> list[int]:
        """Persist one row per turn result and return the new row IDs.

        Raises on a genuinely unwritable store so callers can report the
        failure; read paths degrade to empty instead (see ``_read_connection``).
        """
        created_at = datetime.now(timezone.utc).isoformat()
        messages = parse_items(request.message)
        if not messages:
            messages = [request.message]
        by_turn = {(result.model, result.message_index): result for result in results}
        ids: list[int] = []
        with self._connect() as connection:
            for result in results:
                index = result.message_index
                current_message = messages[index] if index < len(messages) else request.message
                conversation: list[dict[str, str]] = []
                for prior_index in range(index + 1):
                    prior_message = messages[prior_index] if prior_index < len(messages) else request.message
                    conversation.append({"role": "user", "content": prior_message})
                    if prior_index < index:
                        prior_result = by_turn.get((result.model, prior_index))
                        if prior_result is not None:
                            conversation.append(
                                {
                                    "role": "assistant",
                                    "content": prior_result.response_text,
                                }
                            )
                turn_request = TestRequest(
                    compatibility=request.compatibility,
                    base_url=request.base_url,
                    api_key=request.api_key,
                    model=result.model,
                    message=current_message,
                    stream=request.stream,
                    timeout_seconds=request.timeout_seconds,
                    messages=tuple(conversation),
                    proxy=request.proxy,
                    temperature=request.temperature,
                    max_tokens=request.max_tokens,
                    top_p=request.top_p,
                    system_prompt=request.system_prompt,
                    reasoning_effort=request.reasoning_effort,
                )
                request_values = self._request_values(turn_request)
                cursor = connection.execute(
                    """
                    INSERT INTO history (
                        created_at, compatibility, base_url, api_key, model, message,
                        messages_json, stream, timeout_seconds, proxy, temperature,
                        max_tokens, top_p, system_prompt, reasoning_effort,
                        message_index, response_text, latency_ms, input_tokens,
                        output_tokens, usage_reported, status, error, error_kind,
                        http_status, error_explanation, raw_error_body, warning
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        created_at,
                        *request_values,
                        result.message_index,
                        result.response_text,
                        result.latency_ms,
                        result.input_tokens,
                        result.output_tokens,
                        int(result.usage_reported),
                        "error" if result.error is not None else "ok",
                        result.error,
                        result.error_kind,
                        result.http_status,
                        result.error_explanation,
                        result.raw_error_body,
                        result.warning,
                    ),
                )
                last_id = cursor.lastrowid
                if last_id is None:
                    raise RuntimeError("SQLite did not return a history row id.")
                ids.append(int(last_id))
        return ids

    @staticmethod
    def _row_to_record(row: sqlite3.Row) -> HistoryRow:
        request = TestRequest(
            compatibility=row["compatibility"],
            base_url=row["base_url"],
            api_key=row["api_key"],
            model=row["model"],
            message=row["message"],
            stream=bool(row["stream"]),
            timeout_seconds=row["timeout_seconds"],
            messages=tuple(json.loads(row["messages_json"])),
            proxy=row["proxy"],
            temperature=row["temperature"],
            max_tokens=row["max_tokens"],
            top_p=row["top_p"],
            system_prompt=row["system_prompt"],
            reasoning_effort=row["reasoning_effort"],
        )
        result = Result(
            model=request.model,
            message_index=row["message_index"],
            response_text=row["response_text"],
            latency_ms=row["latency_ms"],
            input_tokens=row["input_tokens"],
            output_tokens=row["output_tokens"],
            usage_reported=bool(row["usage_reported"]),
            error=row["error"],
            error_kind=row["error_kind"],
            http_status=row["http_status"],
            error_explanation=row["error_explanation"],
            raw_error_body=row["raw_error_body"],
            warning=row["warning"],
        )
        return HistoryRow(
            id=row["id"], created_at=row["created_at"], request=request, result=result
        )

    def rows(self, *, newest_first: bool = True) -> list[HistoryRow]:
        order = "DESC" if newest_first else "ASC"
        connection = self._read_connection()
        if connection is None:
            return []
        try:
            with connection:
                raw_rows = connection.execute(
                    f"SELECT * FROM history ORDER BY created_at {order}, id {order}"
                ).fetchall()
        except sqlite3.Error:
            # A damaged or schema-incompatible database must not crash the GUI.
            return []
        records: list[HistoryRow] = []
        for row in raw_rows:
            try:
                records.append(self._row_to_record(row))
            except (KeyError, TypeError, ValueError, json.JSONDecodeError):
                # Skip individual malformed rows rather than losing the whole list.
                continue
        return records

    def delete(self, row_id: int) -> bool:
        """Delete one history row without affecting any other row."""
        connection = self._read_connection()
        if connection is None:
            return False
        try:
            with connection:
                cursor = connection.execute("DELETE FROM history WHERE id = ?", (row_id,))
                return cursor.rowcount > 0
        except sqlite3.Error:
            return False

    def _record_by_id(self, row_id: int) -> HistoryRow | None:
        connection = self._read_connection()
        if connection is None:
            return None
        try:
            with connection:
                row = connection.execute(
                    "SELECT * FROM history WHERE id = ?", (row_id,)
                ).fetchone()
        except sqlite3.Error:
            return None
        if row is None:
            return None
        try:
            return self._row_to_record(row)
        except (KeyError, TypeError, ValueError, json.JSONDecodeError):
            return None

    def document(self, row_id: int) -> dict[str, Any] | None:
        """Serialize one history row through the shared run document contract."""
        from .export import build_document

        record = self._record_by_id(row_id)
        return build_document(record.request, [record.result]) if record is not None else None

    def request_by_id(self, row_id: int) -> TestRequest | None:
        record = self._record_by_id(row_id)
        return record.request if record is not None else None

    def replay_request(self, row_id: int) -> TestRequest | None:
        """Return the exact request snapshot stored for a history row."""
        return self.request_by_id(row_id)

    def latest_request(self) -> TestRequest | None:
        records = self.rows()
        return records[0].request if records else None
