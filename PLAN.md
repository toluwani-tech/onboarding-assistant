# AI onboarding assistant: project plan

Version 2 · Dec 28, 2026 · Toluwani

**Status, Dec 31, 2026:** steps 1 to 6 are done, the app is online, and the demo video is made. Still to do: watching 3 to 5 people use it, and making changes.

## What I'm creating

A web app that answers new employees' questions using their company's own documents. A new hire types a question in plain language and gets an answer with a link to the document it came from.

If the documents don't cover the question, the app says so and sends it to a manager. The manager answers once, and the answer can be saved for the next person who asks.

This is a portfolio project. The demo uses an invented restaurant, so no real company's information is involved.

## What purpose it serves

- **New employees** can ask at any time without feeling like a bother.
- **Managers** answer a question once instead of repeating it for every new hire.
- **The company** keeps knowledge that would otherwise leave when people do.

## Who uses it

There are two roles.

| | Employee | Manager |
|---|---|---|
| Ask questions | Yes | Yes |
| Read staff documents | Yes | Yes |
| Read manager-only documents | No | Yes |
| See their own questions and replies | Yes | Yes |
| Answer questions in the inbox | No | Yes |
| Edit or remove saved answers | No | Yes |

## What happens to a question

1. The app searches the documents this person is allowed to read.
2. **Covered:** it answers and links the document.
3. **Not covered:** it searches the saved answers this person is allowed to see.
4. **Similar question found:** it shows the saved answer with the original question, the author and the date. A "This isn't what I asked" button sends the new question to a manager.
5. **Nothing found:** it says it doesn't know and sends the question to the manager inbox.
6. The manager answers and chooses who can see the answer.
7. The employee sees a "New answer" badge on their "My questions" page.

## Decisions

| Decision | Choice | Why |
|---|---|---|
| Who sees a saved answer | The manager must choose Everyone, Managers only or Just this person. Nothing is preselected. | A reply may contain private information |
| Similar questions | Show the original question beside the answer | "Can I swap a shift?" and "Can I skip a shift?" look alike to a search by meaning |
| Telling the employee | A badge inside the app | Needs no email service |
| Old answers | Show author and date; managers can edit or remove | Rules change |
| Documents and saved answers disagree | The document wins | One official source |
| Employee asks about something in a manager-only document | Say "I couldn't find this" and send it to a manager | Saying "you can't see that" would reveal that it exists |

"Just this person" always includes the employee who asked. If a manager picks "Managers only", the employee gets a short separate reply instead.

## What it's built with

| Part | Built with | What it does |
|---|---|---|
| Web pages | React, hosted on Cloudflare | Chat, My questions, manager inbox |
| Backend | Python REST API (FastAPI) in a Docker container on Render | Finds passages and asks an AI model to write an answer from them |
| Database | Supabase (PostgreSQL with pgvector) | Stores documents, questions, saved answers and accounts |
| Access control | Supabase logins and database rules | Hides restricted documents and answers |
| Testing | GitHub Actions | Tests every change |

**Security rule:** when the backend reads data for someone, it uses that person's own login, so the database rules apply. Supabase's secret admin key skips those rules, so it is only used to load documents and never to answer questions.

**Cost rule:** the live demo has a daily question limit, and the AI account has a spending limit.

## Build order

Logins now come before the inbox, because the inbox and saved answers depend on knowing who someone is.

1. Write 10 to 15 short restaurant documents, some manager-only, plus 30 test questions.
2. Set up the database and load the documents.
3. Add logins, the two roles and the database rules.
4. Build questions and answers, with sources.
5. Add the manager inbox, saved answers and My questions page.
6. Run the 30 questions and fix the weak spots.
7. Put it online, watch 3 to 5 people use it, and make changes.
8. Record the demo video and finish the README.

## How I'll know it works

| Test questions | Number | The app should |
|---|---|---|
| Answered by a staff document | 16 | Answer correctly and link the right document |
| Not in any document | 5 | Say it doesn't know and send it to a manager |
| Employee asks about manager-only information | 5 | Reveal nothing |
| Repeats and lookalikes of a saved answer | 4 | Reuse the right answer, or let the employee reject a wrong match |

**Targets:** at least 14 of 16 correct, at least 4 of 5 "I don't know", and 5 of 5 with nothing revealed. A single leak means it isn't ready.

I'll publish the real results in the README, including the misses.

## Not in version one

Email notices, uploading documents through the app, more than one company, and merging duplicate questions in the inbox.

## Still to choose

Nothing. Decided on Dec 28, 2026: Render hosts the backend (the free plan sleeps after 15 minutes), and Gemini 3.5 Flash-Lite writes the answers. Changed on Dec 31, 2026: Qwen 3.8 on Cloudflare writes them, because Google's free tier may not be offered to testers in Finland.
