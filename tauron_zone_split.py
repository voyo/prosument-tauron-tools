#!/usr/bin/env python3
"""Dzieli godzinowe dane Taurona (measurement `measurement`) na strefy taryfy (domyślnie G13, konfigurowalne w [zones]) -> `zone_measurement` z tagiem zone=I|II|III.

Użycie: tauron_zone_split.py [--days N]   (domyślnie cały zakres; do crona: --days 7). Zapis idempotentny.
"""
import datetime as dt
import sys
from zoneinfo import ZoneInfo

import common
import zones

FIELDS = ["consumed", "produced", "net_consumed", "net_produced"]


def main(argv):
    cfg, _ = common.load_config()
    tz = ZoneInfo(cfg["timezone"])
    zcfg = common.load_zones()
    where = f" WHERE time > now() - {int(argv[argv.index('--days') + 1])}d" if "--days" in argv else ""
    res = common.influx_query(cfg, f'SELECT {",".join(FIELDS)} FROM "{cfg["measurement"]}"{where}', epoch="s")
    rows = res.get("series", [{}])[0].get("values", [])
    lines = []
    for ts, *vals in rows:
        zone = zones.zone_at(dt.datetime.fromtimestamp(ts, tz), zcfg)
        f = ",".join(f"{k}={v}" for k, v in zip(FIELDS, vals) if v is not None)
        if f:
            lines.append(f'{cfg["zone_measurement"]},zone={zone} {f} {ts}')
    common.influx_write(cfg, lines)
    print(dt.datetime.now().isoformat(timespec="seconds"), f'zapisano {len(lines)} godzin do {cfg["zone_measurement"]}')


if __name__ == "__main__":
    main(sys.argv)
