# AI onboarding assistant

[![Tests](https://github.com/toluwani-tech/onboarding-assistant/actions/workflows/ci.yml/badge.svg)](https://github.com/toluwani-tech/onboarding-assistant/actions/workflows/ci.yml)

A web app that answers new employees' questions from their company's own documents, and shows where each answer came from. When the documents don't have the answer, it asks a manager instead of guessing. The manager answers once, and the next person who asks something similar is offered that answer.

**[Watch the demo (1 min 49 s)](docs/demo.mp4)** · **[Open the live app](https://onboarding-assistant.toluwanibamiro.workers.dev)** (sign-in needed)

![An employee's question, a short answer, and the exact rule below it](docs/answer.png)

The restaurant in the demo, Harbour Spoon, is invented. So are its rules, pay and people.

## What it does

- **Answers with proof.** Every answer shows the exact section of the document it came from.
- **Admits when it doesn't know.** The question goes to a manager's inbox.
- **Reuses answers.** Managers choose who can see each one: everyone, managers only, or just the person who asked.
- **Keeps private documents private.** Employees never see manager-only information, or a hint that it exists.

| Checking the source | A manager answering |
|---|---|
| ![The full document with the source section marked](docs/source.png) | ![The manager's inbox, with the choice of who can see the answer](docs/inbox.png) |

## How it works

```mermaid
flowchart LR
  A[Web page<br>React, Cloudflare] <--> B[Backend<br>FastAPI, Render]
  B <--> C[(Database and logins<br>Supabase, pgvector)]
  B <--> D[AI model<br>Qwen on Cloudflare]
  A -. sign in .-> C
```

1. **Search.** The database finds the five passages closest in meaning to the question, among those this person may read.
2. **Write.** The AI gets only those passages. It decides whether they answer the question, writes a short answer, and copies the words that prove it.
3. **Check.** The code confirms that the copied words are in the passage, and that every number in the answer has a source. If not, the answer is not shown. See [`answers.py`](backend/app/answers.py).
4. **Otherwise, ask.** The app offers a saved answer to a similar question, or sends the question to a manager.

**Who can see what is decided by the database**, not by the web page or the AI. The backend tells PostgreSQL who is asking, and [row level security](supabase/migrations/20261228000002_access.sql) returns only what that person may read. Text an employee may not see never reaches the AI, so the AI cannot reveal it.

**Similar is not the same.** "Can I park my *car* behind the restaurant?" scores higher against a saved answer about a *bike* than some real repeats do. No similarity limit can separate them, so the app shows the original question and lets the person decide.

## Test results

December 2026. The live app uses Qwen 3.8 on Cloudflare Workers AI. The demo video was made with Gemini.

| 26 fresh questions | **Qwen 3.8 (live)** | Gemini 3.5 Flash-Lite | gpt-oss-120b | No AI |
|---|---|---|---|---|
| Answered by a staff document | 12 of 12 | 11 of 12 | 11 of 12 | 8 of 12 |
| Not in any document | 5 of 5 | 5 of 5 | 5 of 5 | 3 of 5 |
| Manager-only information | 5 of 5 | 5 of 5 | 4 of 5 | 0 of 5 |
| Repeats and lookalikes | 2 of 4 | 2 of 4 | 1 of 4 | 0 of 4 |
| **Total** | **24 of 26** | **23 of 26** | **21 of 26** | **11 of 26** |
| Private information shown to an employee | 0 times | 0 times | 0 times | 0 times |

On the 30 main questions, which were also used to improve the app, Qwen got 29 right and Gemini 30.

**Reading the answers mattered more than the score.** gpt-oss-120b was only two points behind Gemini, but it told an employee to take their belongings with them in an emergency. The fire rule says the opposite. The automatic check did not catch it, because the quoted words were real. That model was rejected.

[What went wrong, and how it is tested](docs/TESTING.md).

In addition, 134 automated tests run on every change. They include forged logins, employees trying to make themselves managers, and invented quotes.

## Known limits

- It is a portfolio project. It has not been tested with real users yet; [the plan is ready](USER-TESTS.md).
- The checks catch invented quotes and numbers, but not every misunderstanding. That is why the source is always shown.
- The live backend is on a free plan. After 15 minutes without use, the first visit takes about a minute.
- Documents are added by the owner, not uploaded through the app.

## Run it on your computer

You need Python 3.12 or newer and Node.js. You need no accounts and no Docker. On Windows, use a short folder path such as `C:\dev\onboarding-assistant`.

```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
python scripts/start.py
```

Open http://localhost:5174. The first start creates two demo people, with random passwords in `backend/.data/demo-accounts.json`.

To run the tests, use a second window: `python -m pytest` in `backend`, and `npm test` in `frontend`.

### Demo mode and real AI

Without an API key the app runs in **demo mode**. It repeats the closest passage, or says it doesn't know when no passage is similar enough. It cannot judge whether a passage really answers the question, so it makes mistakes.

For real answers, copy `backend/.env.example` to `backend/.env`, fill in one service and start again. The question and the five closest passages are then sent to that company.

| | Cloudflare Workers AI | Google Gemini | Anthropic Claude |
|---|---|---|---|
| Settings | `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_API_TOKEN` | `GEMINI_API_KEY` | `ANTHROPIC_API_KEY` |
| Default model | Qwen 3.8 27B | Gemini 3.5 Flash-Lite | Claude Opus 5.6 |
| Price | Free allowance, about 75 questions a day | Free tier, 15 questions a minute when tested | A small amount per question |
| Good to know | About 5 seconds an answer, sometimes much longer | Google's [terms](https://ai.google.dev/gemini-api/terms) allow only the **paid** service when an app is offered to people in the EEA, Switzerland or the UK | Not tested with real answers. Needs 30-day data retention |

With more than one key, `AI_PROVIDER` decides: `cloudflare`, `gemini`, `claude` or `demo`.

## Where things are

| Folder | What is in it |
|---|---|
| [`backend/app`](backend/app) | Search, answering, checking, logins and the web addresses |
| [`frontend/src`](frontend/src) | The web page |
| [`supabase/migrations`](supabase/migrations) | Tables and access rules |
| [`documents`](documents) | The 14 invented documents: 11 for staff, 3 for managers |
| [`tests`](tests) | Test questions, and every reply from the latest runs |
| [`LAUNCH.md`](LAUNCH.md) | How it was put online |
| [`PLAN.md`](PLAN.md) | The original plan and decisions |

Built by Toluwani Bamiro with AI-assisted development (Claude Code).
