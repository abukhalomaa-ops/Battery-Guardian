"""
Reusable "caption + value" row for Battery Guardian.

Groups a descriptive label with the control that holds its value (spin box,
combo box, time edit, badge...) inside one soft bordered frame. The frame is
themed in ui/theme.py (.SettingRow), so the same widget looks consistent in
both the light and the dark mode.
"""
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel
from PyQt6.QtCore import Qt


class FieldPairRow(QFrame):
    """Soft bordered row holding a caption (and optional icon) plus its value widget."""

    def __init__(self, caption=None, control=None, icon_text: str = "", extra_widget=None, parent=None):
        super().__init__(parent)
        # Styled by the application stylesheet (.SettingRow selector).
        self.setProperty("class", "SettingRow")
        # A QWidget subclass only paints its stylesheet background when this is on.
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFrameShape(QFrame.Shape.NoFrame)

        row = QHBoxLayout(self)
        row.setContentsMargins(14, 8, 14, 8)
        row.setSpacing(10)

        self.icon_label = None
        if icon_text:
            self.icon_label = QLabel(icon_text)
            self.icon_label.setStyleSheet("font-size: 18px;")
            row.addWidget(self.icon_label, alignment=Qt.AlignmentFlag.AlignVCenter)

        # Caption side: the label (and its icon) hug the leading edge, which Qt
        # mirrors automatically for Arabic (right) and English (left).
        self.caption = caption
        if caption is not None:
            row.addWidget(caption)

        row.addStretch(1)

        # Value side: the control that shows/edits the setting.
        self.control = control
        if control is not None:
            row.addWidget(control)

        self.extra_widget = extra_widget
        if extra_widget is not None:
            row.addWidget(extra_widget)
