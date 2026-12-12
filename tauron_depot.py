#!/usr/bin/env python3
"""Symulacja depozytu prosumenckiego (net-metering) z godzinowych danych Tauron-hourly.

MODEL (SZACUNEK, nie dane Taurona; założenia opisane niżej nie są potwierdzone przez Tauron):
- jeden wspólny depozyt dla wszystkich stref taryfy,
- krok miesięczny (miesiące kalendarzowe w strefie czasowej z config.toml),
- w miesiącu m: P = suma net_produced, C = suma net_consumed (dane "po zbilansowaniu" godzinowo),
  nadwyżka = coefficient * P - C,
- nadwyżka > 0 -> nowa porcja depozytu z miesiąca m,
- nadwyżka < 0 -> niedobór pokrywany z najstarszych niewygasłych porcji (FIFO); reszta = "do zapłaty" (kWh),
- porcja z miesiąca m jest ważna przez expiry_months miesięcy po miesiącu m (domyślnie 12), potem wygasa.
Pierwsze expiry_months miesięcy symulacji mogą być zaniżone/zawyżone (nieznany depozyt sprzed danych).
Miesiąc bieżący (niepełny) jest pomijany.

Konfiguracja (sekcja [depot] w config.toml):
    [depot]
    coefficient = 0.8        # 0.8 dla instalacji do 10 kW, 0.7 dla 10-50 kW
    expiry_months = 12
    initial_kwh = 0.0        # depozyt przed pierwszym miesiącem danych (jedna porcja, wygasa jak najstarsza)

Zapis do Influxa: measurement `depot_measurement` (domyślnie Tauron-depozyt), timestamp = początek miesiąca (czas lokalny),
pola kWh: depot_end, lot, drawn, expired, shortfall, produced, consumed. Idempotentny, przelicza całość.
"""
import datetime as dt
import sys
from zoneinfo import ZoneInfo

import common

S, D = common.load_config()
TZ = ZoneInfo(S["timezone"])


def month_sums():
    res = common.influx_query(S, f'SELECT net_consumed,net_produced FROM "{S["measurement"]}"', epoch="s")
    rows = res["series"][0]["values"]
    out = {}
    for ts, c, p in rows:
        if c is None or p is None:   # Tauron uzupełnia pola "po zbilansowaniu" z opóźnieniem
            continue
        t = dt.datetime.fromtimestamp(ts, TZ)
        a = out.setdefault((t.year, t.month), [0.0, 0.0, 0])
        a[0] += c; a[1] += p; a[2] += 1
    return out


def simulate(sums, today):
    cur = (today.year, today.month)
    months = sorted(k for k in sums if k < cur)
    idx = lambda k: k[0] * 12 + k[1]
    lots = []  # [month_index, kwh]
    if D["initial_kwh"] > 0 and months:
        lots.append([idx(months[0]) - 1, float(D["initial_kwh"])])
    res = []
    for k in months:
        c, p, n = sums[k]
        mi = idx(k)
        expired = 0.0
        for lot in lots:                       # porcja z miesiąca L ważna do miesiąca L+expiry włącznie
            if mi > lot[0] + D["expiry_months"]:
                expired += lot[1]; lot[1] = 0.0
        lots = [l for l in lots if l[1] > 0]
        surplus = D["coefficient"] * p - c
        new, drawn, short = 0.0, 0.0, 0.0
        if surplus >= 0:
            new = surplus
            lots.append([mi, new])
        else:
            need = -surplus
            for lot in lots:                   # FIFO
                t = min(lot[1], need)
                lot[1] -= t; need -= t; drawn += t
            lots = [l for l in lots if l[1] > 1e-9]
            short = need
        res.append((k, dict(depot_end=sum(l[1] for l in lots), lot=new, drawn=drawn, expired=expired,
                            shortfall=short, produced=p, consumed=c)))
    return res


def main():
    res = simulate(month_sums(), dt.datetime.now(TZ).date())
    meas = S["depot_measurement"]
    lines = []
    for (y, m), f in res:
        ts = int(dt.datetime(y, m, 1, tzinfo=TZ).timestamp())
        lines.append(f"{meas} " + ",".join(f"{k}={v:.3f}" for k, v in f.items()) + f" {ts}")
    common.influx_write(S, lines)
    if "--print" in sys.argv:
        for (y, m), f in res:
            print(f"{y}-{m:02d} " + " ".join(f"{k}={v:7.1f}" for k, v in f.items()))
    print(dt.datetime.now().isoformat(timespec="seconds"), f"zapisano {len(lines)} miesięcy do {meas}")


if __name__ == "__main__":
    main()
