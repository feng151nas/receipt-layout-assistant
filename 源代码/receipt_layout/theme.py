"""界面主题与样式表。"""
from __future__ import annotations

BG = "#F3F5FA"
CARD = "#FFFFFF"
BORDER = "#E6EAF2"
TEXT = "#182235"
MUTED = "#6B7688"
PRIMARY = "#2563EB"
PRIMARY_DARK = "#1D4ED8"
PRIMARY_SOFT = "#EEF4FF"
GREEN = "#0F9F6E"
AMBER = "#D97706"
DANGER = "#DC2626"

APP_STYLESHEET = f"""
* {{
    font-family: "Microsoft YaHei UI", "Microsoft YaHei", "Segoe UI", sans-serif;
    font-size: 13px;
    color: {TEXT};
}}
QMainWindow, QWidget#Root {{
    background: {BG};
}}
QFrame#Header {{
    background: #FFFFFF;
    border-bottom: 1px solid {BORDER};
}}
QLabel#AppTitle {{
    font-size: 19px;
    font-weight: 700;
    color: #111827;
}}
QLabel#AppTagline {{
    font-size: 11.5px;
    color: #7A8597;
}}
QLabel#VersionPill {{
    background: #F1F5FB;
    color: #7C889B;
    border-radius: 9px;
    padding: 2px 8px;
    font-size: 10.5px;
    font-weight: 600;
}}
QLabel#PanelTitle {{
    font-size: 14px;
    font-weight: 700;
    color: #1F2937;
}}
QLabel#CountPill {{
    background: #EEF4FF;
    color: {PRIMARY_DARK};
    border-radius: 10px;
    padding: 2px 9px;
    font-size: 11px;
    font-weight: 700;
}}
QLabel#HintText {{
    color: #8490A3;
    font-size: 11.5px;
}}
QLabel#SectionLabel {{
    color: #5B6678;
    font-size: 12px;
    font-weight: 600;
}}
QLabel#MutedValue {{
    color: #7B8698;
    font-size: 11.5px;
}}
QLabel#PathBadge {{
    background: #F5F7FB;
    color: #7B8698;
    border: 1px solid #E7ECF4;
    border-radius: 9px;
    padding: 2px 8px;
    font-size: 10.5px;
}}
QFrame#PanelCard {{
    background: #FFFFFF;
    border: 1px solid {BORDER};
    border-radius: 14px;
}}
QFrame#PreviewCard {{
    background: #FFFFFF;
    border: 1px solid {BORDER};
    border-radius: 14px;
}}
QFrame#PreviewBody {{
    background: #EDF1F7;
    border: none;
    border-top: 1px solid #E8ECF3;
    border-bottom-left-radius: 14px;
    border-bottom-right-radius: 14px;
}}
QFrame#FooterBar {{
    background: #FFFFFF;
    border-top: 1px solid {BORDER};
}}
QFrame#Divider {{
    background: #EDF0F5;
    max-height: 1px;
    min-height: 1px;
    border: none;
}}
QFrame#ItemCard {{
    background: #FFFFFF;
    border: 1px solid #E8ECF3;
    border-radius: 11px;
}}
QFrame#ItemCard:hover {{
    background: #FAFCFF;
    border: 1px solid #C9D9F5;
}}
QFrame#ItemCard[selected="true"] {{
    background: #F3F7FF;
    border: 1.5px solid {PRIMARY};
}}
QLabel#ItemIndex {{
    background: #EEF2F8;
    color: #6B778B;
    border-radius: 11px;
    font-size: 10.5px;
    font-weight: 700;
}}
QLabel#ItemIndex[selected="true"] {{
    background: {PRIMARY};
    color: #FFFFFF;
}}
QLabel#ItemName {{
    font-size: 12.5px;
    font-weight: 600;
    color: #1F2937;
}}
QLabel#ItemMeta {{
    font-size: 11px;
    color: #7B8698;
}}
QLabel#ItemMeta[manual="true"] {{
    color: {AMBER};
    font-weight: 600;
}}
QLabel#Thumb {{
    background: #F5F7FB;
    border: 1px solid #E4E9F1;
    border-radius: 7px;
    font-size: 10px;
    font-weight: 700;
}}
QLabel#EmptyTitle {{
    font-size: 14px;
    font-weight: 700;
    color: #4B5870;
}}
QLabel#EmptySub {{
    font-size: 12px;
    color: #8A96A8;
}}
QLabel#EmptyIcon {{
    background: #EEF4FF;
    color: {PRIMARY};
    border-radius: 30px;
    font-size: 28px;
    font-weight: 500;
}}
QLabel#StatusAuto {{
    background: #EAF9F2;
    color: #0B8A5F;
    border-radius: 10px;
    padding: 3px 9px;
    font-size: 11px;
    font-weight: 700;
}}
QLabel#StatusManual {{
    background: #FFF4E5;
    color: #C26A05;
    border-radius: 10px;
    padding: 3px 9px;
    font-size: 11px;
    font-weight: 700;
}}
QLabel#CurrentName {{
    font-size: 14px;
    font-weight: 700;
    color: #1D2939;
}}
QLabel#ActualSize {{
    color: #5E6B80;
    font-size: 12px;
}}
QLabel#ActualSize[overflow="true"] {{
    color: #C26A05;
    font-weight: 600;
}}
QLabel#SummaryLabel {{
    color: #4D5A70;
    font-size: 12.5px;
}}
QLabel#Toast {{
    background: #111827;
    color: #FFFFFF;
    border-radius: 9px;
    padding: 10px 18px;
    font-size: 12.5px;
    font-weight: 600;
}}
QPushButton {{
    border: none;
    background: transparent;
    padding: 7px 13px;
    border-radius: 8px;
    font-size: 12.5px;
    font-weight: 600;
    color: #364155;
}}
QPushButton:disabled {{
    color: #A7B1C2;
}}
QPushButton#PrimaryButton {{
    background: {PRIMARY};
    color: #FFFFFF;
    padding: 9px 18px;
    border-radius: 9px;
    font-size: 13px;
    font-weight: 700;
}}
QPushButton#PrimaryButton:hover {{
    background: {PRIMARY_DARK};
}}
QPushButton#PrimaryButton:pressed {{
    background: #1E40AF;
}}
QPushButton#PrimaryButton:disabled {{
    background: #C7D8F8;
    color: #FFFFFF;
}}
QPushButton#SoftButton {{
    background: {PRIMARY_SOFT};
    color: {PRIMARY_DARK};
    border: 1px solid #DCE8FF;
}}
QPushButton#SoftButton:hover {{
    background: #E3EEFF;
}}
QPushButton#SoftButton:pressed {{
    background: #D5E5FF;
}}
QPushButton#SoftButton:disabled {{
    background: #F3F6FB;
    color: #A7B1C2;
    border: 1px solid #E9EDF4;
}}
QPushButton#OutlineButton {{
    background: #FFFFFF;
    color: #364155;
    border: 1px solid #D6DEEA;
}}
QPushButton#OutlineButton:hover {{
    background: #F6F9FE;
    border-color: #B9C8DE;
}}
QPushButton#OutlineButton:pressed {{
    background: #EDF2FA;
}}
QPushButton#OutlineButton:disabled {{
    background: #FAFBFD;
    color: #B3BDCC;
    border-color: #E7ECF3;
}}
QPushButton#GhostButton {{
    background: transparent;
    color: #6B778B;
    padding: 6px 10px;
}}
QPushButton#GhostButton:hover {{
    background: #F0F4FA;
    color: #334155;
}}
QPushButton#GhostButton:disabled {{
    color: #B8C1CF;
}}
QPushButton#DangerGhostButton {{
    background: transparent;
    color: #8A94A6;
    padding: 6px 10px;
}}
QPushButton#DangerGhostButton:hover {{
    background: #FEF2F2;
    color: {DANGER};
}}
QPushButton#DangerGhostButton:disabled {{
    color: #C0C8D4;
}}
QPushButton#CardRemoveButton {{
    background: transparent;
    color: #A0AABC;
    padding: 0px;
    border-radius: 10px;
    font-size: 15px;
    font-weight: 500;
}}
QPushButton#CardRemoveButton:hover {{
    background: #FEECEC;
    color: {DANGER};
}}
QPushButton#RotButton {{
    background: #FFFFFF;
    color: #647086;
    border: 1px solid #DDE4EE;
    border-radius: 7px;
    padding: 5px 9px;
    font-size: 11.5px;
    font-weight: 600;
    min-width: 38px;
}}
QPushButton#RotButton:hover {{
    background: #F4F8FF;
    border-color: #BFD2F2;
}}
QPushButton#RotButton:checked {{
    background: {PRIMARY};
    color: #FFFFFF;
    border: 1px solid {PRIMARY};
}}
QComboBox {{
    background: #FFFFFF;
    border: 1px solid #D9E1EC;
    border-radius: 8px;
    padding: 4px 26px 4px 10px;
    color: #39465B;
    font-size: 12px;
    font-weight: 600;
}}
QComboBox:hover {{
    border-color: #B9C8DF;
}}
QComboBox:focus {{
    border-color: {PRIMARY};
}}
QComboBox::drop-down {{
    border: none;
    width: 24px;
}}
QComboBox QAbstractItemView {{
    background: #FFFFFF;
    border: 1px solid #D9E1EC;
    selection-background-color: #EEF4FF;
    selection-color: {PRIMARY_DARK};
    outline: 0;
    padding: 4px;
}}
QSlider::groove:horizontal {{
    height: 4px;
    background: #E5EAF2;
    border-radius: 2px;
}}
QSlider::sub-page:horizontal {{
    background: {PRIMARY};
    border-radius: 2px;
}}
QSlider::handle:horizontal {{
    width: 16px;
    height: 16px;
    margin: -6px 0;
    background: #FFFFFF;
    border: 2px solid {PRIMARY};
    border-radius: 8px;
}}
QSlider::handle:horizontal:hover {{
    background: #EFF5FF;
}}
QSlider::handle:horizontal:disabled {{
    border-color: #C5CFDD;
    background: #F5F7FA;
}}
QDoubleSpinBox {{
    background: #FFFFFF;
    border: 1px solid #D9E1EC;
    border-radius: 7px;
    padding: 3px 5px;
    color: #2C3A50;
    font-size: 12px;
    font-weight: 600;
    selection-background-color: {PRIMARY};
    selection-color: #FFFFFF;
}}
QDoubleSpinBox:focus {{
    border-color: {PRIMARY};
}}
QDoubleSpinBox:disabled {{
    background: #F7F9FC;
    color: #AEB8C8;
}}
QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{
    width: 15px;
    border: none;
    background: transparent;
}}
QDoubleSpinBox::up-button:hover, QDoubleSpinBox::down-button:hover {{
    background: #EEF3FB;
}}
QScrollArea {{
    background: transparent;
    border: none;
}}
QScrollBar:vertical {{
    background: transparent;
    width: 8px;
    margin: 2px 0 2px 0;
}}
QScrollBar::handle:vertical {{
    background: #D4DBE7;
    border-radius: 4px;
    min-height: 30px;
}}
QScrollBar::handle:vertical:hover {{
    background: #B8C4D8;
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
    background: transparent;
}}
QToolTip {{
    background: #111827;
    color: #FFFFFF;
    border: none;
    padding: 6px 9px;
    font-size: 12px;
}}
QMessageBox {{
    background: #FFFFFF;
}}
QMessageBox QLabel {{
    color: #1F2937;
}}
QMessageBox QPushButton {{
    min-width: 84px;
    padding: 7px 14px;
    border: 1px solid #D5DDE9;
    background: #FFFFFF;
    border-radius: 8px;
}}
QMessageBox QPushButton:hover {{
    background: #F4F7FC;
}}
QMessageBox QPushButton:default {{
    background: {PRIMARY};
    color: #FFFFFF;
    border-color: {PRIMARY};
}}
QMenu {{
    background: #FFFFFF;
    border: 1px solid #DDE4EE;
    border-radius: 8px;
    padding: 5px;
}}
QMenu::item {{
    padding: 7px 18px;
    border-radius: 6px;
}}
QMenu::item:selected {{
    background: #EEF4FF;
    color: {PRIMARY_DARK};
}}
"""