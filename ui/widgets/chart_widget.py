"""
Lightweight, beautiful custom Chart for Battery Percentage history.
Renders smooth curves, gridlines, fill gradients, and hover tooltips.
"""
from datetime import datetime
from typing import List, Dict, Any, Optional
from PyQt6.QtWidgets import QWidget, QToolTip
from PyQt6.QtGui import QPainter, QColor, QPen, QPainterPath, QLinearGradient, QFont, QBrush
from PyQt6.QtCore import Qt, QPointF, QRectF

class BatteryChartWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.data_points: List[Dict[str, Any]] = []
        self._accent_color = "#3B82F6"
        self._placeholder_text = "No data available yet"
        self._hover_index: Optional[int] = None
        self.setMouseTracking(True)
        self.setMinimumHeight(240)

    def set_data(self, points: List[Dict[str, Any]]):
        self.data_points = points
        self.update()

    def set_accent_color(self, hex_color: str):
        self._accent_color = hex_color
        self.update()

    def set_placeholder_text(self, text: str):
        """Localized caption drawn while no history rows are available."""
        self._placeholder_text = text
        self.update()

    def mouseMoveEvent(self, event):
        if not self.data_points:
            return

        w = self.width() - 80
        step = w / max(1, len(self.data_points) - 1)
        mx = event.position().x() - 50

        idx = int(round(mx / step)) if step > 0 else 0
        if 0 <= idx < len(self.data_points):
            changed = (self._hover_index != idx)
            self._hover_index = idx
            pt = self.data_points[idx]
            ts = pt.get("timestamp", "")
            perc = pt.get("percent")
            perc_str = "N/A" if perc is None else f"{perc}%"
            status = pt.get("status", "")
            QToolTip.showText(event.globalPosition().toPoint(), f"🕒 {ts}\n🔋 {perc_str}\n⚡ {status}", self)
            if changed:
                self.update()
        else:
            if self._hover_index is not None:
                self._hover_index = None
                QToolTip.hideText()
                self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        if not painter.isActive():
            return
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)

            w = self.width()
            h = self.height()
            pad_left, pad_right, pad_top, pad_bottom = 50, 30, 25, 35

            plot_w = w - pad_left - pad_right
            plot_h = h - pad_top - pad_bottom

            if plot_w <= 10 or plot_h <= 10:
                return

            # Draw Gridlines & Y-axis labels (0%, 25%, 50%, 75%, 100%)
            grid_pen = QPen(QColor(128, 128, 128, 40), 1, Qt.PenStyle.DashLine)
            text_pen = QPen(QColor(140, 140, 140))
            font = QFont("Segoe UI", 9)
            painter.setFont(font)

            for perc in [0, 25, 50, 75, 100]:
                y = pad_top + plot_h - (perc / 100.0) * plot_h
                painter.setPen(grid_pen)
                painter.drawLine(int(pad_left), int(y), int(pad_left + plot_w), int(y))
                painter.setPen(text_pen)
                painter.drawText(QRectF(pad_left - 45, y - 10, 40, 20), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, f"{perc}%")

            if not self.data_points:
                painter.setPen(text_pen)
                painter.drawText(QRectF(pad_left, pad_top, plot_w, plot_h), Qt.AlignmentFlag.AlignCenter,
                                 self._placeholder_text)
                return

            # Calculate coordinates
            n = len(self.data_points)
            step_x = plot_w / (n - 1) if n > 1 else plot_w

            points = []
            for i, pt in enumerate(self.data_points):
                px = pad_left + i * step_x
                raw_perc = pt.get("percent")
                perc = max(0, min(100, 0 if raw_perc is None else raw_perc))
                py = pad_top + plot_h - (perc / 100.0) * plot_h
                points.append(QPointF(px, py))

            if not points:
                return

            # Fill gradient area below the line
            fill_path = QPainterPath()
            fill_path.moveTo(points[0].x(), pad_top + plot_h)
            for p in points:
                fill_path.lineTo(p)
            fill_path.lineTo(points[-1].x(), pad_top + plot_h)
            fill_path.closeSubpath()

            ac = QColor(self._accent_color)
            if not ac.isValid():
                ac = QColor("#3B82F6")
            grad = QLinearGradient(0.0, float(pad_top), 0.0, float(pad_top + plot_h))
            grad.setColorAt(0.0, QColor(ac.red(), ac.green(), ac.blue(), 90))
            grad.setColorAt(1.0, QColor(ac.red(), ac.green(), ac.blue(), 5))
            painter.fillPath(fill_path, QBrush(grad))

            # Draw stroke path
            stroke_pen = QPen(ac, 2.5)
            painter.setPen(stroke_pen)
            line_path = QPainterPath()
            line_path.moveTo(points[0])
            for p in points[1:]:
                line_path.lineTo(p)
            painter.drawPath(line_path)

            # Highlight hover point
            if self._hover_index is not None and self._hover_index < len(points):
                hp = points[self._hover_index]
                painter.setBrush(ac)
                painter.setPen(QPen(Qt.GlobalColor.white, 2))
                painter.drawEllipse(hp, 5, 5)
        finally:
            painter.end()

    def leaveEvent(self, event):
        if self._hover_index is not None:
            self._hover_index = None
            self.update()
        QToolTip.hideText()
