# Установщик AxelSetup.exe

Один файл для Windows 10/11 (64 бита). Python, права администратора и ручная настройка не нужны.

## Что внутри

- программа и Python со всеми библиотеками (PyInstaller, папка `_internal`);
- модели Vosk (русская и английская) и голоса Silero (`v5_5_ru`, `v3_en`): интернет для первого запуска не нужен;
- `config.default.json`: настройки для новых людей. Распознавание — Vosk офлайн, голос — Silero, микрофон — по умолчанию в Windows;
- тексты лицензий (папка `licenses`).

Whisper в установщик не входит, поэтому в настройках его нет. Google, Yandex и Groq можно выбрать в настройках.

## Куда ставится

| Что | Где |
|---|---|
| Программа и модели | `%LOCALAPPDATA%\Programs\Axel` |
| `config.json`, заметки, напоминания, журналы | `%LOCALAPPDATA%\Axel` |

Обновление ставится поверх и не трогает вторую папку. При удалении установщик спрашивает, стереть ли её (по умолчанию нет).
При запуске из исходников всё, как и раньше, лежит в папке проекта (`core/paths.py`).

## Как собрать

```bat
py -3.12 -m venv build\venv
build\venv\Scripts\pip install pyinstaller -r requirements-gui.txt -r requirements-silero.txt
build\venv\Scripts\python installer\build.py --iscc "путь\к\ISCC.exe"
```

`ISCC.exe` — компилятор [Inno Setup 7](https://jrsoftware.org/isdl.php). Результат: `dist\AxelSetup.exe`.
Личные `config.json`, `data` и `logs` в сборку не попадают. Версия берётся из `core/version.py`.

Проверить сборку без микрофона и окна: `Axel.exe --selftest отчёт.json` (Vosk, Silero, голоса Windows, библиотеки, файлы окна).

## Лицензии

- **Silero** — CC BY-NC-SA 4.0, только некоммерческое использование. Условия показаны в установщике (`installer/voice-license.txt`).
  Перед тем как брать деньги за Axel или подписку, нужно согласовать это с авторами: hello@silero.ai.
- **Vosk** и его малые модели — Apache 2.0.
- **Qt / PySide6** — LGPL 3.0, библиотеки лежат отдельными файлами в `_internal`.

## Предупреждение Windows

Файл не подписан цифровой подписью, поэтому SmartScreen может показать «Система Windows защитила ваш компьютер».
Продолжить: «Подробнее» → «Выполнить в любом случае».
