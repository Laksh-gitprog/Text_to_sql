"""Question -> (clarify?) -> SQL -> run, with one repair attempt on failure."""

from dataclasses import dataclass, field

from t2s import llm
from t2s.db import QueryError, run_query


@dataclass
class Clarify:
    question: str
    options: list[str]


@dataclass
class Answer:
    sql: str
    columns: list[str] = field(default_factory=list)
    rows: list[tuple] = field(default_factory=list)
    error: str | None = None
    retried: bool = False


def execute_with_retry(question: str, clarification, sql: str) -> Answer:
    try:
        columns, rows = run_query(sql)
        return Answer(sql, columns, rows)
    except QueryError as first:
        fixed = llm.fix_sql(question, clarification, sql, str(first))
        try:
            columns, rows = run_query(fixed)
            return Answer(fixed, columns, rows, retried=True)
        except QueryError as second:
            return Answer(fixed, error=str(second), retried=True)


def ask(question: str, clarification: tuple[str, str] | None = None,
        allow_clarify: bool = True) -> Clarify | Answer:
    """One step. Returns a Clarify to show the user, or the final Answer.

    clarification is (question we asked, option the user picked).
    """
    decision = llm.decide(question, clarification, allow_clarify)
    if decision.action == "ask":
        return Clarify(decision.clarifying_question, decision.options)
    return execute_with_retry(question, clarification, decision.sql)
