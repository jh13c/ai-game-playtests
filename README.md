# Human and AI Playtests of Four Puzzle Games

Six people and an AI playtester evaluated one design change in each of four browser games. Each person played all eight builds. Each AI session played one build, with five independent sessions per build.

| Submission item | Files |
| --- | --- |
| Project report and editable source | [Report PDF](report/Chen_Jiahong_Bonus_Report.pdf) · [Quarto source](report/Chen_Jiahong_Bonus_Report.qmd) |
| Human ratings and play order | [48 scored rounds](data/human_scores.csv) · [Six original survey exports](data/raw/human) |
| AI ratings | [40 scored trials](data/ai_scores.csv) · [One interrupted attempt](data/ai_other_attempts.csv) |
| Experimental conversation logs | [Browse by game, version and trial](evaluation/ai/README.md) · [Exact evaluator prompts](evaluation/ai/prompts) |

## Game source and version key

Each HTML file contains the complete playable game, including its scripts, styles and assets. Download or clone the repository and open either file in Chrome or Edge. Each game's folder also contains the edited files in their upstream directory layout. The letters are the labels players saw during the experiment.

| Game | Original | Modified | Design change | Edited source |
| --- | --- | --- | --- | --- |
| Water Sort | [A](games/Water-Sort/original.html) | [B](games/Water-Sort/modified.html) | A curved stream in the liquid's color shows the path of each successful pour for 560 ms. | [Source](games/Water-Sort/modified-source) |
| Gem Match | [B](games/Gem-Match/original.html) | [A](games/Gem-Match/modified.html) | Six distinct symbols make the gem colors recognizable by shape. Both boards start with 20 moves. | [Source](games/Gem-Match/modified-source) |
| 2048 | [A](games/2048/original.html) | [B](games/2048/modified.html) | Tiles slide for 240 ms. Two merging tiles travel into the destination cell before the sum appears. | [Source](games/2048/modified-source) |
| Retroban | [B](games/Retroban/original.html) | [A](games/Retroban/modified.html) | Four on-screen arrows let players walk and push crates with a click or tap. | [Source](games/Retroban/modified-source) |

## Repeat the human playtest

1. Recruit six people other than the investigator who have never played either supplied version. Assign each an anonymous ID from H01 through H06. Give each person only their ID and the [human playtest ZIP](evaluation/human/Human_Playtest.zip).
2. Have the player extract the entire ZIP and open `START.html` in a fresh browser profile or private window. They select their ID and choose **Click to start** in each survey round. The assigned game opens in a new tab.
3. Start a four-minute timer at first interaction and stop at the earlier of the time limit or the game's endpoint. For Water Sort and Retroban, finish the opening level. For Gem Match, use the opening board's 20 moves. For 2048, stop at 20 moves or game end.
4. After each round, the player returns to the survey and selects three integers from 1 to 10 for engagement, functionality of controls and feedback, and willingness to continue. The worksheet sums them to a total out of 30. After eight rounds, the player downloads the CSV.

The survey applies the saved order for each ID. For each game, three people played the original first and three played the modification first. The two versions were consecutive. Game-block order varied by person. To regenerate the assignments, initialize Python's `random.Random(1611209)`. In the game order Water Sort, Gem Match, 2048, Retroban, call `sample` on the ascending participant IDs to choose three A-first IDs per game. Then, in ascending ID order, use the same generator to shuffle a fresh list of the four game blocks for each person. [Recorded assignments](evaluation/human/human_orders.json)

## Repeat the AI playtest

OpenAI Codex assisted with the game changes. The evaluators ran in separate, fresh Codex sessions using `gpt-6.2-astra` with default reasoning. Playwright controlled Google Chrome 159.0.8154.58. Each session used a clean 900 × 940 browser context, English (US), and the browser's default motion setting (`no-preference`). After an input the evaluator saw two early views followed by a full-size board image. Actual capture times appear in the transcripts. [Study manifest](evaluation/ai/Formal%20study%20manifest.json)

1. Follow T01 through T40 in the [session schedule](evaluation/ai/LLM_session_schedule.txt). For each slot, start a fresh evaluator chat and browser context. Give the evaluator only that [assigned ZIP](evaluation/ai/packets). Each ZIP contains the tested `PLAY.html` and its exact `PROMPT.txt`.
2. Submit the text of `PROMPT.txt` as the user message. It asks the model to play via visible controls, follow the same stopping rule as people, and score the same three categories. It also asks for a move and its visible result, functionality observations, and the stopping reason. The evaluator receives only its A/B letter.
3. Save the conversation, final JSON, model, browser and tool versions, and trial ID. Use a separate session for each repetition. If a technical problem requires a repeat, retain the affected attempt and record which attempt supplied the score.

For the same timed screenshot interface, use the included browser adapter and replay launcher. Install Node.js 20.9 or later, Google Chrome, and a signed-in Codex CLI with access to the study model. The launcher uses the formal prompt and writes the new session's inputs, final answer, and browser evidence to a new directory. Run these commands from the repository root.

```sh
npm install --prefix evaluation/ai/runner --no-package-lock
python3 evaluation/ai/runner/run_trial.py T01 replay/T01
```

Use the next scheduled ID and a new output directory for each additional run. The original trials used up to three independent sessions concurrently. Water Sort, Gem Match and 2048 generate new boards, so repeated sessions can produce different moves and ratings. The published conversations preserve the actual play. [Browser adapter and launcher](evaluation/ai/runner)

## Scores and analysis

In the human table, `first_version` gives the first A/B letter played for that game, `first_condition` gives its original/modified label, and `round` is the position in the participant's eight-round session. In the AI table, **Trial 1** through **Trial 5** count repetitions within a particular game and condition. `trial_id` is the schedule slot shared by its score, prompt and transcript. All tables use `continue_playing` for willingness to continue.

The scored AI data include T39, which reached the time limit during modified Retroban. A service interruption also affected T40's first original Gem Match attempt. The decision to repeat T40 was recorded before either response was available. Attempt 1 scored 25 and is retained separately. Attempt 2 scored 23 and supplies the fifth original Gem Match rating. [Interruption record](evaluation/ai/trials/T40/attempt-01/technical-note.json) · [Scored response](evaluation/ai/trials/T40/attempt-02/response.json)

From the repository root, Python 3.9 or later can verify the scores, play order, responses and screenshot hashes. Running the first script without `--check` regenerates the three score CSVs from the original records.

```sh
python3 scripts/score_tables.py --check
python3 scripts/check_evidence.py
```

The report computes group means separately for each game and version and pairs human scores by participant. Its Quarto source contains the recorded ratings and can be rendered with Quarto (Typst support), R, knitr and rmarkdown.

```sh
quarto render report/Chen_Jiahong_Bonus_Report.qmd
```

## Rebuild the games

Python 3.9 or later and Git can rebuild the eight HTML files from four pinned upstream revisions. Run the following commands from the repository root. The builder fetches each revision, applies the game's design patch to the modified copy, and packages both versions for offline play. Running the checksum command from the new build directory verifies all eight outputs.

```sh
python3 source/build_games.py --output rebuilt
cd rebuilt
shasum -a 256 -c ../source/SHA256SUMS.txt
```

The original game licenses are included in their respective folders. The packaging source includes the four design patches and the Clear Sans font license used by 2048. [Build script and patches](source) · [Water Sort upstream](https://github.com/mashukui/web-games/tree/b718ed3c2b92aea243023a7cd07668481584027f) · [Gem Match upstream](https://github.com/gamelabz/html5-game-match-3/tree/54013e77223fa7a2f426a1c08253382899630f0d) · [2048 upstream](https://github.com/Hanazar-Games/2048-Original/tree/d5623620faa81a7f11dc92fa1dca235a64e96063) · [Retroban upstream](https://github.com/607011/Retroban/tree/4769498c5a939304983255149391743d5e8b68db)
