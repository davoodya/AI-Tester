"""PySide6 GUI for AI Tester.

The rendering helpers are deliberately pure and importable without Qt so they can be
unit-tested on headless CI. The widget layer starts only when :func:`main` is called.
"""

from __future__ import annotations

import html
import re
import threading
from collections import defaultdict
from collections.abc import Iterable
from typing import Any

from .engine import Result, TestRequest, parse_items, run_matrix
from .history import HistoryStore


_PERSIAN_RE = re.compile(r"[\u0600-\u06ff\u0750-\u077f\u08a0-\u08ff]")
_CODE_RE = re.compile(
    r"```.*?```|`[^`]*`|\b(?:print|def|import|return|function|const|let)\s*[\(\{:]",
    re.DOTALL,
)


def is_persian(text: str) -> bool:
    """Return whether a response should render right-to-left."""
    if not text or _CODE_RE.search(text):
        return False
    persian = len(_PERSIAN_RE.findall(text))
    letters = len(re.findall(r"\w", text, flags=re.UNICODE))
    return bool(letters and persian / letters >= 0.30)


def token_text(value: int | None) -> str:
    return "not reported" if value is None else str(value)


def history_rows(rows: Iterable[Any]) -> list[tuple[int, str, str, str, str, str, str, str]]:
    """Return the history table view model without depending on Qt."""
    return [
        (
            row.id,
            row.created_at,
            row.request.model,
            row.request.base_url,
            row.request.message,
            f"{row.result.latency_ms} ms",
            f"{token_text(row.result.input_tokens if row.result.usage_reported else None)} / "
            f"{token_text(row.result.output_tokens if row.result.usage_reported else None)}",
            "error" if row.result.error is not None else "ok",
        )
        for row in rows
    ]


def aggregate_results(results: Iterable[Result]) -> dict[str, Any]:
    """Build model-level and whole-run aggregates without guessing missing usage."""
    items = list(results)
    grouped: dict[str, list[Result]] = defaultdict(list)
    for result in items:
        grouped[result.model].append(result)

    def metrics(values: list[Result]) -> dict[str, Any]:
        inputs = [r.input_tokens for r in values if r.usage_reported and r.input_tokens is not None]
        outputs = [r.output_tokens for r in values if r.usage_reported and r.output_tokens is not None]
        return {
            "calls": len(values),
            "failed": sum(r.error is not None for r in values),
            "latency_ms": round(sum(r.latency_ms for r in values), 1),
            "input_tokens": sum(inputs) if inputs else None,
            "output_tokens": sum(outputs) if outputs else None,
        }

    return {
        "total_calls": len(items),
        "failed": sum(item.error is not None for item in items),
        "latency_ms": round(sum(item.latency_ms for item in items), 1),
        "total_input_tokens": metrics(items)["input_tokens"],
        "total_output_tokens": metrics(items)["output_tokens"],
        "models": {model: metrics(values) for model, values in grouped.items()},
    }


def result_html(result: Result, message_preview: str) -> str:
    direction = "rtl" if is_persian(result.response_text) else "ltr"
    response = html.escape(result.response_text)
    status = "error" if result.error is not None else "ok"
    parts = [
        f'<article class="result-card {status}" data-model="{html.escape(result.model)}">',
        f'<div class="result-head"><strong>{html.escape(result.model)}</strong>',
        f'<span>Turn {result.message_index + 1}</span></div>',
        f'<div class="message-preview">Prompt: {html.escape(message_preview)}</div>',
        f'<pre class="response" dir="{direction}">{response}</pre>',
        f'<div class="metrics">Latency: {result.latency_ms} ms · Input: '
        f'{token_text(result.input_tokens if result.usage_reported else None)} · '
        f'Output: {token_text(result.output_tokens if result.usage_reported else None)}</div>',
    ]
    if result.warning:
        parts.append(f'<div class="warning">Warning: {html.escape(result.warning)}</div>')
    if result.error is not None:
        parts.append(
            f'<div class="error">Error ({html.escape(result.error_kind or "unknown")}): '
            f'{html.escape(result.error)}</div>'
        )
        if result.error_explanation:
            parts.append(f'<div class="explanation">Why: {html.escape(result.error_explanation)}</div>')
        if result.raw_error_body is not None:
            parts.append(f'<pre class="provider-error">{html.escape(result.raw_error_body)}</pre>')
    parts.append("</article>")
    return "".join(parts)


def render_results(request: TestRequest, results: Iterable[Result]) -> str:
    """Render the shared result model as safe HTML for the GUI results pane."""
    items = list(results)
    messages = [item.strip() for item in request.message.split(",") if item.strip()]
    summary = aggregate_results(items)
    model_cards = []
    for model, model_results in _grouped(items).items():
        model_cards.append(
            f'<section class="model-group"><h2>{html.escape(model)}</h2>'
            + "".join(
                result_html(
                    result,
                    messages[result.message_index]
                    if result.message_index < len(messages)
                    else request.message,
                )
                for result in model_results
            )
            + "</section>"
        )
    return (
        "<style>"
        ".results{font-family:system-ui,sans-serif;color:#e5e7eb}"
        ".model-group{margin:18px 0}.result-card{background:#172033;border:1px solid #29364d;"
        "border-radius:12px;padding:14px;margin:10px 0}.result-head{display:flex;justify-content:space-between}"
        ".response{white-space:pre-wrap;overflow-wrap:anywhere;background:#0d1422;padding:12px;"
        "border-radius:8px;line-height:1.55}.metrics,.message-preview{color:#9fb0c9;font-size:12px}"
        ".error{color:#ff9a9a}.warning{color:#ffd479}.explanation{color:#c5d4ec}"
        ".provider-error{white-space:pre-wrap;color:#ffb0b0}.summary{color:#9fb0c9}"
        "</style>"
        f'<div class="results"><div class="summary">{summary["total_calls"]} calls · '
        f'{summary["failed"]} failed · latency {summary["latency_ms"]} ms · '
        f'input {token_text(summary["total_input_tokens"])} · '
        f'output {token_text(summary["total_output_tokens"])}</div>'
        + "".join(model_cards)
        + "</div>"
    )


def _grouped(results: Iterable[Result]) -> dict[str, list[Result]]:
    grouped: dict[str, list[Result]] = defaultdict(list)
    for result in results:
        grouped[result.model].append(result)
    return grouped


def _create_window_class(*, history_path="ai-tester.db"):
    try:
        from PySide6 import QtCore
        from PySide6.QtCore import QThread, Signal
        from PySide6.QtWidgets import (
            QApplication,
            QCheckBox,
            QComboBox,
            QFormLayout,
            QGroupBox,
            QHBoxLayout,
            QHeaderView,
            QLabel,
            QLineEdit,
            QListWidget,
            QMainWindow,
            QMessageBox,
            QPushButton,
            QRadioButton,
            QSpinBox,
            QTableWidget,
            QTableWidgetItem,
            QTextEdit,
            QToolButton,
            QVBoxLayout,
            QWidget,
        )
    except ImportError as exc:
        raise RuntimeError(
            "PySide6 is required for the GUI. Install the GUI dependency with "
            "`uv pip install PySide6` in the project virtual environment."
        ) from exc

    class RunWorker(QThread):
        completed = Signal(object)
        failed = Signal(str)
        stopped = Signal()

        def __init__(self, request: TestRequest, parent=None):
            super().__init__(parent)
            self.request = request
            self._stop = threading.Event()

        def stop(self) -> None:
            self._stop.set()

        def run(self) -> None:
            try:
                if self._stop.is_set():
                    self.stopped.emit()
                    return
                results = run_matrix(self.request)
                if self._stop.is_set():
                    self.stopped.emit()
                else:
                    self.completed.emit(results)
            except Exception as exc:
                self.failed.emit(str(exc))

    class MainWindow(QMainWindow):
        def __init__(self, parent=None):
            super().__init__(parent)
            self.setWindowTitle("AI Tester")
            self.resize(1180, 820)
            self.worker: RunWorker | None = None
            self.history_store = HistoryStore(history_path)
            self._build_ui()

        def _build_ui(self) -> None:
            root = QWidget()
            layout = QVBoxLayout(root)
            layout.setContentsMargins(22, 20, 22, 20)
            layout.setSpacing(14)

            title = QLabel("AI Tester")
            title.setObjectName("title")
            subtitle = QLabel("Fast, provider-agnostic endpoint checks")
            subtitle.setObjectName("subtitle")
            layout.addWidget(title)
            layout.addWidget(subtitle)

            form_group = QGroupBox("Request")
            form = QFormLayout(form_group)
            self.openai_radio = QRadioButton("OpenAI compatible")
            self.anthropic_radio = QRadioButton("Anthropic compatible")
            self.openai_radio.setChecked(True)
            type_row = QHBoxLayout()
            type_row.addWidget(self.openai_radio)
            type_row.addWidget(self.anthropic_radio)
            type_row.addStretch()
            form.addRow("API type", type_row)
            self.base_url = QLineEdit("https://provider.example/v1")
            self.api_key = QLineEdit()
            self.api_key.setEchoMode(QLineEdit.EchoMode.Password)
            self.api_key.setPlaceholderText("API key")
            self.model = QLineEdit()
            self.model.setPlaceholderText("model-a, model-b")
            self.proxy = QLineEdit()
            self.proxy.setPlaceholderText("Optional: http://host:port")
            form.addRow("Base URL", self.base_url)
            form.addRow("API key", self.api_key)
            form.addRow("Models", self.model)
            form.addRow("Proxy", self.proxy)
            layout.addWidget(form_group)

            messages_group = QGroupBox("Messages")
            messages_layout = QVBoxLayout(messages_group)
            self.messages: list[QTextEdit] = []
            self._add_message_widget(messages_layout)
            add_message = QPushButton("+ Add message")
            add_message.clicked.connect(lambda: self._add_message_widget(messages_layout))
            messages_layout.addWidget(add_message)
            layout.addWidget(messages_group)

            advanced = QToolButton()
            advanced.setText("Advanced")
            advanced.setCheckable(True)
            advanced.setToolButtonStyle(QtCore.Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            advanced.setArrowType(QtCore.Qt.ArrowType.RightArrow)
            layout.addWidget(advanced)
            advanced_box = QGroupBox("Advanced parameters")
            advanced_box.setVisible(False)
            advanced.toggled.connect(advanced_box.setVisible)
            advanced.toggled.connect(
                lambda checked: advanced.setArrowType(
                    QtCore.Qt.ArrowType.DownArrow if checked else QtCore.Qt.ArrowType.RightArrow
                )
            )
            advanced_form = QFormLayout(advanced_box)
            self.temperature = QLineEdit("0.3")
            self.max_tokens = QSpinBox()
            self.max_tokens.setRange(1, 10_000_000)
            self.max_tokens.setValue(1024)
            self.top_p = QLineEdit()
            self.system_prompt = QLineEdit()
            self.effort = QComboBox()
            self.effort.addItems(["Unset", "High", "Medium", "Low", "Extra High", "XHigh", "MAX", "Ultra", "Custom"])
            self.custom_effort = QLineEdit()
            self.custom_effort.setPlaceholderText("Custom literal value")
            self.custom_effort.setVisible(False)
            self.effort.currentTextChanged.connect(
                lambda value: self.custom_effort.setVisible(value == "Custom")
            )
            advanced_form.addRow("Temperature", self.temperature)
            advanced_form.addRow("Max tokens", self.max_tokens)
            advanced_form.addRow("Top-p", self.top_p)
            advanced_form.addRow("System prompt", self.system_prompt)
            advanced_form.addRow("Reasoning effort", self.effort)
            advanced_form.addRow("", self.custom_effort)
            layout.addWidget(advanced_box)

            controls = QHBoxLayout()
            self.stream = QCheckBox("Streaming")
            self.run_button = QPushButton("Run test")
            self.run_button.setObjectName("runButton")
            self.stop_button = QPushButton("Stop")
            self.stop_button.setEnabled(False)
            controls.addWidget(self.stream)
            controls.addStretch()
            controls.addWidget(self.stop_button)
            controls.addWidget(self.run_button)
            layout.addLayout(controls)
            self.status = QLabel("Ready")
            layout.addWidget(self.status)
            self.results = QTextEdit()
            self.results.setReadOnly(True)
            self.results.setAcceptRichText(True)
            layout.addWidget(self.results, 1)

            history_group = QGroupBox("History")
            history_layout = QVBoxLayout(history_group)
            self.history_notice = QLabel(
                f"Credential-bearing history file: {self.history_store.path}. "
                "Keep it private; it contains API keys for exact replay."
            )
            self.history_notice.setWordWrap(True)
            history_layout.addWidget(self.history_notice)
            self.history_table = QTableWidget(0, 8)
            self.history_table.setHorizontalHeaderLabels(
                ["Timestamp", "Endpoint", "Model", "Message", "Latency", "Tokens", "Status", "Actions"]
            )
            self.history_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
            self.history_table.horizontalHeader().setStretchLastSection(False)
            self.history_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
            self.history_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
            history_layout.addWidget(self.history_table)
            layout.addWidget(history_group)
            self._refresh_history()
            self.setCentralWidget(root)
            self.setStyleSheet(
                "QMainWindow{background:#0b1220;color:#e5e7eb}"
                "QGroupBox{border:1px solid #29364d;border-radius:12px;margin-top:12px;padding:12px}"
                "QLineEdit,QTextEdit,QSpinBox,QComboBox{background:#111c2e;color:#e5e7eb;"
                "border:1px solid #334155;border-radius:8px;padding:8px}"
                "QPushButton{background:#2563eb;border:0;border-radius:8px;padding:9px 16px}"
                "QPushButton:disabled{background:#334155;color:#94a3b8}"
                "QLabel#title{font-size:26px;font-weight:700}QLabel#subtitle{color:#94a3b8}"
                "QToolButton{background:#172033;border:1px solid #29364d;border-radius:8px;padding:8px;text-align:left}"
            )
            self.run_button.clicked.connect(self._run)
            self.stop_button.clicked.connect(self._stop)
            self.history_table.cellDoubleClicked.connect(self._replay_selected)

        def _refresh_history(self) -> None:
            rows = history_rows(self.history_store.rows())
            self.history_table.setRowCount(len(rows))
            for row_index, (row_id, timestamp, model, endpoint, message, latency, tokens, status) in enumerate(rows):
                values = [timestamp, endpoint, model, message, latency, tokens, status]
                for column, value in enumerate(values):
                    item = QTableWidgetItem(str(value))
                    if column == 0:
                        item.setData(QtCore.Qt.ItemDataRole.UserRole, row_id)
                    self.history_table.setItem(row_index, column, item)
                action_widget = QWidget()
                action_layout = QHBoxLayout(action_widget)
                action_layout.setContentsMargins(2, 2, 2, 2)
                replay = QPushButton("Replay")
                replay.clicked.connect(lambda _checked=False, rid=row_id: self._start_replay(rid))
                delete = QPushButton("Delete")
                delete.clicked.connect(lambda _checked=False, rid=row_id: self._delete_history_row(rid))
                action_layout.addWidget(replay)
                action_layout.addWidget(delete)
                self.history_table.setCellWidget(row_index, 7, action_widget)

        def _replay_selected(self, row: int, _column: int) -> None:
            item = self.history_table.item(row, 0)
            if item is not None:
                self._start_replay(int(item.data(QtCore.Qt.ItemDataRole.UserRole) or 0))

        def _delete_history_row(self, row_id: int) -> None:
            if self.history_store.delete(row_id):
                self._refresh_history()
                self.status.setText(f"Deleted history row {row_id}")

        def _start_replay(self, row_id: int, run_callback=None) -> None:
            request = self.history_store.replay_request(row_id)
            if request is None:
                self.status.setText("History row not found")
                return
            if run_callback is not None:
                run_callback(request)
                return
            if self.worker is not None:
                self.status.setText("A run is already in progress")
                return
            self.worker = RunWorker(request, self)
            self.worker.completed.connect(self._complete)
            self.worker.failed.connect(self._failed)
            self.worker.stopped.connect(self._stopped)
            self.run_button.setEnabled(False)
            self.stop_button.setEnabled(True)
            self.status.setText(f"Replaying history row {row_id}…")
            self.worker.start()

        def _add_message_widget(self, layout) -> None:
            field = QTextEdit()
            field.setPlaceholderText("Enter a message…")
            field.setMinimumHeight(88)
            field.setLayoutDirection(QtCore.Qt.LayoutDirection.RightToLeft)
            field.setAlignment(QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignTop)
            row = QWidget()
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(0, 0, 0, 0)
            row_layout.addWidget(field, 1)
            remove = QPushButton("Remove")
            remove.setEnabled(len(self.messages) > 0)
            remove.clicked.connect(lambda: self._remove_message(field, row, remove, layout))
            row_layout.addWidget(remove)
            self.messages.append(field)
            layout.insertWidget(layout.count() - 1, row)

        def _remove_message(self, field, row, button, layout) -> None:
            if field not in self.messages:
                return
            self.messages.remove(field)
            row.deleteLater()
            for index, item in enumerate(self.messages):
                item.parentWidget().findChildren(QPushButton)[-1].setEnabled(index > 0 or len(self.messages) > 1)

        def _request(self) -> TestRequest:
            messages = [field.toPlainText().strip() for field in self.messages if field.toPlainText().strip()]
            effort = None if self.effort.currentText() in {"Unset", "Custom"} else self.effort.currentText()
            if self.effort.currentText() == "Custom":
                effort = self.custom_effort.text().strip() or None
            top_p = float(self.top_p.text()) if self.top_p.text().strip() else None
            return TestRequest(
                compatibility="anthropic" if self.anthropic_radio.isChecked() else "openai",
                base_url=self.base_url.text().strip(),
                api_key=self.api_key.text(),
                model=self.model.text().strip(),
                message=",".join(messages),
                stream=self.stream.isChecked(),
                temperature=float(self.temperature.text()),
                max_tokens=self.max_tokens.value(),
                top_p=top_p,
                system_prompt=self.system_prompt.text().strip() or None,
                reasoning_effort=effort,
                proxy=self.proxy.text().strip() or None,
            )

        def _run(self) -> None:
            if self.worker is not None:
                return
            try:
                request = self._request()
            except Exception as exc:
                self.status.setText(f"Input error: {exc}")
                return
            self.worker = RunWorker(request, self)
            self.worker.completed.connect(self._complete)
            self.worker.failed.connect(self._failed)
            self.worker.stopped.connect(self._stopped)
            self.run_button.setEnabled(False)
            self.stop_button.setEnabled(True)
            self.status.setText("Running in background…")
            self.worker.start()

        def _stop(self) -> None:
            if self.worker is not None:
                self.worker.stop()
                self.status.setText("Stopping…")

        def _complete(self, results: list[Result]) -> None:
            request = self.worker.request if self.worker else None
            if request is not None:
                self.history_store.save_run(request, results)
                self._refresh_history()
            self.results.setHtml(render_results(request, results) if request else "")
            self.status.setText(f"Finished: {len(results)} result(s)")
            self._reset_worker()

        def _failed(self, message: str) -> None:
            self.status.setText(f"Run failed: {message}")
            self._reset_worker()

        def _stopped(self) -> None:
            self.status.setText("Stopped")
            self._reset_worker()

        def _reset_worker(self) -> None:
            self.run_button.setEnabled(True)
            self.stop_button.setEnabled(False)
            if self.worker is not None:
                self.worker.deleteLater()
            self.worker = None

        def closeEvent(self, event) -> None:
            if self.worker is not None:
                self.worker.stop()
                self.worker.wait(1500)
            super().closeEvent(event)

    return MainWindow


def main() -> int:
    """Launch the desktop GUI without touching Windows-only APIs."""
    try:
        from PySide6.QtWidgets import QApplication
    except ImportError as exc:
        raise RuntimeError(
            "PySide6 is required for the GUI. Install the GUI dependency with "
            "`uv pip install PySide6` in the project virtual environment."
        ) from exc
    app = QApplication.instance() or QApplication([])
    window = _create_window_class()()
    window.show()
    return int(app.exec())
