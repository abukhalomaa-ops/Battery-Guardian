"""
In-window alert banner for Battery Guardian.

Windows can silently swallow a toast (Do Not Disturb, notifications switched off
for the app, or a blocked PowerShell). The banner is a second, guaranteed
channel: whenever the window is on screen the alert is visible inside the app as
well, and critical alerts stay until the user dismisses them.

Styled in ui/theme.py (#alertBanner / [severity="warning"|"critical"]).
"""
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton
from PyQt6.QtCore import Qt, QTimer

# How long a non-critical alert stays on screen.
DEFAULT_AUTO_HIDE_MS = 12000


class AlertBanner(QFrame):
    """A themed strip that shows the latest battery alert inside the window."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("alertBanner")
        # A plain QWidget subclass only paints its stylesheet background when
        # this attribute is enabled.
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setProperty("severity", "warning")

        row = QHBoxLayout(self)
        row.setContentsMargins(16, 10, 12, 10)
        row.setSpacing(12)

        self.icon_label = QLabel("⚠️")
        self.icon_label.setObjectName("alertBannerIcon")
        row.addWidget(self.icon_label, alignment=Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignVCenter)

        text_column = QHBoxLayout()
        text_column.setSpacing(10)

        self.title_label = QLabel("")
        self.title_label.setObjectName("alertBannerTitle")
        text_column.addWidget(self.title_label)

        self.message_label = QLabel("")
        self.message_label.setObjectName("alertBannerMessage")
        self.message_label.setWordWrap(True)
        text_column.addWidget(self.message_label, stretch=1)

        row.addLayout(text_column, stretch=1)

        self.close_btn = QPushButton("✕")
        self.close_btn.setObjectName("alertBannerClose")
        self.close_btn.setFixedSize(26, 26)
        self.close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_btn.clicked.connect(self.hide_alert)
        row.addWidget(self.close_btn, alignment=Qt.AlignmentFlag.AlignTop)

        self._auto_hide = QTimer(self)
        self._auto_hide.setSingleShot(True)
        self._auto_hide.timeout.connect(self.hide_alert)

        self._last_signature = None
        self.hide()

    # ------------------------------------------------------------------
    def show_alert(self, title: str, message: str, critical: bool = False,
                   auto_hide_ms: int = DEFAULT_AUTO_HIDE_MS, dismiss_tooltip: str = ""):
        """Display (or refresh) the banner for one alert."""
        self.title_label.setText(title)
        self.message_label.setText(message)
        self.icon_label.setText("🔴" if critical else "⚠️")

        severity = "critical" if critical else "warning"
        if self.property("severity") != severity:
            self.setProperty("severity", severity)
            # Re-resolve the stylesheet for the new severity.
            self.style().unpolish(self)
            self.style().polish(self)

        if dismiss_tooltip:
            self.close_btn.setToolTip(dismiss_tooltip)

        self._last_signature = (title, message, critical)
        self.show()

        # A critical alert waits for the user; a warning fades out by itself.
        if critical or auto_hide_ms <= 0:
            self._auto_hide.stop()
        else:
            self._auto_hide.start(auto_hide_ms)

    def hide_alert(self):
        """Hide the banner and drop any pending auto-hide."""
        self._auto_hide.stop()
        self.hide()

    def retranslate_ui(self, dismiss_tooltip: str = ""):
        if dismiss_tooltip:
            self.close_btn.setToolTip(dismiss_tooltip)
