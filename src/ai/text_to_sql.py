"""Strict JSON parsing and the mandatory Text-to-SQL execution pipeline."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

import pandas as pd

from src.ai.llm_engine import LanguageModel, LLMError
from src.ai.prompt_builder import build_messages
from src.database.duckdb_manager import DuckDBManager
from src.database.query_executor import ExecutionInfo, QueryExecutionError, QueryExecutor
from src.database.sql_validator import SQLValidationError, SQLValidator


class TextToSQLError(RuntimeError):
    """Safe failure in response parsing, validation or query execution."""


class AssistantStatus(StrEnum):
    READY = "ready"
    CLARIFICATION_NEEDED = "clarification_needed"
    OUT_OF_SCOPE = "out_of_scope"
    REJECTED_REQUEST = "rejected_request"
    VALIDATION_REJECTED = "validation_rejected"


@dataclass(frozen=True)
class AssistantResponse:
    status: AssistantStatus
    sql: str | None
    explanation: str
    chart_type: str | None
    clarification_question: str | None
    results: pd.DataFrame | None = None
    execution_info: ExecutionInfo | None = None


_EXPECTED_KEYS = {
    "status", "sql", "explanation", "chart_type", "clarification_question"
}
_CHART_TYPES = {"bar", "line", "scatter", "histogram", "pie", "table"}
_MUTATION_REQUEST = re.compile(
    r"^\s*(?:supprime|efface|modifie|mets\s+à\s+jour|ajoute|insère|crée\s+(?:une\s+)?table|"
    r"delete|drop|update|insert|alter|create\s+(?:a\s+)?table|change\s+the\s+data)\b",
    re.IGNORECASE,
)


def parse_assistant_response(content: str) -> AssistantResponse:
    try:
        payload = json.loads(content)
    except (json.JSONDecodeError, TypeError) as exc:
        raise TextToSQLError("La réponse du modèle n’est pas un JSON valide.") from exc
    if not isinstance(payload, dict) or set(payload) != _EXPECTED_KEYS:
        raise TextToSQLError("Le JSON du modèle ne respecte pas le format attendu.")
    try:
        status = AssistantStatus(payload["status"])
    except (ValueError, TypeError) as exc:
        raise TextToSQLError("Le statut renvoyé par le modèle est invalide.") from exc
    sql = payload["sql"]
    explanation = payload["explanation"]
    chart = payload["chart_type"]
    clarification = payload["clarification_question"]
    if explanation is not None and not isinstance(explanation, str):
        raise TextToSQLError("L’explication du modèle doit être une chaîne.")
    if sql is not None and not isinstance(sql, str):
        raise TextToSQLError("Le champ SQL doit être une chaîne ou null.")
    if chart is not None and (not isinstance(chart, str) or chart not in _CHART_TYPES):
        raise TextToSQLError("Le type de graphique renvoyé n’est pas reconnu.")
    if clarification is not None and not isinstance(clarification, str):
        raise TextToSQLError("La demande de précision doit être une chaîne ou null.")
    if status == AssistantStatus.READY and (not isinstance(sql, str) or not sql.strip()):
        raise TextToSQLError("Le modèle a indiqué ready sans fournir de SQL.")
    if status != AssistantStatus.READY and sql is not None:
        raise TextToSQLError("Le modèle a fourni du SQL alors que la demande ne doit pas être exécutée.")
    if status == AssistantStatus.CLARIFICATION_NEEDED and not clarification:
        raise TextToSQLError("Le modèle demande une précision sans poser de question.")
    return AssistantResponse(
        status=status,
        sql=sql,
        explanation=explanation or "",
        chart_type=chart,
        clarification_question=clarification,
    )


class TextToSQLService:
    """Question → bounded schema context → provider → validation → DuckDB."""

    def __init__(
        self,
        manager: DuckDBManager,
        dataframe: pd.DataFrame,
        model: LanguageModel,
        *,
        validator: SQLValidator | None = None,
        executor: QueryExecutor | None = None,
    ) -> None:
        self._manager = manager
        self._dataframe = dataframe
        self._model = model
        self._validator = validator or SQLValidator(manager)
        self._executor = executor or QueryExecutor(manager, validator=self._validator)

    def ask(self, question: str) -> AssistantResponse:
        if not isinstance(question, str) or not question.strip():
            raise TextToSQLError("La question ne peut pas être vide.")
        if _MUTATION_REQUEST.search(question):
            return AssistantResponse(
                status=AssistantStatus.REJECTED_REQUEST,
                sql=None,
                explanation="Les demandes de modification ou de suppression ne sont pas prises en charge.",
                chart_type=None,
                clarification_question=None,
            )
        try:
            context = build_messages(question, self._manager.get_schema(), self._dataframe)
            raw_response = self._model.generate_json(context.messages)
        except (ValueError, LLMError) as exc:
            raise TextToSQLError(str(exc)) from exc
        parsed = parse_assistant_response(raw_response)
        if parsed.status != AssistantStatus.READY:
            return parsed
        try:
            validated = self._validator.validate(parsed.sql or "")
        except SQLValidationError as exc:
            return AssistantResponse(
                status=AssistantStatus.VALIDATION_REJECTED,
                sql=parsed.sql,
                explanation=f"La requête a été bloquée par le contrôle SQL : {exc}",
                chart_type=None,
                clarification_question=None,
            )
        try:
            result = self._executor.execute(validated)
        except QueryExecutionError as exc:
            raise TextToSQLError(str(exc)) from exc
        return AssistantResponse(
            status=AssistantStatus.READY,
            sql=validated.sql,
            explanation=parsed.explanation,
            chart_type=parsed.chart_type,
            clarification_question=None,
            results=result,
            execution_info=self._executor.last_execution_info,
        )
