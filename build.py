"""Сборка автономного Windows-приложения в каталог dist/BogiNozPOS."""
from __future__ import annotations

import subprocess
import sys
import shutil
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parent


def find_menu_excel() -> Path | None:
    import openpyxl

    for candidate in sorted(ROOT.glob("*.xlsx")):
        try:
            workbook = openpyxl.load_workbook(candidate, read_only=True, data_only=True)
            is_menu_source = "База" in workbook.sheetnames
            workbook.close()
            if is_menu_source:
                return candidate
        except (OSError, ValueError):
            continue
    return None


def main() -> None:
    menu_excel = find_menu_excel()
    default_icon = ROOT / "assets" / "bogi_noz_photo.png"
    if not default_icon.is_file():
        raise FileNotFoundError(f"Не найдена стандартная иконка: {default_icon}")
    custom_icon = ROOT / "data" / "branding" / "logo.png"
    icon_path = custom_icon if custom_icon.is_file() else default_icon
    command = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--name",
        "BogiNozPOS",
        "--icon",
        str(icon_path),
        "--windowed",
        "--onedir",
        "--clean",
        "--noconfirm",
        "--exclude-module",
        "numpy",
        "--exclude-module",
        "PIL",
        "--exclude-module",
        "matplotlib",
    ]
    if menu_excel:
        command.extend(["--add-data", f"{menu_excel};."])
    command.extend(["--add-data", f"{ROOT / 'assets'};assets"])
    command.append(str(ROOT / "run.py"))
    # PyInstaller пересоздаёт dist. Рабочую локальную базу из предыдущей сборки
    # временно выносим и возвращаем, чтобы обновление программы не стирало продажи.
    current_data = ROOT / "dist" / "BogiNozPOS" / "data"
    with tempfile.TemporaryDirectory(prefix="bogi_noz_build_") as temporary:
        preserved_data = Path(temporary) / "data"
        if current_data.exists():
            shutil.copytree(current_data, preserved_data)
        subprocess.run(command, cwd=ROOT, check=True)
        if preserved_data.exists():
            current_data.mkdir(parents=True, exist_ok=True)
            shutil.copytree(preserved_data, current_data, dirs_exist_ok=True)
    print(f"Готово: {ROOT / 'dist' / 'BogiNozPOS' / 'BogiNozPOS.exe'}")


if __name__ == "__main__":
    main()
