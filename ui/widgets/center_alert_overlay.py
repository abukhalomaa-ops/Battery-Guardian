"""
Frameless Center Alert Overlay for Battery Guardian.
Displays a high-visibility, always-on-top, centered modal-like notification overlay
with smooth fade-in/fade-out animations, severity glowing borders, bold typography,
countdown progress bar, and interactive dismiss / pause-on-hover capabilities.
"""
from typing import Optional
from PyQt6 import sip
from PyQt6.QtCore import Qt, QTimer, pyqtSignal, QPropertyAnimation, QEasingCurve
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QApplication, QFrame, QGraphicsDropShadowEffect,
    QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget, QProgressBar
)

# Severity Icons
SEVERITY_ICONS = {
    "info": "🔔",
    "warning": "⚠️",
    "critical": "🔴",
}


class CenterAlertOverlay(QWidget):
    """
    A frameless, translucent, always-on-top alert overlay centered on the primary screen.
    Includes rich aesthetics: glow borders, large icon badge, countdown progress bar,
    fade animations, and pause-on-hover.
    """
    activated = pyqtSignal()  # User clicked card (open app)
    closed = pyqtSignal()     # Overlay closed / hidden

    _SHADOW_MARGIN = 24
    _CARD_WIDTH = 440
    _ALERT_WINDOW_FLAGS = (
        Qt.WindowType.Tool
        | Qt.WindowType.FramelessWindowHint
        | Qt.WindowType.WindowStaysOnTopHint
        | Qt.WindowType.WindowDoesNotAcceptFocus
    )

    def __init__(self, parent=None):
        super().__init__(parent, self._ALERT_WINDOW_FLAGS)
        self.setObjectName("centerAlertOverlayWindow")
        self.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self._anim = None

        # Layout reservations for soft outer shadow
        outer_layout = QVBoxLayout(self)
        outer_layout.setContentsMargins(
            self._SHADOW_MARGIN, self._SHADOW_MARGIN, self._SHADOW_MARGIN, self._SHADOW_MARGIN
        )

        # Main Card Widget
        self.card = QFrame(self)
        self.card.setObjectName("centerAlertCard")
        self.card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.card.setProperty("severity", "info")
        outer_layout.addWidget(self.card)

        # Soft drop shadow on card
        card_shadow = QGraphicsDropShadowEffect(self.card)
        card_shadow.setBlurRadius(36)
        card_shadow.setOffset(0, 8)
        card_shadow.setColor(QColor(0, 0, 0, 130))
        self.card.setGraphicsEffect(card_shadow)

        card_layout = QVBoxLayout(self.card)
        card_layout.setContentsMargins(20, 18, 20, 14)
        card_layout.setSpacing(12)

        # Top row: Icon badge, Title, and Close Button
        top_row = QHBoxLayout()
        top_row.setSpacing(14)

        # Icon Badge
        self.icon_badge = QLabel(SEVERITY_ICONS["info"], self.card)
        self.icon_badge.setObjectName("centerAlertIconBadge")
        self.icon_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.icon_badge.setFixedSize(52, 52)
        top_row.addWidget(self.icon_badge, alignment=Qt.AlignmentFlag.AlignTop)

        # Title Label
        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        self.title_label = QLabel("", self.card)
        self.title_label.setObjectName("centerAlertTitle")
        self.title_label.setWordWrap(True)
        title_box.addWidget(self.title_label)

        # Optional Sub-badge / tag
        self.tag_label = QLabel("", self.card)
        self.tag_label.setObjectName("centerAlertTag")
        self.tag_label.hide()
        title_box.addWidget(self.tag_label)
        top_row.addLayout(title_box, stretch=1)

        # Close Button
        self.close_btn = QPushButton("✕", self.card)
        self.close_btn.setObjectName("centerAlertClose")
        self.close_btn.setFixedSize(28, 28)
        self.close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_btn.clicked.connect(self.hide_alert)
        top_row.addWidget(self.close_btn, alignment=Qt.AlignmentFlag.AlignTop)

        card_layout.addLayout(top_row)

        # Body: Alert Message
        self.message_label = QLabel("", self.card)
        self.message_label.setObjectName("centerAlertMessage")
        self.message_label.setWordWrap(True)
        card_layout.addWidget(self.message_label)

        # Countdown Progress Bar
        self.progress_bar = QProgressBar(self.card)
        self.progress_bar.setObjectName("centerAlertProgressBar")
        self.progress_bar.setFixedHeight(4)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setRange(0, 1000)
        self.progress_bar.setValue(1000)
        card_layout.addWidget(self.progress_bar)

        self.setFixedWidth(self._CARD_WIDTH + 2 * self._SHADOW_MARGIN)

        # Timers for auto-hide & smooth progress bar countdown
        self._total_duration_ms = 5000
        self._remaining_ms = 5000
        self._tick_interval_ms = 40  # 25 fps updates for smooth countdown bar

        self._tick_timer = QTimer(self)
        self._tick_timer.setInterval(self._tick_interval_ms)
        self._tick_timer.timeout.connect(self._on_tick)

        self._is_paused = False
        self._dismiss_tooltip = ""

    def _opacity_anim(self):
        if self._anim is None:
            self._anim = QPropertyAnimation(self, b"windowOpacity", self)
            self._anim.setDuration(240)
            self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        return self._anim

    def set_theme_stylesheet(self, sheet: str):
        """Carry the app stylesheet: top-level windows do not inherit it automatically."""
        self.setStyleSheet(sheet)

    def show_alert(self, title: str, message: str, severity: str = "info",
                   duration_ms: int = 5000, dismiss_tooltip: str = ""):
        """
        Show or update the center alert overlay.
        duration_ms = 0 means wait until dismissed (e.g. for critical alarms).
        """
        self.title_label.setText(title)
        self.message_label.setText(message)
        self.icon_badge.setText(SEVERITY_ICONS.get(severity, SEVERITY_ICONS["info"]))

        if dismiss_tooltip:
            self._dismiss_tooltip = dismiss_tooltip
        if self._dismiss_tooltip:
            self.close_btn.setToolTip(self._dismiss_tooltip)

        # Update severity property for styling
        if self.card.property("severity") != severity:
            for widget in (self.card, self.icon_badge, self.progress_bar):
                widget.setProperty("severity", severity)
                widget.style().unpolish(widget)
                widget.style().polish(widget)

        self._total_duration_ms = max(0, int(duration_ms or 0))
        self._remaining_ms = self._total_duration_ms
        self._is_paused = False

        if self._total_duration_ms > 0:
            self.progress_bar.setVisible(True)
            self.progress_bar.setValue(1000)
            self._tick_timer.start()
        else:
            self.progress_bar.setVisible(False)
            self._tick_timer.stop()

        self.adjustSize()
        self._center_on_screen()

        self.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, False)
        self.setWindowOpacity(0.0)
        self.show()
        self.raise_()
        anim = self._opacity_anim()
        anim.stop()
        try:
            anim.finished.disconnect()
        except (TypeError, RuntimeError):
            pass
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.start()

    def hide_alert(self):
        """Hide the overlay immediately so no fade callback can outlive the widget."""
        if sip.isdeleted(self):
            return
        self._tick_timer.stop()
        if self._anim is not None:
            self._anim.stop()
            try:
                self._anim.finished.disconnect()
            except (TypeError, RuntimeError):
                pass
        was_visible = self.isVisible()
        self.hide()
        if was_visible:
            self.closed.emit()

    def _on_tick(self):
        if self._is_paused:
            return
        self._remaining_ms -= self._tick_interval_ms
        if self._remaining_ms <= 0:
            self._tick_timer.stop()
            self.progress_bar.setValue(0)
            self.hide_alert()
        else:
            pct = int((self._remaining_ms / self._total_duration_ms) * 1000)
            self.progress_bar.setValue(max(0, min(1000, pct)))

    def _center_on_screen(self):
        """Center the overlay window on the active primary screen."""
        screen = self.screen() or QApplication.primaryScreen()
        if screen is None:
            return
        geo = screen.availableGeometry()
        x = geo.left() + (geo.width() - self.width()) // 2
        y = geo.top() + (geo.height() - self.height()) // 2
        self.move(x, y)

    def retranslate_ui(self, dismiss_tooltip: str = ""):
        if dismiss_tooltip:
            self._dismiss_tooltip = dismiss_tooltip
            self.close_btn.setToolTip(self._dismiss_tooltip)

    def mouseReleaseEvent(self, event):
        """Clicking anywhere on the card raises the main app window and closes the alert."""
        if event.button() == Qt.MouseButton.LeftButton:
            self.activated.emit()
            self.hide_alert()
            return
        super().mouseReleaseEvent(event)

    def enterEvent(self, event):
        """Pause the auto-hide countdown when the mouse hovers over the alert."""
        self._is_paused = True
        super().enterEvent(event)

    def leaveEvent(self, event):
        """Resume the countdown when mouse leaves the alert."""
        self._is_paused = False
        super().leaveEvent(event)

    def hideEvent(self, event):
        self._tick_timer.stop()
        if self._anim is not None:
            self._anim.stop()
            try:
                self._anim.finished.disconnect()
            except (TypeError, RuntimeError):
                pass
        self.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        super().hideEvent(event)

    def closeEvent(self, event):
        self._tick_timer.stop()
        if self._anim is not None:
            self._anim.stop()
            try:
                self._anim.finished.disconnect()
            except (TypeError, RuntimeError):
                pass
        super().closeEvent(event)
