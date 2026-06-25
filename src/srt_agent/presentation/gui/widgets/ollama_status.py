"""Ollama connection status indicator widget."""

from __future__ import annotations

from PySide6.QtCore import QTimer, Signal, Slot, QThread, QObject
from PySide6.QtWidgets import QHBoxLayout, QLabel, QWidget

import httpx


class _PingWorker(QObject):
    """Background ping worker — runs in a QThread."""

    result = Signal(bool)

    def __init__(self, url: str, timeout: float = 3.0) -> None:
        super().__init__()
        self._url = url.rstrip("/") + "/api/tags"
        self._timeout = timeout

    @Slot()
    def ping(self) -> None:
        try:
            resp = httpx.get(self._url, timeout=self._timeout)
            self.result.emit(resp.status_code == 200)
        except Exception:
            self.result.emit(False)


class OllamaStatusWidget(QWidget):
    """
    Small status pill showing whether Ollama is reachable.

    Polls every *poll_interval_ms* milliseconds in a background thread.
    Emits ``status_changed(bool)`` when connectivity changes.
    """

    status_changed = Signal(bool)

    def __init__(
        self,
        base_url: str = "http://localhost:11434",
        poll_interval_ms: int = 10_000,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._url = base_url
        self._online = False
        self._dot_phase = 0

        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 2, 6, 2)
        layout.setSpacing(6)

        self._dot = QLabel("●")
        self._dot.setFixedWidth(14)
        self._label = QLabel("Ollama: checking…")
        self._label.setObjectName("subheading")

        layout.addWidget(self._dot)
        layout.addWidget(self._label)

        # Poll timer
        self._poll_timer = QTimer(self)
        self._poll_timer.setInterval(poll_interval_ms)
        self._poll_timer.timeout.connect(self._do_ping)

        # Animate dot while checking
        self._anim_timer = QTimer(self)
        self._anim_timer.setInterval(500)
        self._anim_timer.timeout.connect(self._animate_dot)

        # Background thread
        self._thread = QThread(self)
        self._worker = _PingWorker(base_url)
        self._worker.moveToThread(self._thread)
        self._worker.result.connect(self._on_result)
        self._thread.start()

        self._do_ping()
        self._poll_timer.start()

    def _do_ping(self) -> None:
        self._anim_timer.start()
        # Invoke ping in worker thread
        from PySide6.QtCore import QMetaObject, Qt
        QMetaObject.invokeMethod(self._worker, "ping", Qt.ConnectionType.QueuedConnection)

    @Slot()
    def _animate_dot(self) -> None:
        phases = ["●", "○", "●", "○"]
        self._dot_phase = (self._dot_phase + 1) % len(phases)
        self._dot.setText(phases[self._dot_phase])
        self._dot.setStyleSheet("color: #888;")

    @Slot(bool)
    def _on_result(self, online: bool) -> None:
        self._anim_timer.stop()
        if online != self._online:
            self._online = online
            self.status_changed.emit(online)
        self._update_ui()

    def _update_ui(self) -> None:
        if self._online:
            self._dot.setText("●")
            self._dot.setStyleSheet("color: #a6e3a1;")
            self._label.setText("Ollama: online")
        else:
            self._dot.setText("●")
            self._dot.setStyleSheet("color: #f38ba8;")
            self._label.setText("Ollama: offline")

    def is_online(self) -> bool:
        return self._online

    def closeEvent(self, event: object) -> None:  # type: ignore[override]
        self._poll_timer.stop()
        self._anim_timer.stop()
        self._thread.quit()
        self._thread.wait(2000)
        super().closeEvent(event)  # type: ignore[arg-type]
