"""Verify the distributed games, prompts, and public gameplay transcripts against the formal records."""

import hashlib
import json
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
AI = ROOT / "evaluation" / "ai"


def check(ok, message):
    if not ok:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def main():
    manifest = read_json(AI / "Formal study manifest.json")
    with zipfile.ZipFile(ROOT / "evaluation/human/Human_Playtest.zip") as human:
        for name, expected in manifest["packet_fingerprints"].items():
            slug, letter = name.rsplit("-", 1)
            game = slug.replace("-", " ")
            condition = "original" if manifest["original_letters"][game] == letter else "modified"
            html = (ROOT / "games" / slug / (condition + ".html")).read_bytes()
            prompt = (AI / "prompts" / (name + ".txt")).read_bytes()
            packet = AI / "packets" / (name + ".zip")
            check(digest(html) == expected["game_sha256"], f"{name}: game hash")
            check(digest(prompt) == expected["prompt_sha256"], f"{name}: prompt hash")
            check(digest(packet.read_bytes()) == expected["packet_sha256"], f"{name}: packet hash")
            check(html == human.read("games/" + name + ".html"), f"{name}: human build differs")
            with zipfile.ZipFile(packet) as archive:
                check(html == archive.read("PLAY.html") and prompt == archive.read("PROMPT.txt"),
                      f"{name}: AI packet contents differ")

    recorded = set()
    for entry in [*manifest["scored_sessions"].values(), *manifest["other_attempts"]]:
        path = (AI / entry["transcript"]).parent
        check(path not in recorded, f"Repeated attempt in manifest: {path}")
        recorded.add(path)
    found = {p.parent for p in (AI / "trials").glob("*/*/conversation.jsonl")}
    check(recorded == found, "Transcript inventory differs from the formal manifest")
    image_count = 0
    for path in sorted(recorded):
        session = read_json(path / "session.json")
        check(session["phase"] == "formal" and (path / "transcript.html").is_file(), str(path))
        messages = [json.loads(line) for line in (path / "conversation.jsonl").read_text(encoding="utf-8").splitlines()]
        prompt = (AI / "prompts" / (Path(session["packet"]).stem + ".txt")).read_text(encoding="utf-8")
        check(messages[0]["role"] == "user" and messages[0]["text"].strip() == prompt.strip(),
              f"{path}: opening prompt mismatch")
        answer = messages[-1]
        check(answer["role"] == "assistant", f"{path}: missing final answer")
        final = answer["text"].strip().removeprefix("```json").removesuffix("```").strip()
        check(json.loads(final) == read_json(path / "response.json"), f"{path}: final response mismatch")
        files = set()
        for message in messages:
            check(message["role"] in {"user", "assistant", "tool"}, f"{path}: unexpected transcript role")
            for item in message.get("content", []):
                if item["type"] == "image":
                    frame = path / item["file"]
                    check(digest(frame.read_bytes()) == item["sha256"], f"{frame}: image hash")
                    files.add(frame)
        check(files == set((path / "frames").iterdir()), f"{path}: screenshot inventory differs")
        image_count += len(files)
    print(f"Verified {len(manifest['packet_fingerprints'])} game/prompt pairs, {len(found)} experimental "
          f"conversations and {image_count:,} gameplay images.")


if __name__ == "__main__":
    main()
