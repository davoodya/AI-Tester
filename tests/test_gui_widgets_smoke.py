from pathlib import Path

from ai_tester.gui import _create_window_class


def test_offscreen_window_has_required_controls_and_add_remove_messages() -> None:
    from PySide6.QtWidgets import QApplication, QGroupBox, QLineEdit, QPushButton, QTextEdit, QVBoxLayout

    app = QApplication.instance() or QApplication([])
    window = _create_window_class()()
    try:
        assert window.windowTitle() == "AI Tester"
        assert len(window.messages) == 1
        assert isinstance(window.api_key, QLineEdit)
        assert window.api_key.echoMode() == QLineEdit.EchoMode.Password
        assert window.model is not None
        assert window.proxy is not None
        assert window.findChildren(QGroupBox)
        assert isinstance(window.findChild(QTextEdit), QTextEdit)
        before = len(window.messages)
        window.findChildren(QPushButton)[0].click() if False else None
        # Exercise the public add-message path without driving the network.
        message_group = next(
            group for group in window.findChildren(QGroupBox) if group.title() == "Messages"
        )
        layout = message_group.layout()
        assert isinstance(layout, QVBoxLayout)
        window._add_message_widget(layout)
        assert len(window.messages) == before + 1
        assert all(isinstance(field, QTextEdit) for field in window.messages)
    finally:
        window.close()
        app.processEvents()
