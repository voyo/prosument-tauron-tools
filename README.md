# prosument-tauron-tools

**English (short):** Unofficial tools for Polish prosumers on Tauron Dystrybucja. They download hourly import/export data from the
Tauron eLicznik portal into InfluxDB, split it into G13 tariff zones, estimate the net-metering "deposit" (virtual store) month by month,
and ship Grafana dashboards. Polish-specific on purpose (Tauron, G13, net-metering rules), so the rest of this page is in Polish.

---

Nieoficjalne narzędzia dla prosumentów rozliczanych przez TAURON Dystrybucja (net-metering, taryfa G13). Nie mają związku z firmą Tauron.

Po co: Tauron pokazuje w eLicznik godzinowy pobór i oddanie, ale nie pokazuje wprost, **ile energii masz w depozytcie** ani czy rozliczenie
się zgadza z Twoim własnym licznikiem. Te skrypty zbierają dane do InfluxDB, porównują je i szacują depozyt, a Grafana to pokazuje.

![Pobór per strefa G13](docs/img/strefy-pobor.png)

## Co jest w środku

| Plik | Do czego |
|---|---|
| `tauron_sync.py` | pobiera godzinowe dane z eLicznik (CSV) i zapisuje do InfluxDB 1.x |
| `tauron_zone_split.py` | przypisuje godziny do stref G13 (I, II, III) i zapisuje osobny measurement |
| `zones.py` | strefy taryfy: domyślnie G13 (lato/zima, dni wolne i święta), konfigurowalne w `config.toml` |
| `tauron_depot.py` | szacuje stan depozytu miesiąc po miesiącu (jeden depozyt, FIFO, wygasanie po 12 miesiącach) |
| `grafana/` | gotowe dashboardy do zaimportowania |
| `tests/` | testy (parser CSV, strefy, depozyt) |

## Stan i ograniczenia (przeczytaj przed użyciem)

- Sprawdzone na **jednym** punkcie poboru: prosument z net-metering, taryfa G13, instalacja do 10 kW, grudzień 2026.
- To **scraping** strony eLicznik, bez oficjalnego API. Tauron zmieniał logowanie i format CSV w 2026 roku, więc skrypt może przestać działać.
  Nie sprawdzałem regulaminu eLicznik pod kątem automatycznego pobierania danych. Używasz na własną odpowiedzialność.
- **Depozyt jest szacunkiem, nie danymi Taurona.** Model opiera się na założeniach, których Tauron nie potwierdził (patrz [docs/model-depozytu.md](docs/model-depozytu.md)).
  Prawdziwy stan depozytu w kWh jest na fakturze rozliczeniowej.
- Obsługa zmiany czasu (powtórzona godzina w październiku) jest przetestowana tylko na sztucznych danych.
- Pola "po zbilansowaniu" Tauron uzupełnia z opóźnieniem kilku godzin. Ostatnie godziny mogą być puste.
- Godziny stref G13 pochodzą z taryfy TAURON Dystrybucja i zgadzały się z odczytami licznika (różnice do 1 kWh, okres 04-11.2026). Jeśli taryfa się zmieni, ustaw godziny w sekcji `[zones]` w `config.toml`.

## Wymagania

Python 3.11+, pakiet `requests`, InfluxDB 1.x (InfluxQL), Grafana. Konto w eLicznik / Mój Tauron z dostępem do danych godzinowych.

## Instalacja

1. Dane logowania do eLicznik: zmienne `TAURON_USER` i `TAURON_PASSWORD` albo plik `~/.config/tauron/credentials` (`chmod 600`):

       username=twoj_login
       password=twoje_haslo

   Skrypt odmawia pracy, gdy plik ma szersze uprawnienia, i nigdy nie wypisuje hasła. Hasła nie wpisuj do repozytorium ani na czat.
2. Konfiguracja (opcjonalna): skopiuj `config.example.toml` do `~/.config/tauron/config.toml` i ustaw adres InfluxDB, nazwy measurementów, współczynnik (0,8 lub 0,7).
3. Pierwsze pobranie historii (u autora historia sięga kwietnia 2022; zakres zależy od Twojego licznika):

       ./tauron_sync.py backfill --auto

4. Cron (raz dziennie wystarczy):

       15 6 * * * /ścieżka/tauron_sync.py sync >> ~/.local/state/tauron-sync/cron.log 2>&1
       25 6 * * * /ścieżka/tauron_zone_split.py --days 7 >> ~/.local/state/tauron-sync/cron.log 2>&1
       30 6 * * * /ścieżka/tauron_depot.py >> ~/.local/state/tauron-sync/cron.log 2>&1

5. Dashboardy: w Grafanie `Dashboards -> New -> Import`, wskaż plik z `grafana/` i wybierz swoje źródło InfluxDB.

## Strefy G13 a depozyt: dwie osobne sprawy

- **Strefy (I, II, III)** służą tu tylko do **raportowania**: pokazują, w którym oknie taryfowym pobierasz i oddajesz energię (panele per strefa).
  Są zgodne z odczytami licznika Taurona.
- **Depozyt** liczy `tauron_depot.py` jako **jeden wspólny worek** dla wszystkich stref. To założenie, nie wiedza: wynika z porównania faktur z danymi autora
  (patrz [docs/model-depozytu.md](docs/model-depozytu.md)). Jeśli Twój sprzedawca prowadzi depozyt osobno per strefa, ten model da inny wynik.
  Panel "Bilans 12 mies." pokazuje oba warianty obok siebie (per strefa i razem).

## Inne taryfy (G11, G12, G12w...)

- `tauron_sync.py` i `tauron_depot.py` **nie zależą od taryfy**: czytają godzinowe pobranie i oddanie, a model depozytu liczy kWh bez cen.
  U autora sprawdzone tylko na G13. Dla G11 i G12 nie testowałem, czy eLicznik zwraca ten sam układ CSV.
- Podział na strefy (`tauron_zone_split.py`) domyślnie używa godzin G13. Dla innej taryfy ustaw godziny w sekcji `[zones]` w `config.toml`
  (wzór dla G12 jest w `config.example.toml`; okna mogą przechodzić przez północ, dni wolne można traktować jak robocze). Godzin G12 nie sprawdzałem
  z taryfą, zweryfikuj je z cennikiem swojego operatora. Dla taryfy jednostrefowej (G11) pomiń ten krok.
- Nazwy stref w danych i na panelach to I, II, III. Przy własnych nazwach (np. `N`, `D`) panele z kolorami per strefa trzeba dostosować.

## Dane w InfluxDB

Measurement `Tauron-hourly` (tag `source=elicznik`), timestamp = **początek godziny, UTC**, pola w kWh:

| Pole | Znaczenie w eLicznik |
|---|---|
| `consumed` | pobór |
| `produced` | oddanie |
| `net_consumed` | pobrana po zbilansowaniu |
| `net_produced` | oddana po zbilansowaniu |

Z moich danych (34 558 godzin od 2023) wynika, że `net_consumed = max(pobór − oddanie, 0)` i odwrotnie dla `net_produced`:
Tauron saldouje pobór z oddaniem **w obrębie tej samej godziny**. To jest zaobserwowana zależność, nie dokumentacja Taurona.

`Tauron-zone` ma te same pola z tagiem `zone` (I, II, III), `Tauron-depozyt` ma pola miesięczne (`depot_end`, `lot`, `drawn`, `expired`, `shortfall`).

## Dashboardy Grafany

- `grafana/tauron-strefy-depozyt.json` - pobór i oddanie per strefa, okna 30-dniowe, bilans 12-miesięczny, depozyt na koniec miesiąca i przepływy.
- `grafana/tauron-vs-licznik.example.json` - **przykład**: porównanie z własnym licznikiem DDS238-7 zapisywanym do InfluxDB przez Domoticz.
  Zapytania o własny licznik trzeba dostosować do nazw swoich urządzeń.

Zrzuty pochodzą z losowo wygenerowanych danych demonstracyjnych, nie z prawdziwego licznika.

![Depozyt na koniec miesiąca](docs/img/depozyt-koniec-miesiaca.png)
![Przepływy depozytu](docs/img/depozyt-przeplywy.png)
![Bilans 12 miesięcy](docs/img/bilans-12m.png)

## Testy

    python3 -m unittest discover -s tests -t . -v

## Licencja i podziękowania

MIT. Logowanie do eLicznik i format CSV opracowano na podstawie [mlesniew/elicznik](https://github.com/mlesniew/elicznik) (MIT).
