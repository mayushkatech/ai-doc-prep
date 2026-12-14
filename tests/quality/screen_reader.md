# Keyboard and screen-reader review

Use only the invented files in this folder. Keep this worksheet and your observations separate from any private documents. Record the words you actually hear, whether you can continue by keyboard, and any missed or duplicate announcements.

## Start the workspace

From the repository checkout with Python 3.12 or newer installed, run `python app.py --port 8787`. Open [the local workspace](http://127.0.0.1:8787/) and start Narrator, NVDA or your usual screen reader. Use Tab, Shift+Tab and Enter. For each file, activate **Choose a document**, then **Convert document**. Stop the local server with Ctrl+C when finished.

| Test environment | Observed value |
| --- | --- |
| Date and reviewer | |
| Application version and revision | |
| Operating system and browser version | |
| Screen reader and version | |

## Practice sequence

1. Open `practice/sources/practice-c.json`. Check that focus moves to **Conversion output**, the error and its location are announced and downloads are unavailable.
2. Open `practice/sources/practice-b.jsonl`. Listen for partial recovery and skipped line 2. Activate **Download AI-ready JSON** and confirm both the first and last records survived.
3. Open `practice/sources/practice-a.csv`. Listen for completion and the element count. Confirm that the earlier warning has cleared. Download the JSON and confirm the two references retain leading zeros and the first amount is negative.
4. Open `pages.txt`, choose **Elements** and activate **Show more**. Check that you land on section 41 and can read the newly displayed text in sequence.
5. Open `long.txt`, choose **Elements** and activate **Load full element**. Confirm that focus stays in the expanded result. Verify that the text ends with “End.” and that replacing the file clears this result.

| Case | Pass, fail or untested | What was announced and where focus moved |
| --- | --- | --- |
| JSON error | | |
| JSON Lines partial result and download | | |
| CSV completion and download | | |
| More elements | | |
| Full element and file replacement | | |

If you encounter a problem, record the last key pressed and what happened next. An empty row means the check is outstanding.
