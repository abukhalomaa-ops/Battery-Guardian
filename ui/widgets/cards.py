"""
Modern UI Card Widget with title, value, icon, and optional sub-text.
"""
from PyQt6.QtWidgets import QFrame, QVBoxLayout, QHBoxLayout, QLabel
from PyQt6.QtCore import Qt

class InfoCard(QFrame):
    def __init__(self, title: str, value: str = "-", icon_text: str = "", sub_text: str = "", parent=None):
        super().__init__(parent)
        self.setProperty("class", "CardWidget")
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(6)

        # Top row: icon and title
        top_layout = QHBoxLayout()
        top_layout.setSpacing(8)

        self.icon_label = QLabel(icon_text)
        self.icon_label.setStyleSheet("font-size: 20px;")
        if not icon_text:
            self.icon_label.hide()
        top_layout.addWidget(self.icon_label)

        self.title_label = QLabel(title)
        self.title_label.setObjectName("subText")
        self.title_label.setStyleSheet("font-weight: 600; font-size: 13px;")
        top_layout.addWidget(self.title_label)
        top_layout.addStretch()

        layout.addLayout(top_layout)

        # Big Value label
        self.value_label = QLabel(value)
        self.value_label.setStyleSheet("font-size: 22px; font-weight: 700;")
        layout.addWidget(self.value_label)

        # Optional Sub text
        self.sub_label = QLabel(sub_text)
        self.sub_label.setObjectName("subText")
        if not sub_text:
            self.sub_label.hide()
        layout.addWidget(self.sub_label)

    def update_data(self, value: str, sub_text: str = None):
        self.value_label.setText(value)
        if sub_text is not None:
            self.sub_label.setText(sub_text)
            self.sub_label.show()
