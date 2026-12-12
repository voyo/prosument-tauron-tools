#!/usr/bin/env python3
"""Tauron eLicznik -> InfluxDB (godzinowe dane z licznika bilansującego).

Po co: sprawdzić, czy Tauron dobrze rozlicza net-metering (porównanie z własnym
licznikiem DDS238) i policzyć stan depozytu / nad- lub niedopłatę.

Logowanie i format CSV wzorowane na mlesniew/elicznik (MIT), stan na 2026-06
(Keycloak CAS, /energia/do/dane). Własna wersja: zapis do Influxa, obsługa zmiany czasu (UTC),
idempotentny zapis, brak zależności poza `requests`.

Dane logowania: zmienne TAURON_USER / TAURON_PASSWORD albo plik
~/.config/tauron/credentials (chmod 600), dwie linie:
    username=...
    password=...
Skrypt NIGDY nie loguje hasła i odmawia pracy, gdy plik ma szersze uprawnienia.

Konfiguracja (opcjonalna): ~/.config/tauron/config.toml lub plik z TAURON_CONFIG,
patrz config.example.toml. Brak pliku = wartości domyślne.

Użycie:
    tauron_sync.py sync [--days N]          # domyślnie ostatnie 3 dni (cron)
    tauron_sync.py backfill OD [DO]         # YYYY-MM-DD, kawałki po 31 dni
    tauron_sync.py backfill --auto          # wstecz co 31 dni aż do 3 pustych miesięcy z rzędu
    tauron_sync.py import-csv PLIK          # plik pobrany ręcznie z eLicznik (bez logowania)

Zapis do InfluxDB 1.x (domyślnie baza "tauron", measurement "Tauron-hourly", tag source=elicznik),
pola w kWh, timestamp = POCZĄTEK godziny (UTC):
    consumed      "pobór"                    (pobrana z sieci, przed bilansowaniem)
    produced      "oddanie"                  (oddana do sieci, przed bilansowaniem)
    net_consumed  "pobrana po zbilansowaniu"
    net_produced  "oddana po zbilansowaniu"
"""
import csv
import datetime as dt
import io
import json
import os
import re
import stat
import sys
from zoneinfo import ZoneInfo

import requests

import common

CFG, _ = common.load_config()
CRED = os.path.join(common.CONF_DIR, "credentials")
STATE_DIR = os.path.expanduser("~/.local/state/tauron-sync")
STATE = os.path.join(STATE_DIR, "state.json")
MEAS = CFG["measurement"]
TZ = ZoneInfo(CFG["timezone"])
LOGIN_URL = "https://logowanie.tauron-dystrybucja.pl/login"
SERVICE = "https://elicznik.tauron-dystrybucja.pl"
DATA_URL = SERVICE + "/energia/do/dane"
TYPES = {  # wartość kolumny "Rodzaj" (bez " [kWh]") -> pole Influx
    "pobór": "consumed",
    "oddanie": "produced",
    "pobrana po zbilansowaniu": "net_consumed",
    "oddana po zbilansowaniu": "net_produced",
}


def log(msg):
    print(dt.datetime.now().isoformat(timespec="seconds"), msg, flush=True)


def read_credentials():
    if os.environ.get("TAURON_USER") and os.environ.get("TAURON_PASSWORD"):
        return os.environ["TAURON_USER"], os.environ["TAURON_PASSWORD"]
    st = os.stat(CRED)
    if st.st_mode & (stat.S_IRWXG | stat.S_IRWXO):
        sys.exit(f"{CRED}: uprawnienia za szerokie, wykonaj chmod 600")
    kv = {}
    for line in open(CRED, encoding="utf-8"):
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.rstrip("\n").split("=", 1)
            kv[k.strip()] = v
    return kv["username"], kv["password"]


def login():
    user, pw = read_credentials()
    s = requests.Session()
    s.headers["User-Agent"] = "Mozilla/5.0 (X11; Linux x86_64) tauron-sync"
    r = s.get(f"{LOGIN_URL}?service={SERVICE}", timeout=30)
    m = re.search(r'<form[^>]+id="kc-form-login"[^>]+action="([^"]+)"', r.text)
    if not m:
        raise RuntimeError("nie znaleziono formularza logowania Keycloak (zmiana strony?)")
    s.post(m.group(1).replace("&amp;", "&"),
           data={"username": user, "password": pw, "credentialId": ""},
           timeout=30, allow_redirects=True)
    return s


def fetch_csv(s, d_from, d_to):
    r = s.get(DATA_URL, timeout=60, params={
        "form[from]": d_from.strftime("%d.%m.%Y"),
        "form[to]": d_to.strftime("%d.%m.%Y"),
        "form[type]": "godzin",
        "form[energy][consum]": 1, "form[energy][oze]": 1,
        "form[energy][netto]": 1, "form[energy][netto_oze]": 1,
        "form[fileType]": "CSV",
    })
    r.raise_for_status()
    text = r.text
    if not text.lstrip().startswith("Data") and "Rodzaj" not in text[:200]:
        # zły login / zmiana formatu: nie zapisuj niczego
        raise RuntimeError("odpowiedź nie wygląda na CSV (logowanie nieudane lub zmiana formatu)")
    return text


def parse_csv(text):
    """-> {utc_datetime_początku_godziny: {pole: kWh}}.

    Etykieta czasu w CSV to czas lokalny KOŃCA godziny ("2026-07-01 1:00" = 00:00-01:00).
    Przy zmianie CEST->CET ta sama etykieta występuje dwa razy: drugie wystąpienie
    (per rodzaj) traktuję jako fold=1 (czas zimowy). NIEZWERYFIKOWANE na żywych danych
    z nocy zmiany czasu, sprawdzić po pierwszym takim dniu.
    """
    out = {}
    seen = {}
    rdr = csv.DictReader(io.StringIO(text), delimiter=";")
    for rec in rdr:
        rec = {k.strip(): (v or "").strip() for k, v in rec.items() if k}
        kind = rec["Rodzaj"].replace("[kWh]", "").strip()
        field = TYPES.get(kind)
        if field is None:
            continue
        date, hhmm = rec["Data"].split(None, 1)
        hour = int(hhmm.split(":")[0])
        key = (kind, date, hour)
        seen[key] = seen.get(key, 0) + 1
        base = dt.datetime.strptime(date, "%Y-%m-%d") + dt.timedelta(hours=hour - 1)
        local = base.replace(tzinfo=TZ, fold=1 if seen[key] > 1 else 0)
        ts = local.astimezone(dt.timezone.utc)
        out.setdefault(ts, {})[field] = float(rec["Wartość"].replace(",", "."))
    return out


def write_influx(rows):
    lines = []
    for ts in sorted(rows):
        fields = ",".join(f"{k}={v}" for k, v in sorted(rows[ts].items()))
        lines.append(f"{MEAS},source=elicznik {fields} {int(ts.timestamp())}")
    common.influx_write(CFG, lines)
    return len(lines)


def save_state(**kw):
    os.makedirs(STATE_DIR, exist_ok=True)
    try:
        st = json.load(open(STATE))
    except Exception:
        st = {}
    st.update(kw)
    json.dump(st, open(STATE, "w"), indent=1)


def run_range(d_from, d_to):
    s = login()
    total = 0
    cur = d_from
    while cur <= d_to:
        end = min(cur + dt.timedelta(days=30), d_to)
        rows = parse_csv(fetch_csv(s, cur, end))
        n = write_influx(rows)
        log(f"{cur}..{end}: {n} godzin zapisanych")
        total += n
        cur = end + dt.timedelta(days=1)
    return total


def backfill_auto(max_empty=3):
    """Idzie wstecz miesiącami od dziś; kończy po max_empty pustych kawałkach z rzędu.
    Pisze podsumowanie: najstarsza godzina z danymi. Jedno logowanie."""
    s = login()
    end = dt.date.today()
    empty = 0
    oldest = None
    total = 0
    while empty < max_empty and end.year > 2015:
        start = end - dt.timedelta(days=30)
        rows = parse_csv(fetch_csv(s, start, end))
        if rows:
            empty = 0
            oldest = min(rows)
            total += write_influx(rows)
        else:
            empty += 1
        log(f"{start}..{end}: {len(rows)} godzin")
        end = start - dt.timedelta(days=1)
    log(f"KONIEC: zapisano {total} godzin, najstarsza: {oldest}")


def main(argv):
    cmd = argv[1] if len(argv) > 1 else "sync"
    today = dt.date.today()
    if cmd == "sync":
        days = int(argv[argv.index("--days") + 1]) if "--days" in argv else 3
        n = run_range(today - dt.timedelta(days=days), today)
        if n == 0:
            raise RuntimeError("0 wierszy: brak danych albo zmiana formatu")
        save_state(last_ok=dt.datetime.now().isoformat(timespec="seconds"), last_rows=n)
    elif cmd == "backfill" and argv[2:3] == ["--auto"]:
        backfill_auto()
    elif cmd == "backfill":
        d_from = dt.date.fromisoformat(argv[2])
        d_to = dt.date.fromisoformat(argv[3]) if len(argv) > 3 else today
        run_range(d_from, d_to)
    elif cmd == "import-csv":
        n = write_influx(parse_csv(open(argv[2], encoding="utf-8-sig").read()))
        log(f"zaimportowano {n} godzin z {argv[2]}")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    try:
        main(sys.argv)
    except Exception as e:  # nie wypisuj nic, co mogłoby zawierać dane logowania
        log(f"BŁĄD: {type(e).__name__}: {e}")
        sys.exit(1)
