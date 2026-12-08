# dbt + ClickHouse starter

A small dbt project for ClickHouse. It models raw NYC taxi data through staging views into star-schema marts and validates the pipeline with automated tests and data-quality checks.

| Start with | What you’ll see |
| :--- | :--- |
| [Sources](models/staging/sources.yml) | The raw NYC taxi tables and zone lookup. |
| [Staging model](models/staging/stg_taxi_zones.sql) | A view that gives the raw fields consistent column names. |
| [Tests](models/staging/schema.yml) | Uniqueness and non-null checks for the zone ID. |
| [Marts](models/marts) | Final zone dimension and daily zone-metrics fact tables. |

The setup below expects access to the ClickHouse instance configured in [setup.py](setup.py) and provisioned raw taxi tables. After setup, run all models and their tests with a single command.

```sh
dbt build
```

## Nastavení projektu

### 1. Vytvoření vlastního repozitáře ze šablony

1. Klikněte na GitHubu nahoře na tlačítko **Use this template → Create a new repository**.
2. Zvolte název repozitáře a klikněte na **Create repository**.

---

### 2. Otevření projektu

#### Možnost A: Lokálně ve Visual Studio Code
1. Otevřete **Visual Studio Code** na svém počítači.
2. Stiskněte `Ctrl + Shift + P`, napište **`Git: Clone`** a vyberte **`Clone from GitHub`**.
3. Vyberte svůj nově vytvořený repozitář, uložte ho na disk a klikněte na **Open**.

#### Možnost B: GitHub Codespaces
1. Na stránce svého repozitáře na GitHubu klikněte na zelené tlačítko **`<> Code`**.
2. Přepněte na záložku **Codespaces** a klikněte na **Create codespace on main**.

---

### 3. Nastavení připojení a volba projektu

Otevřete terminál ve VS Code (`Ctrl + ~`) a spusťte:

```bash
python setup.py
```

Skript:
1. Ověří váš ClickHouse login a heslo (při opakovaném spuštění použije již uložený profil z `~/.dbt/profiles.yml`).
2. Zeptá se na zkratku projektu (`yt`, `gt`, `capstone` apod.), nastaví ji v `dbt_project.yml` a připraví v ClickHouse schémata `<login>_<projekt>_staging` a `<login>_<projekt>_marts` (zdrojová data se čtou z `<login>_<projekt>_raw`).
3. Nainstaluje `dbt-clickhouse` a ověří spojení příkazem `dbt debug`.

---

### 4. Základní příkazy

```bash
dbt debug                        # Ověření připojení k ClickHouse
dbt compile                      # Překlad Jinja šablon do čistého SQL (složka target/compiled)
dbt run                          # Spuštění všech modelů
dbt run -s nazev_modelu          # Spuštění jednoho konkrétního modelu
dbt test                         # Spuštění testů kvality dat
dbt build                        # Spuštění modelů i testů najednou
```

Příkazy můžete spouštět také přes menu úloh ve VS Code klávesovou zkratkou **`Ctrl + Shift + B`** nebo tlačítky nad SQL kódem.

---

## Reprodukovatelná pipeline a ověření v sandboxu

Repozitář obsahuje tyto pomocné soubory ve složce `scripts/`:

| Soubor | Účel |
| :--- | :--- |
| `build_taxi_zones_insert.py` | Stáhne oficiální NYC `taxi_zone_lookup.csv`, ověří počet, rozsah a unikátnost 265 zón a znovu vygeneruje `taxi_zones_insert.sql`. |
| `taxi_zones_insert.sql` | Hotový jedno-paste SQL příkaz pro naplnění prázdné tabulky `zaigla_oliver_yt_raw.taxi_zones`. |
| `check_data_quality.py` | Spustí kontroly počtů, null/prázdných hodnot, duplicit, typů a rozsahů metrik nad raw/staging/marts. |
| `run_sandbox_pipeline.py` | Postaví čistý lokální ClickHouse v Dockeru, naplní fixture data, spustí `dbt run`, `dbt test`, ověří počty ve všech vrstvách a spustí data-quality suite. |

### Rychlé ověření z čistého stavu

Požadavky: Docker a Python závislosti z `requirements-dev.txt`.

```bash
python3 -m pip install -r requirements-dev.txt
python3 scripts/build_taxi_zones_insert.py
python3 scripts/run_sandbox_pipeline.py
```

Lint a unit testy Python kódu:

```bash
ruff check scripts setup.py tests
python3 -m unittest discover -s tests -p 'test_*.py' -v
```

Repozitář obsahuje GitHub Actions workflow `.github/workflows/verify.yml`, který při push/PR spouští lint, compile check, unit testy, kontrolu deterministického INSERT souboru a clean sandbox pipeline.

`run_sandbox_pipeline.py` pokaždé smaže a znovu vytvoří Docker kontejner `ideal-tribble-clickhouse-sandbox`. Sandbox používá malou ukázkovou sadu jízd, takže ověřuje logiku pipeline end to end, ne objem produkčních dat. Očekávané výsledky:

```text
dbt run:   PASS=4 WARN=0 ERROR=0
dbt test:  PASS=4 WARN=0 ERROR=0
dbt build: PASS=8 WARN=0 ERROR=0
data quality: failures=0
raw.taxi_zones = staging.stg_taxi_zones = marts.dim_zones = 265
```

### Ruční použití INSERT souboru v ClickHouse Play

1. Otevři `scripts/taxi_zones_insert.sql`. Pro jiný login nebo projekt než výchozí `zaigla_oliver_yt_raw` ho nejdřív znovu vygeneruj přes `python3 scripts/build_taxi_zones_insert.py --database '<login>_<projekt>_raw'`.
2. Zkopíruj celý obsah jako jeden SQL dotaz do ClickHouse Play.
3. Spusť ho jen tehdy, když je cílová tabulka prázdná. ClickHouse `MergeTree` sám nededuplikuje opakovaný insert.
4. Ověř počty:

```sql
SELECT count() FROM zaigla_oliver_yt_raw.taxi_zones;
SELECT uniqExact(LocationID) FROM zaigla_oliver_yt_raw.taxi_zones;
```

Oba dotazy mají vrátit `265`. Po `dbt run` má vrátit `265` také:

```sql
SELECT count() FROM zaigla_oliver_yt_marts.dim_zones;
```

Ukázka faktové tabulky:

```sql
SELECT *
FROM zaigla_oliver_yt_marts.fct_daily_zone_metrics
ORDER BY celkove_trzby_usd DESC
LIMIT 10;
```

Podrobnosti o kontrolách a zdokumentovaných vlastnostech zdrojového číselníku jsou v [docs/data-quality.md](docs/data-quality.md).
