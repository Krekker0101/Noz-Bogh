from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QMessageBox

from .config import APP_NAME, APP_VERSION, RESOURCE_DIR
from .branding import active_icon
from .database import Database
from .main_window import MainWindow
from .services import PosService
from .style import APP_STYLE


def create_icon() -> QIcon:
    configured = active_icon()
    if not configured.isNull():
        return configured
    pixmap = QPixmap(128, 128)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setBrush(QColor("#153f34"))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawRoundedRect(4, 4, 120, 120, 28, 28)
    painter.setBrush(QColor("#e9b949"))
    painter.drawEllipse(28, 28, 72, 72)
    painter.setPen(QColor("#153f34"))
    painter.setFont(QFont("Segoe UI", 30, QFont.Weight.Bold))
    painter.drawText(pixmap.rect(), Qt.AlignmentFlag.AlignCenter, "BN")
    painter.end()
    return QIcon(pixmap)


def find_initial_excel() -> Path | None:
    import openpyxl

    for candidate in sorted(RESOURCE_DIR.glob("*.xlsx")):
        try:
            workbook = openpyxl.load_workbook(candidate, read_only=True, data_only=True)
            is_menu_source = "База" in workbook.sheetnames
            workbook.close()
            if is_menu_source:
                return candidate
        except (OSError, ValueError):
            continue
    return None


def main() -> int:
    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)
    app.setWindowIcon(create_icon())
    app.setStyle("Fusion")
    app.setStyleSheet(APP_STYLE)
    database = Database()
    try:
        database.initialize()
        service = PosService(database)
        if not service.menu_items():
            excel = find_initial_excel()
            if excel:
                service.import_excel(excel)
        window = MainWindow(service)
        window.show()
        try:
            return app.exec()
        except KeyboardInterrupt:
            # A console Ctrl+C is a normal shutdown, not an application crash.
            window.network.shutdown()
            return 0
    except Exception as error:
        QMessageBox.critical(None, APP_NAME, f"Не удалось запустить приложение:\n{error}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
