# How the answers are tested

The scores are in the [README](../README.md#test-results). Every reply from Qwen (`cloudflare` files) and Gemini is in [`tests/results/`](../tests/results/).

## Choosing the AI model

Six models were tried in December 2026. Three were tested on both question sets:

- **Qwen 3.8 27B (Cloudflare), used now.** Its two misses on fresh questions are harmless: "Is there a place to lock up my bicycle?" went to a manager although a saved answer existed, and "Can I take my uniform home?" was answered from the uniform rules.
- **Gemini 3.5 Flash-Lite.** About as good, and faster. Its free tier may not be offered to testers in Finland.
- **gpt-oss-120b (Cloudflare), rejected.** It gave wrong fire-safety advice, and sent an allergic reaction to a manager instead of saying "call 112".

Qwen without its "thinking" step was no better on slow moments, got 22 of 26, and missed the allergic reaction, so that step stays on.

Gemma 4 took over 30 seconds and often returned nothing. Mistral Small 3.1 and Llama 3.3 often gave no proof for their answers.

A difference of one point does not show that one model is better. The fresh questions were also used to compare the models, so they are less fresh than they were.

## What the Gemini scores mean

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

## The files

- `tests/questions.json`: the 30 main questions
- `tests/questions-fresh.json`: 26 more, only for checking. Do not tune the app to these
- `tests/saved-answers.json`: 3 example manager answers that some questions use. The app does not load them
