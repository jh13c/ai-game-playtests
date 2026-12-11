"""Rebuild or check the submission CSVs using only the recorded playtests."""

import argparse
import csv
import io
import json
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
AI = ROOT / "evaluation" / "ai"
HUMAN = ROOT / "evaluation" / "human"
GAME_NAMES = {"water": "Water Sort", "gem": "Gem Match", "tiles": "2048", "retro": "Retroban"}
RATINGS = ["engagement", "functionality", "continue_playing"]
HUMAN_COLUMNS = [
    "participant_id", "game", "version", "condition", "first_version", "first_condition",
    "round", "order_in_game", *RATINGS, "total",
]
AI_COLUMNS = [
    "game", "version", "condition", "trial", "trial_id", "attempt", *RATINGS,
    "total", "stop_reason", "play_seconds", "transcript",
]


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def condition(game, letter, original):
    require(letter in ("A", "B"), f"Unknown version {letter!r} for {game}")
    return "Original" if original[game] == letter else "Modified"


def check_ratings(row, label):
    require(row["status"] == "played", f"{label}: missing gameplay")
    ratings = [int(row[key]) for key in RATINGS]
    require(all(1 <= value <= 10 for value in ratings), f"{label}: rating outside 1–10")
    require(sum(ratings) == int(row["total"]), f"{label}: total differs from ratings")


def human_scores(original):
    orders = read_json(HUMAN / "human_orders.json")
    people = {f"H{i:02d}" for i in range(1, 7)}
    require(set(orders) == people, "Expected the six anonymous assignments H01–H06")
    rows = [row for path in sorted((DATA / "raw" / "human").glob("*.csv")) for row in read_rows(path)]
    require({row["participant_id"] for row in rows} == people, "Unexpected participant IDs")
    rows.sort(key=lambda row: (row["participant_id"], int(row["round"])))
    result = []
    for person in sorted(people):
        rounds = [row for row in rows if row["participant_id"] == person]
        require([int(row["round"]) for row in rounds] == list(range(1, 9)), f"{person}: round sequence")
        schedule = [(GAME_NAMES[item["game"]], item["version"]) for item in orders[person]]
        require([(r["game"], r["version"]) for r in rounds] == schedule, f"{person}: assignment mismatch")
        for row in rounds:
            game, letter = row["game"], row["version"]
            order = [v for g, v in schedule if g == game]
            require(sorted(order) == ["A", "B"], f"{person}: missing or duplicate {game} version")
            require(order == list(row["version_order"]), f"{person}: recorded {game} order")
            require(int(row["order_in_game"]) == order.index(letter) + 1, f"{person}: within-game order")
            check_ratings(row, f"{person} {game} {letter}")
            result.append(dict(row, condition=condition(game, letter, original), first_version=order[0],
                               first_condition=condition(game, order[0], original)))
    firsts = Counter((r["game"], r["first_condition"]) for r in result if r["order_in_game"] == "1")
    require(all(firsts[g, c] == 3 for g in original for c in ("Original", "Modified")), "Human order imbalance")
    return result


def ai_scores(manifest):
    rows = sorted(read_rows(AI / "Trial ratings.csv"), key=lambda row: row["trial_id"])
    require([r["trial_id"] for r in rows] == [f"T{i:02d}" for i in range(1, 41)], "Expected T01 through T40")
    require(len({r["chat_id"] for r in rows}) == 40, "Scored trials must use distinct chats")
    counts = Counter()
    result = []
    for row in rows:
        trial, game, letter = row["trial_id"], row["game"], row["version"]
        recorded = manifest["scored_sessions"][trial]
        require(recorded["transcript"] == row["transcript"] and recorded["chat_id"] == row["chat_id"],
                f"{trial}: scored transcript or chat differs from manifest")
        require(recorded["packet"] == manifest["schedule"][trial] == f"{game.replace(' ', '-')}-{letter}.zip",
                f"{trial}: assigned packet differs")
        require(row["condition"] == condition(game, letter, manifest["original_letters"]), f"{trial}: version key")
        path = AI / row["transcript"]
        response = read_json(path.with_name("response.json"))
        session = read_json(path.with_name("session.json"))
        require(path.is_file() and session["phase"] == row["phase"] == "formal", f"{trial}: missing formal record")
        require(str(session["attempt"]) == row["attempt"], f"{trial}: attempt mismatch")
        for key in ("game", "version", "status", *RATINGS, "total", "stop_reason", "move_and_result", "functionality_notes"):
            require(str(response[key]) == row[key], f"{trial}: response differs in {key}")
        check_ratings(row, trial)
        counts[game, letter] += 1
        result.append(dict(row, trial=f"Trial {counts[game, letter]}", transcript=path.relative_to(ROOT).as_posix()))
    require(all(counts[g, v] == 5 for g in manifest["original_letters"] for v in "AB"), "Expected five trials per version")

    by_trial = {r["trial_id"]: r for r in result}
    other = []
    for record in manifest["other_attempts"]:
        trial = record["trial_id"]
        path = AI / record["transcript"]
        response = read_json(path.with_name("response.json"))
        session = read_json(path.with_name("session.json"))
        slot = by_trial[trial]
        require(path.is_file() and str(record["attempt"]) != slot["attempt"], f"{trial}: repeated scored attempt")
        require(response["game"] == slot["game"] and response["version"] == slot["version"], f"{trial}: retry packet")
        check_ratings(response, f"{trial} attempt {record['attempt']}")
        other.append(dict(response, trial=slot["trial"], trial_id=trial, attempt=record["attempt"],
                          condition=slot["condition"], play_seconds=session["play_seconds"],
                          transcript=path.relative_to(ROOT).as_posix(), exclusion_reason=record["reason"]))
    result.sort(key=lambda row: (row["game"], row["condition"] != "Original", row["trial_id"]))
    return result, other


def table(name, columns, rows, check):
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=columns, lineterminator="\n", extrasaction="ignore")
    writer.writeheader()
    writer.writerows(rows)
    expected = buffer.getvalue().encode("utf-8")
    path = DATA / name
    if check:
        require(path.read_bytes() == expected, f"{name} differs from the raw records")
    else:
        path.write_bytes(expected)
    print(f"{name}: {len(rows)} rows")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Compare the committed CSVs without rewriting them")
    args = parser.parse_args()
    manifest = read_json(AI / "Formal study manifest.json")
    human = human_scores(manifest["original_letters"])
    scored, other = ai_scores(manifest)
    table("human_scores.csv", HUMAN_COLUMNS, human, args.check)
    table("ai_scores.csv", AI_COLUMNS, scored, args.check)
    table("ai_other_attempts.csv", AI_COLUMNS + ["exclusion_reason"], other, args.check)


if __name__ == "__main__":
    main()
