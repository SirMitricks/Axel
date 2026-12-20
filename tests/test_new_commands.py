"""Команды этапа 5: погода, напоминания, заметки, калькулятор, система, разговор, свои команды."""
from datetime import datetime

import pytest

from commands import calc, custom, notes, reminders, system, weather
from core import dispatcher
from core.context import CONTEXT
from core.dispatcher import detect, respond


@pytest.fixture(autouse=True)
def _no_pending():
    CONTEXT.pending = None
    yield
    CONTEXT.pending = None


# ------------------------------------------------------------ разбор команд

@pytest.mark.parametrize("text,intent", [
    ("какая погода в казани", "weather"), ("нужен ли зонт завтра", "weather"),
    ("напомни через двадцать минут выпить воды", "reminder_set"),
    ("какие у меня напоминания", "reminder_list"), ("отмени напоминания", "reminder_cancel"),
    ("запиши заметку купить хлеб", "notes_add"), ("прочитай заметки", "notes_read"),
    ("удали заметки", "notes_delete"), ("сколько будет два плюс два", "calc"),
    ("выключи компьютер", "power"), ("перезагрузи компьютер", "power"),
    ("отмени выключение", "power_cancel"), ("заблокируй компьютер", "lock"),
    ("включи спящий режим", "sleep"), ("сверни все окна", "minimize_all"),
    ("сделай скриншот", "screenshot"), ("очисти корзину", "bin_empty"), ("открой корзину", "bin_open"),
    ("загрузка процессора", "sys_status"), ("как дела", "chat_how"), ("спасибо", "chat_thanks"),
    ("расскажи шутку", "chat_joke"), ("кто ты", "chat_who"), ("ты молодец", "chat_praise"),
    ("открой настройки", "ui_settings"), ("покажи окно", "ui_show"), ("спрячься", "ui_hide"),
])
def test_new_intents_ru(text, intent):
    found, _ = detect(text)
    assert found is not None and found.name == intent, text


@pytest.mark.parametrize("text,intent", [
    ("выключи звук", "mute"), ("выключи музыку", "media_pause"), ("открой загрузки", "open_folder"),
    ("создай документ", "create_file"), ("удали файл отчет", "file_op"), ("который час", "time"),
    ("поставь таймер на пять минут", "timer"), ("кто такой пушкин", "question"),
    ("открой рабочий стол", "open_folder"), ("открой калькулятор", "open_app"),
    ("открой диспетчер задач", "open_app"),
])
def test_old_intents_not_stolen(text, intent):
    found, _ = detect(text)
    assert found is not None and found.name == intent, text


@pytest.mark.parametrize("text,intent", [
    ("what's the weather in london", "weather"), ("remind me in ten minutes to call mom", "reminder_set"),
    ("take a note buy milk", "notes_add"), ("what is five plus seven", "calc"),
    ("tell me a joke", "chat_joke"), ("lock the computer", "lock"), ("take a screenshot", "screenshot"),
])
def test_new_intents_en(text, intent):
    found, _ = detect(text, "en")
    assert found is not None and found.name == intent, text


# ------------------------------------------------------------ калькулятор

@pytest.mark.parametrize("text,value", [
    ("сколько будет двадцать пять умножить на четыре", 100), ("посчитай 15 процентов от 2000", 300),
    ("корень из 144", 12), ("семь в квадрате", 49), ("два плюс два умножить на два", 6),
    ("пять минус восемь", -3), ("два в степени десять", 1024), ("what is 5 plus 7", 12),
])
def test_calc_values(text, value):
    assert calc.evaluate(calc.to_expression(text)) == pytest.approx(value)


def test_calc_reply_speech_in_words():
    shown, spoken = calc.calculate("сто разделить на три")
    assert "33,33" in shown and "тридцать три целых тридцать три сотых" in spoken


def test_calc_zero_and_garbage():
    assert "ноль" in calc.calculate("десять разделить на ноль").lower()
    assert calc.to_expression("сколько будет") is None


def test_calc_no_code_execution():
    assert calc.to_expression("__import__ os") is None


# ------------------------------------------------------------ заметки

def test_notes_add_read_delete_flow():
    respond("запиши заметку купить хлеб")
    respond("запомни что код от двери 1234")
    assert [n["text"] for n in notes.load()] == ["купить хлеб", "код от двери 1234"]
    reply = respond("прочитай заметки")
    assert "купить хлеб" in reply.text and "2" in reply.text
    reply = respond("удали последнюю заметку")
    assert "код от двери" in reply.text and len(notes.load()) == 1
    reply = respond("очисти заметки")
    assert reply.expects_answer
    respond("да")
    assert notes.load() == []


def test_note_without_text_asks_and_records_answer():
    reply = respond("запиши заметку")
    assert reply.expects_answer
    respond("позвонить в банк")
    assert notes.load()[-1]["text"] == "позвонить в банк"


def test_notes_change_listener_called():
    calls = []
    notes.on_change(lambda: calls.append(1))
    notes.add("x")
    assert calls
    notes._listeners.clear()


# ------------------------------------------------------------ напоминания

NOW = datetime(2026, 12, 9, 14, 0)


@pytest.mark.parametrize("text,due,what", [
    ("напомни через двадцать минут выпить воды", datetime(2026, 12, 9, 14, 20), "выпить воды"),
    ("напомни мне в семь вечера позвонить маме", datetime(2026, 12, 9, 19, 0), "позвонить маме"),
    ("напомни завтра в 9 утра про встречу", datetime(2026, 12, 10, 9, 0), "про встречу"),
    ("напомни в 19 30 что надо полить цветы", datetime(2026, 12, 9, 19, 30), "надо полить цветы"),
    ("напомни через полчаса проверить духовку", datetime(2026, 12, 9, 14, 30), "проверить духовку"),
    ("напомни через час и десять минут встать", datetime(2026, 12, 9, 15, 10), "встать"),
    ("напомни в 10 выключить чайник", datetime(2026, 12, 9, 22, 0), "выключить чайник"),
    ("напомни в 9 утра зарядка", datetime(2026, 12, 10, 9, 0), "зарядка"),
    ("remind me at 7 pm to call", datetime(2026, 12, 9, 19, 0), "call"),
])
def test_reminder_parse(text, due, what):
    assert reminders.parse(text, NOW) == (due, what)


def test_reminder_without_time_asks_when():
    reply = respond("напомни позвонить")
    assert reply.expects_answer and reminders.load() == []
    reply = respond("через десять минут")
    assert len(reminders.load()) == 1 and reminders.load()[0]["text"] == "позвонить"
    assert "10" not in (reply.speech or "")  # в речи числа словами


def test_reminder_fires_and_is_removed(monkeypatch):
    fired = []
    monkeypatch.setattr("commands.extras._notify", lambda text, lang, speech=None: fired.append(text))
    item = reminders.add("тест", datetime.now(), "ru")
    reminders._timers[item["id"]].cancel()
    reminders._fire(item["id"])
    assert fired and "тест" in fired[0] and reminders.load() == []


def test_reminders_persist_and_restart():
    reminders.add("полить цветы", datetime(2030, 1, 1, 10, 0))
    reminders.stop_all()
    reminders.start()
    assert len(reminders._timers) == 1
    assert "полить цветы" in respond("какие у меня напоминания").text
    respond("отмени все напоминания")
    assert reminders.load() == [] and not reminders._timers


# ------------------------------------------------------------ погода

FAKE_FORECAST = {
    "current": {"temperature_2m": -3.4, "apparent_temperature": -7.6, "weather_code": 0,
                "wind_speed_10m": 4.2},
    "daily": {"weather_code": [3, 71, 61], "temperature_2m_max": [-1, -2, 2],
              "temperature_2m_min": [-6, -8, -1], "precipitation_probability_max": [10, 80, 30]},
}


@pytest.fixture
def fake_weather(monkeypatch):
    calls = []

    def http(url, params):
        calls.append(params)
        if url == weather.GEO_URL:
            if params["name"] == "казань":
                return {"results": [{"name": "Казань", "latitude": 55.8, "longitude": 49.1}]}
            return {}
        return FAKE_FORECAST
    monkeypatch.setattr(weather, "http_json", http)
    monkeypatch.setattr(weather, "default_city", lambda: None)
    return calls


def test_city_extraction_and_cases():
    assert weather.extract_city("какая погода в казани завтра") == "казани"
    assert weather.extract_city("какая погода") is None
    assert "москва" in weather.city_candidates("москве")
    assert "казань" in weather.city_candidates("казани")
    assert "новосибирск" in weather.city_candidates("новосибирске")
    assert "нижний новгород" in weather.city_candidates("нижнем новгороде")


def test_weather_now(fake_weather):
    shown, spoken = weather.weather("какая погода в казани")
    assert "Казань" in shown and "-3°" in shown and "ясно" in shown
    assert "минус три градуса" in spoken and "-" not in spoken.replace("Казань", "")


def test_weather_tomorrow_and_rain(fake_weather):
    shown, _ = weather.weather("погода в казани завтра")
    assert shown.startswith("Завтра") and "снег" in shown and "зонт" in shown.lower()
    shown, spoken = weather.weather("будет дождь завтра в казани")
    assert "80" in shown and "восемьдесят" in spoken


def test_weather_remembers_city(fake_weather, monkeypatch):
    weather.weather("погода в казани")
    monkeypatch.setattr(weather, "default_city", lambda: weather.storage.load_json("weather.json", {})
                        .get("last_city"))
    assert "Казань" in weather.weather("какая погода")[0]


def test_weather_without_city_asks(fake_weather):
    assert "город" in weather.weather("какая погода").lower()


def test_weather_network_error(monkeypatch):
    def boom(url, params):
        raise OSError("нет сети")
    monkeypatch.setattr(weather, "http_json", boom)
    assert "погод" in weather.weather("погода в казани").lower() or "интернет" in \
        weather.weather("погода в казани").lower()


# ------------------------------------------------------------ система

@pytest.fixture
def fake_windows(monkeypatch):
    calls = []
    monkeypatch.setattr(system, "_require_windows", lambda: None)
    monkeypatch.setattr(system, "_run", lambda cmd: calls.append(cmd))
    monkeypatch.setattr(system, "_keys", lambda *vks: calls.append(("keys", vks)))
    return calls


def test_shutdown_needs_confirmation(fake_windows):
    reply = respond("выключи компьютер через десять минут")
    assert reply.expects_answer and fake_windows == []
    assert "десять минут" in (reply.speech or reply.text)
    respond("да")
    assert fake_windows == [["shutdown", "/s", "/t", "600"]]


def test_restart_declined(fake_windows):
    respond("перезагрузи компьютер")
    respond("нет")
    assert fake_windows == []


def test_cancel_shutdown(fake_windows):
    respond("отмени выключение")
    assert fake_windows == [["shutdown", "/a"]]


def test_minimize_and_screenshot(fake_windows):
    respond("сверни все окна")
    respond("сделай скриншот")
    assert fake_windows == [("keys", (system.VK_LWIN, system.VK_D)), ("keys", (system.VK_LWIN, system.VK_SNAPSHOT))]
    assert CONTEXT.last_folder == system.screenshots_folder()


def test_status_with_psutil(monkeypatch):
    monkeypatch.setattr(system, "_cpu", lambda: 23)
    monkeypatch.setattr(system, "_memory", lambda: (5.5, 8.0))
    shown, spoken = system.status("загрузка компьютера")
    assert "23%" in shown and "двадцать три процента" in spoken and "шестьдесят девять процентов" in spoken


def test_status_heavy(monkeypatch):
    monkeypatch.setattr(system, "_cpu", lambda: 95)
    monkeypatch.setattr(system, "_memory", lambda: None)
    shown, _ = system.status("загрузка")
    assert shown.count(".") >= 1 and "95%" in shown


# ------------------------------------------------------------ свои команды

def test_custom_command_runs_actions(monkeypatch):
    opened = []
    cmds = [{"phrases": ["рабочий режим"], "actions": [{"url": "https://github.com"}], "reply": "Погнали"}]
    monkeypatch.setattr(custom, "load_commands", lambda cfg=None: cmds)
    monkeypatch.setattr("webbrowser.open", lambda url: opened.append(url))
    reply = respond("аксель включи рабочий режим")
    assert reply.text == "Погнали" and opened == ["https://github.com"]


def test_custom_command_error_reported(monkeypatch):
    cmds = [{"phrases": ["запусти скрипт"], "actions": [{"run": "/нет/такого/файла.bat"}]}]
    monkeypatch.setattr(custom, "load_commands", lambda cfg=None: cmds)
    reply = respond("запусти скрипт")
    assert "файла.bat" in reply.text


def test_no_custom_commands_does_not_break(monkeypatch):
    monkeypatch.setattr(custom, "load_commands", lambda cfg=None: [])
    assert respond("сколько будет два плюс три").text.endswith("5")


# ------------------------------------------------------------ окно без окна

def test_ui_commands_without_window():
    from commands import ui
    ui.set_handler(None)
    assert "окн" in respond("покажи окно").text.lower()


def test_ui_commands_with_window():
    from commands import ui
    actions = []
    ui.set_handler(actions.append)
    try:
        respond("открой настройки")
        respond("спрячься")
        assert actions == ["settings", "hide"]
    finally:
        ui.set_handler(None)


def test_system_apps_close_protected():
    reply = respond("закрой проводник")
    assert "Проводник" in reply.text


# ------------------------------------------------------------ фразы

def test_new_phrases_have_four_variants():
    from commands.phrases_extra import EXTRA
    for lang, items in EXTRA.items():
        for key, options in items.items():
            assert len(options) >= 4, (lang, key)
    assert set(EXTRA["ru"]) == set(EXTRA["en"])


# Как пишет распознавание Google: цифры, знаки и разряды через точку или пробел
# (живой журнал Nita 2026-12-13: «сколько будет 15% от 2.000», «10 х 100»).
@pytest.mark.parametrize("text,shown", [
    ("сколько будет 15% от 2.000", "300"), ("15% от 2000", "300"), ("10 х 100", "1000"),
    ("10 x 100", "1000"), ("10 × 100", "1000"), ("10*100", "1000"), ("2+2", "4"), ("2 + 2", "4"),
    ("100 / 4", "25"), ("100÷4", "25"), ("10-4", "6"), ("сколько будет 2 000 минус 5", "1995"),
    ("сколько будет 1.500 + 1,5", "1501,5"), ("посчитай 1 000 000 разделить на 4", "250000"),
    ("сколько будет 2,5 умножить на 2", "5"), ("Сколько будет 7 × 8?", "56"), ("10 / 0", "нол"),
])
def test_calc_digits_from_google(text, shown):
    reply = respond(text)
    assert dispatcher._trace["intent"] == "calc", text
    assert shown in reply.text.lower(), (text, reply.text)


@pytest.mark.parametrize("text", [
    "сделай громкость 50%", "поставь таймер на 5 минут", "открой файл 2024-отчет", "привет",
    "напомни через 10 минут позвонить", "сколько времени",
])
def test_not_calc(text):
    found, _ = detect(text)
    assert found is None or found.name != "calc", text


def test_weather_snapshot_for_window(fake_weather):
    assert weather.snapshot() is None                      # город не задан
    snap = weather.snapshot("казани")
    assert snap["city"] == "Казань" and snap["hi"] == -1 and snap["lo"] == -6 and snap["precip"] == 10
    assert isinstance(snap["temp"], int) and snap["sky"]
    with pytest.raises(ValueError):
        weather.snapshot("атлантиды")
