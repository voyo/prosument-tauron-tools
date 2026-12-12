# Model depozytu (szacunek)

`tauron_depot.py` odtwarza stan depozytu prosumenckiego z godzinowych danych eLicznik. **To symulacja, nie dane Taurona.**

## Założenia

1. **Jeden wspólny depozyt** dla wszystkich stref G13. Wniosek z faktur autora (miesiące, w których pobór w strefie II przekraczał
   depozyt z oddania w tej strefie, a rachunek był niski), nie z dokumentu Taurona. Nie ma pewności, że tak jest u Ciebie.
2. **Krok miesięczny** (miesiące kalendarzowe). Od 1.09.2026 TAURON Dystrybucja stosuje jednomiesięczny okres rozliczeniowy dla prosumentów
   (pismo Taurona do klientów, czerwiec 2026).
3. W miesiącu: `nadwyżka = współczynnik × oddana_po_zbilansowaniu − pobrana_po_zbilansowaniu`. Współczynnik 0,8 dla instalacji do 10 kW, 0,7 dla 10-50 kW.
4. Nadwyżka dodatnia tworzy porcję depozytu z danego miesiąca. Niedobór jest pokrywany z najstarszych porcji (FIFO), reszta to "niedobór do zapłaty".
5. Porcja jest ważna 12 miesięcy po miesiącu, w którym powstała (zgodnie z informacją Taurona, że energię można odebrać w ciągu 12 miesięcy od oddania).
   Dokładnego momentu wygaśnięcia (koniec którego miesiąca) nie znam. Parametr `expiry_months`.
6. Pierwsze 12 miesięcy symulacji mogą być zafałszowane, bo nie znamy depozytu sprzed danych (`initial_kwh` pozwala podać go z faktury).

## Czego model nie uwzględnia

- stanu początkowego z faktury rozliczeniowej, chyba że podasz `initial_kwh`,
- opłat stałych, cen energii i podatków (to model energii w kWh, nie kosztów),
- tego, że Tauron może liczyć depozyt inaczej (np. osobno per strefa, inna kolejność zużycia porcji).

## Jak sprawdzić model na swoich danych

Porównaj `niedobór do zapłaty` (kWh) w kolejnych miesiącach z wysokością rachunków. Miesiące z niedoborem 0 powinny mieć rachunek bliski samym
opłatom stałym. U autora: wrzesień i październik 2026 bez niedoboru (rachunki ok. 54 zł), listopad niedobór 884 kWh (rachunek 646 zł).
To zgodność wzorca, nie dowód.
