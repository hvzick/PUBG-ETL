# PUBG ETL Data Engineering Project

## Project overview

This project demonstrates a Python ETL pipeline that ingests PUBG match data and moves it through a Medallion Architecture:

- **Bronze:** download raw match JSON and flatten participant, match, and roster attributes.
- **Silver:** normalize the data into relational match, roster, and participant tables in MySQL.
- **Gold:** generate star-schema dimensions and a player-match fact table, then load the Gold tables into MySQL.

The pipeline uses MySQL for persistence and CSV files as intermediate and export artifacts.

## Architecture and data flow

```mermaid
flowchart LR
    API["PUBG API"] --> LOAD["1. load.ipynb<br/>Download match JSON"]
    LOAD --> BRONZE["Bronze Layer/<br/>Raw JSON"]
    BRONZE --> CONVERT["convert_pubg_matches.py<br/>Flatten match and participant data"]
    CONVERT --> PARTICIPANTS["pubg_participants.csv"]
    PARTICIPANTS --> INSPECT["2. bronze.ipynb<br/>Inspect source DataFrame"]
    PARTICIPANTS --> SILVER["3. silver.ipynb<br/>Normalize and load"]
    SILVER --> SM["silver_matches"]
    SILVER --> SR["silver_rosters"]
    SILVER --> SP["silver_participants"]
    SILVER --> SILVERCSV["Silver Layer/*.csv"]
    SM --> GOLD["4. gold.ipynb<br/>Build dimensions and facts"]
    SP --> GOLD
    SILVERCSV --> GOLD
    GOLD --> DIMS["dim_players<br/>dim_maps<br/>dim_game_modes<br/>dim_date"]
    GOLD --> FACT["fact_player_matches"]
    GOLD --> GOLDCVS["Gold Layer/*.csv"]
```

The Silver tables are stored in the `pubg_silver` database. The Gold loader creates and writes the star schema in `pubg_gold` (or the database configured by `GOLD_DB_NAME`).

## Tech stack

- Python
- Pandas and NumPy
- SQLAlchemy and PyMySQL
- MySQL
- Requests
- Jupyter Notebooks

## Repository structure

| Path | Purpose |
|---|---|
| `1. load.ipynb` | Calls the PUBG API and saves downloaded JSON under `Bronze Layer/`. |
| `convert_pubg_matches.py` | Reads match JSON and creates one flattened participant row per participant in `pubg_participants.csv`. |
| `2. bronze.ipynb` | Loads and inspects `pubg_participants.csv` in a DataFrame. |
| `3. silver.ipynb` | Transforms the source DataFrame into match, roster, and participant DataFrames; loads Silver MySQL tables and exports CSVs. |
| `4. gold.ipynb` | Builds dimension and fact DataFrames, adds surrogate keys, loads Gold MySQL tables, and exports CSVs. |
| `requirements.txt` | Python dependencies for running the converter and notebooks. |
| `Bronze Layer/` | Local raw JSON output from the extraction notebook. |
| `Silver Layer/` | Local CSV exports: `silver_matches.csv`, `silver_rosters.csv`, and `silver_participants.csv`. |
| `Gold Layer/` | Local dimension and fact CSV exports from the Gold notebook. |
| `pubg_participants.csv` | Generated intermediate CSV consumed by the Bronze and Silver notebooks. |
| `.env` | Local API and database configuration; keep private and do not commit. |

Generated data folders and CSVs may be absent from a fresh clone; the pipeline creates them as it runs.

## Gold star schema

**Fact grain:** one row per player per match.

| Table | Key | Role |
|---|---|---|
| `fact_player_matches` | `fact_sk` primary key; dimension foreign keys | Player-match measures such as kills, assists, damage, placement, and survival time. |
| `dim_players` | `player_sk` | Player identifier and name. |
| `dim_maps` | `map_sk` | Map name. |
| `dim_game_modes` | `mode_sk` in MySQL; the CSV DataFrame uses `game_mode_sk` | Game mode and its match context. |
| `dim_date` | `date_sk` | Calendar attributes; `date_sk` is the integer `YYYYMMDD` date key. |

The fact table references the player, map, game-mode, and date dimensions. Silver uses primary and foreign keys to keep match, roster, and participant records normalized.

## Setup and execution

### 1. Clone and install

```powershell
git clone https://github.com/hvzick/PUBG-ETL.git
Set-Location PUBG-ETL
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Install and start MySQL separately. Use the same Python environment as the Jupyter kernel.

### 2. Configure credentials

Create a `.env` file in the project root:

```dotenv
PUBG_API_KEY=your_pubg_api_key
DB_USER=your_mysql_username
DB_PASSWORD=your_mysql_password
DB_HOST=localhost
DB_PORT=3306
DB_NAME=pubg_silver
GOLD_DB_NAME=pubg_gold
```

`PUBG_API_KEY` is used by the extraction notebook. The database loaders require `DB_USER` and `DB_PASSWORD`; `DB_HOST`, `DB_PORT`, `DB_NAME`, and `GOLD_DB_NAME` default to `localhost`, `3306`, `pubg_silver`, and `pubg_gold` respectively. The MySQL account needs permission to create the Gold database and tables.

### 3. Extract and flatten match data

1. Open `1. load.ipynb` from the project root and run its cells. It saves raw JSON under `Bronze Layer/`.
2. The converter reads `raw_pubg_data/match_*.json`, so make those match files available at that path before running it. The current extractor writes to `Bronze Layer/`; copy the downloaded match JSON before running the converter:

   ```powershell
   New-Item -ItemType Directory raw_pubg_data -Force | Out-Null
   Copy-Item "Bronze Layer\match_*.json" raw_pubg_data\
   ```
3. Run the converter:

   ```powershell
   python convert_pubg_matches.py
   ```

   It writes `pubg_participants.csv` in the project root.
4. Run `2. bronze.ipynb` to inspect the participant DataFrame.

### 4. Transform and load Silver

1. Run `3. silver.ipynb` from the project root to build the three Silver DataFrames and CSV exports.
2. The Silver schema cell contains SQL as a Python string; it displays the DDL but does not execute it. Run that DDL in MySQL to create `pubg_silver` and its tables before running the Silver loader cell.
3. The loader appends rows with new primary keys in parent-to-child order: matches, rosters, then participants. Existing rows are left unchanged. It does not migrate an existing table schema.

### 5. Build and load Gold

Run `4. gold.ipynb` from the project root after Silver CSVs and MySQL tables are available. The notebook builds the dimensions and fact DataFrame, creates the Gold database and tables if needed, appends rows that are not already loaded, and writes CSV exports under `Gold Layer/`.

## Engineering highlights and future improvements

- Normalizes match, roster, and participant data into separate Silver tables with relational keys.
- Generates surrogate keys for Gold dimensions and uses `YYYYMMDD` as the date key.
- Uses append-only loading with existing-key checks to support safe reruns and incremental data loads.
- Potential next steps: automate orchestration and retries, add data-quality checks and tests, and improve monitoring and load reporting.

## Security

Keep API and database credentials in the local `.env` file. Do not commit credentials or generated player data.
