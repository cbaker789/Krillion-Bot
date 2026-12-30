# Krillion party bots


# COMMAND s

cd "/Users/calvinbaker/Krillion Bot/Krillion-Bot"
.venv/bin/python krillion_bot.py --assist --auto-question

A Python browser bot for [Krillion Puffer Party](https://krillion.io/party). It prepares uncommon answers, waits for your puffer, types through the normal answer field, and submits automatically. Rejected and repeated answers are skipped on the next attempt. It never submits the same candidate twice during a category.

Krillion decides validity and rarity on its server. **This bot aims for rare answers; it cannot guarantee maximum points or extra hearts.** AI candidates and the sample answer bank are not a verified answer key. An answer another player used may be tried once before the server rejects it.

## Install

Python 3.10 or newer:

```bash
cd "$HOME/Krillion Bot/Krillion-Bot"
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m playwright install chromium
```

For automatic answer generation, install [Ollama](https://ollama.com/download), open it, and download a model:

```bash
ollama pull qwen3:8b
```

Ollama runs locally and needs no API key. The default [Qwen3 8B model](https://ollama.com/library/qwen3:8b) is a 5.2 GB download and needs additional memory to run. You can select a different installed model with `--model`. Generation disables thinking output and requests structured JSON using [Ollama's generate API](https://docs.ollama.com/api/generate). Assist mode automatically warms the model while you join, keeps it loaded for 15 minutes after use, and displays each complete suggestion as it arrives. Saved answers appear immediately. For a separate manual warm-up, run:

```bash
ollama run qwen3:8b "Return only a JSON array containing three uncommon building materials."
```

## Play in your usual browser

Assist mode opens a floating feed over the game and mirrors it in Terminal. It shows the complete detected question and up to 30 numbered answers, starting with those Ollama estimates other players are least likely to use. Saved suggestions appear first. Each new batch appends in estimated rarity order without moving existing answers. Scroll up for earlier questions. The feed aims for at least 25 distinct answers. It requests up to four batches and stops after two consecutive batches add nothing. Fixed lists and dictionary matches can be shorter. Some categories have fewer valid options. Krillion decides the actual scores.

Scroll for more answers or resize the window. Closing the floating feed stops automatic scanning. Country letter prompts use the bundled English names in `countries.txt`. Matching saved examples appear immediately for supported letter constraints. Add `--terminal-only` to hide the floating feed. With `--bank-only`, the feed uses the saved ordering.

If verification blocks the automated window, run this from the project folder.

```bash
.venv/bin/python krillion_bot.py --assist
```

Choose Quick Play yourself, complete any verification, and type each category in Terminal. Enter your chosen answer in the game manually. A blank line exits. This mode opens the lobby in your default browser and never reads or controls the page.

### Automatic question entry on macOS

```bash
cd "$HOME/Krillion Bot/Krillion-Bot"
.venv/bin/python krillion_bot.py --assist --auto-question
```

Join a game in Safari or Chrome. Keep the Puffer Party tab selected and its window unminimized. No Terminal focus or corner selection is needed. If prompted, grant Screen Recording access to the app running Python and restart it. Press Ctrl+C to stop.

The reader captures the frontmost matching Puffer Party browser window, including its browser controls, and processes it locally with Apple Vision. Temporary images are removed after reading. It looks for stable prompts beginning with Name, What, Which, Give or List. Only detected prompts go to the configured Ollama endpoint (local by default). Use `--bank-only` to disable generation. Scanning continues during generation. A newly detected question stops updates from the previous one. Enter answers yourself.

## Run with Playwright

```bash
cd "$HOME/Krillion Bot/Krillion-Bot"
source .venv/bin/activate
python krillion_bot.py --name Calvin
```

By default the bot enters your name and clicks **Quick Play** once for an unrated public game. To join a specific party, add `--room ABCD` with its current code. Add `--manual-join` to choose the game yourself.

Complete any verification in the browser. Cloudflare may reject Playwright sessions even with manual verification. The bot waits for game controls. Ready up when prompted and keep the terminal open. Stop with Ctrl+C. Only run one copy per browser profile (`.browser-profile/` by default).

Generation starts as soon as a category appears, including during other players' turns. A cold or slow model may miss a short turn. It generates up to 30 candidates per distinct question per run, ordered by estimated rarity. Prepared candidates are reused when that question returns.

You can customize `answers.json`: map the exact question to an array of answers, best first. Matching ignores capitalization and repeated whitespace. Bank answers have priority over generated candidates. The included categories are examples, not comprehensive coverage or guaranteed highest-tier answers.

To use only your bank, without Ollama:

```bash
python krillion_bot.py --bank-only
```

The bot waits when it has no remaining candidates. It logs submissions as processed when the game clears the input or passes the puffer; this does not itself prove that an answer earned points. An unresolved submission pauses further attempts until the UI resolves it. Site UI changes may require updating `READ_UI` and the answer/join locators in `krillion_bot.py`.

## Verification

```bash
python -m unittest discover -s tests -v
```

Tests use a local browser fixture, including turn gating, rejection recovery, candidate deduplication, and a simulated Ollama response. They do not join a live room or establish live scores.
