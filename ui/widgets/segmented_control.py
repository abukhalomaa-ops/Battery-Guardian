"""
Segmented Control widget for Battery Guardian.
Provides a modern pill-style segmented button bar (toggle group) matching Windows 11 design.
"""
from typing import List, Tuple, Dict, Optional
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QPushButton, QButtonGroup
from PyQt6.QtCore import Qt, pyqtSignal


class SegmentedControl(QFrame):
    """
    A segmented toggle button bar.
    Items are tuples of (key, display_text).
    Emits selection_changed(key) when the user clicks a segment.
    """
    selection_changed = pyqtSignal(str)

    def __init__(self, items: Optional[List[Tuple[str, str]]] = None, parent=None):
        super().__init__(parent)
        self.setObjectName("segmentedControlFrame")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

        self._buttons: Dict[str, QPushButton] = {}
        self._button_group = QButtonGroup(self)
        self._button_group.setExclusive(True)
        self._current_key: Optional[str] = None

        self._layout = QHBoxLayout(self)
        self._layout.setContentsMargins(3, 3, 3, 3)
        self._layout.setSpacing(2)

        if items:
            self.set_items(items)

    def set_items(self, items: List[Tuple[str, str]]):
        """Populate the segmented control with a list of (key, label) tuples."""
        # Clear existing buttons
        for btn in self._buttons.values():
            self._button_group.removeButton(btn)
            self._layout.removeWidget(btn)
            btn.deleteLater()
        self._buttons.clear()

        for key, text in items:
            btn = QPushButton(text)
            btn.setObjectName("segmentedControlButton")
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setProperty("segmentKey", key)
            self._button_group.addButton(btn)
            self._layout.addWidget(btn)
            self._buttons[key] = btn

            btn.clicked.connect(lambda checked, k=key: self._on_button_clicked(k))

        if items and self._current_key not in self._buttons:
            self.set_current_key(items[0][0])

    def _on_button_clicked(self, key: str):
        if self._current_key != key:
            self._current_key = key
            self._update_button_states()
            self.selection_changed.emit(key)

    def set_current_key(self, key: str, emit_signal: bool = False):
        """Set the active segment by its key."""
        if key not in self._buttons:
            return
        self._current_key = key
        self._update_button_states()
        if emit_signal:
            self.selection_changed.emit(key)

    def current_key(self) -> Optional[str]:
        """Return the currently selected segment key."""
        return self._current_key

    def _update_button_states(self):
        for k, btn in self._buttons.items():
            is_active = (k == self._current_key)
            btn.blockSignals(True)
            btn.setChecked(is_active)
            btn.setProperty("active", "true" if is_active else "false")
            btn.style().unpolish(btn)
            btn.style().polish(btn)
            btn.blockSignals(False)

    def set_item_text(self, key: str, text: str):
        """Update the display text of a segment (used for localization)."""
        if key in self._buttons:
            self._buttons[key].setText(text)
