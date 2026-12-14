"""
About View for Battery Guardian.
Displays app version, features, developers, and update checking.
"""
import json
import re

from PyQt6 import sip
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QLabel, QPushButton, QFrame, QMessageBox
)
from PyQt6.QtCore import Qt, QUrl
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtNetwork import (
    QNetworkAccessManager, QNetworkReply, QNetworkRequest
)

from core.localization_manager import LocalizationManager
from core.logger import get_logger
from utils.constants import (
    APP_NAME, APP_VERSION, APP_AUTHOR, GITHUB_URL, GITHUB_API_URL
)

logger = get_logger()

# GitHub rejects API requests that do not carry a User-Agent header.
API_USER_AGENT = "BatteryGuardian-Updater"
REQUEST_TIMEOUT_MS = 15000

_VERSION_PREFIX_RE = re.compile(r"^[vV]?(\d+(?:\.\d+)*)")


def parse_version(version: str) -> tuple:
    """Return the numeric core of a version string as a comparable tuple.

    "v1.2.3" -> (1, 2, 3); suffixes such as "-beta.2" are ignored, so a
    pre-release tag never outranks the final release of the same version.
    """
    if not isinstance(version, str):
        return ()
    match = _VERSION_PREFIX_RE.match(version.strip())
    if match is None:
        return ()
    return tuple(int(part) for part in match.group(1).split("."))


def is_newer_version(candidate: str, current: str) -> bool:
    """Return True when `candidate` is strictly newer than `current`."""
    candidate_parts = parse_version(candidate)
    if not candidate_parts:
        return False
    current_parts = parse_version(current)
    width = max(len(candidate_parts), len(current_parts))
    candidate_parts = candidate_parts + (0,) * (width - len(candidate_parts))
    current_parts = current_parts + (0,) * (width - len(current_parts))
    return candidate_parts > current_parts

class AboutView(QWidget):
    def __init__(self, loc: LocalizationManager, parent=None):
        super().__init__(parent)
        self.loc = loc
        self._network = QNetworkAccessManager(self)
        self._pending_reply = None
        self._checking = False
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
        self.btn_github.clicked.connect(self._open_github)
        card_layout.addWidget(self.btn_github)

        layout.addWidget(card)
        layout.addStretch()

    def _open_github(self):
        QDesktopServices.openUrl(QUrl(GITHUB_URL))

    # ------------------------------------------------------------------
    # Update checking (GitHub Releases / latest tag)
    # ------------------------------------------------------------------
    def _check_updates(self):
        """Ask GitHub for the newest release without blocking the GUI thread."""
        if self._checking:
            return
        self._set_checking(True)
        self._start_request(f"{GITHUB_API_URL}/releases/latest", self._on_latest_release)

    def _start_request(self, url: str, handler):
        request = QNetworkRequest(QUrl(url))
        # GitHub rejects API requests that do not carry a User-Agent.
        request.setHeader(QNetworkRequest.KnownHeaders.UserAgentHeader, API_USER_AGENT)
        request.setRawHeader(b"Accept", b"application/vnd.github+json")
        request.setTransferTimeout(REQUEST_TIMEOUT_MS)
        reply = self._network.get(request)
        self._pending_reply = reply
        reply.finished.connect(lambda r=reply: handler(r))

    def _consume_reply(self, reply):
        """Read the response body and release the reply object."""
        data = bytes(reply.readAll())
        reply.deleteLater()
        if self._pending_reply is reply:
            self._pending_reply = None
        return data

    def _on_latest_release(self, reply):
        if sip.isdeleted(self):
            return
        status = reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
        error = reply.error()
        data = self._consume_reply(reply)

        if error == QNetworkReply.NetworkError.NoError:
            try:
                payload = json.loads(data.decode("utf-8"))
            except (ValueError, UnicodeDecodeError):
                self._fail_check()
                return
            if not isinstance(payload, dict):
                self._fail_check()
                return
            tag = payload.get("tag_name") or ""
            release_url = payload.get("html_url") or f"{GITHUB_URL}/releases"
            self._finish_check(tag, release_url)
        elif status == 404:
            # No published releases yet: fall back to the repository tags.
            self._start_request(f"{GITHUB_API_URL}/tags", self._on_latest_tag)
        else:
            self._fail_check()

    def _on_latest_tag(self, reply):
        if sip.isdeleted(self):
            return
        error = reply.error()
        data = self._consume_reply(reply)
        if error != QNetworkReply.NetworkError.NoError:
            self._fail_check()
            return
        try:
            payload = json.loads(data.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            self._fail_check()
            return
        if not isinstance(payload, list):
            self._fail_check()
            return
        tags = [
            item.get("name", "")
            for item in payload
            if isinstance(item, dict) and item.get("name")
        ]
        if not tags:
            self._set_checking(False)
            QMessageBox.information(
                self, self.loc.tr("check_updates"), self.loc.tr("no_releases")
            )
            return
        self._finish_check(max(tags, key=parse_version), f"{GITHUB_URL}/releases")

    def _finish_check(self, latest_tag: str, releases_url: str):
        self._set_checking(False)
        logger.info(
            f"Update check finished: latest tag {latest_tag!r}, running v{APP_VERSION}"
        )
        if is_newer_version(latest_tag, APP_VERSION):
            self._show_update_available(latest_tag, releases_url)
        else:
            QMessageBox.information(
                self, self.loc.tr("check_updates"), self.loc.tr("up_to_date")
            )

    def _show_update_available(self, latest_tag: str, releases_url: str):
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Information)
        box.setWindowTitle(self.loc.tr("update_available_title"))
        box.setText(self.loc.tr(
            "update_available_msg",
            version=latest_tag,
            current=f"v{APP_VERSION}",
        ))
        open_btn = box.addButton(
            self.loc.tr("open_releases"), QMessageBox.ButtonRole.AcceptRole
        )
        box.addButton(self.loc.tr("cancel"), QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if box.clickedButton() is open_btn:
            QDesktopServices.openUrl(QUrl(releases_url))

    def _fail_check(self):
        self._set_checking(False)
        logger.warning("Update check failed: GitHub API request did not complete.")
        QMessageBox.warning(
            self, self.loc.tr("check_updates"), self.loc.tr("update_check_failed")
        )

    def _set_checking(self, checking: bool):
        self._checking = checking
        self.btn_check_update.setEnabled(not checking)
        self.btn_check_update.setText(
            self.loc.tr("checking_updates" if checking else "check_updates")
        )

    def retranslate_ui(self):
        self.lbl_desc.setText(self.loc.tr("app_tagline"))
        self.lbl_tech.setText(self.loc.tr("technologies"))
        self.lbl_dev.setText(f"{self.loc.tr('developer')}: {APP_AUTHOR}")
        self.btn_check_update.setText(
            self.loc.tr("checking_updates" if self._checking else "check_updates")
        )
        self.btn_github.setText(self.loc.tr("github_repo"))
