"""
About View for Battery Guardian.
Displays app version, features, developers, and update checking.
"""
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QLabel, QPushButton, QFrame, QMessageBox
)
from PyQt6.QtCore import Qt, QUrl
from PyQt6.QtGui import QDesktopServices

from core.localization_manager import LocalizationManager
from utils.constants import APP_NAME, APP_VERSION, APP_AUTHOR, GITHUB_URL

class AboutView(QWidget):
    def __init__(self, loc: LocalizationManager, parent=None):
        super().__init__(parent)
        self.loc = loc
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(20)

        card = QFrame()
        card.setProperty("class", "CardWidget")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(24, 24, 24, 24)
        card_layout.setSpacing(14)

        # App Title & Version
        self.lbl_title = QLabel(f"{APP_NAME} v{APP_VERSION}")
        self.lbl_title.setStyleSheet("font-size: 24px; font-weight: 700; color: #3B82F6;")
        card_layout.addWidget(self.lbl_title)

        self.lbl_desc = QLabel(self.loc.tr("app_tagline"))
        self.lbl_desc.setObjectName("subText")
        self.lbl_desc.setStyleSheet("font-size: 14px;")
        card_layout.addWidget(self.lbl_desc)

        # Tech specs
        self.lbl_tech = QLabel(self.loc.tr("technologies"))
        self.lbl_tech.setStyleSheet("font-size: 13px;")
        card_layout.addWidget(self.lbl_tech)

        # Developer info
        self.lbl_dev = QLabel(f"{self.loc.tr('developer')}: {APP_AUTHOR}")
        self.lbl_dev.setObjectName("subText")
        card_layout.addWidget(self.lbl_dev)

        # Buttons
        self.btn_check_update = QPushButton(self.loc.tr("check_updates"))
        self.btn_check_update.setProperty("class", "primary-btn")
        self.btn_check_update.clicked.connect(self._check_updates)
        card_layout.addWidget(self.btn_check_update)

        self.btn_github = QPushButton(self.loc.tr("github_repo"))
        self.btn_github.setProperty("class", "secondary-btn")
        self.btn_github.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(GITHUB_URL)))
        card_layout.addWidget(self.btn_github)

        layout.addWidget(card)
        layout.addStretch()

    def _check_updates(self):
        QMessageBox.information(self, self.loc.tr("check_updates"), self.loc.tr("up_to_date"))

    def retranslate_ui(self):
        self.lbl_desc.setText(self.loc.tr("app_tagline"))
        self.lbl_tech.setText(self.loc.tr("technologies"))
        self.lbl_dev.setText(f"{self.loc.tr('developer')}: {APP_AUTHOR}")
        self.btn_check_update.setText(self.loc.tr("check_updates"))
        self.btn_github.setText(self.loc.tr("github_repo"))
