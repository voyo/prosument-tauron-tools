"""Strefy czasowe taryfy wielostrefowej (domyślnie G13 TAURON Dystrybucja) dla danej godziny.

Domyślne godziny = G13 (lato 1.04-30.09, zima 1.10-31.03; soboty, niedziele i święta ustawowe cały dzień
strefa III). Zgodność z odczytami licznika sprawdzona na jednym punkcie poboru (04-11.2026, różnice <= 1 kWh).
Inną taryfę (G12, G12w...) lub zmienione godziny ustawiasz w config.toml, sekcja [zones] (patrz config.example.toml),
bez edycji kodu. Nazwy stref to dowolne teksty (domyślnie I, II, III jak w Mój Tauron).
"""
import datetime as dt

DEFAULT_ZONES = {
    "default": "III",                       # poza oknami i w dni wolne od okien "workdays"
    "summer_months": [4, 5, 6, 7, 8, 9],
    "windows": [                            # pierwsze pasujące okno wygrywa
        {"season": "lato", "days": "workdays", "from": 7, "to": 13, "zone": "I"},
        {"season": "lato", "days": "workdays", "from": 19, "to": 22, "zone": "II"},
        {"season": "zima", "days": "workdays", "from": 7, "to": 13, "zone": "I"},
        {"season": "zima", "days": "workdays", "from": 16, "to": 21, "zone": "II"},
    ],
}


def easter(year):
    """Niedziela Wielkanocna (algorytm anonimowy gregoriański)."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month, day = divmod(h + l - 7 * m + 114, 31)
    return dt.date(year, month, day + 1)


def holidays(year):
    e = easter(year)
    days = {dt.date(year, 1, 1), dt.date(year, 1, 6), dt.date(year, 5, 1), dt.date(year, 5, 3),
            dt.date(year, 8, 15), dt.date(year, 11, 1), dt.date(year, 11, 11),
            dt.date(year, 12, 25), dt.date(year, 12, 26),
            e, e + dt.timedelta(days=1), e + dt.timedelta(days=49), e + dt.timedelta(days=60)}
    if year >= 2025:                      # Wigilia jest dniem wolnym od 2025
        days.add(dt.date(year, 12, 24))
    return days


def is_free_day(d):
    return d.weekday() >= 5 or d in holidays(d.year)


def _in_hours(h, start, end):
    """Godzina h w oknie [start, end); okno może przechodzić przez północ (np. 22-6)."""
    return start <= h < end if start < end else (h >= start or h < end)


def zone_at(t, zones=None):
    """Strefa dla lokalnego czasu t (początek godziny). zones: słownik jak DEFAULT_ZONES (domyślnie G13)."""
    z = zones or DEFAULT_ZONES
    free = is_free_day(t.date())
    season = "lato" if t.month in z["summer_months"] else "zima"
    for w in z["windows"]:
        if w.get("season", "all") not in ("all", season):
            continue
        if w.get("days", "all") == "workdays" and free:
            continue
        if _in_hours(t.hour, w["from"], w["to"]):
            return w["zone"]
    return z["default"]


def validate(z):
    """Zgłasza ValueError przy błędnej konfiguracji stref (lepiej przerwać niż po cichu źle przypisać strefy)."""
    for w in z["windows"]:
        if w.get("season", "all") not in ("all", "lato", "zima"):
            raise ValueError(f"[zones] season musi być lato/zima/all: {w}")
        if w.get("days", "all") not in ("all", "workdays"):
            raise ValueError(f"[zones] days musi być all/workdays: {w}")
        if not (0 <= w["from"] <= 24 and 0 <= w["to"] <= 24) or w["from"] == w["to"]:
            raise ValueError(f"[zones] godziny 0-24, from != to: {w}")
        if not w.get("zone"):
            raise ValueError(f"[zones] brak nazwy strefy: {w}")
    return z
