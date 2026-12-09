"""LLM calls (Groq): decide (ask vs. write SQL) and fix SQL after an execution error."""

import os
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from groq import Groq
from pydantic import BaseModel, ValidationError

from t2s.schema import schema_text

# Picks up GROQ_API_KEY (and optional GROQ_MODEL) from the repo's .env; shell variables win.
load_dotenv(Path(__file__).resolve().parent.parent / ".env")

MODEL = os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b")

_client = None


def client() -> Groq:
    global _client
    if _client is None:
        # Free tier allows ~8k tokens/min; the SDK waits out 429s (honouring retry-after) before retrying.
        _client = Groq(max_retries=8)
    return _client


class Decision(BaseModel):
    action: Literal["ask", "sql"]
    clarifying_question: str | None
    options: list[str] | None
    sql: str | None


class FixedSQL(BaseModel):
    sql: str


class RefusalError(Exception):
    pass


BASE_RULES = """You translate questions about a SQLite database into one SQLite SELECT query.

Database schema:
{schema}
Rules for SQL:
- SQLite dialect, a single SELECT (or WITH ... SELECT) statement, no comments.
- Return only the columns the question needs, with readable aliases.
- For "top N" questions, ORDER BY the ranking metric and LIMIT N.
- Use the date range in the data; there is no data after 2013.
"""

CLARIFY_RULES = """
Before writing SQL, decide whether the question is ambiguous.

A question is ambiguous only when reasonable readings would return materially different
answers and the schema gives no sensible default. Typical cases:
- an unstated ranking metric ("top", "best", "biggest": by revenue? by count?)
- a vague time window ("recently", "lately") or vague threshold ("expensive", "long")
- an unclear entity or grain ("sales by region": country or city? "artists' songs": composer or album artist?)

Do NOT ask when there is one obvious reading, when the difference would not change the answer,
or about presentation details (column names, sort direction of a list).

If ambiguous: set action="ask", write ONE short clarifying_question, and give 2-4 options.
Each option must be a concrete, mutually exclusive interpretation the user can pick as-is.
If a clarification has already been given, you MUST set action="sql" and follow it.
Otherwise set action="sql" and write the query.
"""

NO_CLARIFY_RULES = """
Always set action="sql". If the question is ambiguous, pick the most reasonable reading yourself.
"""


def _system(allow_clarify: bool) -> str:
    rules = CLARIFY_RULES if allow_clarify else NO_CLARIFY_RULES
    return BASE_RULES.format(schema=schema_text()) + rules


def _user_message(question: str, clarification: tuple[str, str] | None) -> str:
    text = f"Question: {question}"
    if clarification:
        asked, answer = clarification
        text += f"\n\nYou asked: {asked}\nThe user answered: {answer}"
    return text


def _parse(system: str, user: str, output_format, attempts: int = 2):
    """Ask for JSON matching output_format (a Pydantic model); retry once if it doesn't validate."""
    for _ in range(attempts):
        response = client().chat.completions.create(
            model=MODEL,
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
            response_format={"type": "json_schema", "json_schema": {
                "name": output_format.__name__, "schema": output_format.model_json_schema()}},
        )
        choice = response.choices[0]
        try:
            return output_format.model_validate_json(choice.message.content or "")
        except ValidationError:
            continue
    raise RefusalError(f"Model returned no usable answer (finish_reason={choice.finish_reason}).")


def decide(question: str, clarification: tuple[str, str] | None = None,
           allow_clarify: bool = True) -> Decision:
    decision = _parse(_system(allow_clarify), _user_message(question, clarification), Decision)
    # Never loop: once clarified (or when asking is off), a missing SQL is an error, not another question.
    if decision.action == "ask" and (clarification or not allow_clarify or not decision.options):
        raise RefusalError("Model asked a question when it had to write SQL.")
    if decision.action == "sql" and not decision.sql:
        raise RefusalError("Model chose to write SQL but returned none.")
    return decision


def fix_sql(question: str, clarification: tuple[str, str] | None, sql: str, error: str) -> str:
    user = (_user_message(question, clarification)
            + f"\n\nThis query failed:\n{sql}\n\nSQLite error: {error}\n\nReturn a corrected query.")
    return _parse(_system(allow_clarify=False), user, FixedSQL).sql
