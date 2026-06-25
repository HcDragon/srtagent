"""
Settings dialog.

Tabbed form exposing all configuration groups.
Changes are staged locally; only saved when the user clicks Apply/OK.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from srt_agent.config import Settings
from srt_agent.constants import LANGUAGE_DISPLAY_NAMES, WHISPER_MODEL_INFO
from srt_agent.enums import AppTheme, ComputeDevice, ComputeType, LogLevel, WhisperModel
from srt_agent.infrastructure.logging import get_logger

log = get_logger(__name__)


class SettingsDialog(QDialog):
    """
    Full settings editor.

    Signals:
        settings_saved(Settings): Emitted when the user clicks OK or Apply
                                   with the updated Settings object.
    """

    settings_saved = Signal(object)  # Settings

    def __init__(self, settings: Settings, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._settings = settings
        self.setWindowTitle("Settings")
        self.setMinimumSize(620, 520)
        self._build_ui()
        self._populate(settings)

    # ── UI construction ──────────────────────────────────────────────────────

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        self._tabs = QTabWidget()

        self._tabs.addTab(self._build_general_tab(),      "General")
        self._tabs.addTab(self._build_paths_tab(),        "Paths")
        self._tabs.addTab(self._build_transcription_tab(),"Transcription")
        self._tabs.addTab(self._build_subtitle_tab(),     "Subtitles")
        self._tabs.addTab(self._build_ollama_tab(),       "Ollama / LLM")
        self._tabs.addTab(self._build_translation_tab(),  "Translation")
        self._tabs.addTab(self._build_watcher_tab(),      "File Watcher")

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok |
            QDialogButtonBox.StandardButton.Apply |
            QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._on_ok)
        buttons.rejected.connect(self.reject)
        buttons.button(QDialogButtonBox.StandardButton.Apply).clicked.connect(self._on_apply)

        layout.addWidget(self._tabs)
        layout.addWidget(buttons)

    # ── Tab builders ─────────────────────────────────────────────────────────

    def _build_general_tab(self) -> QWidget:
        w = QWidget()
        form = QFormLayout(w)
        self._theme_combo = QComboBox()
        for t in AppTheme:
            self._theme_combo.addItem(t.value.capitalize(), t)
        self._log_level_combo = QComboBox()
        for lvl in LogLevel:
            self._log_level_combo.addItem(lvl.value, lvl)
        self._log_to_file_cb = QCheckBox("Write logs to file")
        form.addRow("Theme:", self._theme_combo)
        form.addRow("Log level:", self._log_level_combo)
        form.addRow("", self._log_to_file_cb)
        return w

    def _build_paths_tab(self) -> QWidget:
        w = QWidget()
        form = QFormLayout(w)
        self._input_dir  = self._dir_row(form, "Input folder:")
        self._output_dir = self._dir_row(form, "Output folder:")
        self._temp_dir   = self._dir_row(form, "Temp folder:")
        self._models_dir = self._dir_row(form, "Models folder:")
        return w

    def _build_transcription_tab(self) -> QWidget:
        w = QWidget()
        form = QFormLayout(w)
        self._model_combo = QComboBox()
        for m in WhisperModel:
            info = WHISPER_MODEL_INFO.get(m.value, {})
            label = f"{m.value}  ({info.get('params','')}, {info.get('speed','')})"
            self._model_combo.addItem(label, m)
        self._device_combo = QComboBox()
        for d in ComputeDevice:
            if d != ComputeDevice.AUTO:
                self._device_combo.addItem(d.value, d)
        self._compute_combo = QComboBox()
        for c in ComputeType:
            if c != ComputeType.AUTO:
                self._compute_combo.addItem(c.value, c)
        self._lang_edit = QLineEdit()
        self._lang_edit.setPlaceholderText("Leave empty for auto-detect")
        self._beam_spin = QSpinBox()
        self._beam_spin.setRange(1, 20)
        self._vad_cb = QCheckBox("Enable VAD filter")
        self._threads_spin = QSpinBox()
        self._threads_spin.setRange(1, 64)
        form.addRow("Model:", self._model_combo)
        form.addRow("Device:", self._device_combo)
        form.addRow("Compute type:", self._compute_combo)
        form.addRow("Language:", self._lang_edit)
        form.addRow("Beam size:", self._beam_spin)
        form.addRow("Threads:", self._threads_spin)
        form.addRow("", self._vad_cb)
        return w

    def _build_subtitle_tab(self) -> QWidget:
        w = QWidget()
        form = QFormLayout(w)
        self._max_len_spin = QSpinBox()
        self._max_len_spin.setRange(20, 80)
        self._max_lines_spin = QSpinBox()
        self._max_lines_spin.setRange(1, 3)
        self._min_dur_spin = QSpinBox()
        self._min_dur_spin.setRange(0, 5000)
        self._min_dur_spin.setSuffix(" ms")
        self._gap_spin = QSpinBox()
        self._gap_spin.setRange(0, 1000)
        self._gap_spin.setSuffix(" ms")
        self._fmt_srt_cb  = QCheckBox("SRT")
        self._fmt_vtt_cb  = QCheckBox("VTT")
        self._fmt_ass_cb  = QCheckBox("ASS")
        fmt_row = QHBoxLayout()
        for cb in (self._fmt_srt_cb, self._fmt_vtt_cb, self._fmt_ass_cb):
            fmt_row.addWidget(cb)
        fmt_row.addStretch()
        fmt_widget = QWidget()
        fmt_widget.setLayout(fmt_row)
        form.addRow("Max line length:", self._max_len_spin)
        form.addRow("Max lines:", self._max_lines_spin)
        form.addRow("Min duration:", self._min_dur_spin)
        form.addRow("Gap merge:", self._gap_spin)
        form.addRow("Output formats:", fmt_widget)
        return w

    def _build_ollama_tab(self) -> QWidget:
        w = QWidget()
        form = QFormLayout(w)
        self._ollama_enabled_cb   = QCheckBox("Enable Ollama enhancement")
        self._ollama_url_edit     = QLineEdit()
        self._ollama_model_edit   = QLineEdit()
        self._ollama_timeout_spin = QSpinBox()
        self._ollama_timeout_spin.setRange(10, 600)
        self._ollama_timeout_spin.setSuffix(" s")
        self._ollama_batch_spin   = QSpinBox()
        self._ollama_batch_spin.setRange(20, 50)
        self._ollama_grammar_cb   = QCheckBox("Grammar correction")
        self._ollama_punct_cb     = QCheckBox("Punctuation improvement")
        self._ollama_filler_cb    = QCheckBox("Filler-word removal")
        form.addRow("", self._ollama_enabled_cb)
        form.addRow("Base URL:", self._ollama_url_edit)
        form.addRow("Model:", self._ollama_model_edit)
        form.addRow("Timeout:", self._ollama_timeout_spin)
        form.addRow("Batch size:", self._ollama_batch_spin)
        form.addRow("", self._ollama_grammar_cb)
        form.addRow("", self._ollama_punct_cb)
        form.addRow("", self._ollama_filler_cb)
        return w

    def _build_translation_tab(self) -> QWidget:
        w = QWidget()
        form = QFormLayout(w)
        self._trans_enabled_cb = QCheckBox("Enable translation")
        self._trans_lang_combo = QComboBox()
        for code, name in LANGUAGE_DISPLAY_NAMES.items():
            self._trans_lang_combo.addItem(f"{name} ({code})", code)
        self._trans_batch_spin = QSpinBox()
        self._trans_batch_spin.setRange(20, 50)
        form.addRow("", self._trans_enabled_cb)
        form.addRow("Target language:", self._trans_lang_combo)
        form.addRow("Batch size:", self._trans_batch_spin)
        return w

    def _build_watcher_tab(self) -> QWidget:
        w = QWidget()
        form = QFormLayout(w)
        self._watcher_enabled_cb  = QCheckBox("Enable folder watcher")
        self._watcher_recursive_cb= QCheckBox("Watch subfolders")
        self._watcher_poll_spin   = QDoubleSpinBox()
        self._watcher_poll_spin.setRange(0.5, 60.0)
        self._watcher_poll_spin.setSuffix(" s")
        self._watcher_debounce_spin = QDoubleSpinBox()
        self._watcher_debounce_spin.setRange(0.5, 30.0)
        self._watcher_debounce_spin.setSuffix(" s")
        form.addRow("", self._watcher_enabled_cb)
        form.addRow("", self._watcher_recursive_cb)
        form.addRow("Poll interval:", self._watcher_poll_spin)
        form.addRow("Debounce:", self._watcher_debounce_spin)
        return w

    # ── Populate / collect ───────────────────────────────────────────────────

    def _populate(self, s: Settings) -> None:
        # General
        _set_combo_by_data(self._theme_combo, s.app.theme)
        _set_combo_by_data(self._log_level_combo, s.app.log_level)
        self._log_to_file_cb.setChecked(s.app.log_to_file)
        # Paths
        self._input_dir.setText(str(s.paths.input_dir))
        self._output_dir.setText(str(s.paths.output_dir))
        self._temp_dir.setText(str(s.paths.temp_dir))
        self._models_dir.setText(str(s.paths.models_dir))
        # Transcription
        _set_combo_by_data(self._model_combo, s.transcription.model)
        _set_combo_by_data(self._device_combo, s.transcription.device)
        _set_combo_by_data(self._compute_combo, s.transcription.compute_type)
        self._lang_edit.setText(s.transcription.language)
        self._beam_spin.setValue(s.transcription.beam_size)
        self._threads_spin.setValue(s.transcription.threads)
        self._vad_cb.setChecked(s.transcription.vad_filter)
        # Subtitle
        self._max_len_spin.setValue(s.subtitle.max_line_length)
        self._max_lines_spin.setValue(s.subtitle.max_lines)
        self._min_dur_spin.setValue(s.subtitle.min_duration_ms)
        self._gap_spin.setValue(s.subtitle.gap_merge_ms)
        self._fmt_srt_cb.setChecked("srt" in s.subtitle.formats)
        self._fmt_vtt_cb.setChecked("vtt" in s.subtitle.formats)
        self._fmt_ass_cb.setChecked("ass" in s.subtitle.formats)
        # Ollama
        self._ollama_enabled_cb.setChecked(s.ollama.enabled)
        self._ollama_url_edit.setText(s.ollama.base_url)
        self._ollama_model_edit.setText(s.ollama.model)
        self._ollama_timeout_spin.setValue(s.ollama.timeout_seconds)
        self._ollama_batch_spin.setValue(s.ollama.batch_size)
        self._ollama_grammar_cb.setChecked(s.ollama.grammar_correction)
        self._ollama_punct_cb.setChecked(s.ollama.punctuation)
        self._ollama_filler_cb.setChecked(s.ollama.filler_word_removal)
        # Translation
        self._trans_enabled_cb.setChecked(s.translation.enabled)
        _set_combo_by_value(self._trans_lang_combo, s.translation.target_language)
        self._trans_batch_spin.setValue(s.translation.batch_size)
        # Watcher
        self._watcher_enabled_cb.setChecked(s.watcher.enabled)
        self._watcher_recursive_cb.setChecked(s.watcher.recursive)
        self._watcher_poll_spin.setValue(s.watcher.poll_interval_seconds)
        self._watcher_debounce_spin.setValue(s.watcher.debounce_seconds)

    def _collect(self) -> Settings:
        s = self._settings.model_copy(deep=True)
        # General
        s.app.theme     = self._theme_combo.currentData()
        s.app.log_level = self._log_level_combo.currentData()
        s.app.log_to_file = self._log_to_file_cb.isChecked()
        # Paths
        s.paths.input_dir  = Path(self._input_dir.text())
        s.paths.output_dir = Path(self._output_dir.text())
        s.paths.temp_dir   = Path(self._temp_dir.text())
        s.paths.models_dir = Path(self._models_dir.text())
        # Transcription
        s.transcription.model        = self._model_combo.currentData()
        s.transcription.device       = self._device_combo.currentData()
        s.transcription.compute_type = self._compute_combo.currentData()
        s.transcription.language     = self._lang_edit.text().strip()
        s.transcription.beam_size    = self._beam_spin.value()
        s.transcription.threads      = self._threads_spin.value()
        s.transcription.vad_filter   = self._vad_cb.isChecked()
        # Subtitle
        s.subtitle.max_line_length = self._max_len_spin.value()
        s.subtitle.max_lines       = self._max_lines_spin.value()
        s.subtitle.min_duration_ms = self._min_dur_spin.value()
        s.subtitle.gap_merge_ms    = self._gap_spin.value()
        fmts = []
        if self._fmt_srt_cb.isChecked(): fmts.append("srt")
        if self._fmt_vtt_cb.isChecked(): fmts.append("vtt")
        if self._fmt_ass_cb.isChecked(): fmts.append("ass")
        s.subtitle.formats = fmts
        # Ollama
        s.ollama.enabled           = self._ollama_enabled_cb.isChecked()
        s.ollama.base_url          = self._ollama_url_edit.text().strip()
        s.ollama.model             = self._ollama_model_edit.text().strip()
        s.ollama.timeout_seconds   = self._ollama_timeout_spin.value()
        s.ollama.batch_size        = self._ollama_batch_spin.value()
        s.ollama.grammar_correction= self._ollama_grammar_cb.isChecked()
        s.ollama.punctuation       = self._ollama_punct_cb.isChecked()
        s.ollama.filler_word_removal=self._ollama_filler_cb.isChecked()
        # Translation
        s.translation.enabled         = self._trans_enabled_cb.isChecked()
        s.translation.target_language = self._trans_lang_combo.currentData()
        s.translation.batch_size      = self._trans_batch_spin.value()
        # Watcher
        s.watcher.enabled              = self._watcher_enabled_cb.isChecked()
        s.watcher.recursive            = self._watcher_recursive_cb.isChecked()
        s.watcher.poll_interval_seconds= self._watcher_poll_spin.value()
        s.watcher.debounce_seconds     = self._watcher_debounce_spin.value()
        return s

    # ── Actions ──────────────────────────────────────────────────────────────

    def _on_apply(self) -> None:
        updated = self._collect()
        self._settings = updated
        self.settings_saved.emit(updated)
        log.info("Settings applied.")

    def _on_ok(self) -> None:
        self._on_apply()
        self.accept()

    # ── Helpers ──────────────────────────────────────────────────────────────

    def _dir_row(self, form: QFormLayout, label: str) -> QLineEdit:
        row = QHBoxLayout()
        edit = QLineEdit()
        btn  = QPushButton("Browse…")
        btn.setFixedWidth(80)
        row.addWidget(edit)
        row.addWidget(btn)
        container = QWidget()
        container.setLayout(row)
        form.addRow(label, container)
        btn.clicked.connect(lambda: self._browse_dir(edit))
        return edit

    @staticmethod
    def _browse_dir(edit: QLineEdit) -> None:
        d = QFileDialog.getExistingDirectory(None, "Select Folder", edit.text())
        if d:
            edit.setText(d)


# ── Utility helpers ───────────────────────────────────────────────────────────

def _set_combo_by_data(combo: QComboBox, value: object) -> None:
    for i in range(combo.count()):
        if combo.itemData(i) == value:
            combo.setCurrentIndex(i)
            return


def _set_combo_by_value(combo: QComboBox, value: str) -> None:
    for i in range(combo.count()):
        if combo.itemData(i) == value:
            combo.setCurrentIndex(i)
            return
