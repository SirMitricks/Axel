# Этап 1. Распознавание речи и голосовой ответ

Axel слушает микрофон, распознаёт русскую фразу офлайн через Vosk и отвечает
голосом Windows (SAPI напрямую; на других системах pyttsx3).

## Установка (Windows, PowerShell, из папки проекта)

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
python scripts/download_model.py      # малая русская модель, ~45 МБ, в models/
```

На этом компьютере Python 3.12 нужно указывать явно (`py -3.12`), потому что по умолчанию запускается 3.15. Внутри активированного `.venv` команда `python` уже будет 3.12.

Если PowerShell не даёт запустить `Activate.ps1`, выполните один раз:
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

## Проверка по шагам

```powershell
python main.py --voices        # должен быть русский голос (Microsoft Irina)
python main.py --say "Привет, я Аксель"
python main.py --devices       # список микрофонов
python main.py                 # демо: говорите, Axel повторяет
python -m pytest               # тесты (в том числе проверка на настоящей модели)
```

В демо Axel печатает распознанный текст и отвечает «Вы сказали: …».
Выход: скажите «стоп» или нажмите Ctrl+C.

## Настройки (config.json)

| Ключ | Что значит |
|---|---|
| `audio.device` | `null` — микрофон по умолчанию; номер из `--devices` или часть названия, например `"USB Audio"` |
| `audio.sample_rate` | 16000, менять не нужно |
| `audio.blocksize` | размер чанка в сэмплах, 4000 = 0,25 с |
| `vosk.model_path` | папка модели; относительный путь считается от папки проекта |
| `tts.voice` | часть названия голоса, сейчас `"Pavel"` (мужской); `null` — первый русский голос. Голоса OneCore тоже ищутся, список: `python main.py --voices` |
| `tts.rate` | скорость речи, слов в минуту (по умолчанию 180) |
| `tts.volume` | громкость от 0.0 до 1.0 |

## Модули

- `core/listener.py`: `Listener` открывает микрофон (16 кГц, моно, int16) и
  отдаёт чанки через `chunks(timeout=None)`. `pause()`/`resume()` выключают
  приём звука, пока Axel говорит.
- `core/recognizer.py`: `load_model(path)` загружает модель один раз;
  `Recognizer.recognize_once(chunks, timeout=None, max_seconds=15)` возвращает
  одну фразу. Для потоковой работы есть `accept()`, `partial()`, `final()`, `reset()`.
- `core/speaker.py`: `Speaker.say(text)` говорит фразу и на это время
  ставит `Listener` на паузу. На Windows используется `SapiEngine`
  (pyttsx3 там после первой фразы мог молчать).

## Известные ограничения

- Малая модель ошибается чаще большой (`vosk-model-ru-0.42`, ~1,8 ГБ):
  `python scripts/download_model.py --name vosk-model-ru-0.42`, затем
  поменять `vosk.model_path` в config.json.
- Если используются колонки, а не наушники, хвост ответа может попасть в
  микрофон. На это есть пауза 0,2 с после речи (`Speaker.tail_pause`).
