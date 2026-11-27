# lecture-study

side project. upload lecture pdfs, get flashcards / quizzes out of them so i dont have to make them by hand before exams. uses claude haiku for the ai bits (cheapest one) with a monthly cap so it cant eat my credit.

still wip, see todo at the bottom

## stack

- backend: fastapi + sqlalchemy + alembic, sqlite for now. python 3.12
- frontend: vite + react + ts + tailwind, tanstack query
- pdf stuff: pdfplumber for text, pypdfium2 for rendering the slides to png

## setup

need python 3.12 (`brew install python@3.12`) and node 22

```bash
cd backend
/opt/homebrew/bin/python3.12 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
cp .env.example .env
cd ../frontend
npm install
```

api key goes in `backend/.env` as `ANTHROPIC_API_KEY=...` (dont commit it, its gitignored). app runs fine without one, the ai stuff just wont work. i keep a small prepaid balance on the console with auto reload off

## running it

two terminals:

```bash
cd backend
.venv/bin/uvicorn app.main:app --reload --port 8000
```

```bash
cd frontend
npm run dev
```

then open http://localhost:5173 (vite proxies /api to the backend). or in vscode run the `Dev: start all` task

migrations run on startup. db is `backend/data/app.db`, uploads go in `backend/data/uploads/`. `rm -rf backend/data` wipes everything

## env vars

all optional, in `backend/.env`

- `ANTHROPIC_API_KEY` - unset by default
- `ANTHROPIC_MODEL` - `claude-haiku-5-5`
- `APP_MONTHLY_BUDGET_USD` - 5.0, hard cap per month
- `USER_MONTHLY_BUDGET_USD` - 0.25 (only matters once theres logins)
- `DATABASE_URL`, `UPLOADS_DIR` - default to backend/data
- `CORS_ORIGINS`, `LOG_LEVEL`

## uploading lectures

open a subject and upload a pdf. max 25mb / 150 pages. uploading the same file again just opens the one you already have (stays in whatever subject it was first in).

it pulls the text out of every slide (headings, bullets, tables) and renders each slide to a png in the background, theres a progress bar. slides that are mostly screenshots/diagrams get flagged "needs image reading" since theres barely any text to pull out

## reading the image slides

on a lecture page you click read. it shows a cost estimate first and you confirm it before anything gets sent. it only reads the flagged slides. the ui reads all the flagged ones (the api can do specific slides but theres no button for that yet).

readings are cached per lecture file + slide number, so reading twice or re-uploading the same pdf costs nothing (changing the prompt or model means reading again). "process again" re-extracts the text and brings the readings back for free.

## making cards and quizzes

on a lecture page theres a generate panel with three things: cards, quiz and summary. pick one, it shows an estimate first, you confirm, and it runs in the background. cards and quiz you can set how many (cards can be q&a, cloze or mixed)

cards dont go straight into study, they land as drafts in a deck (pick one from the subject or make a new one). go to the deck page and approve them there. keys: j/k to move down/up, a to approve, r to reject, e to edit. quiz questions get saved as a quiz, you find it in the list on the quiz page

every card cites the slides it came from. anything marked "weak" means claudes answer wasnt clearly in the cited slides, so check those before approving. stuff with bad citations or broken cloze gets dropped automatically

running the same thing again is free, its cached per lecture file + settings, and it adds nothing new (duplicates get skipped). changing the count or the prompt/model means it actually runs again

cost: cards + quiz + summary for one lecture came to about 1.5-2 cents when i tried it (both test lectures together were around 3.5 cents)

## studying

approved cards go into study. the study page lets you pick a deck (or all of them) and goes through whats due today, then new cards. new cards are capped per day (20 by default, change it in settings). space flips the card, 0-5 rates it (0-2 = forgot, 3 hard, 4 good, 5 easy), u undoes the last rating. each rating button shows when youll see the card next. its plain sm-2, no ai involved

the dashboard shows whats due, a streak, the last 2 weeks of reviews and the decks/quizzes. the deck page shows when each approved card is due

## asking questions

the assistant page is a chat about your lectures. start a new chat and pick what it searches: all your lectures, one subject or a single lecture. it answers from your slides and puts a little S3 style link after each claim that jumps to that slide. if the lectures dont cover something it says so, and anything it adds from its own knowledge is marked as general knowledge. a question costs well under a tenth of a cent

## usage and costs

the usage page shows what ive spent this month and per day. theres a monthly cap (`APP_MONTHLY_BUDGET_USD`, 5 by default). if a read would go over it, it gets blocked before the call, not after. the check uses a worst-case estimate, so a read can get blocked a bit before you actually hit the cap.

## tests

```bash
cd backend
.venv/bin/pytest -q
.venv/bin/ruff check app tests migrations
```

```bash
cd frontend
npm test
npm run typecheck
npm run lint
npm run build
```

some tests run on two of my actual lecture pdfs. those arent in the repo (not mine to share), drop them in `backend/tests/fixtures/private/` and run `.venv/bin/pytest -m real_pdf -v`. they skip if the files arent there

`LECTURE_STUDY_LIVE=1 .venv/bin/pytest -m live` runs the tests that call the real api. needs the key in `backend/.env`, skips without it. it spends a tiny bit of real credit, under a cent. never runs by default, and without `LECTURE_STUDY_LIVE=1` they skip even if you pass `-m live` or some other `-m`. `LECTURE_STUDY_LIVE=1 .venv/bin/pytest -m "live and real_pdf"` reads two slides of the linear regression lecture end to end.

`LECTURE_STUDY_LIVE=1 .venv/bin/pytest -m live tests/test_generation_live.py -s` runs cards + quiz generation on 3 made up slides through the real api and prints the tokens, cost and what survived the checks. costs about a cent

api docs at http://127.0.0.1:8000/docs when the backend is up

## todo

- [x] basic app, subjects
- [x] pdf upload + processing
- [x] claude integration, usage tracking, reading the image slides
- [x] flashcards, cloze cards, quizzes
- [x] spaced repetition (sm-2) + study sessions
- [x] assistant that answers questions from the slides
- [ ] anki export, cleanup
- [ ] deploy it somewhere w/ logins + postgres
