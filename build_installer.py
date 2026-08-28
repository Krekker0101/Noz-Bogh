"""Build a clean, versioned Windows installer for Боғи Ноз POS."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent
APP_VERSION = "1.2.3"
APP_DIST = ROOT / "dist" / "BogiNozPOS"
PAYLOAD = ROOT / "build" / "installer_payload"


def find_makensis() -> Path:
    from_path = shutil.which("makensis")
    candidates = [
        Path(from_path) if from_path else None,
        Path(os.environ.get("ProgramFiles(x86)", "")) / "NSIS" / "makensis.exe",
        Path(os.environ.get("ProgramFiles", "")) / "NSIS" / "makensis.exe",
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "NSIS" / "makensis.exe",
    ]
    for candidate in candidates:
        if candidate and candidate.is_file():
            return candidate
    raise FileNotFoundError("NSIS не найден. Установите NSIS 3 и повторите сборку.")


def stage_clean_payload() -> int:
    if not (APP_DIST / "BogiNozPOS.exe").is_file():
        raise FileNotFoundError(f"Сначала соберите приложение: {APP_DIST}")
    if PAYLOAD.exists():
        shutil.rmtree(PAYLOAD)
    shutil.copytree(APP_DIST, PAYLOAD, ignore=shutil.ignore_patterns("data"))
    forbidden = list(PAYLOAD.rglob("bogi_noz.db")) + list(PAYLOAD.rglob("backups"))
    if forbidden:
        raise RuntimeError(f"В установочный пакет попали рабочие данные: {forbidden}")
    return sum(path.stat().st_size for path in PAYLOAD.rglob("*") if path.is_file())


def main() -> None:
    subprocess.run([sys.executable, str(ROOT / "build.py")], cwd=ROOT, check=True)
    payload_size = stage_clean_payload()
    estimated_kb = max(1, (payload_size + 1023) // 1024)
    makensis = find_makensis()
    subprocess.run(
        [
            str(makensis),
            "/V3",
            "/INPUTCHARSET",
            "UTF8",
            f"/DAPP_VERSION={APP_VERSION}",
            f"/DESTIMATED_SIZE_KB={estimated_kb}",
            str(ROOT / "build_installer.nsi"),
        ],
        cwd=ROOT,
        check=True,
    )
    installer = ROOT / "dist" / f"BogiNozPOS-{APP_VERSION}-Setup.exe"
    if not installer.is_file():
        raise FileNotFoundError(f"NSIS не создал файл: {installer}")
    print(f"Готово: {installer} ({installer.stat().st_size / 1024 / 1024:.1f} MiB)")


if __name__ == "__main__":
    main()
