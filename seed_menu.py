"""Безопасный импорт меню из Excel в локальную базу Боғи Ноз POS."""
from __future__ import annotations

import sys
from pathlib import Path

from app.database import Database
from app.services import PosService


def main(path: str) -> None:
    database = Database()
    database.initialize()
    result = PosService(database).import_excel(Path(path))
    print(
        f"Найдено: {result['found']}; добавлено: {result['added']}; "
        f"обновлено: {result['updated']}"
    )


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Использование: python seed_menu.py <путь_к_файлу.xlsx>")
    main(sys.argv[1])
