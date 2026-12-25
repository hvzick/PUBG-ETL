import csv
import json
from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parent
DATA_DIR = ROOT_DIR / "raw_pubg_data"
OUTPUT_FILE = ROOT_DIR / "pubg_telemetry.csv"
FIXED_COLUMNS = ("match_id", "event_index", "_T", "_D")


def flatten_event(value: dict, prefix: str = "") -> dict:
    flattened = {}
    for key, child in value.items():
        column = f"{prefix}.{key}" if prefix else str(key)
        if isinstance(child, dict):
            if child:
                flattened.update(flatten_event(child, column))
            else:
                flattened[column] = "{}"
        elif isinstance(child, list):
            flattened[column] = json.dumps(child, ensure_ascii=False)
        else:
            flattened[column] = child
    return flattened


def load_events(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as file:
        events = json.load(file)

    if not isinstance(events, list):
        raise ValueError(f"Expected a JSON array of events in {path}")
    if any(not isinstance(event, dict) for event in events):
        raise ValueError(f"Expected every telemetry event to be an object in {path}")
    return events


def telemetry_columns(paths: list[Path]) -> list[str]:
    columns = set(FIXED_COLUMNS)
    for path in paths:
        for event in load_events(path):
            columns.update(flatten_event(event))

    remaining_columns = sorted(columns.difference(FIXED_COLUMNS))
    return [*FIXED_COLUMNS, *remaining_columns]


def convert_telemetry_to_csv() -> Path:
    telemetry_files = sorted(DATA_DIR.glob("telemetry_*.json"))
    if not telemetry_files:
        raise FileNotFoundError(f"No telemetry_*.json files found in {DATA_DIR}")

    fieldnames = telemetry_columns(telemetry_files)
    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)

    event_count = 0
    with OUTPUT_FILE.open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()

        for path in telemetry_files:
            match_id = path.stem.removeprefix("telemetry_")
            for event_index, event in enumerate(load_events(path)):
                row = {
                    "match_id": match_id,
                    "event_index": event_index,
                    **flatten_event(event),
                }
                writer.writerow(row)
                event_count += 1

    print(
        f"Wrote {event_count} telemetry events from {len(telemetry_files)} "
        f"matches to {OUTPUT_FILE}"
    )
    return OUTPUT_FILE


if __name__ == "__main__":
    convert_telemetry_to_csv()
