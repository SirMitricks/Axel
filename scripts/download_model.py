"""Скачать русскую модель Vosk в папку models/.

    python scripts/download_model.py              # малая модель (~45 МБ)
    python scripts/download_model.py --name vosk-model-ru-0.42   # большая (~1,8 ГБ)

Список моделей: https://alphacephei.com/vosk/models
"""
from __future__ import annotations

import argparse
import shutil
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASE_URL = "https://alphacephei.com/vosk/models/"
DEFAULT_NAME = "vosk-model-small-ru-0.22"


def _progress(blocks: int, block_size: int, total: int) -> None:
    if total > 0:
        done = min(blocks * block_size, total)
        sys.stdout.write(f"\r  {done / 2**20:6.1f} / {total / 2**20:.1f} МБ")
        sys.stdout.flush()


def download(name: str, dest: Path) -> Path:
    target = dest / name
    if (target / "am").is_dir():
        print(f"Модель уже есть: {target}")
        return target
    dest.mkdir(parents=True, exist_ok=True)
    url = f"{BASE_URL}{name}.zip"
    print(f"Скачиваю {url}")
    with tempfile.TemporaryDirectory() as tmp:
        zip_path = Path(tmp) / f"{name}.zip"
        urllib.request.urlretrieve(url, zip_path, _progress)
        print("\nРаспаковываю…")
        with zipfile.ZipFile(zip_path) as zf:
            for member in zf.namelist():
                # защита от путей вида ../ в архиве
                resolved = (Path(tmp) / member).resolve()
                if not str(resolved).startswith(str(Path(tmp).resolve())):
                    raise RuntimeError(f"подозрительный путь в архиве: {member}")
            zf.extractall(tmp)
        extracted = Path(tmp) / name
        if not extracted.is_dir():
            raise RuntimeError(f"в архиве нет папки {name}")
        shutil.move(str(extracted), str(target))
    print(f"Готово: {target}")
    return target


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--name", default=DEFAULT_NAME, help="имя модели на сайте Vosk")
    parser.add_argument("--dest", default=str(ROOT / "models"), help="куда положить")
    args = parser.parse_args()
    download(args.name, Path(args.dest))


if __name__ == "__main__":
    main()
