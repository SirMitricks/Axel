# Этап 2: слово активации «Аксель»

Код: `core/wakeword.py`, тесты: `tests/test_wakeword.py` (`python -m pytest tests/test_wakeword.py`).

## Как работает
1. Отдельный распознаватель Vosk с грамматикой только из вариантов «Аксель» постоянно слушает микрофон.
2. «Аксель, открой браузер» одной фразой: команда сразу уходит в обработчик, без «Слушаю».
3. «Аксель» и пауза: короткий сигнал + случайная фраза («Слушаю», «Да?», «Я здесь»…), потом ждём команду до 5 секунд.
4. Не услышал команду за 5 секунд: тихо возвращается в ожидание.
5. Кнопка ручной активации в GUI вызывает `loop.activate()`.

## Секция для config.json
```json
"wakeword": {
  "words": ["аксель", "акселя", "аксел", "оксель", "аксаль"],
  "replies": ["Слушаю", "Да?", "Я здесь", "Говори", "Слушаю тебя", "Да, слушаю"],
  "beep": true,
  "command_timeout": 5,
  "max_command_seconds": 10,
  "followup_window": 0.8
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
