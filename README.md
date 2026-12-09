# Text_to_sql

A text-to-SQL assistant that **knows when a question is ambiguous**. It asks one
clarifying question with 2–4 options, and gets a better answer because of it.

```
"Who are our 3 most valuable customers?"
   -> "Most valuable by: (a) total revenue, (b) number of orders, (c) number of tracks bought?"
   -> user picks (a)
   -> SELECT ... ORDER BY SUM(Total) DESC LIMIT 3   -> results table
```

## What's in the MVP

| Piece | Where |
|---|---|
| Sample database: Chinook (11 tables, music store sales 2009–2013) with column descriptions | `data/chinook.db`, `t2s/schema.py` |
| Text-to-SQL core using Groq (`openai/gpt-oss-120b`, override with `GROQ_MODEL`); queries run read-only | `t2s/llm.py`, `t2s/db.py` |
| Clarification step: the model decides "clear" vs "ambiguous" before writing SQL | `t2s/llm.py` (`decide`) |
| One automatic retry: a failing query is sent back with the SQLite error | `t2s/pipeline.py` |
| Streamlit chat UI showing the clarifying question, the SQL and the results | `app.py` |
| Evaluation: 20 clear and 20 ambiguous questions with gold SQL, run with and without clarification | `eval/` |

## Setup

```powershell
py -3.14 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env    # then put your key after GROQ_API_KEY= (free at console.groq.com)
```

`.env` is git-ignored. A key already set in your shell takes precedence.

## Run the app

```powershell
streamlit run app.py
```

Use the sidebar toggle to turn clarifying questions off and compare.

## Run the evaluation

```powershell
python eval/run_eval.py              # all 40 questions, both modes
python eval/run_eval.py --limit 5    # quick smoke test: 5 clear + 5 ambiguous
```

It prints an accuracy table and writes per-question results to `eval/results/`.

**How it's scored.** A prediction is correct when its result matches the gold query's
result: the same number of rows, and every gold column appears among the predicted
columns. Order is ignored, extra columns are allowed, and numbers are rounded to 2 decimals.

**How ambiguity is simulated.** Each ambiguous question has an `intent`, the reading the
asker actually meant. In clarify mode, a simulated user (the same LLM) picks the option
matching that intent. If no option matches, it types the intent as a free-text answer, just
as a real user can in the UI. In no-clarify mode the model has to guess. Intents are
deliberately spread across readings and are not always the most common one, because real
users don't always mean the default.

Also reported: how often the model asks on *clear* questions. It should be near zero,
because asking unnecessarily is a cost too.

## Results

_Run `python eval/run_eval.py` and paste the table here._
