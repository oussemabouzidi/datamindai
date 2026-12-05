from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pandas as pd
import pytest

from src.database.duckdb_manager import DuckDBManager
from src.database.query_executor import QueryExecutionError, QueryExecutor
from src.database.sql_validator import SQLValidator
from src.ingestion.file_loader import load_dataset


@pytest.fixture
def active_database() -> tuple[DuckDBManager, SQLValidator]:
    path = Path(__file__).resolve().parents[1] / "fichier-subvdeg-2025-au-format-data-gouv.csv"
    dataframe, _ = load_dataset(path)
    manager = DuckDBManager()
    manager.register_dataframe(dataframe)
    return manager, SQLValidator(manager)


def test_runs_read_analytics_against_real_dataset(active_database) -> None:
    manager, validator = active_database
    executor = QueryExecutor(manager, validator=validator)
    try:
        count = executor.execute(validator.validate("SELECT COUNT(*) AS n FROM dataset"))
        assert int(count.loc[0, "n"]) == 13

        amounts = "TRY_CAST(montant AS DOUBLE)"
        totals = executor.execute(validator.validate(f"SELECT SUM({amounts}) AS total FROM dataset"))
        assert float(totals.loc[0, "total"]) == pytest.approx(2117632.32)

        stats = executor.execute(
            validator.validate(
                f"SELECT AVG({amounts}) AS average, MEDIAN({amounts}) AS median FROM dataset"
            )
        )
        assert float(stats.loc[0, "average"]) == pytest.approx(162894.79384615386)
        assert float(stats.loc[0, "median"]) == pytest.approx(36000)

        by_beneficiary = executor.execute(
            validator.validate(
                f"SELECT nomBeneficiaire, SUM({amounts}) AS total "
                "FROM dataset GROUP BY nomBeneficiaire ORDER BY total DESC"
            )
        )
        assert by_beneficiary.iloc[0]["nomBeneficiaire"] == "CCAS (CENTRE COMMUNAL D'ACTION SOCIALE)"

        by_condition = executor.execute(
            validator.validate(
                f"SELECT conditionsVersement, SUM({amounts}) AS total "
                "FROM dataset GROUP BY conditionsVersement ORDER BY total DESC"
            )
        )
        assert by_condition.iloc[0]["conditionsVersement"] == "ÉCHELONNÉ"

        filtered = executor.execute(
            validator.validate("SELECT nomBeneficiaire FROM dataset WHERE conditionsVersement = 'UNIQUE'")
        )
        assert len(filtered) == 4

        ordered = executor.execute(
            validator.validate(f"SELECT {amounts} AS amount FROM dataset ORDER BY amount DESC")
        )
        assert float(ordered.iloc[0, 0]) == 1314950
    finally:
        manager.close()


def test_empty_results_and_result_limit(active_database) -> None:
    manager, validator = active_database
    try:
        executor = QueryExecutor(manager, validator=validator)
        empty = executor.execute(validator.validate("SELECT montant FROM dataset WHERE 1 = 0"))
        assert isinstance(empty, pd.DataFrame)
        assert empty.empty
        assert list(empty.columns) == ["montant"]

        limited = QueryExecutor(manager, validator=validator, max_rows=2)
        result = limited.execute(validator.validate("SELECT nomBeneficiaire FROM dataset ORDER BY nomBeneficiaire"))
        assert len(result) == 2
        assert limited.last_execution_info is not None
        assert limited.last_execution_info.result_truncated
    finally:
        manager.close()


def test_executor_refuses_plain_strings_and_revalidates_tokens(active_database) -> None:
    manager, validator = active_database
    try:
        executor = QueryExecutor(manager, validator=validator)
        with pytest.raises(QueryExecutionError, match="validation SQL"):
            executor.execute("SELECT COUNT(*) FROM dataset")  # type: ignore[arg-type]

        valid = validator.validate("SELECT COUNT(*) FROM dataset")
        forged = replace(valid, sql="DELETE FROM dataset")
        with pytest.raises(QueryExecutionError, match="validation SQL"):
            executor.execute(forged)
    finally:
        manager.close()


def test_rejects_token_after_dataset_schema_changes(active_database) -> None:
    manager, validator = active_database
    try:
        executor = QueryExecutor(manager, validator=validator)
        validated = validator.validate("SELECT COUNT(*) FROM dataset")
        manager.register_dataframe(pd.DataFrame({"other": [1]}))
        with pytest.raises(QueryExecutionError, match="schéma"):
            executor.execute(validated)
    finally:
        manager.close()


def test_timeout_is_enforced(active_database) -> None:
    manager, validator = active_database
    try:
        executor = QueryExecutor(manager, validator=validator, timeout_seconds=0.001)
        query = validator.validate(
            "SELECT COUNT(*) AS n FROM dataset a, dataset b, dataset c, dataset d, "
            "dataset e, dataset f, dataset g, dataset h"
        )
        with pytest.raises(QueryExecutionError, match="limite"):
            executor.execute(query)
    finally:
        manager.close()
