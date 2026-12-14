"""
Modern Theme & Stylesheet definitions for Battery Guardian.
Supports Clean Windows 11 style Dark and Light modes with dynamic accent colors.
"""
from typing import Dict

from utils.constants import ICONS_DIR

def _rgb(hex_color: str):
    """Parse '#RRGGBB' (or '#RGB') into an (r, g, b) tuple with a safe fallback."""
    value = str(hex_color or "").strip().lstrip("#")
    if len(value) == 3:
        value = "".join(ch * 2 for ch in value)
    if len(value) < 6:
        return 0x25, 0x63, 0xEB
    try:
        return int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)
    except ValueError:
        return 0x25, 0x63, 0xEB


def _rgba(hex_color: str, alpha: float) -> str:
    """Translucent variant of a color.

    QSS reads an eight digit value as #AARRGGBB ("#2563EB33" is *not* a soft
    blue but a nearly transparent green), so alpha is always spelled out.
    """
    red, green, blue = _rgb(hex_color)
    return f"rgba({red}, {green}, {blue}, {alpha:g})"


def _shade(hex_color: str, factor: float) -> str:
    """Lighten (factor > 1) or darken (factor < 1) a color, staying in range."""
    red, green, blue = _rgb(hex_color)
    clamp = lambda channel: max(0, min(255, round(channel * factor)))  # noqa: E731
    return "#{:02X}{:02X}{:02X}".format(clamp(red), clamp(green), clamp(blue))


def get_stylesheet(theme: str = "dark", accent_color: str = "#2563EB", is_rtl: bool = False) -> str:
    """Generate dynamic QSS stylesheet based on theme, accent, and layout direction."""
    is_dark = (theme == "dark")
    
    # Palette
    if is_dark:
        bg_main = "#0F172A"       # Slate 900
        bg_surface = "#1E293B"    # Slate 800
        bg_card = "#1E293B"       # Slate 800
        bg_card_hover = "#334155" # Slate 700
        text_primary = "#F8FAFC"
        text_secondary = "#94A3B8"
        border_color = "#334155"
        input_bg = "#0F172A"
        # Frame that groups a caption with its value (kept a nuance lighter than
        # the card so the pair reads as one field in dark mode).
        row_bg = "#223049"
        row_border = "#3B4C69"
        active_nav = "#2563EB"
        nav_text_active = "#FFFFFF"
    else:
        bg_main = "#F1F5F9"       # Slate 100
        bg_surface = "#FFFFFF"    # Pure White
        bg_card = "#FFFFFF"
        bg_card_hover = "#F8FAFC"
        text_primary = "#0F172A"
        text_secondary = "#64748B"
        border_color = "#E2E8F0"
        input_bg = "#FFFFFF"
        row_bg = "#F8FAFC"
        row_border = "#E2E8F0"
        active_nav = "#2563EB"
        nav_text_active = "#FFFFFF"

    # Normalize accent_color so malformed config values never corrupt QSS.
    accent_color = "#{:02X}{:02X}{:02X}".format(*_rgb(accent_color))

    # Translucent / shaded variants of the accent (correct alpha for QSS).
    accent_hover = _shade(accent_color, 1.15)
    accent_pressed = _shade(accent_color, 0.85)
    accent_soft = _rgba(accent_color, 0.25)

    # Scrollbar & disabled-check palette: soft translucent pill in rest state, crisp on hover.
    if is_dark:
        scroll_handle = "rgba(148, 163, 184, 0.35)"
        scroll_handle_hover = "rgba(148, 163, 184, 0.65)"
        check_disabled_bg = "rgba(148, 163, 184, 0.45)"
    else:
        scroll_handle = "rgba(100, 116, 139, 0.30)"
        scroll_handle_hover = "rgba(100, 116, 139, 0.60)"
        check_disabled_bg = "rgba(100, 116, 139, 0.45)"

    font_family = "'Segoe UI', 'Segoe UI Variable', 'Tahoma', 'Arial', sans-serif"

    # Sidebar nav labels must hug the leading edge of the sidebar: the RIGHT side
    # in Arabic and the LEFT side in English. Qt mirrors horizontal alignment for
    # widgets living in an RTL layout (QStyle::visualAlignment swaps left/right),
    # so the stylesheet keyword that lands on the leading edge is "left" for both
    # languages ("right" would push the Arabic labels back to the left side).
    nav_text_align = "left"

    # Qt mirrors the QSS sub-control position keywords for RTL widgets (measured:
    # "right" lands on the physical left in Arabic, "left" on the physical right),
    # so the *logical* keyword "right" is what produces the mirrored combo layout
    # Windows itself shows - arrow on the left in Arabic, on the right in English.
    # The padding below stays physical, so it is spelled out per language.
    arrow_position = "right"
    arrow_edge = "left" if is_rtl else "right"
    text_edge = "right" if is_rtl else "left"
    # Room kept for the drop-down button (arrow + breathing space).
    arrow_space = 26

    # Combo box caret: Qt's stylesheet engine paints a CSS "border triangle" as a
    # filled rectangle (it only sees a border box), so the chevron is a real asset
    # whose stroke already carries the theme's secondary text color.
    arrow_icon = (ICONS_DIR / (
        "chevron-down-dark.svg" if is_dark else "chevron-down-light.svg"
    )).as_posix()
    white_arrow_icon = (ICONS_DIR / "chevron-down-white.svg").as_posix()
    check_icon = (ICONS_DIR / "check-white.svg").as_posix()

    return f"""
    * {{
        font-family: {font_family};
        font-size: 13px;
        color: {text_primary};
    }}

    QMainWindow, QWidget#centralWidget {{
        background-color: {bg_main};
    }}

    /* Sidebar Navigation */
    #sidebar {{
        background-color: {bg_surface};
        border-right: 1px solid {border_color};
    }}

    #sidebar[rtl="true"] {{
        border-right: none;
        border-left: 1px solid {border_color};
    }}

    #sidebar QPushButton {{
        background-color: transparent;
        border: none;
        border-radius: 8px;
        padding: 10px 14px;
        text-align: {nav_text_align};
        font-weight: 500;
        font-size: 13px;
        color: {text_secondary};
    }}

    #sidebar QPushButton:hover {{
        background-color: {border_color};
        color: {text_primary};
    }}

    #sidebar QPushButton:checked, #sidebar QPushButton[active="true"] {{
        background-color: {accent_color};
        color: #FFFFFF;
        font-weight: 600;
    }}

    /* Collapse/expand toggle in the sidebar header */
    #sidebar QPushButton#sidebarToggle {{
        text-align: center;
        padding: 10px 8px;
        font-size: 15px;
    }}

    /* Icon-only rail: labels are hidden, so keep the glyph centered */
    #sidebar QPushButton[collapsed="true"] {{
        text-align: center;
        padding: 10px 0px;
        font-size: 16px;
    }}

    /* In-window alert banner (battery alerts that must not be missed).
       severity is a dynamic property switched by ui/widgets/alert_banner.py */
    #alertBanner {{
        border: none;
        border-bottom: 1px solid {border_color};
    }}

    #alertBanner[severity="warning"] {{
        background-color: rgba(245, 158, 11, 0.18);
        border-bottom: 1px solid rgba(245, 158, 11, 0.45);
    }}

    #alertBanner[severity="critical"] {{
        background-color: rgba(239, 68, 68, 0.20);
        border-bottom: 1px solid rgba(239, 68, 68, 0.50);
    }}

    #alertBanner QLabel {{
        background: transparent;
    }}

    QLabel#alertBannerTitle {{
        font-weight: 700;
        font-size: 13px;
        color: {text_primary};
    }}

    QLabel#alertBannerMessage {{
        font-size: 13px;
        color: {text_secondary};
    }}

    QPushButton#alertBannerClose {{
        background: transparent;
        border: none;
        border-radius: 13px;
        color: {text_secondary};
        font-weight: 700;
        font-size: 13px;
    }}

    QPushButton#alertBannerClose:hover {{
        background-color: {bg_card_hover};
        color: {text_primary};
    }}

    /* Side popup notification (ui/widgets/notification_popup.py).
       It is a frameless top-level tool window outside the main window tree, so
       it carries the whole sheet itself and must style every part it shows.
       severity is set to info / warning / critical by the widget. */
    #notificationPopup {{
        background-color: {bg_surface};
        border: 1px solid {border_color};
        border-radius: 12px;
    }}

    #notificationPopup[severity="warning"] {{
        border: 1px solid rgba(245, 158, 11, 0.55);
    }}

    #notificationPopup[severity="critical"] {{
        border: 1px solid rgba(239, 68, 68, 0.60);
    }}

    #notificationPopup QLabel {{
        background: transparent;
    }}

    #notificationPopupAccent {{
        border: none;
        border-top-left-radius: 11px;
        border-top-right-radius: 11px;
        background-color: {accent_color};
    }}

    #notificationPopupAccent[severity="warning"] {{
        background-color: #F59E0B;
    }}

    #notificationPopupAccent[severity="critical"] {{
        background-color: #EF4444;
    }}

    QLabel#notificationPopupTitle {{
        font-weight: 700;
        font-size: 13px;
        color: {text_primary};
    }}

    QLabel#notificationPopupMessage {{
        font-size: 12px;
        color: {text_secondary};
    }}

    QPushButton#notificationPopupClose {{
        background: transparent;
        border: none;
        border-radius: 12px;
        color: {text_secondary};
        font-weight: 700;
        font-size: 12px;
    }}

    QPushButton#notificationPopupClose:hover {{
        background-color: {bg_card_hover};
        color: {text_primary};
    }}

    /* Frameless Center Alert Overlay (ui/widgets/center_alert_overlay.py) */
    #centerAlertCard {{
        background-color: {bg_surface};
        border: 2px solid {border_color};
        border-radius: 20px;
    }}

    #centerAlertCard[severity="info"] {{
        border: 2px solid rgba(59, 130, 246, 0.85);
    }}

    #centerAlertCard[severity="warning"] {{
        border: 2px solid rgba(245, 158, 11, 0.85);
    }}

    #centerAlertCard[severity="critical"] {{
        border: 2px solid rgba(239, 68, 68, 0.85);
    }}

    #centerAlertIconBadge {{
        border-radius: 26px;
        font-size: 26px;
        background-color: rgba(59, 130, 246, 0.15);
    }}

    #centerAlertIconBadge[severity="warning"] {{
        background-color: rgba(245, 158, 11, 0.15);
    }}

    #centerAlertIconBadge[severity="critical"] {{
        background-color: rgba(239, 68, 68, 0.18);
    }}

    QLabel#centerAlertTitle {{
        font-size: 18px;
        font-weight: 800;
        color: {text_primary};
    }}

    QLabel#centerAlertMessage {{
        font-size: 14px;
        font-weight: 500;
        color: {text_secondary};
    }}

    QPushButton#centerAlertClose {{
        background: transparent;
        border: none;
        border-radius: 14px;
        color: {text_secondary};
        font-weight: 700;
        font-size: 13px;
    }}

    QPushButton#centerAlertClose:hover {{
        background-color: {bg_card_hover};
        color: {text_primary};
    }}

    QProgressBar#centerAlertProgressBar {{
        border: none;
        border-radius: 2px;
        background-color: rgba(148, 163, 184, 0.25);
    }}

    QProgressBar#centerAlertProgressBar::chunk {{
        border-radius: 2px;
        background-color: {accent_color};
    }}

    QProgressBar#centerAlertProgressBar[severity="warning"]::chunk {{
        background-color: #F59E0B;
    }}

    QProgressBar#centerAlertProgressBar[severity="critical"]::chunk {{
        background-color: #EF4444;
    }}

    /* Segmented Control Bar (ui/widgets/segmented_control.py) */
    #segmentedControlFrame {{
        background-color: {"#64748B" if not is_dark else "#334155"};
        border: 1px solid {"#475569" if not is_dark else "#475569"};
        border-radius: 8px;
    }}

    QPushButton#segmentedControlButton {{
        background: transparent;
        color: #F1F5F9;
        font-size: 13px;
        font-weight: 600;
        border: none;
        border-radius: 6px;
        padding: 6px 14px;
    }}

    QPushButton#segmentedControlButton:hover {{
        background-color: rgba(255, 255, 255, 0.15);
        color: #FFFFFF;
    }}

    QPushButton#segmentedControlButton[active="true"] {{
        background-color: {accent_color};
        color: #FFFFFF;
        font-weight: 700;
    }}

    /* Repeat Settings Sub-card, Popup Sub-card & Accent Comboboxes */
    #repeatSubCard, #popupSubCard {{
        background-color: {"#E2E8F0" if not is_dark else "#1E293B"};
        border: 1px solid {"#CBD5E1" if not is_dark else "#334155"};
        border-radius: 8px;
    }}

    QComboBox#accentComboBox {{
        background-color: {accent_color};
        color: #FFFFFF;
        font-size: 13px;
        font-weight: 600;
        border: none;
        border-radius: 6px;
        padding-{text_edge}: 12px;
        padding-{arrow_edge}: {arrow_space}px;
        padding-top: 5px;
        padding-bottom: 5px;
        min-width: 110px;
    }}

    QComboBox#accentComboBox:hover {{
        background-color: {accent_hover};
    }}

    QComboBox#accentComboBox:disabled {{
        background-color: {bg_card_hover};
        color: {text_secondary};
    }}

    QComboBox#accentComboBox::drop-down {{
        subcontrol-origin: padding;
        subcontrol-position: center {arrow_position};
        border: none;
        width: {arrow_space}px;
        background: transparent;
    }}

    QComboBox#accentComboBox::drop-down:hover {{
        background-color: transparent;
    }}

    QComboBox#accentComboBox::down-arrow {{
        image: url("{white_arrow_icon}");
        width: 16px;
        height: 16px;
    }}

    QComboBox#accentComboBox::down-arrow:disabled {{
        image: url("{arrow_icon}");
    }}

    QComboBox#accentComboBox QAbstractItemView {{
        background-color: {bg_surface};
        color: {text_primary};
        border: 1px solid {border_color};
        selection-background-color: {accent_color};
        selection-color: #FFFFFF;
    }}

    /* Card Panels */
    .CardWidget {{
        background-color: {bg_surface};
        border: 1px solid {border_color};
        border-radius: 12px;
        padding: 16px;
    }}

    .CardWidget:hover {{
        background-color: {bg_card_hover};
    }}

    /* Field rows: a caption and the value facing it share one soft frame.
       The same rule paints Settings rows and Diagnostics rows, so the frame
       stays consistent in the light and in the dark mode. */
    .SettingRow {{
        background-color: {row_bg};
        border: 1px solid {row_border};
        border-radius: 10px;
    }}

    .SettingRow:hover {{
        border-color: {accent_color};
    }}

    .SettingRow QLabel {{
        color: {text_primary};
        background: transparent;
    }}

    .SettingRow QLabel#subText {{
        color: {text_secondary};
    }}

    /* Section Headers */
    QLabel#sectionHeader {{
        font-size: 16px;
        font-weight: 700;
        color: {text_primary};
        margin-bottom: 4px;
    }}

    QLabel#subText {{
        color: {text_secondary};
        font-size: 12px;
    }}

    /* Buttons */
    QPushButton.primary-btn {{
        background-color: {accent_color};
        color: #FFFFFF;
        border: none;
        border-radius: 8px;
        padding: 8px 18px;
        font-weight: 600;
        font-size: 13px;
    }}

    QPushButton.primary-btn:hover {{
        background-color: {accent_hover};
    }}

    QPushButton.primary-btn:pressed {{
        background-color: {accent_pressed};
    }}

    QPushButton.secondary-btn {{
        background-color: transparent;
        border: 1px solid {border_color};
        border-radius: 8px;
        padding: 8px 16px;
        color: {text_primary};
        font-weight: 500;
    }}

    QPushButton.secondary-btn:hover {{
        background-color: {border_color};
    }}

    /* Input controls (the combo box is styled separately: it also owns the
       drop-down button, which the default style would otherwise paint with its
       native arrow on top of the rounded themed border). */
    QSpinBox, QDoubleSpinBox, QLineEdit, QTimeEdit {{
        background-color: {input_bg};
        border: 1px solid {border_color};
        border-radius: 6px;
        padding: 6px 10px;
        color: {text_primary};
        selection-background-color: {accent_color};
        selection-color: #FFFFFF;
    }}

    QComboBox {{
        background-color: {input_bg};
        border: 1px solid {border_color};
        border-radius: 6px;
        /* Text side keeps the normal inset, the arrow side reserves the button. */
        padding-{text_edge}: 10px;
        padding-{arrow_edge}: {arrow_space}px;
        padding-top: 6px;
        padding-bottom: 6px;
        min-height: 18px;
        min-width: 90px;
        color: {text_primary};
        selection-background-color: {accent_color};
        selection-color: #FFFFFF;
    }}

    QComboBox::drop-down {{
        subcontrol-origin: padding;
        subcontrol-position: center {arrow_position};
        width: {arrow_space}px;
        border: none;
        background: transparent;
    }}

    QComboBox::drop-down:hover {{
        background-color: {bg_card_hover};
        /* One radius for every corner: the side keywords are mirrored together
           with the sub-control position in RTL, and a uniform radius stays
           correct on both sides of the widget. */
        border-radius: 5px;
    }}

    /* Themed caret: a themed SVG chevron replaces the native arrow (which the
       default style would paint in black on top of the rounded border). The path
       is absolute because the sheet is also applied to windows that live outside
       this widget tree (tray menu, side popup). 16px keeps the asset at its
       native size, so the stroke stays crisp instead of being rescaled. */
    QComboBox::down-arrow {{
        image: url("{arrow_icon}");
        width: 16px;
        height: 16px;
    }}

    QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus, QLineEdit:focus, QTimeEdit:focus {{
        border: 1px solid {accent_color};
    }}

    QSpinBox:disabled, QDoubleSpinBox:disabled, QComboBox:disabled,
    QLineEdit:disabled, QTimeEdit:disabled {{
        color: {text_secondary};
        background-color: {bg_card_hover};
    }}

    /* Dropdown popup: it inherits the app font color, so it must also inherit
       the themed background, otherwise dark mode shows white on white. */
    QComboBox QAbstractItemView {{
        background-color: {bg_surface};
        color: {text_primary};
        border: 1px solid {border_color};
        border-radius: 8px;
        outline: none;
        padding: 4px;
        selection-background-color: {accent_color};
        selection-color: #FFFFFF;
    }}

    QComboBox QAbstractItemView::item {{
        min-height: 26px;
        padding: 4px 8px;
        border-radius: 6px;
        color: {text_primary};
    }}

    QComboBox QAbstractItemView::item:selected,
    QComboBox QAbstractItemView::item:hover {{
        background-color: {accent_color};
        color: #FFFFFF;
    }}

    /* Popup menus (right-click menus and tray menu) follow the theme too */
    QMenu {{
        background-color: {bg_surface};
        color: {text_primary};
        border: 1px solid {border_color};
        border-radius: 8px;
        padding: 6px;
    }}

    QMenu::item {{
        padding: 6px 18px;
        border-radius: 6px;
        background: transparent;
    }}

    QMenu::item:selected {{
        background-color: {accent_color};
        color: #FFFFFF;
    }}

    QMenu::item:disabled {{
        color: {text_secondary};
    }}

    QMenu::separator {{
        height: 1px;
        background: {border_color};
        margin: 6px 8px;
    }}

    QToolTip {{
        background-color: {bg_surface};
        color: {text_primary};
        border: 1px solid {border_color};
        border-radius: 6px;
        padding: 4px 6px;
    }}

    /* Dialogs (message boxes, color picker) must not fall back to light colors */
    QDialog, QMessageBox {{
        background-color: {bg_main};
    }}

    QMessageBox QLabel {{
        color: {text_primary};
        background: transparent;
    }}

    QDialog QPushButton, QMessageBox QPushButton {{
        background-color: {bg_card};
        color: {text_primary};
        border: 1px solid {border_color};
        border-radius: 6px;
        padding: 6px 16px;
        min-width: 72px;
        font-weight: 500;
    }}

    QDialog QPushButton:hover, QMessageBox QPushButton:hover {{
        background-color: {bg_card_hover};
        border-color: {accent_color};
    }}

    QDialog QPushButton:default, QMessageBox QPushButton:default {{
        background-color: {accent_color};
        color: #FFFFFF;
        border-color: {accent_color};
    }}

    /* Checkbox & Switch */
    QCheckBox {{
        spacing: 8px;
        font-weight: 500;
    }}

    QCheckBox:disabled {{
        color: {text_secondary};
    }}

    QCheckBox::indicator {{
        width: 18px;
        height: 18px;
        border-radius: 4px;
        border: 1px solid {border_color};
        background: {input_bg};
    }}

    QCheckBox::indicator:hover {{
        border-color: {accent_color};
    }}

    QCheckBox::indicator:checked {{
        background-color: {accent_color};
        border-color: {accent_color};
        image: url("{check_icon}");
    }}

    QCheckBox::indicator:checked:hover {{
        background-color: {accent_hover};
        border-color: {accent_hover};
    }}

    QCheckBox::indicator:disabled {{
        background: transparent;
        border-color: {border_color};
    }}

    QCheckBox::indicator:checked:disabled {{
        background-color: {check_disabled_bg};
        border-color: {check_disabled_bg};
        image: url("{check_icon}");
    }}

    /* Tables */
    QTableWidget {{
        background-color: {bg_surface};
        border: 1px solid {border_color};
        border-radius: 8px;
        gridline-color: {border_color};
        outline: none;
    }}

    QTableWidget::item {{
        padding: 8px;
        border-bottom: 1px solid {border_color};
    }}

    QTableWidget::item:selected {{
        background-color: {accent_soft};
        color: {text_primary};
    }}

    QHeaderView::section {{
        background-color: {bg_main};
        color: {text_secondary};
        padding: 8px;
        border: none;
        border-bottom: 2px solid {border_color};
        font-weight: 600;
        font-size: 12px;
    }}

    QTableCornerButton::section {{
        background-color: {bg_main};
        border: none;
        border-bottom: 2px solid {border_color};
    }}

    /* Scroll areas must inherit the theme background (Settings page) */
    QScrollArea, QScrollArea > QWidget, QScrollArea > QWidget > QWidget {{
        background-color: {bg_main};
        border: none;
    }}

    /* Tab widget (History page) */
    QTabWidget::pane {{
        border: 1px solid {border_color};
        border-radius: 10px;
        background-color: {bg_main};
        top: -1px;
    }}

    QTabBar::tab {{
        background: transparent;
        color: {text_secondary};
        padding: 8px 18px;
        margin-{'left' if is_rtl else 'right'}: 4px;
        border-radius: 8px;
        font-weight: 500;
    }}

    QTabBar::tab:selected {{
        background-color: {accent_color};
        color: #FFFFFF;
        font-weight: 600;
    }}

    QTabBar::tab:hover:!selected {{
        background-color: {border_color};
        color: {text_primary};
    }}

    /* Scrollbars (Windows 11 style pill thumb, transparent track) */
    QScrollBar:vertical {{
        background: transparent;
        width: 10px;
        margin: 4px 2px 4px 2px;
        border: none;
    }}

    QScrollBar::handle:vertical {{
        background: {scroll_handle};
        min-height: 32px;
        border-radius: 3px;
    }}

    QScrollBar::handle:vertical:hover {{
        background: {scroll_handle_hover};
    }}

    QScrollBar::handle:vertical:pressed {{
        background: {accent_color};
    }}

    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
        height: 0px;
        width: 0px;
        border: none;
        background: none;
    }}

    QScrollBar::up-arrow:vertical, QScrollBar::down-arrow:vertical {{
        width: 0px;
        height: 0px;
        background: none;
    }}

    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
        background: transparent;
    }}

    QScrollBar:horizontal {{
        background: transparent;
        height: 10px;
        margin: 2px 4px 2px 4px;
        border: none;
    }}

    QScrollBar::handle:horizontal {{
        background: {scroll_handle};
        min-width: 32px;
        border-radius: 3px;
    }}

    QScrollBar::handle:horizontal:hover {{
        background: {scroll_handle_hover};
    }}

    QScrollBar::handle:horizontal:pressed {{
        background: {accent_color};
    }}

    QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
        width: 0px;
        height: 0px;
        border: none;
        background: none;
    }}

    QScrollBar::left-arrow:horizontal, QScrollBar::right-arrow:horizontal {{
        width: 0px;
        height: 0px;
        background: none;
    }}

    QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{
        background: transparent;
    }}

    QAbstractScrollArea::corner {{
        background: transparent;
        border: none;
    }}
    """
