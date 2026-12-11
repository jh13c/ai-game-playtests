"""Replay one scheduled packet in a fresh Codex session using the study's browser adapter."""

import argparse
import hashlib
import json
import shutil
import subprocess
import zipfile
from pathlib import Path


HERE = Path(__file__).resolve().parent
AI = HERE.parent
BOARD_TOOLS = ("screen", "click", "drag", "key", "scroll")


def load_packet(path, fingerprints):
    with zipfile.ZipFile(path) as archive:
        game = archive.read("PLAY.html")
        prompt = archive.read("PROMPT.txt")
    for data, key in [(path.read_bytes(), "packet_sha256"), (game, "game_sha256"), (prompt, "prompt_sha256")]:
        if hashlib.sha256(data).hexdigest() != fingerprints[key]:
            raise ValueError(f"{path.name}: {key} does not match the formal study")
    return game, prompt


def main():
    manifest = json.loads((AI / "Formal study manifest.json").read_text(encoding="utf-8"))
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trial", choices=sorted(manifest["schedule"]))
    parser.add_argument("output", type=Path, help="A new directory for this replay")
    args = parser.parse_args()
    codex, node = shutil.which("codex"), shutil.which("node")
    if not codex or not node:
        parser.error("Install Codex CLI and Node.js and put both executables on PATH.")
    packet = AI / "packets" / manifest["schedule"][args.trial]
    game, prompt = load_packet(packet, manifest["packet_fingerprints"][packet.stem])
    output = args.output.resolve()
    if output.exists():
        parser.error(f"Choose a new output directory. {output} already exists.")
    output.mkdir(parents=True)
    inputs = output / "packet"
    inputs.mkdir()
    (inputs / "PLAY.html").write_bytes(game)
    (inputs / "PROMPT.txt").write_bytes(prompt)
    evidence = output / "record"
    evidence.mkdir()

    # Mirror the formal sessions: only the one-game board adapter supplies observations and inputs.
    command = [codex, "exec", "--ephemeral", "--skip-git-repo-check", "--ignore-user-config",
               "--ignore-rules", "--sandbox", "read-only", "-m", manifest["model"], "--json",
               "--color", "never", "--output-last-message", str(output / "response.txt")]
    for feature in ("apps", "browser_use", "computer_use", "multi_agent", "memories", "shell_tool",
                    "unified_exec", "view_image"):
        command.extend(["--disable", feature])
    config = {
        "web_search": "disabled",
        "approvals_reviewer": "auto_review",
        "mcp_servers.board.command": node,
        "mcp_servers.board.args": [str(HERE / "board.cjs"), str(inputs), str(evidence)],
        "mcp_servers.board.startup_timeout_sec": 45,
        "mcp_servers.board.tool_timeout_sec": 60,
        "mcp_servers.board.required": True,
    }
    for name in BOARD_TOOLS:
        config[f"mcp_servers.board.tools.{name}.approval_mode"] = "approve"
    for key, value in config.items():
        command.extend(["-c", f"{key}={json.dumps(value)}"])
    print(f"Starting {args.trial} in a fresh session. Output: {output}", flush=True)
    subprocess.run(command + ["-"], cwd=inputs, input=prompt, stdout=subprocess.DEVNULL,
                   check=True, timeout=620)


if __name__ == "__main__":
    main()
