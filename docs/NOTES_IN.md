# Notes in, canon out

**Story → Notes** in the Workbench. Drop any text, Markdown or PDF into the game's `notes_in\_drop` folder and press
**Take in what's in the drop folder** — or drag files onto `notes_in.bat`, or paste a note on the page.

- A PDF is read by its text layer; a page with none is read by OCR, offline (run `get_ocr.bat` once to install it).
- An exported chat is split into **your words** and **the assistant's words** by its markers (`User prompt:` / `Response:`,
  `You said:` / `ChatGPT said:` and the like). A plain note is all yours.
- Every proper name and coined term is checked against the game's canon files and claims register:
  **already canon · new · may contradict** (with the line it may contradict — the check is a hint, not a verdict).
- Each passage gets three presses:
  - **Canon** — a line in the rulings book with its source and date (the note's title), its names in the claims register;
  - **Later game** — two lines in the game's seeds file;
  - **Not used** — kept, marked.
- **Your own words go to canon in one press. An assistant's words are marked and need a second look** — and an assistant
  never presses an assistant's words to canon.
- An assistant may sort for you only while **Don't wait for me** is on (Settings), signed; **Take back** undoes any press
  (a ruling stays in the book, which is never edited — retire it there).

Where things go is the game adapter's: `notes_canon_files()`, `claims_files()`, `claims_out_file()`, `seeds_file()`.
Connector: `notes.list`, `notes.show`, `notes.take_in`, `notes.press`, `notes.undo`. Code: `forge/suite/notes_in.py`.
