from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

from src.ai.result_summarizer import SummaryError, summarize_results
from src.database.duckdb_manager import DuckDBManager
from src.database.query_executor import QueryExecutor
from src.database.sql_validator import SQLValidator
from src.ingestion.file_loader import load_dataset


class FakeSummaryModel:
    def __init__(self, payload: dict[str, object] | str) -> None:
        self.payload = payload
        self.calls = 0
        self.messages = None

    def generate_json(self, messages):
        self.calls += 1
        self.messages = messages
        return self.payload if isinstance(self.payload, str) else json.dumps(self.payload, ensure_ascii=False)


def _summary(
    direct: str,
    *,
    findings: list[str] | None = None,
    interpretation: str = "Lecture descriptive des valeurs retournées.",
    limitations: list[str] | None = None,
    follow_up: str | None = "Souhaitez-vous examiner la répartition par catégorie ?",
) -> dict[str, object]:
    return {
        "direct_answer": direct,
        "main_findings": findings or [],
        "interpretation": interpretation,
        "limitations": limitations or [],
        "follow_up_question": follow_up,
    }


@pytest.fixture
def actual_total() -> tuple[pd.DataFrame, str, dict[str, object]]:
    csv = Path(__file__).resolve().parents[1] / "fichier-subvdeg-2025-au-format-data-gouv.csv"
    dataframe, _ = load_dataset(csv)
    manager = DuckDBManager()
    manager.register_dataframe(dataframe)
    validator = SQLValidator(manager)
    sql = "SELECT SUM(TRY_CAST(montant AS DOUBLE)) AS montant_total FROM dataset"
    try:
        results = QueryExecutor(manager, validator=validator).execute(validator.validate(sql))
    finally:
        manager.close()
    return results, sql, {"dataset_row_count": len(dataframe), "fully_missing_columns": ["rnaBeneficiaire", "idRAE", "dispositifAide"]}


def test_summary_uses_actual_query_results_and_removes_unverified_numbers(actual_total) -> None:
    results, sql, metadata = actual_total
    model = FakeSummaryModel(
        _summary(
            "Le montant total calculé est 2 117 632,32.",
            findings=["Le résultat SQL contient une valeur vérifiable.", "La moyenne est 999999."],
            interpretation="Une hausse provoque nécessairement un impact sur les aides.",
            limitations=[
                "Le fichier Manosque contient 13 lignes, ce qui ne permet pas de généraliser à toutes les associations françaises.",
                "Les colonnes rnaBeneficiaire, idRAE et dispositifAide ne sont pas renseignées.",
            ],
        )
    )
    summary = summarize_results(
        model,
        question="Quel est le montant total ?",
        validated_sql=sql,
        execution_status="succeeded",
        results=results,
        metadata=metadata,
        limits=[
            "Le dataset actif comporte 13 lignes ; ces résultats ne se généralisent pas à toute la France.",
            "Le périmètre correspond au dataset actif uniquement.",
        ],
    )
    assert summary.direct_answer == "Le montant total calculé est 2 117 632,32."
    assert summary.main_findings == ("Le résultat SQL contient une valeur vérifiable.",)
    assert summary.follow_up_question
    assert "ne permettent pas" in summary.interpretation
    assert summary.removed_claims == (
        "La moyenne est 999999.",
        "Une hausse provoque nécessairement un impact sur les aides.",
    )
    assert not summary.verified
    assert any("13 lignes" in limit for limit in summary.limitations)
    assert sum("13 lignes" in limit for limit in summary.limitations) == 1
    assert any("rnaBeneficiaire" in limit for limit in summary.limitations)
    payload = json.loads(model.messages[1]["content"])
    assert payload["sql_valide_executee"] == sql
    assert payload["statut_execution"] == "succeeded"
    assert "resultats_sql_bornes" in payload
    assert "nomAttribuant" not in payload  # No source dataframe/schema is sent.


def test_summary_for_second_real_query_verifies_beneficiary_claim(actual_total) -> None:
    csv = Path(__file__).resolve().parents[1] / "fichier-subvdeg-2025-au-format-data-gouv.csv"
    dataframe, _ = load_dataset(csv)
    manager = DuckDBManager()
    manager.register_dataframe(dataframe)
    validator = SQLValidator(manager)
    sql = (
        "SELECT nomBeneficiaire, SUM(TRY_CAST(montant AS DOUBLE)) AS montant_total "
        "FROM dataset GROUP BY nomBeneficiaire ORDER BY montant_total DESC LIMIT 1"
    )
    try:
        results = QueryExecutor(manager, validator=validator).execute(validator.validate(sql))
    finally:
        manager.close()
    name = str(results.loc[0, "nomBeneficiaire"])
    amount = float(results.loc[0, "montant_total"])
    model = FakeSummaryModel(_summary(f"{name} est en tête avec {amount:.0f} euros."))
    summary = summarize_results(
        model,
        question="Quel bénéficiaire a le montant total le plus élevé ?",
        validated_sql=sql,
        execution_status="succeeded",
        results=results,
    )
    assert name in summary.direct_answer
    assert summary.verified


@pytest.mark.parametrize("status", ["failed", "insufficient"])
def test_failed_or_insufficient_results_are_handled_without_llm(status: str) -> None:
    model = FakeSummaryModel(_summary("Une réponse"))
    summary = summarize_results(
        model,
        question="Question ambiguë",
        validated_sql="",
        execution_status=status,  # type: ignore[arg-type]
        results=None,
    )
    assert model.calls == 0
    assert summary.follow_up_question if status == "insufficient" else "aucun résultat" in summary.direct_answer


def test_empty_result_is_explicit_and_does_not_call_llm() -> None:
    model = FakeSummaryModel(_summary("Ne doit pas être appelée"))
    summary = summarize_results(
        model,
        question="Question avec filtre sans correspondance",
        validated_sql="SELECT * FROM dataset WHERE 1 = 0",
        execution_status="succeeded",
        results=pd.DataFrame(columns=["amount"]),
    )
    assert model.calls == 0
    assert "aucune ligne" in summary.direct_answer
    assert summary.follow_up_question is not None


def test_invalid_model_json_is_reported() -> None:
    with pytest.raises(SummaryError, match="JSON valide"):
        summarize_results(
            FakeSummaryModel("not json"),
            question="Total ?",
            validated_sql="SELECT 1",
            execution_status="succeeded",
            results=pd.DataFrame({"value": [1]}),
        )
