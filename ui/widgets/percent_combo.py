"""Dropdown that picks a battery-threshold percent from a fixed list.

Keeps the QSpinBox-style API (value / setValue / valueChanged / minimum /
maximum) so SettingsView and its tests can switch without rewriting callers.
Unknown saved values snap to the nearest preset instead of inventing a new one.
"""
from typing import Iterable

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import QComboBox

from utils.helpers import nearest_preset


class PercentCombo(QComboBox):
    """QComboBox of percent presets with a spin-box compatible surface."""

    valueChanged = pyqtSignal(int)

    def __init__(self, options: Iterable[int], current=None, default: int = 0, parent=None):
        super().__init__(parent)
        self.setObjectName("accentComboBox")
        self._options = tuple(int(option) for option in options)
        self._default = int(default if default in self._options else (self._options[0] if self._options else 0))
        self._updating = False
        for option in self._options:
            self.addItem(f"{option} %", option)
        self._select(nearest_preset(current, self._options, self._default), emit_signal=False)
        self.currentIndexChanged.connect(self._emit_value_changed)

    def preset_values(self) -> tuple:
        return self._options

    def value(self) -> int:
        data = self.currentData()
        if data is None:
            return self._default
        return int(data)

    def setValue(self, value: int):
        self._select(nearest_preset(value, self._options, self._default), emit_signal=True)

    def minimum(self) -> int:
        return min(self._options) if self._options else 0

    def maximum(self) -> int:
        return max(self._options) if self._options else 0

    def _select(self, value: int, emit_signal: bool):
        index = self.findData(value)
        if index < 0:
            index = self.findData(self._default)
        if index < 0:
            index = 0
        if index == self.currentIndex():
            return
        self._updating = not emit_signal
        try:
            self.setCurrentIndex(index)
        finally:
            self._updating = False

    def _emit_value_changed(self, _index: int = 0):
        if self._updating:
            return
        self.valueChanged.emit(self.value())
