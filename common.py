"""Wspólny kod: konfiguracja i dostęp do InfluxDB 1.x (tylko biblioteka standardowa)."""
import json
import os
import tomllib
import urllib.error
import urllib.parse
import urllib.request

CONF_DIR = os.path.expanduser("~/.config/tauron")
DEFAULTS = {
    "influx_url": "http://localhost:8086",
    "influx_db": "tauron",
    "influx_user": "",
    "influx_password": "",
    "timezone": "Europe/Warsaw",
    "measurement": "Tauron-hourly",          # dane godzinowe z eLicznik
    "zone_measurement": "Tauron-zone",       # te same dane z tagiem strefy G13
    "depot_measurement": "Tauron-depozyt",   # symulacja depozytu
}
DEPOT_DEFAULTS = {"coefficient": 0.8, "expiry_months": 12, "initial_kwh": 0.0}


def load_config():
    """Zwraca (sync_cfg, depot_cfg). Plik: $TAURON_CONFIG albo ~/.config/tauron/config.toml (opcjonalny)."""
    path = os.environ.get("TAURON_CONFIG", os.path.join(CONF_DIR, "config.toml"))
    raw = {}
    if os.path.exists(path):
        with open(path, "rb") as f:
            raw = tomllib.load(f)
    return {**DEFAULTS, **raw.get("sync", {})}, {**DEPOT_DEFAULTS, **raw.get("depot", {})}


def load_zones():
    """Konfiguracja stref z sekcji [zones] (albo domyślne G13). Waliduje wpisy."""
    import zones
    path = os.environ.get("TAURON_CONFIG", os.path.join(CONF_DIR, "config.toml"))
    raw = {}
    if os.path.exists(path):
        with open(path, "rb") as f:
            raw = tomllib.load(f).get("zones", {})
    if not raw:
        return zones.DEFAULT_ZONES
    z = {**zones.DEFAULT_ZONES, **raw}
    return zones.validate(z)


def _auth(cfg):
    return {"u": cfg["influx_user"], "p": cfg["influx_password"]} if cfg["influx_user"] else {}


def influx_query(cfg, q, epoch=None):
    params = {"db": cfg["influx_db"], "q": q, **_auth(cfg)}
    if epoch:
        params["epoch"] = epoch
    url = f'{cfg["influx_url"]}/query?' + urllib.parse.urlencode(params)
    return json.load(urllib.request.urlopen(url, timeout=120))["results"][0]


def influx_write(cfg, lines):
    """Zapis line protocol (precision=s), kawałki po 5000; tworzy bazę, jeśli jej nie ma."""
    try:   # brak uprawnień admina nie jest błędem: baza może już istnieć
        urllib.request.urlopen(urllib.request.Request(
            f'{cfg["influx_url"]}/query?' + urllib.parse.urlencode(
                {"q": f'CREATE DATABASE "{cfg["influx_db"]}"', **_auth(cfg)}), data=b"", method="POST"), timeout=30).read()
    except urllib.error.HTTPError:
        pass
    for i in range(0, len(lines), 5000):
        q = urllib.parse.urlencode({"db": cfg["influx_db"], "precision": "s", **_auth(cfg)})
        urllib.request.urlopen(urllib.request.Request(
            f'{cfg["influx_url"]}/write?{q}', data="\n".join(lines[i:i + 5000]).encode(), method="POST"),
            timeout=60).read()
