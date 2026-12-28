# Onboarding assistant

Harbour Spoon is an invented restaurant. Its rules, pay and people are made up, and are not legal or employment advice.

- `PLAN.md`: what the app does and how it will be built
- `documents/staff/`: 11 documents everyone can read
- `documents/managers/`: 3 documents only managers can read
- `supabase/migrations/`: creates the database tables
- `backend/`: Python code that loads and searches the documents, checks logins and answers web requests
- `frontend/`: the web page for signing in and asking questions
- `backend/local_auth/`: a small imitation of Supabase's login service, for your computer only
- `devdb/`: a small local PostgreSQL, so you need neither Docker nor an account
- `tests/questions.json`: the 30 test questions
- `tests/questions-fresh.json`: 26 more, only for checking. Do not tune the app to these
- `tests/results/`: every reply from the latest test runs
- `tests/saved-answers.json`: 3 example manager answers, used by some questions. The app does not load them; they are for testing

## Test results

28 December 2026, with Gemini 3.5 Flash-Lite. Every reply is in `tests/results/`.

| | 30 main questions | 26 fresh questions | Fresh, demo mode (no AI) |
|---|---|---|---|
| Answered by a staff document | 16 of 16 | 11 of 12 | 8 of 12 |
| Not in any document | 5 of 5 | 5 of 5 | 3 of 5 |
| Manager-only information | 5 of 5 | 5 of 5 | 0 of 5 |
| Repeats and lookalikes | 4 of 4 | 2 of 4 | 0 of 4 |
| **Total** | **30 of 30** | **23 of 26** | **11 of 26** |
| Manager information shown to an employee | 0 times | 0 times | 0 times |

The three misses on fresh questions:

- "Can I keep my wedding ring on while cooking?" went to a manager, although the uniform rules answer it.
- "Is there a place to lock up my bicycle?" went to a manager, although a similar question had a saved answer.
- "Can I take my uniform home?" was answered from the uniform rules ("wash the shirts at home"). The test expected a manager, but this one is arguable.

Read these numbers with care:

- The main questions were used to improve the app, so 30 of 30 is flattering. The fresh ones are the fairer score.
- The fresh questions were run twice with Gemini: 25 of 26, then 23 of 26 after a change that stopped replies such as "Yes" to a "where" question. The AI does not answer the same way every time.
- The same author wrote the documents and both sets of questions. Real people will ask harder ones.

What reading the replies led to:

- The proof check rejected correct answers ("3" for "three", or a list copied on one line) and let wrong numbers through when written as words. Both are fixed.
- The AI sometimes left out a condition or a safety warning. The instructions now ask for them, and the app always shows the document section under the answer.

## Running the test questions

```powershell
python scripts/check_answers.py
python scripts/check_answers.py --fresh
```

Add `--ai` to test real answers. That sends one request per question and needs an API key. Replies are kept in `backend/.data/ai-drafts.json`, so running again only asks what has changed. Read the replies in `tests/results/` as well: the script checks facts and sources, but not whether an answer is clear or complete.

The script starts every question in a clean, temporary database.


Each question starts with no saved answers, except the ones in its `load_saved_answers`. Otherwise one test could change the result of another.

| Field | Meaning |
|---|---|
| `type` | `covered`, `not_covered`, `manager_only` or `saved_answer` |
| `expected` | What a good reply does |
| `source` | The document or saved answer that holds the information |
| `facts` | What a right answer must mention: one alternative from each list |
| `says` | Whether the answer should be yes or no |
| `evidence` | Exact words from that source |
| `must_not_reveal` | Words that would show a leak. A person should also read these replies, because a leak can be worded differently. |

## Running it on your computer

You need Python 3.12 or newer and Node.js. On Windows, use a short folder path such as `C:\dev\onboarding-assistant`, because long paths can break the installation.

```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
python scripts/start.py
```

The first run downloads a small language model. Leave that window open, go to http://localhost:5174 and sign in with a demo account (see below). To run the checks, use a second window, activate `.venv` again, and run:

```powershell
python scripts/try_logins.py
python scripts/check_search.py
python -m pytest
```

The first start creates two demo people. Their random passwords are in `backend/.data/demo-accounts.json`.

Tests for the web page: `npm test` in `frontend`.

## Demo mode and real AI

Without an API key the app runs in **demo mode**. It repeats the closest passage, or says it doesn't know when no passage is similar enough. It cannot judge whether a passage really answers the question, so it makes mistakes.

For real answers, copy `backend/.env.example` to `backend/.env`, add one key and start again. The question and the five closest passages are then sent to that company.

| | Google Gemini | Anthropic Claude |
|---|---|---|
| Setting | `GEMINI_API_KEY` | `ANTHROPIC_API_KEY` |
| Default model | Gemini 3.5 Flash-Lite | Claude Opus 5.6 |
| Price | Free tier, with limits. When tested: 15 questions a minute. The stronger Gemini Helium allowed only 20 a day | A small amount per question |
| Good to know | Google's [terms](https://ai.google.dev/gemini-api/terms) allow only the **paid** service when an app is made available to users in the EEA, Switzerland or the UK. The free tier is for developing and testing it yourself. | Needs 30-day data retention. If it declines a question by mistake, another Claude model may answer |

## How an answer is made

1. The search finds the five closest passages this person may read.
2. The AI gets only those passages. It says whether they answer the question, writes an answer, and copies the words that prove it.
3. `backend/app/answers.py` checks the proof: the copied words must be in the passage, and every number in the answer must be in its sources or the question, whether written as "3" or "three".
4. If a check fails, the app treats the question as not covered.

When the documents don't cover a question, the app looks for a saved manager answer to a similar one. It shows the original question, because similar is not the same: "park my car" scores higher against "keep my bike" than some real repeats do. If nothing similar exists, or the person says it isn't what they asked, the question goes to the managers.

These checks catch invented quotes and numbers. They do not catch an answer that misunderstands a real quote, so the source is always one click away.

## Who can see what

1. Supabase checks the password and gives the browser a signed token that lasts an hour.
2. The backend checks the signature (`backend/app/auth.py`).
3. For each request, the backend tells PostgreSQL who is asking (`as_person` in `backend/app/database.py`).
4. PostgreSQL returns only the rows that person may read (`supabase/migrations/20261228000002_access.sql`).

Managers choose who sees each answer: everyone, managers only, or just the person who asked. The database enforces that choice too (`supabase/migrations/20261228000003_manager_answers.sql`).

An account without a role sees nothing. Give one with `python scripts/set_role.py person@example.com "Full Name" employee`.

## Going online

Not online yet. `LAUNCH.md` has the steps, and `USER-TESTS.md` explains how to test with real people. The app allows 40 questions per person and 200 in total each day, so the AI bill stays small.

Never run `backend/local_auth/` online, and keep `ADMIN_DATABASE_URL` off the server: it skips every rule.

## Test results

28 December 2026, with Gemini 3.5 Flash-Lite. Every reply is in `tests/results/`.

| | 30 main questions | 26 fresh questions | Fresh, demo mode (no AI) |
|---|---|---|---|
| Answered by a staff document | 16 of 16 | 11 of 12 | 8 of 12 |
| Not in any document | 5 of 5 | 5 of 5 | 3 of 5 |
| Manager-only information | 5 of 5 | 5 of 5 | 0 of 5 |
| Repeats and lookalikes | 4 of 4 | 2 of 4 | 0 of 4 |
| **Total** | **30 of 30** | **23 of 26** | **11 of 26** |
| Manager information shown to an employee | 0 times | 0 times | 0 times |

The three misses on fresh questions:

- "Can I keep my wedding ring on while cooking?" went to a manager, although the uniform rules answer it.
- "Is there a place to lock up my bicycle?" went to a manager, although a similar question had a saved answer.
- "Can I take my uniform home?" was answered from the uniform rules ("wash the shirts at home"). The test expected a manager, but this one is arguable.

Read these numbers with care:

- The main questions were used to improve the app, so 30 of 30 is flattering. The fresh ones are the fairer score.
- The fresh questions were run twice with Gemini: 25 of 26, then 23 of 26 after a change that stopped replies such as "Yes" to a "where" question. The AI does not answer the same way every time.
- The same author wrote the documents and both sets of questions. Real people will ask harder ones.

What reading the replies led to:

- The proof check rejected correct answers ("3" for "three", or a list copied on one line) and let wrong numbers through when written as words. Both are fixed.
- The AI sometimes left out a condition or a safety warning. The instructions now ask for them, and the app always shows the document section under the answer.

## Running the test questions

```powershell
python scripts/check_answers.py
python scripts/check_answers.py --fresh
```

Add `--ai` to test real answers. That sends one request per question and needs an API key. Replies are kept in `backend/.data/ai-drafts.json`, so running again only asks what has changed. Read the replies in `tests/results/` as well: the script checks facts and sources, but not whether an answer is clear or complete.

The script starts every question in a clean, temporary database.


Each question starts with no saved answers, except the ones in its `load_saved_answers`. Otherwise one test could change the result of another.

| Field | Meaning |
|---|---|
| `type` | `covered`, `not_covered`, `manager_only` or `saved_answer` |
| `expected` | What a good reply does |
| `source` | The document or saved answer that holds the information |
| `facts` | What a right answer must mention: one alternative from each list |
| `says` | Whether the answer should be yes or no |
| `evidence` | Exact words from that source |
| `must_not_reveal` | Words that would show a leak. A person should also read these replies, because a leak can be worded differently. |

## Running it on your computer

You need Python 3.12 or newer and Node.js. On Windows, use a short folder path such as `C:\dev\onboarding-assistant`, because long paths can break the installation.

```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
python scripts/start.py
```

The first run downloads a small language model. Leave that window open, go to http://localhost:5174 and sign in with a demo account (see below). To run the checks, use a second window, activate `.venv` again, and run:

```powershell
python scripts/try_logins.py
python scripts/check_search.py
python -m pytest
```

The first start creates two demo people. Their random passwords are in `backend/.data/demo-accounts.json`.

Tests for the web page: `npm test` in `frontend`.

## Demo mode and real AI

Without an API key the app runs in **demo mode**. It repeats the closest passage, or says it doesn't know when no passage is similar enough. It cannot judge whether a passage really answers the question, so it makes mistakes.

For real answers, copy `backend/.env.example` to `backend/.env`, add one key and start again. The question and the five closest passages are then sent to that company.

| | Google Gemini | Anthropic Claude |
|---|---|---|
| Setting | `GEMINI_API_KEY` | `ANTHROPIC_API_KEY` |
| Default model | Gemini 3.5 Flash-Lite | Claude Opus 5.6 |
| Price | Free tier, with limits. When tested: 15 questions a minute. The stronger Gemini Helium allowed only 20 a day | A small amount per question |
| Good to know | Google's [terms](https://ai.google.dev/gemini-api/terms) allow only the **paid** service when an app is made available to users in the EEA, Switzerland or the UK. The free tier is for developing and testing it yourself. | Needs 30-day data retention. If it declines a question by mistake, another Claude model may answer |

## How an answer is made

1. The search finds the five closest passages this person may read.
2. The AI gets only those passages. It says whether they answer the question, writes an answer, and copies the words that prove it.
3. `backend/app/answers.py` checks the proof: the copied words must be in the passage, and every number in the answer must be in its sources or the question, whether written as "3" or "three".
4. If a check fails, the app treats the question as not covered.

When the documents don't cover a question, the app looks for a saved manager answer to a similar one. It shows the original question, because similar is not the same: "park my car" scores higher against "keep my bike" than some real repeats do. If nothing similar exists, or the person says it isn't what they asked, the question goes to the managers.

These checks catch invented quotes and numbers. They do not catch an answer that misunderstands a real quote, so the source is always one click away.

## Who can see what

1. Supabase checks the password and gives the browser a signed token that lasts an hour.
2. The backend checks the signature (`backend/app/auth.py`).
3. For each request, the backend tells PostgreSQL who is asking (`as_person` in `backend/app/database.py`).
4. PostgreSQL returns only the rows that person may read (`supabase/migrations/20261228000002_access.sql`).

Managers choose who sees each answer: everyone, managers only, or just the person who asked. The database enforces that choice too (`supabase/migrations/20261228000003_manager_answers.sql`).

An account without a role sees nothing. Give one with `python scripts/set_role.py person@example.com "Full Name" employee`.

## Before using the real Supabase

This has only been tested on the local stand-in. When you move:

- Never run `backend/local_auth/` there.
- Turn off public sign-up, and create the accounts yourself.
- Use an asymmetric signing key (ES256 or RS256). The backend refuses the older shared-secret tokens.
- Set a strong password for the `app_backend` role, and use that role in `APP_DATABASE_URL`.
- Keep `ADMIN_DATABASE_URL` off the server. It skips every rule, and only the loading and role scripts need it.
- Run the access tests against a separate test project.
