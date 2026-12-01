"""Unified QSS stylesheet generated exclusively from ui/theme.py tokens."""

from ui import theme as T


def build_stylesheet() -> str:
    return f"""
QMainWindow, QDialog {{
    background-color: {T.BG_WINDOW};
    color: {T.TEXT_PRIMARY};
    font-family: {T.FONT_FAMILY};
    font-size: 12px;
}}

QWidget {{
    color: {T.TEXT_PRIMARY};
    font-family: {T.FONT_FAMILY};
    font-size: 12px;
}}

QToolTip {{
    background-color: {T.BG_CARD};
    color: {T.TEXT_PRIMARY};
    border: 1px solid {T.BORDER};
    border-radius: {T.RADIUS_SM}px;
    padding: 5px 8px;
    font-size: 11px;
}}

QSplitter::handle {{
    background-color: {T.BG_WINDOW};
    width: 4px;
}}
QSplitter::handle:hover {{
    background-color: {T.BORDER};
}}

/* --- Panels & Cards (surface elevation instead of heavy frames) --- */
QFrame#SidePanel, QFrame#ControlBar {{
    background-color: {T.BG_PANEL};
    border-radius: {T.RADIUS_MD}px;
    border: none;
}}

QFrame#SurfaceCard {{
    background-color: {T.BG_CARD};
    border-radius: {T.RADIUS_MD}px;
    border: 1px solid {T.BORDER_SUBTLE};
}}

QFrame#VideoContainer {{
    background-color: #000000;
    border-radius: {T.RADIUS_MD}px;
    border: none;
}}

/* --- Typography Roles --- */
QLabel#SectionTitle {{
    color: {T.TEXT_SECONDARY};
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 0.6px;
}}

QLabel#FieldLabel {{
    color: {T.TEXT_SECONDARY};
    font-size: 11px;
    font-weight: 500;
}}

QLabel#PrimaryTitle {{
    color: {T.TEXT_PRIMARY};
    font-size: 13px;
    font-weight: 600;
}}

QLabel#SecondaryText {{
    color: {T.TEXT_SECONDARY};
    font-size: 11px;
}}

QLabel#MonoTimePrimary {{
    color: {T.TEXT_PRIMARY};
    font-family: {T.FONT_MONO};
    font-size: 13px;
    font-weight: 600;
}}

QLabel#MonoTimeSecondary {{
    color: {T.TEXT_SECONDARY};
    font-family: {T.FONT_MONO};
    font-size: 12px;
}}

QLabel#DurationPill {{
    color: {T.ACCENT};
    background-color: {T.ACCENT_FILL_12};
    border-radius: {T.RADIUS_SM}px;
    padding: 3px 9px;
    font-family: {T.FONT_MONO};
    font-size: 11px;
    font-weight: 600;
}}

QLabel#BadgeHdr {{
    background-color: {T.WARN_BG};
    color: {T.WARN};
    border: 1px solid {T.WARN_BORDER};
    border-radius: 4px;
    padding: 1px 6px;
    font-size: 10px;
    font-weight: 600;
}}

QLabel#BadgeSdr {{
    background-color: {T.BG_CARD};
    color: {T.TEXT_SECONDARY};
    border: 1px solid {T.BORDER};
    border-radius: 4px;
    padding: 1px 6px;
    font-size: 10px;
}}

QLabel#WarnLabel {{
    color: {T.WARN};
    background-color: {T.WARN_BG};
    border: 1px solid {T.WARN_BORDER};
    border-left: 3px solid {T.WARN};
    border-radius: {T.RADIUS_SM}px;
    padding: 6px 10px;
    font-size: 11px;
}}

QLabel#EstimateLabel {{
    color: {T.TEXT_SECONDARY};
    font-size: 12px;
}}

/* --- 3 Button Tiers + Danger Ghost --- */
QPushButton {{
    background-color: transparent;
    color: {T.TEXT_PRIMARY};
    border: 1px solid {T.BORDER};
    border-radius: {T.RADIUS_SM}px;
    padding: 6px 12px;
    font-weight: 500;
}}
QPushButton:hover {{
    background-color: {T.BG_HOVER};
    border-color: #343A46;
}}
QPushButton:pressed {{
    background-color: {T.BG_ACTIVE};
}}
QPushButton:disabled {{
    background-color: transparent;
    color: {T.TEXT_DISABLED};
    border-color: {T.BORDER_SUBTLE};
}}

/* Tier 1: Primary Solid Accent Button (Export) */
QPushButton#ExportBtn {{
    background-color: {T.ACCENT};
    color: {T.ACCENT_TEXT};
    border: none;
    border-radius: {T.RADIUS_MD}px;
    font-size: 14px;
    font-weight: 600;
    padding: 0px 16px;
}}
QPushButton#ExportBtn:hover {{
    background-color: {T.ACCENT_HOVER};
}}
QPushButton#ExportBtn:pressed {{
    background-color: {T.ACCENT_PRESSED};
}}
QPushButton#ExportBtn:disabled {{
    background-color: {T.BG_CARD};
    color: {T.TEXT_DISABLED};
    border: 1px solid {T.BORDER_SUBTLE};
}}

/* Tier 2: Secondary Subtle Button */
QPushButton#SecondaryBtn {{
    background-color: {T.BG_CARD};
    color: {T.TEXT_PRIMARY};
    border: 1px solid {T.BORDER};
    border-radius: {T.RADIUS_SM}px;
    padding: 5px 10px;
    font-size: 12px;
    font-weight: 500;
}}
QPushButton#SecondaryBtn:hover {{
    background-color: {T.BG_HOVER};
    border-color: #373D49;
}}
QPushButton#SecondaryBtn:disabled {{
    background-color: {T.BG_PANEL};
    color: {T.TEXT_DISABLED};
    border-color: {T.BORDER_SUBTLE};
}}

/* Tier 3: Borderless Icon Buttons */
QPushButton#IconBtn {{
    background-color: transparent;
    border: none;
    border-radius: {T.RADIUS_SM}px;
    padding: 0px;
}}
QPushButton#IconBtn:hover {{
    background-color: {T.BG_HOVER};
}}
QPushButton#IconBtn:pressed {{
    background-color: {T.BG_ACTIVE};
}}
QPushButton#IconBtn:checked {{
    background-color: {T.BG_CARD};
}}
QPushButton#IconBtn:disabled {{
    background-color: transparent;
}}

QPushButton#MiniIconBtn {{
    background-color: transparent;
    border: none;
    border-radius: 4px;
    padding: 0px;
}}
QPushButton#MiniIconBtn:hover {{
    background-color: {T.BG_HOVER};
}}
QPushButton#MiniIconBtn:disabled {{
    background-color: transparent;
}}

/* Hero Play Button (44px circle) */
QPushButton#PlayHeroBtn {{
    background-color: {T.ACCENT};
    color: {T.ACCENT_TEXT};
    border: none;
    border-radius: 22px;
    padding: 0px;
}}
QPushButton#PlayHeroBtn:hover {{
    background-color: {T.ACCENT_HOVER};
}}
QPushButton#PlayHeroBtn:pressed {{
    background-color: {T.ACCENT_PRESSED};
}}
QPushButton#PlayHeroBtn:disabled {{
    background-color: {T.BG_CARD};
    border: 1px solid {T.BORDER};
}}

/* Danger Ghost Buttons (Delete & Cancel: gray at rest, red on hover) */
QPushButton#DeleteBtn {{
    background-color: transparent;
    color: {T.TEXT_SECONDARY};
    border: none;
    border-radius: {T.RADIUS_SM}px;
    padding: 0px;
}}
QPushButton#DeleteBtn:hover {{
    background-color: {T.DANGER_SOFT};
    color: {T.DANGER};
}}
QPushButton#DeleteBtn:pressed {{
    background-color: rgba(229, 72, 77, 0.24);
}}
QPushButton#DeleteBtn:disabled {{
    background-color: transparent;
    color: {T.TEXT_DISABLED};
}}

QPushButton#CancelBtn {{
    background-color: {T.DANGER_SOFT};
    color: {T.DANGER};
    border: 1px solid rgba(229, 72, 77, 0.35);
    border-radius: {T.RADIUS_MD}px;
    font-size: 12px;
    font-weight: 600;
    padding: 0px 12px;
}}
QPushButton#CancelBtn:hover {{
    background-color: {T.DANGER};
    color: #FFFFFF;
    border-color: {T.DANGER};
}}

/* Drop Placeholder */
QPushButton#DropLabel {{
    background-color: {T.BG_WINDOW};
    border: 1px dashed {T.BORDER};
    border-radius: {T.RADIUS_MD}px;
    color: {T.TEXT_SECONDARY};
    font-size: 12px;
    font-weight: 500;
    padding: 16px;
}}
QPushButton#DropLabel:hover {{
    border: 1px dashed {T.ACCENT};
    color: {T.ACCENT};
    background-color: {T.BG_CARD};
}}

/* --- Segmented Control --- */
QFrame#SegmentedControl {{
    background-color: {T.BG_WINDOW};
    border: 1px solid {T.BORDER_SUBTLE};
    border-radius: {T.RADIUS_MD}px;
}}
QPushButton#SegmentBtn {{
    background-color: transparent;
    color: {T.TEXT_SECONDARY};
    border: none;
    border-radius: {T.RADIUS_SM}px;
    padding: 0px 10px;
    font-size: 12px;
    font-weight: 500;
}}
QPushButton#SegmentBtn:hover {{
    color: {T.TEXT_PRIMARY};
}}
QPushButton#SegmentBtn:checked {{
    background-color: {T.BG_CARD};
    color: {T.ACCENT};
    border: 1px solid {T.BORDER};
    font-weight: 600;
}}
QPushButton#SegmentBtn:disabled {{
    color: {T.TEXT_DISABLED};
}}

/* --- Timecode Capsule --- */
QFrame#TimecodeCapsule {{
    background-color: {T.BG_CARD};
    border: 1px solid {T.BORDER};
    border-radius: {T.RADIUS_SM}px;
}}
QLabel#CapsuleTag {{
    color: {T.ACCENT};
    font-size: 10px;
    font-weight: 600;
    letter-spacing: 0.6px;
}}
QPushButton#CapsuleTimeBtn {{
    background-color: transparent;
    border: none;
    color: {T.TEXT_PRIMARY};
    font-family: {T.FONT_MONO};
    font-size: 12px;
    font-weight: 500;
    padding: 2px 4px;
}}
QPushButton#CapsuleTimeBtn:hover {{
    color: {T.ACCENT};
    background-color: {T.BG_HOVER};
    border-radius: 4px;
}}
QPushButton#CapsuleTimeBtn:disabled {{
    color: {T.TEXT_DISABLED};
}}
QLineEdit#CapsuleTimeEdit {{
    background-color: {T.BG_WINDOW};
    color: {T.TEXT_PRIMARY};
    font-family: {T.FONT_MONO};
    font-size: 12px;
    border: 1px solid {T.ACCENT};
    border-radius: 4px;
    padding: 1px 4px;
}}

/* --- Inputs with Accent Focus Ring --- */
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {{
    background-color: {T.BG_CARD};
    color: {T.TEXT_PRIMARY};
    border: 1px solid {T.BORDER};
    border-radius: {T.RADIUS_SM}px;
    padding: 5px 8px;
    selection-background-color: {T.ACCENT};
    selection-color: {T.ACCENT_TEXT};
}}
QLineEdit:hover, QComboBox:hover, QSpinBox:hover, QDoubleSpinBox:hover {{
    border-color: #363C48;
}}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {{
    border: 1px solid {T.ACCENT};
    outline: none;
}}
QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled {{
    background-color: {T.BG_WINDOW};
    color: {T.TEXT_DISABLED};
    border-color: {T.BORDER_SUBTLE};
}}
QComboBox::drop-down {{
    border: none;
    width: 20px;
}}
QComboBox QAbstractItemView {{
    background-color: {T.BG_CARD};
    color: {T.TEXT_PRIMARY};
    border: 1px solid {T.BORDER};
    border-radius: {T.RADIUS_SM}px;
    padding: 4px;
    selection-background-color: {T.BG_HOVER};
    selection-color: {T.ACCENT};
}}
QSpinBox::up-button, QSpinBox::down-button,
QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{
    background: transparent;
    border: none;
    width: 16px;
}}

/* --- Slim Volume Slider (no heavy shadows) --- */
QSlider::groove:horizontal {{
    background: {T.BG_CARD};
    height: 4px;
    border-radius: 2px;
}}
QSlider::sub-page:horizontal {{
    background: {T.ACCENT};
    height: 4px;
    border-radius: 2px;
}}
QSlider::handle:horizontal {{
    background: {T.TEXT_PRIMARY};
    width: 12px;
    height: 12px;
    margin: -4px 0;
    border-radius: 6px;
    border: none;
}}
QSlider::handle:horizontal:hover {{
    background: {T.ACCENT};
}}

/* --- Progress Bar --- */
QProgressBar {{
    background-color: {T.BG_CARD};
    border: 1px solid {T.BORDER};
    border-radius: {T.RADIUS_SM}px;
    text-align: center;
    color: {T.TEXT_PRIMARY};
    font-size: 11px;
    font-weight: 600;
    min-height: 22px;
}}
QProgressBar::chunk {{
    background-color: {T.ACCENT};
    border-radius: 5px;
}}

/* --- Lists & Thin 6px Scrollbars --- */
QListWidget {{
    background-color: transparent;
    border: none;
    outline: none;
}}
QListWidget::item {{
    border: none;
    padding: 0px;
}}
QListWidget::item:selected {{
    background-color: transparent;
}}

QListWidget#SegmentList {{
    background-color: {T.BG_WINDOW};
    border: 1px solid {T.BORDER_SUBTLE};
    border-radius: {T.RADIUS_SM}px;
    font-family: {T.FONT_MONO};
    font-size: 11px;
    padding: 2px;
}}
QListWidget#SegmentList::item {{
    padding: 5px 8px;
    color: {T.TEXT_PRIMARY};
    border-radius: 4px;
}}
QListWidget#SegmentList::item:hover {{
    background-color: {T.BG_CARD};
}}
QListWidget#SegmentList::item:selected {{
    background-color: {T.BG_HOVER};
    color: {T.ACCENT};
}}

QScrollArea {{
    background-color: transparent;
    border: none;
}}

QScrollBar:vertical {{
    background: transparent;
    width: 6px;
    margin: 2px 0px;
}}
QScrollBar::handle:vertical {{
    background: rgba(139, 145, 156, 0.28);
    border-radius: 3px;
    min-height: 28px;
}}
QScrollBar::handle:vertical:hover {{
    background: rgba(139, 145, 156, 0.55);
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
    height: 0px;
    background: transparent;
}}
"""


DARK_STYLESHEET = build_stylesheet()
