"""
Circular Battery Ring Gauge with smooth rendering and dynamic color states.
Draws the ring with the percentage value centered inside it.
"""
from PyQt6.QtWidgets import QWidget
from PyQt6.QtGui import QPainter, QColor, QPen, QFont, QLinearGradient
from PyQt6.QtCore import Qt, QRectF, pyqtProperty

class BatteryRingWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._value = 0
        self._is_charging = False
        self._custom_accent = "#3B82F6"
        self.setMinimumSize(200, 200)

    @pyqtProperty(float)
    def value(self) -> float:
        return self._value

    @value.setter
    def value(self, val: float):
        new_value = max(0.0, min(100.0, float(val)))
        # Repainting an unchanged ring is pure overhead (the dashboard is
        # refreshed on every polling cycle).
        if new_value == self._value:
            return
        self._value = new_value
        self.update()

    def set_charging(self, charging: bool):
        charging = bool(charging)
        if charging == self._is_charging:
            return
        self._is_charging = charging
        self.update()

    def set_accent_color(self, hex_color: str):
        if hex_color == self._custom_accent:
            return
        self._custom_accent = hex_color
        self.update()

    def _get_ring_colors(self):
        """Dynamic color scheme based on level and charging state."""
        if self._is_charging:
            # Energized vibrant cyan / green gradient
            return QColor("#10B981"), QColor("#3B82F6")
        if self._value <= 10:
            # Critical Danger Red
            return QColor("#EF4444"), QColor("#DC2626")
        elif self._value <= 20:
            # Warning Amber
            return QColor("#F59E0B"), QColor("#D97706")
        elif self._value >= 90:
            # Full Emerald
            return QColor("#10B981"), QColor("#059669")
        else:
            # Default custom accent / teal
            return QColor(self._custom_accent), QColor(self._custom_accent)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        width = self.width()
        height = self.height()
        size = min(width, height) - 24
        x = (width - size) / 2
        y = (height - size) / 2
        rect = QRectF(x, y, size, size)

        # Background track
        track_pen = QPen(QColor(128, 128, 128, 40), 14, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        painter.setPen(track_pen)
        painter.drawArc(rect, -90 * 16, -360 * 16)

        # Value Arc
        c1, c2 = self._get_ring_colors()
        grad = QLinearGradient(rect.topLeft(), rect.bottomRight())
        grad.setColorAt(0.0, c1)
        grad.setColorAt(1.0, c2)

        active_pen = QPen(grad, 14, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        painter.setPen(active_pen)

        # 360 deg = 100%
        span_angle = int(-(self._value / 100.0) * 360 * 16)
        painter.drawArc(rect, 90 * 16, span_angle)

        # Percentage value only, perfectly centered inside the ring
        painter.setPen(c1)
        pct_font = QFont("Segoe UI", max(12, int(size * 0.22)), QFont.Weight.Bold)
        painter.setFont(pct_font)
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, f"{int(round(self._value))}%")

        painter.end()
