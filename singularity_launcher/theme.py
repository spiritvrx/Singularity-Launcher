ACCENT_PRIMARY = "#1E6BFF"
ACCENT_HOVER = "#3B82FF"
ACCENT_PRESSED = "#1554CC"
ACCENT_SOFT = "rgba(30, 107, 255, 0.18)"

BG_WINDOW = "#131519"
BG_SIDEBAR = "#181B20"
BG_SURFACE = "#1E2229"
BG_CARD = "#242932"
BG_CARD_HOVER = "#2B313C"
BORDER_SUBTLE = "#2F3542"
BORDER_FOCUS = "#1E6BFF"

TEXT_PRIMARY = "#F3F6FB"
TEXT_SECONDARY = "#9CA7B8"
TEXT_MUTED = "#6C7687"

STYLESHEET = f"""
QWidget, QMainWindow, QDialog {{
    color: {TEXT_PRIMARY};
    font-family: "Segoe UI", "Inter", sans-serif;
    font-size: 13px;
}}

QFrame#WindowShell {{
    background-color: {BG_WINDOW};
    border: 1px solid {BORDER_SUBTLE};
    border-radius: 12px;
}}

QFrame#Sidebar {{
    background-color: {BG_SIDEBAR};
    border-right: 1px solid {BORDER_SUBTLE};
    border-top-left-radius: 12px;
    border-bottom-left-radius: 12px;
}}

QFrame#TopHeader {{
    background-color: {BG_SIDEBAR};
    border-bottom: 1px solid {BORDER_SUBTLE};
    border-top-right-radius: 12px;
}}

QFrame#SurfaceCard {{
    background-color: {BG_SURFACE};
    border: 1px solid {BORDER_SUBTLE};
    border-radius: 10px;
}}

QFrame#ModItemCard {{
    background-color: {BG_CARD};
    border: 1px solid {BORDER_SUBTLE};
    border-radius: 10px;
}}

QFrame#ModItemCard:hover {{
    background-color: {BG_CARD_HOVER};
    border-color: {ACCENT_PRIMARY};
}}

QLabel#BrandTitle {{
    font-size: 15px;
    font-weight: 800;
    letter-spacing: 0.9px;
    color: {TEXT_PRIMARY};
}}

QLabel#PageTitle {{
    font-size: 17px;
    font-weight: 700;
    color: {TEXT_PRIMARY};
}}

QLabel#SectionLabel {{
    font-size: 11px;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.7px;
    color: {TEXT_SECONDARY};
}}

QLabel#ValueReadout {{
    font-size: 13px;
    font-weight: 700;
    color: #6EA4FF;
}}

QLabel#StatusText {{
    font-size: 12px;
    color: {TEXT_SECONDARY};
}}

QLabel#PillTag {{
    background-color: {ACCENT_SOFT};
    border: 1px solid rgba(30, 107, 255, 0.45);
    color: #82B1FF;
    border-radius: 5px;
    padding: 2px 7px;
    font-size: 11px;
    font-weight: 600;
}}

QComboBox, QLineEdit {{
    background-color: {BG_CARD};
    border: 1px solid {BORDER_SUBTLE};
    border-radius: 8px;
    padding: 7px 11px;
    color: {TEXT_PRIMARY};
    selection-background-color: {ACCENT_PRIMARY};
}}

QComboBox:hover, QLineEdit:hover {{
    border-color: #465166;
}}

QComboBox:focus, QLineEdit:focus {{
    border-color: {BORDER_FOCUS};
}}

QComboBox:disabled {{
    background-color: #191D24;
    color: {TEXT_MUTED};
}}

QComboBox::drop-down {{
    border: none;
    width: 24px;
}}

QComboBox QAbstractItemView {{
    background-color: {BG_CARD};
    border: 1px solid {BORDER_SUBTLE};
    border-radius: 8px;
    color: {TEXT_PRIMARY};
    selection-background-color: {ACCENT_PRIMARY};
    padding: 4px;
}}

QScrollArea {{
    border: none;
    background-color: transparent;
}}

QScrollBar:vertical {{
    background: {BG_WINDOW};
    width: 8px;
    margin: 2px;
    border-radius: 4px;
}}

QScrollBar::handle:vertical {{
    background: #343B48;
    min-height: 28px;
    border-radius: 4px;
}}

QScrollBar::handle:vertical:hover {{
    background: {ACCENT_PRIMARY};
}}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}

QSlider::groove:horizontal {{
    height: 6px;
    background: #2C323E;
    border-radius: 3px;
}}

QSlider::sub-page:horizontal {{
    background: {ACCENT_PRIMARY};
    border-radius: 3px;
}}

QSlider::handle:horizontal {{
    background: #E5EEFF;
    border: 2px solid {ACCENT_PRIMARY};
    width: 14px;
    height: 14px;
    margin: -5px 0;
    border-radius: 8px;
}}

QProgressBar {{
    background-color: #252A34;
    border: none;
    border-radius: 4px;
    height: 7px;
}}

QProgressBar::chunk {{
    background-color: {ACCENT_PRIMARY};
    border-radius: 4px;
}}

QPushButton#LaunchButton {{
    background-color: {ACCENT_PRIMARY};
    color: #FFFFFF;
    border: none;
    border-radius: 9px;
    padding: 12px 28px;
    font-size: 14px;
    font-weight: 800;
    letter-spacing: 0.6px;
}}

QPushButton#LaunchButton:hover {{
    background-color: {ACCENT_HOVER};
}}

QPushButton#LaunchButton:pressed {{
    background-color: {ACCENT_PRESSED};
}}

QPushButton#LaunchButton:disabled {{
    background-color: #253659;
    color: #7D8DA8;
}}

QPushButton#PrimarySmall {{
    background-color: {ACCENT_PRIMARY};
    color: #FFFFFF;
    border: none;
    border-radius: 7px;
    padding: 7px 14px;
    font-weight: 600;
}}

QPushButton#PrimarySmall:hover {{
    background-color: {ACCENT_HOVER};
}}

QPushButton#PrimarySmall:disabled {{
    background-color: #253659;
    color: #7D8DA8;
}}

QPushButton#GhostButton {{
    background-color: {BG_CARD};
    border: 1px solid {BORDER_SUBTLE};
    border-radius: 7px;
    padding: 6px 12px;
    color: {TEXT_SECONDARY};
    font-weight: 600;
}}

QPushButton#GhostButton:hover {{
    background-color: {BG_CARD_HOVER};
    border-color: {ACCENT_PRIMARY};
    color: {TEXT_PRIMARY};
}}

QPushButton#SideNavBtn {{
    background-color: transparent;
    border: none;
    border-radius: 8px;
    padding: 10px 12px;
    text-align: left;
    color: {TEXT_SECONDARY};
    font-weight: 600;
}}

QPushButton#SideNavBtn:checked {{
    background-color: {ACCENT_SOFT};
    color: #FFFFFF;
}}

QPushButton#SideNavBtn:hover:!checked {{
    background-color: #21252D;
    color: {TEXT_PRIMARY};
}}

QPushButton#WindowControl {{
    background-color: transparent;
    border: none;
    border-radius: 6px;
    min-width: 28px;
    max-width: 28px;
    min-height: 28px;
    max-height: 28px;
    color: {TEXT_SECONDARY};
    font-weight: 700;
}}

QPushButton#WindowControl:hover {{
    background-color: #282D37;
    color: {TEXT_PRIMARY};
}}
"""