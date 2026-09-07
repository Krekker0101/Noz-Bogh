"""Лёгкая светло-изумрудная тема без дорогих графических эффектов."""

APP_STYLE = """
QWidget {
    color: #18352d;
    font-family: "Segoe UI", "Noto Sans";
    font-size: 14px;
}
QMainWindow, QWidget#AppRoot { background: #f7faf8; }
QFrame#Sidebar {
    background: #ffffff;
    border: none;
    border-right: 1px solid #e3ebe7;
}
QLabel#Brand {
    color: #153c31;
    font-size: 25px;
    font-weight: 800;
    padding: 8px 7px 2px 7px;
}
QLabel#LogoMark {
    color: #ffffff;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #35b982, stop:1 #0c8054);
    border-radius: 22px;
    font-size: 14px;
    font-weight: 850;
}
QLabel#BrandSub {
    color: #7c9189;
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 1px;
    padding: 0 8px 22px 8px;
}
QLabel#NetworkNotice {
    color: #176943;
    background: #e2f5e9;
    border: 1px solid #a6d9ba;
    border-radius: 9px;
    padding: 8px;
    font-size: 11px;
    font-weight: 700;
}
QPushButton#NavButton {
    color: #587068;
    background: transparent;
    border: none;
    border-radius: 11px;
    text-align: left;
    padding: 14px 16px;
    font-size: 15px;
    font-weight: 600;
}
QPushButton#NavButton:hover { background: #f0f7f3; color: #16825a; }
QPushButton#NavButton:checked {
    background: #e7f6ef;
    color: #087a50;
    font-weight: 750;
}
QPushButton#LanguageButton {
    color: #27483e;
    background: #ffffff;
    border: 1px solid #d9e5df;
    border-radius: 10px;
    padding: 11px;
}
QPushButton#LanguageButton:hover { border: 1px solid #44a981; background: #f5fbf8; }
QLabel#PageTitle { font-size: 29px; font-weight: 800; color: #15382e; }
QLabel#PageHint { color: #778b84; }
QLabel#DashboardMetricTitle {
    color: #71867e;
    font-size: 13px;
    font-weight: 650;
}
QLabel#DashboardValue {
    color: #15382e;
    font-size: 27px;
    font-weight: 850;
}
QLabel#DashboardPanelTitle {
    color: #21483b;
    font-size: 15px;
    font-weight: 750;
    padding: 2px 3px;
}
QFrame#Card, QFrame#SummaryCard, QFrame#SummaryCardClickable {
    background: #ffffff;
    border: 1px solid #e1e9e5;
    border-radius: 15px;
}
QFrame#SummaryCard, QFrame#SummaryCardClickable { border-top: 3px solid #32a878; }
QFrame#SummaryCardClickable:hover { background: #f2fbf6; border: 1px solid #a9d9c4; border-top: 3px solid #16875b; }
QFrame#DashboardPanel {
    background: #ffffff;
    border: 1px solid #e1e9e5;
    border-radius: 14px;
}
QLabel#ReadyWaiting {
    color: #08784f;
    background: #dff3e9;
    border: 1px solid #9bd2b9;
    border-radius: 8px;
    padding: 8px;
    font-weight: 700;
}
QLabel#PaymentWaiting {
    color: #8b6517;
    background: #fff6d9;
    border: 1px solid #efd48b;
    border-radius: 9px;
    padding: 9px 11px;
    font-size: 12px;
    font-weight: 700;
}
QFrame#KitchenCard, QFrame#KitchenReady {
    background: #ffffff;
    border: 1px solid #e0e8e4;
    border-radius: 15px;
}
QFrame#KitchenReady { background: #f0fff6; border: 2px solid #55b783; }
QLabel#KitchenStatus {
    color: #a16c17;
    background: #fff6d9;
    border-radius: 8px;
    padding: 7px 9px;
    font-weight: 700;
}
QLabel#KitchenStatusReady {
    color: #08784f;
    background: #dff3e9;
    border: 1px solid #9bd2b9;
    border-radius: 8px;
    padding: 7px 9px;
    font-weight: 800;
}
QLabel#LogoPreview {
    background: #ffffff;
    border: 1px solid #d5e0db;
    border-radius: 14px;
    padding: 4px;
}
QFrame#TableFree {
    background: #ffffff;
    border: 1px solid #dfe8e3;
    border-radius: 16px;
}
QFrame#TableOccupied {
    background: #fffbf1;
    border: 1px solid #f0d89b;
    border-radius: 16px;
}
QFrame#TableReady {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #e4fff0, stop:1 #bdf4d5);
    border: 3px solid #17a865;
    border-radius: 16px;
}
QLabel#TableName { font-size: 18px; font-weight: 750; color: #17382f; }
QLabel#TableStatusFree { color: #22966a; font-weight: 700; }
QLabel#TableStatusOccupied { color: #bd7c11; font-weight: 700; }
QLabel#TableStatusReady {
    color: #087a45;
    font-size: 16px;
    font-weight: 850;
}
QLabel#ReadyServeHint {
    color: #176943;
    background: #ffffff;
    border: 1px solid #76d5a2;
    border-radius: 7px;
    padding: 5px 8px;
    font-weight: 700;
}
QLabel#ReservationHint {
    color: #8b6517;
    background: #fff4cf;
    border: 1px solid #efd48b;
    border-radius: 7px;
    padding: 5px 7px;
    font-size: 12px;
    font-weight: 700;
}
QListWidget {
    background: #ffffff;
    border: 1px solid #dfe8e3;
    border-radius: 11px;
    padding: 5px;
}
QListWidget::item { padding: 11px 12px; border-radius: 8px; }
QListWidget::item:selected { background: #dff3e9; color: #08784f; }
QPushButton {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #23a873, stop:1 #16875b);
    color: #ffffff;
    border: none;
    border-radius: 9px;
    padding: 9px 15px;
    font-weight: 650;
}
QPushButton:hover { background: #117a51; }
QPushButton:pressed { background: #0d6643; padding-top: 10px; padding-bottom: 8px; }
QPushButton:disabled { background: #b8c8c1; color: #eff4f1; }
QPushButton#SecondaryButton {
    background: #edf5f1;
    color: #226248;
    border: 1px solid #ddeae4;
}
QPushButton#SecondaryButton:hover { background: #e0f0e8; border-color: #b9daca; }
QPushButton#DangerButton { background: #d65b55; padding: 6px 10px; }
QPushButton#PayButton {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #f0b545, stop:1 #d99622);
    color: #49320c;
    font-size: 16px;
    padding: 13px;
}
QFrame#TableReady QPushButton { min-height: 34px; padding: 7px 12px; }
QFrame#TableReady QLabel#TableStatusReady { font-size: 15px; padding: 5px 0; }
QPushButton#CategoryChip {
    background: #f0f5f2;
    color: #4b655c;
    border: 1px solid #e1e9e5;
    border-radius: 16px;
    padding: 7px 13px;
    font-weight: 600;
}
QPushButton#CategoryChip:hover { background: #e5f3ec; color: #137d54; }
QPushButton#CategoryChip:checked {
    background: #dff3e9;
    color: #08784f;
    border: 1px solid #82c9aa;
}
QFrame#WeightPanel {
    background: #f3faf6;
    border: 1px solid #cfe7db;
    border-radius: 11px;
}
QLabel#WeightHint { color: #527067; font-size: 12px; font-weight: 650; }
QLabel#WeightAmount { color: #08784f; font-size: 14px; font-weight: 750; }
QPushButton#WeightChip {
    background: #ffffff;
    color: #356054;
    border: 1px solid #cfe1d8;
    border-radius: 8px;
    padding: 6px 9px;
    font-size: 12px;
    font-weight: 700;
}
QPushButton#WeightChip:hover { background: #e7f5ed; border-color: #82c9aa; }
QPushButton#WeightChip:checked { background: #1c9566; color: #ffffff; border-color: #1c9566; }
QLineEdit, QDoubleSpinBox, QSpinBox, QComboBox {
    background: #ffffff;
    border: 1px solid #d5e0db;
    border-radius: 9px;
    padding: 8px;
    min-height: 20px;
    selection-background-color: #bce4d1;
}
QLineEdit:hover, QDoubleSpinBox:hover, QComboBox:hover { border-color: #9fc9b7; }
QLineEdit:focus, QDoubleSpinBox:focus, QComboBox:focus { border: 2px solid #38a779; }
QComboBox#PeriodCombo {
    min-width: 145px;
    background: #ffffff;
    color: #245344;
    font-weight: 650;
    padding: 8px 12px;
}
QTableWidget {
    background: #ffffff;
    alternate-background-color: #f7faf8;
    border: 1px solid #e0e8e4;
    border-radius: 11px;
    gridline-color: #edf1ef;
    selection-background-color: #ddf2e8;
    selection-color: #15382e;
}
QHeaderView::section {
    background: #eff5f2;
    color: #365a4e;
    border: none;
    border-bottom: 1px solid #dbe5e0;
    padding: 10px;
    font-weight: 700;
}
QHeaderView, QHeaderView::viewport { background: #eff5f2; }
QTableCornerButton::section {
    background: #eff5f2;
    border: none;
    border-bottom: 1px solid #dbe5e0;
}
QTableWidget#DashboardTable {
    border: none;
    border-radius: 8px;
    alternate-background-color: #f8fbf9;
}
QTableWidget#DashboardTable::item { padding: 6px; }
QTabWidget#ReportTabs::pane {
    border: none;
    background: transparent;
    top: -1px;
}
QTabWidget#ReportTabs QTabBar::tab {
    background: #edf4f0;
    color: #536b63;
    padding: 9px 17px;
    margin: 0 4px 2px 0;
    border-radius: 9px;
    font-weight: 650;
}
QTabWidget#ReportTabs QTabBar::tab:hover { background: #e2f1e9; color: #147d55; }
QTabWidget#ReportTabs QTabBar::tab:selected { background: #1c9566; color: #ffffff; }
QTabWidget::pane { border: 1px solid #dfe8e3; background: #ffffff; border-radius: 10px; }
QTabBar::tab {
    background: #eef4f1;
    color: #536b63;
    padding: 10px 16px;
    margin-right: 2px;
    border-radius: 7px 7px 0 0;
}
QTabBar::tab:selected { background: #1c9566; color: #ffffff; }
QDialog, QMessageBox { background: #f7faf8; }
QScrollArea { border: none; background: transparent; }
QScrollArea > QWidget > QWidget { background: transparent; }
QScrollBar:vertical { background: transparent; width: 9px; margin: 2px; }
QScrollBar::handle:vertical { background: #b7c9c1; min-height: 34px; border-radius: 4px; }
QScrollBar:horizontal { background: transparent; height: 7px; }
QScrollBar::handle:horizontal { background: #bfd0c8; min-width: 34px; border-radius: 3px; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QToolTip { background: #173d32; color: #ffffff; border: none; padding: 6px; }
"""
