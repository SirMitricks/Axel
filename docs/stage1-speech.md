# Этап 1. Распознавание речи и голосовой ответ

Axel слушает микрофон, распознаёт русскую фразу офлайн через Vosk и отвечает
голосом: нейросетевым Silero или, если он не установлен, голосом Windows (SAPI).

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

### Голос Silero (по умолчанию в config.json)

```powershell
pip install -r requirements-silero.txt   # torch под процессор, ~200 МБ
python main.py --say "Привет, я Аксель"  # первый запуск скачает модель в models/silero/
python main.py --say "Hello, I am Axel" --lang en
python scripts/silero_voices.py          # прослушать русские голоса aidar и eugene
python scripts/silero_voices.py --lang en --range 0 20   # английские en_0 … en_19
```

Если torch не установлен или модель не загрузилась, Axel пишет
предупреждение и говорит голосом Windows (`tts.voice`, сейчас Pavel).
Модели Silero распространяются по лицензии CC BY-NC 4.0: для личного
использования подходят, для коммерческого нет.

### Распознавание команд через Google (по умолчанию в config.json)

`stt.engine = "google"`: текст команды распознаёт бесплатный сервис Google
через библиотеку SpeechRecognition. Ключ не нужен, но сервис неофициальный:
гарантий и постоянных лимитов нет. Слово «Аксель» и границы фразы
по-прежнему определяет Vosk офлайн, в интернет уходит только команда.
Если Google не ответил, Axel берёт текст Vosk.
Проверка: `python scripts/bench_stt.py --google --models --no-vosk`.

### Распознавание команд через Yandex SpeechKit

Слово «Аксель» и границы фразы определяет Vosk офлайн, текст команды
распознаёт Yandex SpeechKit. В интернет уходит только фраза после слова
активации. Без интернета или без ключа Axel распознаёт через Vosk.
Цена: 0,16 ₽ за запрос длиной до 15 с.

Ограничение: API v1 распознаёт один язык на запрос (`ru-RU`), поэтому
английские названия внутри русской фразы, скорее всего, придут
кириллицей («запусти стим»).

Ключ:
1. [console.yandex.cloud](https://console.yandex.cloud): создать платёжный аккаунт (нужна карта) и каталог.
2. В каталоге: Сервисные аккаунты → Создать, роль `ai.speechkit-stt.user`.
3. В сервисном аккаунте: Создать новый ключ → API-ключ, область действия `yc.ai.speechkitStt.execute`.
4. `setx YANDEX_SPEECHKIT_API_KEY "ключ"` и перезапустить PowerShell. Ключ не кладите в config.json и в git.
5. Проверка: `python scripts/bench_stt.py --yandex --models --no-vosk`.

`stt.engine` в config.json: `"yandex"`, `"groq"` (Whisper в облаке Groq,
ключ в `GROQ_API_KEY`), `"vosk"` или `"whisper"` (локальный faster-whisper,
на слабом процессоре около 5 с на фразу).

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
| `audio.device` | микрофон: часть названия (сейчас `"USB Audio Device"`), номер из `--devices` или `null` — микрофон Windows по умолчанию. По названию Axel держится за один микрофон, даже если Windows переключит основной на другой (например, на камеру) |
| `audio.sample_rate` | 16000, менять не нужно |
| `audio.blocksize` | размер чанка в сэмплах, 4000 = 0,25 с |
| `vosk.model_path` | папка модели; относительный путь считается от папки проекта |
| `tts.voice` | часть названия голоса, сейчас `"Pavel"` (мужской); `null` — первый русский голос. Голоса OneCore тоже ищутся, список: `python main.py --voices` |
| `tts.engine` | `"silero"` — нейросетевой голос (нужен torch), `"sapi"` — голоса Windows |
| `tts.voice_en` | голос Windows для английских фраз, например `"Zira"` |
| `tts.silero.languages.ru` | модель и голос Silero для русского: `v5_5_ru`, `aidar` (мужской; ещё есть `eugene`) |
| `tts.silero.languages.en` | для английского: `v3_en`, голос `en_0` … `en_117` (подобрать через `scripts/silero_voices.py`) |
| `tts.silero.sample_rate` | 48000, 24000 или 8000; меньше — быстрее, но глуше |
| `tts.silero.threads` | сколько ядер процессора отдавать синтезу |

Silero не произносит цифры, поэтому перед синтезом они заменяются словами (`core/numbers.py`, нужен num2words). Время «20:13» читается как «двадцать часов тринадцать минут», даты как «пятое декабря две тысячи двадцать шестого года» (после «до», «с», «от» — «пятого декабря»), «в 2026 году» как «в две тысячи двадцать шестом году», «1 минута» как «одна минута». Остальные числа читаются количественными числительными.

Для русского в Silero включены автоударения и «ё», в том числе в омографах (`put_accent`, `put_yo`, `put_stress_homo`, `put_yo_homo`). Их можно поменять в `tts.silero.languages.ru.options`.
| `tts.rate` | скорость речи, слов в минуту (по умолчанию 180) |
| `tts.volume` | громкость от 0.0 до 1.0 |

## Модули

- `core/listener.py`: `Listener` открывает микрофон (16 кГц, моно, int16) и
  отдаёт чанки через `chunks(timeout=None)`. `pause()`/`resume()` выключают
  приём звука, пока Axel говорит.
- `core/recognizer.py`: `load_model(path)` загружает модель один раз;
  `Recognizer.recognize_once(chunks, timeout=None, max_seconds=15)` возвращает
  одну фразу. Для потоковой работы есть `accept()`, `partial()`, `final()`, `reset()`.
- `core/speaker.py`: `Speaker.from_config(cfg["tts"], listener)` собирает движок по
  конфигу; `Speaker.say(text, lang="ru")` говорит фразу и на это время ставит
  `Listener` на паузу. Движки: `SileroEngine`, `SapiEngine` (Windows, в том числе
  голоса OneCore), `Pyttsx3Engine` (другие системы); `FallbackEngine` переключает
  на запасной, если основной не сработал.

## Известные ограничения

- Малая модель ошибается чаще большой (`vosk-model-ru-0.42`, ~1,8 ГБ):
  `python scripts/download_model.py --name vosk-model-ru-0.42`, затем
  поменять `vosk.model_path` в config.json.
- Если используются колонки, а не наушники, хвост ответа может попасть в
  микрофон. На это есть пауза 0,2 с после речи (`Speaker.tail_pause`).
