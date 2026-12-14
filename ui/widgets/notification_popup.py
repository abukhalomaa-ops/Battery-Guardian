"""
Side popup notification for Battery Guardian.

Windows can swallow a toast (Do Not Disturb, per-app notifications switched off
or a blocked PowerShell), and the in-window banner is only visible while the app
window is on screen. This popup is a third, always available channel: a frameless
always-on-top card docked to the bottom corner of the screen, the same place
Windows itself puts its toasts (bottom right in English, bottom left in Arabic).

Styled in ui/theme.py (#notificationPopup / #notificationPopupAccent /
QLabel#notificationPopupTitle / QLabel#notificationPopupMessage /
QPushButton#notificationPopupClose). Because this is a top level window outside
the main window's layout, MainWindow hands it the active stylesheet explicitly,
exactly like the tray menu.
"""
from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QApplication, QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QLabel,
    QPushButton, QVBoxLayout, QWidget,
)

# Icons per severity (the in-window banner uses the same symbols for the same
# two levels, so an alert looks identical in both channels).
SEVERITY_ICONS = {
    "info": "🔔",
    "warning": "⚠️",
    "critical": "🔴",
}


class NotificationPopup(QWidget):
    """A small always-on-top alert card docked to a screen corner."""

    activated = pyqtSignal()   # the user clicked the card (open the app)
    closed = pyqtSignal()      # the card went away (auto-hide or dismissed)

    # Distance kept between the card and the screen edges.
    _MARGIN = 22
    # Room reserved inside the widget for the soft shadow, so the shadow is drawn
    # without ever being clipped by the window rectangle.
    _SHADOW = 18
    _CARD_WIDTH = 330
    _ALERT_WINDOW_FLAGS = (
        Qt.WindowType.Tool
        | Qt.WindowType.FramelessWindowHint
        | Qt.WindowType.WindowStaysOnTopHint
        | Qt.WindowType.WindowDoesNotAcceptFocus
    )

    def __init__(self, parent=None):
        super().__init__(parent, self._ALERT_WINDOW_FLAGS)
        self.setObjectName("notificationPopupWindow")
        self.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(self._SHADOW, self._SHADOW, self._SHADOW, self._SHADOW)

        self.card = QFrame(self)
        self.card.setObjectName("notificationPopup")
        # A plain QWidget/QFrame subclass only paints its stylesheet background
        # when this attribute is enabled.
        self.card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.card.setProperty("severity", "info")
        outer.addWidget(self.card)

        shadow = QGraphicsDropShadowEffect(self.card)
        shadow.setBlurRadius(self._SHADOW * 2)
        shadow.setOffset(0, 4)
        shadow.setColor(QColor(0, 0, 0, 90))
        self.card.setGraphicsEffect(shadow)

        card_layout = QVBoxLayout(self.card)
        card_layout.setContentsMargins(0, 0, 0, 0)
        card_layout.setSpacing(0)

        # Severity strip on top of the card (accent / amber / red).
        self.accent = QFrame(self.card)
        self.accent.setObjectName("notificationPopupAccent")
        self.accent.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.accent.setFixedHeight(4)
        card_layout.addWidget(self.accent)

        body = QVBoxLayout()
        body.setContentsMargins(14, 12, 12, 12)
        body.setSpacing(6)

        header = QHBoxLayout()
        header.setSpacing(8)

        self.icon_label = QLabel(SEVERITY_ICONS["info"])
        header.addWidget(self.icon_label, alignment=Qt.AlignmentFlag.AlignTop)

        self.title_label = QLabel("")
        self.title_label.setObjectName("notificationPopupTitle")
        self.title_label.setWordWrap(True)
        header.addWidget(self.title_label, stretch=1)

        self.close_btn = QPushButton("✕")
        self.close_btn.setObjectName("notificationPopupClose")
        self.close_btn.setFixedSize(24, 24)
        self.close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_btn.setToolTip("")
        self.close_btn.clicked.connect(self.hide_popup)
        header.addWidget(self.close_btn, alignment=Qt.AlignmentFlag.AlignTop)

        body.addLayout(header)

        self.message_label = QLabel("")
        self.message_label.setObjectName("notificationPopupMessage")
        self.message_label.setWordWrap(True)
        body.addWidget(self.message_label)

        card_layout.addLayout(body)

        # Width is fixed so the text wraps exactly like it does in the toast.
        self.setFixedWidth(self._CARD_WIDTH + 2 * self._SHADOW)

        self._auto_hide = QTimer(self)
        self._auto_hide.setSingleShot(True)
        self._auto_hide.timeout.connect(self.hide_popup)

        self._duration_ms = 0
        self._dismiss_tooltip = ""

    # ------------------------------------------------------------------
    def set_theme_stylesheet(self, sheet: str):
        """Carry the app sheet: a top level window inherits nothing by itself."""
        self.setStyleSheet(sheet)

    def show_notification(self, title: str, message: str, severity: str = "info",
                          duration_ms: int = 5000, dismiss_tooltip: str = ""):
        """Display (or refresh) the card for one alert.

        `duration_ms` of 0 keeps the card on screen until the user dismisses it
        (used for critical alerts, exactly like the in-window banner).
        """
        self.title_label.setText(title)
        self.message_label.setText(message)
        self.icon_label.setText(SEVERITY_ICONS.get(severity, SEVERITY_ICONS["info"]))

        if dismiss_tooltip:
            self._dismiss_tooltip = dismiss_tooltip
        if self._dismiss_tooltip:
            self.close_btn.setToolTip(self._dismiss_tooltip)

        if self.card.property("severity") != severity:
            for widget in (self.card, self.accent):
                widget.setProperty("severity", severity)
                widget.style().unpolish(widget)
                widget.style().polish(widget)

        self._duration_ms = max(0, int(duration_ms or 0))
        self.adjustSize()
        self._position_on_screen()
        self.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, False)
        self.show()
        self.raise_()

        if self._duration_ms:
            self._auto_hide.start(self._duration_ms)
        else:
            self._auto_hide.stop()

    def hide_popup(self):
        """Hide the card and drop any pending auto-hide."""
        self._auto_hide.stop()
        self.hide()

    def retranslate_ui(self, dismiss_tooltip: str = ""):
        if dismiss_tooltip:
            self._dismiss_tooltip = dismiss_tooltip
            self.close_btn.setToolTip(self._dismiss_tooltip)

    # ------------------------------------------------------------------
    def _position_on_screen(self):
        """Dock the card to the bottom corner Windows uses for its toasts.

        Toasts appear bottom right for left-to-right languages and bottom left for
        right-to-left ones, so the popup follows the layout direction. The widget
        is larger than the card (it reserves room for the shadow), which is why the
        margin is offset by the shadow before the window is placed.
        """
        screen = self.screen() or QApplication.primaryScreen()
        if screen is None:
            return
        area = screen.availableGeometry()
        inset = self._MARGIN - self._SHADOW
        rtl = (self.layoutDirection() == Qt.LayoutDirection.RightToLeft)
        x = (area.left() + inset) if rtl else (area.right() - self.width() + 1 - inset)
        y = area.bottom() - self.height() + 1 - inset
        self.move(x, y)

    # ------------------------------------------------------------------
    def mouseReleaseEvent(self, event):
        """A click on the card brings the app forward and closes the popup."""
        if event.button() == Qt.MouseButton.LeftButton:
            self.activated.emit()
            self.hide_popup()
            return
        super().mouseReleaseEvent(event)

    def enterEvent(self, event):
        """Keep the card on screen while the user is reading it."""
        self._auto_hide.stop()
        super().enterEvent(event)

    def leaveEvent(self, event):
        """Resume the countdown once the pointer moved away."""
        if self._duration_ms and self.isVisible():
            self._auto_hide.start(self._duration_ms)
        super().leaveEvent(event)

    def hideEvent(self, event):
        self._auto_hide.stop()
        self.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        self.closed.emit()
        super().hideEvent(event)

