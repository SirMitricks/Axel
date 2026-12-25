# Сборка папки dist/Axel (PyInstaller). Запускать через installer/build.py.
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_data_files, collect_submodules

ROOT = Path(SPECPATH).parent

datas = [
    (str(ROOT / "commands" / "templates"), "commands/templates"),
    (str(ROOT / "gui" / "fonts"), "gui/fonts"),
    (str(ROOT / "gui" / "icons"), "gui/icons"),
]
binaries, hidden = [], []
for package in ("vosk", "sounddevice", "_sounddevice_data", "num2words"):
    d, b, h = collect_all(package)
    datas += d; binaries += b; hidden += h
datas += collect_data_files("speech_recognition")
# эти модули Axel подключает по ходу работы, сам PyInstaller часть из них не видит
for package in ("core", "commands", "gui", "pyttsx3", "comtypes", "pycaw"):
    hidden += collect_submodules(package)
# код внутри моделей Silero (.pt) сам импортирует torch и стандартные модули
hidden += collect_submodules("torch.package") + ["torch", "numpy", "main", "psutil", "speech_recognition"]

a = Analysis(
    [str(ROOT / "Axel.pyw")],
    pathex=[str(ROOT)],
    binaries=binaries, datas=datas, hiddenimports=hidden,
    excludes=["tkinter", "pytest", "faster_whisper", "matplotlib", "IPython", "tensorboard"],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="Axel", console=False, upx=False,
          icon=str(ROOT / "assets" / "axel.ico"))
coll = COLLECT(exe, a.binaries, a.datas, name="Axel", upx=False)
