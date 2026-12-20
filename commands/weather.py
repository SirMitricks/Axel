"""Погода через Open-Meteo: бесплатно, без ключа и регистрации.

«какая погода» — город из настроек (weather.city) или последний названный;
«погода в казани», «погода завтра», «будет дождь?», «нужен зонт?».
"""
from __future__ import annotations

import json
import urllib.parse
import urllib.request

from commands import numwords
from commands.info import plural
from commands.phrases import say
from core import storage

GEO_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
TIMEOUT = 6

# WMO weather code → (русский, английский)
WMO = {
    0: ("ясно", "clear sky"), 1: ("в основном ясно", "mostly clear"),
    2: ("переменная облачность", "partly cloudy"), 3: ("пасмурно", "overcast"),
    45: ("туман", "fog"), 48: ("туман с изморозью", "freezing fog"),
    51: ("слабая морось", "light drizzle"), 53: ("морось", "drizzle"), 55: ("сильная морось", "heavy drizzle"),
    56: ("ледяная морось", "freezing drizzle"), 57: ("ледяная морось", "freezing drizzle"),
    61: ("небольшой дождь", "light rain"), 63: ("дождь", "rain"), 65: ("сильный дождь", "heavy rain"),
    66: ("ледяной дождь", "freezing rain"), 67: ("ледяной дождь", "freezing rain"),
    71: ("небольшой снег", "light snow"), 73: ("снег", "snow"), 75: ("сильный снег", "heavy snow"),
    77: ("снежная крупа", "snow grains"),
    80: ("кратковременный дождь", "rain showers"), 81: ("ливень", "showers"),
    82: ("сильный ливень", "violent showers"),
    85: ("снегопад", "snow showers"), 86: ("сильный снегопад", "heavy snow showers"),
    95: ("гроза", "thunderstorm"), 96: ("гроза с градом", "thunderstorm with hail"),
    99: ("гроза с градом", "thunderstorm with hail"),
}

_IN = ("в", "во", "in", "for")
# слова, которые не могут быть городом
_NOT_CITY = {"сегодня", "завтра", "послезавтра", "выходные", "городе", "моем", "моём", "мире",
             "today", "tomorrow", "the", "my", "city", "town", "погода", "weather", "градусов",
             "на", "улице", "будет", "дождь", "снег"}


def http_json(url: str, params: dict) -> dict:
    """GET с параметрами → JSON. Вынесено отдельно, чтобы тесты подменяли сеть."""
    full = url + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(full, headers={"User-Agent": "Axel-voice-assistant"})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        return json.loads(resp.read().decode("utf-8"))


def extract_city(text: str) -> str | None:
    """«какая погода в нижнем новгороде завтра» → «нижнем новгороде»."""
    words = text.split()
    for i, w in enumerate(words):
        if w in _IN and i + 1 < len(words) and words[i + 1] not in _NOT_CITY:
            city = []
            for x in words[i + 1:]:
                if x in _NOT_CITY or x in _IN:
                    break
                city.append(x)
            if city:
                return " ".join(city[:3])
    return None


def city_candidates(city: str) -> list[str]:
    """Падеж → именительный, грубо: «москве» → «москва», «казани» → «казань»,
    «новосибирске» → «новосибирск», «нижнем новгороде» → «нижний новгород».
    Геокодер сам ищет по началу названия, поэтому хватает пары вариантов."""
    words = city.split()

    def variants(w: str) -> list[str]:
        out = [w]
        if w.endswith("ем") and len(w) > 4:
            out.append(w[:-2] + "ий")
        if w.endswith("ом") and len(w) > 4:
            out.append(w[:-2] + "ый")
        if w.endswith("е") and len(w) > 3:
            out += [w[:-1] + "а", w[:-1], w[:-1] + "ь", w[:-1] + "я"]
        if w.endswith("и") and len(w) > 3:
            out += [w[:-1] + "ь", w[:-1] + "а", w]
        return out

    if len(words) == 1:
        seen: list[str] = []
        for v in variants(words[0]):
            if v not in seen:
                seen.append(v)
        return seen
    # несколько слов: склоняем все сразу по первому подходящему правилу
    first = [" ".join(variants(w)[min(k, len(variants(w)) - 1)] for w in words) for k in range(3)]
    result = [city]
    for c in first:
        if c not in result:
            result.append(c)
    return result


def geocode(city: str, lang: str = "ru") -> dict | None:
    for cand in city_candidates(city.lower()):
        data = http_json(GEO_URL, {"name": cand, "count": 1, "language": lang, "format": "json"})
        results = data.get("results") or []
        if results:
            r = results[0]
            return {"name": r.get("name", cand), "lat": r["latitude"], "lon": r["longitude"]}
    return None


def _day_offset(words: list[str]) -> int:
    if any(w.startswith("послезавтр") for w in words) or "after" in words:
        return 2
    if any(w.startswith(("завтр", "tomorrow")) for w in words):
        return 1
    return 0


def _temp_words(t: float, lang: str) -> tuple[str, str]:
    """(для экрана, для речи): -3.4 → «−3°», «минус три градуса»."""
    n = round(t)
    shown = f"{n:+d}°".replace("+0", "0")
    if lang == "en":
        spoken = ("minus " if n < 0 else "") + numwords.en_cardinal(abs(n)) + \
            (" degree" if abs(n) == 1 else " degrees")
    else:
        spoken = ("минус " if n < 0 else "") + numwords.ru_cardinal(abs(n)) + " " + \
            plural(abs(n), "градус", "градуса", "градусов")
    return shown, spoken


def _remember_city(name: str) -> None:
    storage.save_json("weather.json", {"last_city": name})


def default_city() -> str | None:
    from core.config import load_config
    try:
        city = (load_config().get("weather") or {}).get("city")
    except Exception:
        city = None
    return city or storage.load_json("weather.json", {}).get("last_city")


def weather(text: str, lang: str = "ru", alt_texts: list[str] | None = None):
    words = text.split()
    city = extract_city(text) or default_city()
    if not city:
        return say("weather_no_city", lang)
    try:
        place = geocode(city, lang)
        if place is None:
            return say("weather_unknown_city", lang, city=city)
        data = http_json(FORECAST_URL, {
            "latitude": place["lat"], "longitude": place["lon"], "timezone": "auto",
            "current": "temperature_2m,apparent_temperature,weather_code,wind_speed_10m",
            "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max",
            "wind_speed_unit": "ms", "forecast_days": 3,
        })
    except (OSError, ValueError, KeyError):
        return say("weather_error", lang)
    _remember_city(place["name"])
    return describe(data, place["name"], _day_offset(words), lang,
                    rain=any(w.startswith(("дожд", "зонт", "осадк", "rain", "umbrella")) for w in words))


def snapshot(city: str | None = None) -> dict | None:
    """Погода сейчас для плитки окна. None — город не задан; ValueError — город не найден.

    {"city", "temp", "sky", "wind", "hi", "lo", "precip"}: температуры целые, ветер в м/с.
    """
    city = city or default_city()
    if not city:
        return None
    place = geocode(city, "ru")
    if place is None:
        raise ValueError(f"не нашёл город {city}")
    data = http_json(FORECAST_URL, {
        "latitude": place["lat"], "longitude": place["lon"], "timezone": "auto",
        "current": "temperature_2m,weather_code,wind_speed_10m",
        "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max",
        "wind_speed_unit": "ms", "forecast_days": 1,
    })
    cur, daily = data["current"], data["daily"]
    return {
        "city": place["name"], "temp": round(cur["temperature_2m"]),
        "sky": WMO.get(cur.get("weather_code"), ("", ""))[0], "wind": round(cur.get("wind_speed_10m", 0)),
        "hi": round(daily["temperature_2m_max"][0]), "lo": round(daily["temperature_2m_min"][0]),
        "precip": (daily.get("precipitation_probability_max") or [None])[0],
    }


def describe(data: dict, city: str, day: int, lang: str, rain: bool = False) -> tuple[str, str]:
    """Собрать ответ из ответа Open-Meteo. Отдельно от сети — для тестов."""
    en = lang == "en"
    idx = 1 if en else 0
    daily = data["daily"]
    prob = (daily.get("precipitation_probability_max") or [None] * 3)[day]
    when = ("tomorrow" if day == 1 else "the day after tomorrow" if day == 2 else "today") if en else \
        ("завтра" if day == 1 else "послезавтра" if day == 2 else "сегодня")
    where = f"in {city}" if en else f"в городе {city}"

    if rain:
        p = prob if prob is not None else 0
        key = "weather_rain_yes" if p >= 50 else "weather_rain_maybe" if p >= 20 else "weather_rain_no"
        spoken_p = numwords.en_cardinal(p) if en else numwords.ru_cardinal(p)
        tmpl = say(key, lang, when=when, where=where, p="{p}")
        return tmpl.replace("{p}", str(p)), tmpl.replace("{p}", spoken_p)

    if day == 0 and data.get("current"):
        cur = data["current"]
        sky = WMO.get(cur.get("weather_code"), ("", ""))[idx]
        t_show, t_say = _temp_words(cur["temperature_2m"], lang)
        f_show, f_say = _temp_words(cur["apparent_temperature"], lang)
        wind = round(cur.get("wind_speed_10m", 0))
        if en:
            head = f"Right now {where} it's {{t}}, {sky}, feels like {{f}}. Wind {{w}} m/s"
            w_say = f"{numwords.en_cardinal(wind)} meters per second"
        else:
            head = f"Сейчас {where} {{t}}, {sky}, ощущается как {{f}}. Ветер {{w}} м/с"
            w_say = f"{numwords.ru_cardinal(wind)} {plural(wind, 'метр', 'метра', 'метров')} в секунду"
        shown = head.format(t=t_show, f=f_show, w=wind)
        spoken = head.format(t=t_say, f=f_say, w="").replace(" м/с", "").replace(" m/s", "")
        spoken = spoken.rstrip() + " " + w_say
    else:
        sky = WMO.get(daily["weather_code"][day], ("", ""))[idx]
        hi_show, hi_say = _temp_words(daily["temperature_2m_max"][day], lang)
        lo_show, lo_say = _temp_words(daily["temperature_2m_min"][day], lang)
        if en:
            head = f"{when.capitalize()} {where}: {sky}, high {{hi}}, low {{lo}}"
        else:
            head = f"{when.capitalize()} {where}: {sky}, днём {{hi}}, ночью {{lo}}"
        shown = head.format(lo=lo_show, hi=hi_show)
        spoken = head.format(lo=lo_say, hi=hi_say)
    if prob is not None and prob >= 50:
        extra = say("weather_umbrella", lang)
        shown, spoken = f"{shown}. {extra}", f"{spoken}. {extra}"
    return shown, spoken
