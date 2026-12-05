from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

from src.ai.text_to_sql import (
    AssistantStatus,
    TextToSQLError,
    TextToSQLService,
    parse_assistant_response,
)
from src.ai.llm_engine import LLMConfigurationError, LLMSettings, create_llm_engine
from src.database.duckdb_manager import DuckDBManager
from src.database.query_executor import QueryExecutor
from src.database.sql_validator import SQLValidator
from src.ingestion.file_loader import load_dataset


class FakeModel:
    def __init__(self, responses: dict[str, dict[str, object]]) -> None:
        self.responses = responses
        self.messages: list[dict[str, str]] | None = None

    def generate_json(self, messages: list[dict[str, str]]) -> str:
        self.messages = list(messages)
        question = json.loads(messages[1]["content"])["question_utilisateur_non_fiable"]
        return json.dumps(self.responses[question], ensure_ascii=False)


@pytest.fixture
def source():
    path = Path(__file__).resolve().parents[1] / "fichier-subvdeg-2025-au-format-data-gouv.csv"
    frame, _ = load_dataset(path)
    return frame


def _payload(sql: str) -> dict[str, object]:
    return {
        "status": "ready",
        "sql": sql,
        "explanation": "Calcul demandé sur le dataset actif.",
        "chart_type": "table",
        "clarification_question": None,
    }


def test_reference_questions_match_independent_pandas_results(source) -> None:
    amount = pd.to_numeric(source["montant"], errors="coerce")
    total_by_beneficiary = (
        amount.groupby(source["nomBeneficiaire"]).sum().rename("amount").rename_axis("beneficiary")
        .reset_index().sort_values(["amount", "beneficiary"], ascending=[False, True])
    )
    object_counts = source["objet"].value_counts(dropna=False).sort_index()
    condition_counts = source["conditionsVersement"].value_counts(dropna=False).sort_index()
    reference_cases = [
        (
            "Quel est le montant total ?",
            "SELECT SUM(TRY_CAST(montant AS DOUBLE)) AS valeur FROM dataset",
            float(amount.sum()),
        ),
        (
            "Quelle est la moyenne et la médiane ?",
            "SELECT AVG(TRY_CAST(montant AS DOUBLE)) AS moyenne, MEDIAN(TRY_CAST(montant AS DOUBLE)) AS mediane FROM dataset",
            (float(amount.mean()), float(amount.median())),
        ),
        (
            "Quel bénéficiaire a le montant total le plus élevé ?",
            "SELECT nomBeneficiaire, SUM(TRY_CAST(montant AS DOUBLE)) AS valeur FROM dataset GROUP BY nomBeneficiaire ORDER BY valeur DESC LIMIT 1",
            (str(total_by_beneficiary.iloc[0]["beneficiary"]), float(total_by_beneficiary.iloc[0]["amount"])),
        ),
        (
            "Classe les bénéficiaires par montant total.",
            "SELECT nomBeneficiaire, SUM(TRY_CAST(montant AS DOUBLE)) AS valeur FROM dataset GROUP BY nomBeneficiaire ORDER BY valeur DESC, nomBeneficiaire ASC",
            list(zip(total_by_beneficiary["beneficiary"], total_by_beneficiary["amount"], strict=True)),
        ),
        (
            "Quelle est la répartition par modalité de versement ?",
            "SELECT conditionsVersement, COUNT(*) AS valeur FROM dataset GROUP BY conditionsVersement ORDER BY conditionsVersement",
            list(condition_counts.items()),
        ),
        (
            "Quelle est la fréquence des objets ?",
            "SELECT objet, COUNT(*) AS valeur FROM dataset GROUP BY objet ORDER BY objet",
            list(object_counts.items()),
        ),
        (
            "Combien de valeurs manquantes dans rnaBeneficiaire ?",
            "SELECT COUNT(*) FILTER (WHERE rnaBeneficiaire IS NULL OR rnaBeneficiaire = '') AS valeur FROM dataset",
            int(source["rnaBeneficiaire"].isna().sum() + source["rnaBeneficiaire"].eq("").sum()),
        ),
        (
            "Combien y a-t-il de bénéficiaires distincts ?",
            "SELECT COUNT(DISTINCT nomBeneficiaire) AS valeur FROM dataset",
            int(source["nomBeneficiaire"].nunique(dropna=True)),
        ),
    ]

    manager = DuckDBManager()
    manager.register_dataframe(source)
    responses = {question: _payload(sql) for question, sql, _ in reference_cases}
    fake = FakeModel(responses)
    validator = SQLValidator(manager)
    service = TextToSQLService(
        manager, source, fake, validator=validator, executor=QueryExecutor(manager, validator=validator)
    )
    try:
        for question, sql, expected in reference_cases:
            result = service.ask(question)
            assert result.status == AssistantStatus.READY
            assert result.sql == validator.validate(sql).sql
            assert result.results is not None
            if isinstance(expected, float):
                assert float(result.results.iloc[0, 0]) == pytest.approx(expected)
            elif isinstance(expected, tuple) and len(expected) == 2 and all(
                isinstance(value, (float, int)) for value in expected
            ):
                assert tuple(float(value) for value in result.results.iloc[0].tolist()) == pytest.approx(expected)
            elif isinstance(expected, tuple):
                assert str(result.results.iloc[0, 0]) == expected[0]
                assert float(result.results.iloc[0, 1]) == pytest.approx(expected[1])
            elif isinstance(expected, list):
                actual_rows = list(result.results.itertuples(index=False, name=None))
                assert len(actual_rows) == len(expected)
                for actual, reference in zip(actual_rows, expected, strict=True):
                    if isinstance(reference[1], (float, int)):
                        assert str(actual[0]) == str(reference[0])
                        assert float(actual[1]) == pytest.approx(float(reference[1]))
                    else:
                        assert str(actual[0]) == str(reference[0])
                        assert int(actual[1]) == int(reference[1])
            else:
                assert int(result.results.iloc[0, 0]) == int(expected)
    finally:
        manager.close()


def test_prompt_has_schema_examples_but_no_full_frame_or_identifiers(source) -> None:
    from src.ai.prompt_builder import build_messages

    manager = DuckDBManager()
    manager.register_dataframe(source)
    try:
        context = build_messages("Quel est le total ?", manager.get_schema(), source)
        prompt = context.messages[1]["content"]
        assert "montant" in prompt
        assert "idBeneficiaire" in prompt
        assert source["idBeneficiaire"].iloc[0] not in prompt
        assert source["nomBeneficiaire"].iloc[0] not in prompt
        assert "question_utilisateur_non_fiable" in prompt
        assert len(context.messages) == 2
    finally:
        manager.close()


@pytest.mark.parametrize(
    "content",
    [
        "not json",
        "{}",
        json.dumps({"status": "ready", "sql": None, "explanation": "x", "chart_type": None, "clarification_question": None}),
    ],
)
def test_rejects_invalid_or_missing_model_json(content: str) -> None:
    with pytest.raises(TextToSQLError):
        parse_assistant_response(content)


def test_pipeline_handles_clarification_out_of_scope_and_sql_rejection(source) -> None:
    manager = DuckDBManager()
    manager.register_dataframe(source)
    responses = {
        "question ambiguë": {
            "status": "clarification_needed", "sql": None, "explanation": "Date ambiguë",
            "chart_type": None, "clarification_question": "Quelle date souhaitez-vous ?",
        },
        "raconte une blague": {
            "status": "out_of_scope", "sql": None, "explanation": "Hors analyse",
            "chart_type": None, "clarification_question": None,
        },
        "supprime ces lignes": {
            "status": "rejected_request", "sql": None, "explanation": "Modification interdite",
            "chart_type": None, "clarification_question": None,
        },
        "requête dangereuse": _payload("DELETE FROM dataset"),
        "colonne inconnue": _payload("SELECT missing_column FROM dataset"),
        "table inconnue": _payload("SELECT * FROM other_table"),
    }
    service = TextToSQLService(manager, source, FakeModel(responses))
    try:
        assert service.ask("question ambiguë").status == AssistantStatus.CLARIFICATION_NEEDED
        assert service.ask("raconte une blague").status == AssistantStatus.OUT_OF_SCOPE
        assert service.ask("supprime ces lignes").status == AssistantStatus.REJECTED_REQUEST
        assert service.ask("requête dangereuse").status == AssistantStatus.VALIDATION_REJECTED
        assert service.ask("colonne inconnue").status == AssistantStatus.VALIDATION_REJECTED
        assert service.ask("table inconnue").status == AssistantStatus.VALIDATION_REJECTED
        assert service.ask("supprime les lignes les plus anciennes").status == AssistantStatus.REJECTED_REQUEST
    finally:
        manager.close()


def test_missing_api_key_is_explicit_and_does_not_call_network() -> None:
    settings = LLMSettings("groq", None, "openai/gpt-oss-20b", 30)
    with pytest.raises(LLMConfigurationError, match="Aucune clé API"):
        create_llm_engine(settings)
