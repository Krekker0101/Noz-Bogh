"""Сборка автономного Windows-приложения в каталог dist/BogiNozPOS."""
from __future__ import annotations

import shutil
import subprocess
import sys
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
    default_icon = ROOT / "assets" / "app_icon.ico"
    if not default_icon.is_file():
        raise FileNotFoundError(f"Не найдена стандартная иконка: {default_icon}")
    command = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--name",
        "BogiNozPOS",
        "--icon",
        str(default_icon),
        "--version-file",
        str(ROOT / "version_info.txt"),
        "--windowed",
        "--onedir",
        "--clean",
        "--noconfirm",
        "--optimize",
        "2",
        "--exclude-module",
        "numpy",
        "--exclude-module",
        "PIL",
        "--exclude-module",
        "matplotlib",
        "--exclude-module",
        "tkinter",
        "--exclude-module",
        "unittest",
    ]
    if menu_excel:
        command.extend(["--add-data", f"{menu_excel};."])
    command.extend(["--add-data", f"{ROOT / 'assets'};assets"])
    command.append(str(ROOT / "run.py"))
    # PyInstaller пересоздаёт dist. Данные старой portable-сборки временно
    # сохраняются, но build_installer.py принципиально не включает их в установщик.
    current_data = ROOT / "dist" / "BogiNozPOS" / "data"
    with tempfile.TemporaryDirectory(prefix="bogi_noz_build_") as temporary:
        preserved_data = Path(temporary) / "data"
        if current_data.exists():
            shutil.copytree(current_data, preserved_data)
        subprocess.run(command, cwd=ROOT, check=True)
        if preserved_data.exists():
            current_data.mkdir(parents=True, exist_ok=True)
            shutil.copytree(preserved_data, current_data, dirs_exist_ok=True)
    executable = ROOT / "dist" / "BogiNozPOS" / "BogiNozPOS.exe"
    if not executable.is_file():
        raise FileNotFoundError(f"PyInstaller не создал файл: {executable}")
    print(f"Готово: {executable}")


if __name__ == "__main__":
    main()
