# PUBG Data ETL

A small ETL workflow that downloads PUBG match data, flattens match and participant records into a CSV, and prepares Silver tables for MySQL.

## Workflow

1. **Extract** match and telemetry JSON with [`1. load.ipynb`](./1.%20load.ipynb).
2. **Flatten** match metadata, participant statistics, and roster details into [`pubg_participants.csv`](./pubg_participants.csv) with [`convert_pubg_matches.py`](./convert_pubg_matches.py).
3. **Flatten** the event stream into [`pubg_telemetry.csv`](./pubg_telemetry.csv) with [`convert_pubg_telemetry.py`](./convert_pubg_telemetry.py).
4. **Inspect** the participant and telemetry CSVs in [`2. bronze.ipynb`](./2.%20bronze.ipynb). The notebook loads them into separate DataFrames; Bronze data stays in files and is not written to MySQL.
5. **Transform and load** normalized match, roster, and participant tables with [`3. silver.ipynb`](./3.%20silver.ipynb).
6. **Split and load** telemetry by event type into separate Silver MySQL tables using the final telemetry cell in `3. silver.ipynb`.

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
```

`PUBG_API_KEY` is required by the extraction notebook. The Silver notebook requires `DB_USER` and `DB_PASSWORD`; `DB_HOST`, `DB_PORT`, and `DB_NAME` default to `localhost`, `3306`, and `pubg_silver`.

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

The script reads `raw_pubg_data/match_*.json` and writes `pubg_participants.csv` in the project root. It creates one row per participant, with match attributes, flattened player statistics, and roster/team fields. Telemetry JSON is not included in this CSV.

To load the CSV into pandas:

```python
import pandas as pd

df = pd.read_csv("pubg_participants.csv")
```

### 3. Create the telemetry CSV

From the ETL project folder, run:

```powershell
python convert_pubg_telemetry.py
```

The script reads all `raw_pubg_data/telemetry_*.json` files and writes one combined `pubg_telemetry.csv` in the project root. Each row is one event and includes:

- `match_id` and `event_index` to identify the match and event order.
- `_T` for the event type and `_D` for its event timestamp.
- Other event fields, with nested object fields flattened into dot-separated column names. List values are stored as JSON text.

The telemetry schema varies by event type, so the combined CSV has many columns and most rows will have blank values in columns that do not apply to that event. The current data produces a roughly 94 MB CSV; it will grow as more matches are added.

Load a small set of columns for an initial look:

```python
telemetry_df = pd.read_csv(
    "pubg_telemetry.csv",
    usecols=["match_id", "event_index", "_T", "_D"],
)

telemetry_df.head()
```

To inspect a specific event type without loading the entire wide CSV into memory:

```python
for chunk in pd.read_csv("pubg_telemetry.csv", chunksize=50_000):
    positions = chunk[chunk["_T"] == "LogPlayerPosition"]
    if not positions.empty:
        display(positions.head())
        break
```

### 4. Inspect the Bronze inputs

Run `2. bronze.ipynb` to load `pubg_participants.csv` into `df`. For standalone telemetry exploration, use the telemetry CSV and chunked-read examples above; the Bronze notebook does not load telemetry.

### 5. Create the MySQL schema

The Silver notebook contains `CREATE TABLE` statements in a Python triple-quoted string. That cell only defines/displays the SQL; it does not execute it. Run the statements in a MySQL client first, using the `pubg_silver` database.

The schema defines:

- `silver_matches`: one row per match, with `match_id` as the primary key.
- `silver_rosters`: one row per roster, with `roster_id` as the primary key and a foreign key to `silver_matches`.
- `silver_participants`: one row per participant, with `participant_id` as the primary key and foreign keys to `silver_matches` and `silver_rosters`.

### 6. Transform and load Silver tables

Run `3. silver.ipynb` from the top so it reads the CSV, rebuilds the three Silver DataFrames, and then runs the MySQL load cell. The loader appends only rows whose primary keys are not already present, in parent-to-child order: matches, rosters, then participants. Existing rows are left unchanged, so rerunning after a partial or complete load is safe.

The DataFrame column names must match the MySQL table columns. Match duration and participant survival time are kept in seconds. UTC timestamps are converted to timezone-naive UTC values for MySQL `DATETIME` columns.

The load uses `if_exists="append"`; it does not update existing rows or migrate table schemas. The loader checks the existing primary keys before appending.

## Troubleshooting

- **Missing `PUBG_API_KEY`**: Add it to the project-root `.env`, then rerun the extraction setup cell.
- **Unknown column during `to_sql`**: Compare the DataFrame columns with the actual table using `SHOW CREATE TABLE silver_matches;` (and the other Silver tables if needed). `CREATE TABLE IF NOT EXISTS` does not alter a table that already exists. Migrate or recreate an outdated schema only after confirming that existing data can be discarded or backed up.
- **Duplicate primary key during load**: The loader skips keys already in the tables. If a duplicate still occurs, check for duplicate keys inside the transformed DataFrame or another process loading the same rows concurrently.
- **Database connection failure**: Confirm MySQL is running, the database exists, and the `DB_*` values in `.env` are correct.
- **CSV not found in a notebook**: Set the notebook working directory to the ETL project folder. The converter itself locates its input and output relative to its script file.
- **No telemetry CSV generated**: Confirm that `raw_pubg_data/` contains at least one `telemetry_*.json` file, then rerun `python convert_pubg_telemetry.py`.

## Data and credentials

Keep API keys and database credentials in the local `.env` file, not in notebooks or source code. If a credential has been exposed, rotate it and update `.env`.
