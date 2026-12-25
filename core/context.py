"""Память Axel о том, что он только что делал.

Нужна для фраз вроде «открой загрузки» → «создай в этой папке документ Word»
или «создай таблицу» → «открой её».

Каждое действие пишется в журнал logs/actions.jsonl (одна строка JSON на действие),
чтобы после перезапуска помнить последнюю папку и файл.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable

from core import paths

LOG_PATH = paths.user_dir() / "logs" / "actions.jsonl"
HISTORY_LIMIT = 50


YES_WORDS = ("да", "ага", "конечно", "давай", "можно", "угу", "верно", "подтверждаю",
             "yes", "yeah", "yep", "sure", "ok", "okay", "go ahead", "do it")
NO_WORDS = ("нет", "неа", "не надо", "не нужно", "отмена", "отмени", "стоп", "не", "no", "nope",
            "cancel", "stop", "don't")


@dataclass
class Choice:
    """Один вариант ответа: слова/фразы, которые его выбирают, и что сделать."""
    words: tuple[str, ...]
    handler: Callable[[], str]


@dataclass
class Pending:
    """Вопрос, на который Axel ждёт ответа («Заменить файл?», «Какую флешку?»).

    Каждый вариант возвращает фразу ответа. Если пользователь сказал что-то
    другое, вопрос снимается и фраза обрабатывается как обычная команда.
    """
    choices: list[Choice]
    lang: str = "ru"
    # Свободный ответ («на флэшку»): функция получает фразу и возвращает
    # ответ Axel или None, если фраза не подходит как ответ.
    free: Callable[[str], "str | None"] | None = None

    def match(self, text: str) -> Choice | None:
        """Ищем самую длинную совпавшую фразу среди всех вариантов
        («не заменяй» важнее, чем «заменяй»)."""
        padded = f" {text} "
        tokens = text.split()
        best, best_len = None, 0
        for choice in self.choices:
            for w in choice.words:
                # «~основа» — совпадение по началу слова («~таблиц» → «таблицу»)
                hit = any(t.startswith(w[1:]) for t in tokens) if w.startswith("~") else f" {w} " in padded
                size = len(w) - 1 if w.startswith("~") else len(w)
                if hit and size > best_len:
                    best, best_len = choice, size
        return best


@dataclass
class Context:
    last_folder: Path | None = None
    last_file: Path | None = None
    history: list[dict] = field(default_factory=list)
    log_path: Path | None = LOG_PATH
    pending: Pending | None = None

    def ask(self, on_yes: Callable[[], str], on_no: Callable[[], str], lang: str = "ru") -> None:
        """Вопрос «да / нет»."""
        self.pending = Pending([Choice(YES_WORDS, on_yes), Choice(NO_WORDS, on_no)], lang)

    def ask_free(self, handler: Callable[[str], "str | None"], lang: str = "ru") -> None:
        """Вопрос с ответом в свободной форме («Куда?» → «на флешку»)."""
        self.pending = Pending([Choice(NO_WORDS, lambda: "")], lang, free=handler)

    def ask_choice(self, choices: list[Choice], lang: str = "ru") -> None:
        """Вопрос с несколькими вариантами («первый, второй…», «заменить / оба / отмена»)."""
        self.pending = Pending(choices, lang)

    def remember(self, action: str, *, folder: Path | None = None, file: Path | None = None,
                 **extra) -> None:
        if file is not None:
            self.last_file = Path(file)
            self.last_folder = Path(file).parent
        if folder is not None:
            self.last_folder = Path(folder)
        entry = {"time": datetime.now().isoformat(timespec="seconds"), "action": action,
                 "folder": str(self.last_folder) if self.last_folder else None,
                 "file": str(self.last_file) if self.last_file else None, **extra}
        self.history.append(entry)
        del self.history[:-HISTORY_LIMIT]
        if self.log_path:
            try:
                self.log_path.parent.mkdir(parents=True, exist_ok=True)
                with self.log_path.open("a", encoding="utf-8") as f:
                    f.write(json.dumps(entry, ensure_ascii=False) + "\n")
            except OSError:
                pass  # журнал не должен ломать команды

    def load(self) -> None:
        """Восстановить последнюю папку и файл из журнала после перезапуска."""
        if not self.log_path or not self.log_path.exists():
            return
        try:
            lines = self.log_path.read_text(encoding="utf-8").splitlines()[-HISTORY_LIMIT:]
        except OSError:
            return
        for line in lines:
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                continue
            self.history.append(entry)
            if entry.get("folder"):
                self.last_folder = Path(entry["folder"])
            if entry.get("file"):
                self.last_file = Path(entry["file"])


CONTEXT = Context()
CONTEXT.load()
