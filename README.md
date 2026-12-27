# PUBG ETL

This project extracts PUBG match data, transforms it through Bronze and Silver layers, and builds Gold dimensions and a player-match fact table. Match and participant data is processed by the notebooks and Python converter in this repository. Raw and generated data files are local outputs and are not committed.

## Workflow

1. **Extract** match and telemetry JSON with [`1. load.ipynb`](./1.%20load.ipynb).
2. **Flatten** match metadata, participant statistics, and roster details into `pubg_participants.csv` with [`convert_pubg_matches.py`](./convert_pubg_matches.py).
3. **Inspect and transform** participant data with [`2. bronze.ipynb`](./2.%20bronze.ipynb) and [`3. silver.ipynb`](./3.%20silver.ipynb). The Silver notebook creates normalized match, roster, and participant tables, writes CSVs to `Silver Layer/`, and loads them into MySQL.
4. **Build Gold dimensions and facts** with [`4. gold.ipynb`](./4.%20gold.ipynb). It writes dimension and fact CSVs to `Gold Layer/` and loads the Gold star schema into MySQL.

Run commands from the ETL project folder unless otherwise noted. The extraction notebook uses a relative `raw_pubg_data` path.

## Requirements

Use Python 3.9 or newer. Install the packages used by the notebooks:

```powershell
python -m pip install requests python-dotenv pandas numpy sqlalchemy pymysql
```

Run the notebooks with the same Python environment that has these packages installed.

## Configuration

Create or update the `.env` file in the ETL project folder. Do not commit this file; it is excluded by `.gitignore`.

```dotenv
PUBG_API_KEY=your_pubg_api_key
DB_USER=your_mysql_username
DB_PASSWORD=your_mysql_password
DB_HOST=localhost
DB_PORT=3306
DB_NAME=pubg_silver
# Optional; defaults to pubg_gold
GOLD_DB_NAME=pubg_gold
```

`PUBG_API_KEY` is required by the extraction notebook. The Silver and Gold loaders use `DB_USER`, `DB_PASSWORD`, `DB_HOST`, and `DB_PORT`. `DB_NAME` selects the Silver database and defaults to `pubg_silver`; `GOLD_DB_NAME` selects the Gold database and defaults to `pubg_gold`.

## Run the ETL

### 1. Extract raw JSON

Open `1. load.ipynb` and run its cells from the ETL project folder. The notebook currently uses the `steam` shard and requests up to five sample matches. Change `SHARD` or the `extract_matches(limit=5)` call in the notebook if needed.

Raw files are written to `raw_pubg_data/`:

- `match_<match_id>.json` — match attributes and included participants, rosters, and asset metadata.
- `telemetry_<match_id>.json` — telemetry events downloaded from the match asset URL when one is available.

This step requires network access and a valid PUBG API key.

### 2. Create the participant CSV

From the ETL project folder, run:

```powershell
python convert_pubg_matches.py
```

The script reads `raw_pubg_data/match_*.json` and writes `pubg_participants.csv` in the project root. It creates one row per participant, with match attributes, flattened player statistics, and roster/team fields. Telemetry JSON is not included in this CSV, and this repository does not include a telemetry-to-CSV converter.

To load the CSV into pandas:

```python
import pandas as pd

df = pd.read_csv("pubg_participants.csv")
```

### 3. Inspect the Bronze inputs

Run `2. bronze.ipynb` to load `pubg_participants.csv` into `df` and inspect the extracted participant data.

### 4. Create the Silver MySQL schema

The Silver notebook contains `CREATE TABLE` statements in a Python triple-quoted string. That cell only defines/displays the SQL; it does not execute it. Run the statements in a MySQL client first, using the `pubg_silver` database.

The schema defines:

- `silver_matches`: one row per match, with `match_id` as the primary key.
- `silver_rosters`: one row per roster, with `roster_id` as the primary key and a foreign key to `silver_matches`.
- `silver_participants`: one row per participant, with `participant_id` as the primary key and foreign keys to `silver_matches` and `silver_rosters`.

### 5. Transform and load Silver tables

Run `3. silver.ipynb` from the top so it reads the CSV, rebuilds the three Silver DataFrames, and then runs the MySQL load cell. The loader appends only rows whose primary keys are not already present, in parent-to-child order: matches, rosters, then participants. Existing rows are left unchanged, so rerunning after a partial or complete load is safe.

The DataFrame column names must match the MySQL table columns. Match duration and participant survival time are kept in seconds. UTC timestamps are converted to timezone-naive UTC values for MySQL `DATETIME` columns.

The load uses `if_exists="append"`; it does not update existing rows or migrate table schemas. The loader checks the existing primary keys before appending.

### 6. Build and save Gold tables

Run `4. gold.ipynb` from the project folder. Its CSV-based cells build player, map, game-mode, and date dimensions, merge their surrogate keys into the fact DataFrame, and write CSVs to `Gold Layer/`.

The Gold SQL loader reads `silver_matches` and `silver_participants` from the database named by `DB_NAME`. It creates `GOLD_DB_NAME` and its Gold tables if needed, then appends missing dimension and fact rows. The MySQL user must have permission to create the Gold database and tables.

## Troubleshooting

- **Missing `PUBG_API_KEY`**: Add it to the project-root `.env`, then rerun the extraction setup cell.
- **Unknown column during `to_sql`**: Compare the DataFrame columns with the actual table using `SHOW CREATE TABLE silver_matches;` (and the other Silver tables if needed). `CREATE TABLE IF NOT EXISTS` does not alter a table that already exists. Migrate or recreate an outdated schema only after confirming that existing data can be discarded or backed up.
- **Duplicate primary key during load**: The loader skips keys already in the tables. If a duplicate still occurs, check for duplicate keys inside the transformed DataFrame or another process loading the same rows concurrently.
- **Database connection failure**: Confirm MySQL is running, the database exists, and the `DB_*` values in `.env` are correct.
- **CSV not found in a notebook**: Set the notebook working directory to the ETL project folder. The participant converter locates its input and output relative to its script file.
- **Gold load fails**: Verify the Silver tables exist in `DB_NAME`, and that the configured MySQL account can create and write to `GOLD_DB_NAME`.

## Data and credentials

Keep API keys and database credentials in the local `.env` file, not in notebooks or source code. If a credential has been exposed, rotate it and update `.env`.
