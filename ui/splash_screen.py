"""
SplashScreen for Battery Guardian.
"""
from PyQt6.QtWidgets import QSplashScreen, QLabel, QVBoxLayout, QWidget
from PyQt6.QtGui import QPixmap, QPainter, QColor, QFont
from PyQt6.QtCore import Qt, QTimer

class ModernSplashScreen(QSplashScreen):
    def __init__(self, icon_pixmap: QPixmap = None):
        super().__init__()
        self.setWindowFlags(Qt.WindowType.SplashScreen | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

        # Create canvas
        pix = QPixmap(420, 260)
        pix.fill(Qt.GlobalColor.transparent)

        painter = QPainter(pix)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        # Background rounded card
        painter.setBrush(QColor(15, 23, 42))  # Slate 900
        painter.setPen(QColor(51, 65, 85))   # Slate 700
        painter.drawRoundedRect(0, 0, 420, 260, 20, 20)

        # App Icon or Emblem
        painter.setBrush(QColor(37, 99, 235)) # Modern Blue
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(180, 40, 60, 60, 16, 16)

        painter.setPen(Qt.GlobalColor.white)
        painter.setFont(QFont("Segoe UI", 26, QFont.Weight.Bold))
        painter.drawText(180, 40, 60, 60, Qt.AlignmentFlag.AlignCenter, "⚡")

        # Title
        painter.setFont(QFont("Segoe UI", 18, QFont.Weight.Bold))
        painter.drawText(0, 115, 420, 35, Qt.AlignmentFlag.AlignCenter, "Battery Guardian")

        # Subtitle
        painter.setPen(QColor(148, 163, 184))
        painter.setFont(QFont("Segoe UI", 11, QFont.Weight.Medium))
        painter.drawText(0, 150, 420, 25, Qt.AlignmentFlag.AlignCenter, "Monitoring your battery smarter")

        # Small Loading prompt
        painter.setFont(QFont("Segoe UI", 9))
        painter.drawText(0, 205, 420, 20, Qt.AlignmentFlag.AlignCenter, "Starting service...")

        painter.end()
        self.setPixmap(pix)
