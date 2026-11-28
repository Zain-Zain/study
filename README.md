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
- online only: `AUTH_MODE` (`local` default, `password` for logins), `SIGNUP_CODE`, `STATIC_DIR`, `R2_BUCKET`, `R2_ENDPOINT`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`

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

## putting it online

runs on cloudflare containers (one container running the backend + the built frontend), neon for postgres, r2 for the lecture files. a tiny worker in `deploy/` just forwards every request to the container. steps in order:

1. get the cloudflare workers paid plan ($5/mo). containers need it. the domain (`zainsajid.dev`) has to already be on cloudflare, because `study.zainsajid.dev` is set up as a custom domain in `deploy/wrangler.jsonc`
2. make a project on neon.tech. on the project dashboard hit "connect" and copy the connection string (`postgresql://user:pass@host/db?sslmode=require`). thats your `DATABASE_URL`, paste it as is, the app rewrites it to the right driver itself
3. cloudflare dashboard -> R2 -> create bucket (any name, e.g. `lecture-study`). then R2 overview -> "manage API tokens" -> create API token with "object read & write" on that bucket. copy the access key id + secret access key (only shown once). the endpoint is `https://<account id>.r2.cloudflarestorage.com`, account id is on the right of the R2 overview page
4. make a cloudflare API token: my profile -> API tokens -> create token -> use the "edit cloudflare workers" template and add these permissions: Account → Cloudchamber: Edit (if the template doesn't have it), plus Zone → Workers Routes: Edit and Zone → DNS: Edit for zainsajid.dev (needed to set up the `study.zainsajid.dev` custom domain; set zone resources to include zainsajid.dev). then in the github repo go to settings -> secrets and variables -> actions and add `CLOUDFLARE_API_TOKEN` (that token) and `CLOUDFLARE_ACCOUNT_ID` (same account id as above)
5. the workflow file has to be on the default branch (main) before the "run workflow" button shows up, so merge the deploy branch into main first. then on github go to the actions tab -> deploy -> run workflow. it builds the docker image and deploys, first time takes a few minutes. i havent got docker locally so this is how it gets built
6. set the worker secrets, from the `deploy/` folder (do `npm install` there once, and `npx wrangler login` the first time):

```bash
cd deploy
npx wrangler secret put ANTHROPIC_API_KEY
npx wrangler secret put DATABASE_URL
npx wrangler secret put SIGNUP_CODE
npx wrangler secret put R2_BUCKET
npx wrangler secret put R2_ENDPOINT
npx wrangler secret put R2_ACCESS_KEY_ID
npx wrangler secret put R2_SECRET_ACCESS_KEY
```

each one prompts for the value. `ANTHROPIC_API_KEY` is the only one you can skip (the ai stuff just stays off). `SIGNUP_CODE` is the invite code, anyone who has it can sign up and spend my anthropic credit, so pick something random, at least 16 characters, and only give it to people i trust. if neon's connect dialog gives you the `-pooler` host thats fine, it works as is.

optional, same way (the defaults are $5/month for the whole app, $0.25/month per user and 300 ai calls an hour):

```bash
npx wrangler secret put APP_MONTHLY_BUDGET_USD
npx wrangler secret put USER_MONTHLY_BUDGET_USD
npx wrangler secret put AI_HOURLY_CALL_LIMIT
```

 the container reads these when it starts, so if it was already running, hit the deploy workflow again (or wait out the 30 min sleep)

7. open https://study.zainsajid.dev, sign up with the invite code. the first load is slow (cold start, the container has to boot and run the migrations)

things to know: theres only ever one container (`max_instances: 1`), it sleeps after 30 min of nothing, and its disk is wiped when it does. the db is on neon and the lecture files get copied to r2 and pulled back when needed, so nothing is lost. the login rate limit is kept in memory so it resets on a restart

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
- [x] deploy it somewhere w/ logins + postgres (study.zainsajid.dev)
