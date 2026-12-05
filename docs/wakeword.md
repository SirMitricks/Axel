# Этап 2: слово активации «Аксель»

Код: `core/wakeword.py`, тесты: `tests/test_wakeword.py` (`python -m pytest tests/test_wakeword.py`).

## Как работает
1. Отдельный распознаватель Vosk с грамматикой только из вариантов «Аксель» постоянно слушает микрофон.
2. «Аксель, открой браузер» одной фразой: команда сразу уходит в обработчик, без «Слушаю».
3. Сразу после «Аксель» короткий сигнал, слушать начинает сразу (микрофон не выключается).
4. Если 5 секунд тишина: переспрашивает («Что-нибудь нужно?», «Чем могу помочь?»…) и ждёт ещё 5 секунд, потом тихо возвращается в ожидание.
5. Кнопка ручной активации в GUI вызывает `loop.activate()`.

## Секция для config.json
```json
"wakeword": {
  "words": ["аксель", "акселя", "эксель"],
  "ask_replies": ["Что-нибудь нужно?", "Чем могу помочь?", "Я слушаю. Что сделать?", "Нужна помощь?", "Да? Что сделать?"],
  "beep": true,
  "command_timeout": 5,
  "max_command_seconds": 10
}
```

## Подключение в main.py (после этапов 1 и 3)
```python
from core.listener import Listener
from core.recognizer import Recognizer, load_model
from core.speaker import Speaker
from core.wakeword import WakeConfig, WakeLoop, WakeWordDetector

model = load_model(cfg["vosk"]["model_path"])
wcfg = WakeConfig.from_dict(cfg.get("wakeword"))
with Listener(sample_rate=16000, device=cfg["audio"]["device"]) as listener:
    speaker = Speaker(listener=listener)
    loop = WakeLoop(
        listener,
        WakeWordDetector(model, listener.sample_rate, wcfg.words),
        Recognizer(model, listener.sample_rate),
        speaker,
        on_command=lambda text: speaker.say(dispatcher.handle(text)),  # этап 3
        config=wcfg,
    )
    loop.run()
```

## Что проверить на ПК
- Есть ли «аксель» и варианты в словаре модели: Vosk пишет предупреждение `Ignoring word missing in vocabulary` для неизвестных слов.
- Ложные срабатывания на обычной речи и на видео/музыке.
- Не съедается ли начало команды в варианте одной фразой.

## Пауза
- **Автопауза:** пока другая программа пишет микрофон (диктовка в Claude, Discord), Axel не слушает. Проверка по реестру Windows (`core/micbusy.py`), сам Axel исключён. Отключить: `"auto_pause": false` в секции `wakeword`.
- **Только в начале фразы:** «Аксель» засчитывается, если с него начинается фраза (после паузы). «…сделай, чтобы аксель…» посреди речи не будит. Отключить: `"require_start": false`.
- **Голосом:** «Аксель, не слушай» (или «перестань слушать», «отдохни») — на паузе Axel реагирует только на «Аксель, слушай».
- **Горячая клавиша:** `Ctrl+Alt+A` переключает паузу (низкий сигнал — пауза, высокий — снова слушаю). Сменить: `"hotkey": "ctrl+alt+a"` в секции `wakeword`, пустая строка — выключить.
