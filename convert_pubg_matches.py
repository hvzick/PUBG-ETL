import csv
import json
from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parent
DATA_DIR = ROOT_DIR / "raw_pubg_data"
OUTPUT_FILE = ROOT_DIR / "pubg_participants.csv"


def flatten(values: dict, prefix: str) -> dict:
    return {f"{prefix}{key}": value for key, value in values.items()}


def participant_rows(match_path: Path) -> list[dict]:
    with match_path.open(encoding="utf-8") as file:
        match_json = json.load(file)

    match = match_json.get("data", {})
    match_attributes = match.get("attributes", {})
    included = match_json.get("included", [])

    rosters = {}
    for item in included:
        if item.get("type") != "roster":
            continue

        attributes = item.get("attributes", {})
        roster_stats = attributes.get("stats") or {}
        roster = {
            "roster_id": item.get("id"),
            "roster_rank": roster_stats.get("rank"),
            "team_id": roster_stats.get("teamId"),
            "roster_won": attributes.get("won"),
        }
        participants = item.get("relationships", {}).get("participants", {}).get("data", [])
        for participant in participants:
            rosters[participant.get("id")] = roster

    rows = []
    for item in included:
        if item.get("type") != "participant":
            continue

        attributes = item.get("attributes", {})
        stats = attributes.get("stats") or {}
        rows.append(
            {
                "match_id": match.get("id"),
                **flatten(match_attributes, "match_"),
                "participant_id": item.get("id"),
                **flatten(stats, "player_"),
                **rosters.get(item.get("id"), {}),
            }
        )

    return rows


def main() -> None:
    match_files = sorted(DATA_DIR.glob("match_*.json"))
    if not match_files:
        raise FileNotFoundError(f"No match_*.json files found in {DATA_DIR}")

    rows = []
    for match_file in match_files:
        rows.extend(participant_rows(match_file))

    if not rows:
        raise ValueError(f"No participant records found in {DATA_DIR}")

    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = list(dict.fromkeys(key for row in rows for key in row))
    with OUTPUT_FILE.open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    print(f"Wrote {len(rows)} participant rows from {len(match_files)} matches to {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
