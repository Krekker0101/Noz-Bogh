from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon, QImage, QImageReader, QPainter
from PySide6.QtWidgets import QApplication

from .config import CUSTOM_LOGO_PATH, RESOURCE_DIR, ensure_directories


DEFAULT_LOGO_PATH = RESOURCE_DIR / "assets" / "bogi_noz_photo.png"


def active_logo_path() -> Path:
    return CUSTOM_LOGO_PATH if CUSTOM_LOGO_PATH.is_file() else DEFAULT_LOGO_PATH


def active_icon() -> QIcon:
    path = active_logo_path()
    return QIcon(str(path)) if path.is_file() else QIcon()


def save_custom_logo(source: Path, destination: Path = CUSTOM_LOGO_PATH) -> Path:
    reader = QImageReader(str(source))
    reader.setAutoTransform(True)
    image = reader.read()
    if image.isNull():
        raise ValueError("Выбранный файл не является поддерживаемым изображением")

    canvas = QImage(512, 512, QImage.Format.Format_ARGB32_Premultiplied)
    canvas.fill(Qt.GlobalColor.transparent)
    scaled = image.scaled(
        488,
        488,
        Qt.AspectRatioMode.KeepAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )
    painter = QPainter(canvas)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    painter.drawImage((512 - scaled.width()) // 2, (512 - scaled.height()) // 2, scaled)
    painter.end()

    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(".tmp.png")
    if not canvas.save(str(temporary), "PNG"):
        raise OSError("Не удалось сохранить выбранную иконку")
    os.replace(temporary, destination)
    return destination


def reset_custom_logo() -> None:
    if CUSTOM_LOGO_PATH.exists():
        CUSTOM_LOGO_PATH.unlink()


def apply_branding() -> QIcon:
    icon = active_icon()
    application = QApplication.instance()
    if application is not None and not icon.isNull():
        application.setWindowIcon(icon)
        for window in application.topLevelWidgets():
            window.setWindowIcon(icon)
    return icon
