"""Собрать dist/AxelSetup.exe.

    py -3.12 -m venv build/venv
    build\\venv\\Scripts\\pip install pyinstaller -r requirements-gui.txt -r requirements-silero.txt
    build\\venv\\Scripts\\python installer/build.py --iscc "C:\\...\\ISCC.exe"

Личный config.json, data/ и logs/ в сборку не попадают: берутся только
перечисленные здесь файлы и installer/config.default.json.
"""
from __future__ import annotations

import argparse
import importlib.metadata as md
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
OUT = ROOT / "dist" / "Axel"
VOSK = ("vosk-model-small-ru-0.22", "vosk-model-small-en-us-0.15")
SILERO = {"v5_5_ru": "ru", "v3_en": "en"}
PERSONAL = {"config.json", "actions.jsonl", "axel-diagnostics.log", "axel-console.log"}


def ensure_models() -> None:
    from core.speaker import SILERO_URL
    from download_model import download
    for name in VOSK:
        download(name, ROOT / "models")
    for model, lang in SILERO.items():
        path = ROOT / "models" / "silero" / f"{model}.pt"
        if not path.is_file():
            path.parent.mkdir(parents=True, exist_ok=True)
            print("Скачиваю", path.name)
            tmp = path.with_suffix(".part")
            urllib.request.urlretrieve(SILERO_URL.format(lang=lang, model=model), tmp)
            tmp.replace(path)


def copy_licenses() -> None:
    """Тексты лицензий всех библиотек окружения и наши файлы из installer/licenses."""
    dest = OUT / "licenses"
    shutil.copytree(ROOT / "installer" / "licenses", dest)
    shutil.copy(ROOT / "installer" / "voice-license.txt", dest / "README.txt")
    for dist in md.distributions():
        for f in dist.files or []:
            if ".dist-info" in str(f) and any(w in f.name.upper() for w in ("LICEN", "COPYING", "NOTICE")):
                src = Path(dist.locate_file(f))
                if src.is_file():
                    folder = dest / "python" / dist.metadata["Name"]
                    folder.mkdir(parents=True, exist_ok=True)
                    shutil.copy(src, folder / f.name)
    python_license = Path(sys.base_prefix) / "LICENSE.txt"
    if python_license.is_file():
        shutil.copy(python_license, dest / "python" / "PYTHON-LICENSE.txt")


def assemble() -> None:
    for name in VOSK:
        shutil.copytree(ROOT / "models" / name, OUT / "models" / name)
    (OUT / "models" / "silero").mkdir()
    for model in SILERO:
        shutil.copy(ROOT / "models" / "silero" / f"{model}.pt", OUT / "models" / "silero")
    shutil.copy(ROOT / "installer" / "config.default.json", OUT)
    copy_licenses()
    leaked = [p for p in OUT.rglob("*") if p.name in PERSONAL and "_internal" not in p.parts]
    leaked += [p for p in (OUT / "_internal").glob("*") if p.name in PERSONAL | {"data", "logs"}]
    if leaked:
        raise SystemExit(f"в сборку попали личные файлы: {leaked}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--iscc", help="путь к ISCC.exe; без него собирается только папка dist/Axel")
    args = parser.parse_args()
    from core.version import VERSION, VERSION_LABEL
    ensure_models()
    if not (ROOT / "assets" / "axel.ico").is_file():
        from make_shortcut import make_icon
        make_icon()
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
                    "--distpath", str(ROOT / "dist"), "--workpath", str(ROOT / "build" / "pyinstaller"),
                    str(ROOT / "installer" / "axel.spec")], check=True, cwd=ROOT)
    assemble()
    if args.iscc:
        subprocess.run([args.iscc, "/Qp", f"/DAppVersion={VERSION}", f"/DAppLabel={VERSION_LABEL}",
                        f"/DFileVersion={VERSION.split('-')[0]}.0", str(ROOT / "installer" / "axel.iss")], check=True)
        setup = ROOT / "dist" / "AxelSetup.exe"
        print(f"Готово: {setup} ({setup.stat().st_size / 2**20:.0f} МБ)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
