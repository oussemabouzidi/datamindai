from __future__ import annotations

import pandas as pd
import pytest

from src.database.duckdb_manager import DuckDBManager
from src.database.sql_validator import SQLValidationError, SQLValidator


@pytest.fixture
def database() -> tuple[DuckDBManager, SQLValidator]:
    manager = DuckDBManager()
    manager.register_dataframe(
        pd.DataFrame(
            {
                "nomBeneficiaire": ["Association A", "Association B"],
                "montant": ["100", "200"],
                "conditionsVersement": ["UNIQUE", "ECHELONNE"],
            }
        )
    )
    return manager, SQLValidator(manager)


@pytest.mark.parametrize(
    "query",
    [
        "SELECT COUNT(*) AS n FROM dataset",
        "SELECT SUM(TRY_CAST(montant AS DOUBLE)) FROM dataset",
        "SELECT nomBeneficiaire FROM dataset WHERE montant <> '' ORDER BY nomBeneficiaire",
        "WITH x AS (SELECT montant FROM dataset) SELECT * FROM x",
        "SELECT 'DROP TABLE' AS text_value FROM dataset",
        "SELECT COUNT(*) FROM dataset;",
        "SELECT COUNT(*) FROM dataset WHERE montant IS NULL OR montant = ''",
    ],
)
def test_accepts_single_read_queries_and_safe_literals(database, query: str) -> None:
    _, validator = database
    validated = validator.validate(query)
    assert validated.sql
    assert validated.schema_fingerprint


@pytest.mark.parametrize(
    "query",
    [
        "DELETE FROM dataset",
        "DROP TABLE dataset",
        "UPDATE dataset SET montant = '0'",
        "INSERT INTO dataset VALUES ('x')",
        "ALTER TABLE dataset ADD COLUMN x INT",
        "CREATE TABLE other AS SELECT * FROM dataset",
        "COPY dataset TO 'out.csv'",
        "ATTACH 'other.db' AS other",
        "DETACH other",
        "PRAGMA show_tables",
        "SELECT COUNT(*) FROM dataset; DELETE FROM dataset",
        "SELECT * FROM unknown_table",
        "SELECT unknown_column FROM dataset",
        "SELECT * FROM read_csv('private.csv')",
        "SELECT read_parquet('private.parquet')",
        "SELECT RANDOM() FROM dataset",
        "SELECT NEXTVAL('sequence') FROM dataset",
        "SELECT * FROM main.dataset",
        "SELECT * FROM dataset WHERE nomBeneficiaire = 'A' OR 1=1; SELECT 2",
        "SELEC FROM dataset",
        "WITH dataset AS (SELECT * FROM dataset) SELECT * FROM dataset",
    ],
)
def test_rejects_unsafe_unknown_or_unparsed_queries(database, query: str) -> None:
    _, validator = database
    with pytest.raises(SQLValidationError):
        validator.validate(query)


def test_rejects_unknown_column_inside_cte_and_ambiguous_columns(database) -> None:
    _, validator = database
    with pytest.raises(SQLValidationError):
        validator.validate("WITH x AS (SELECT missing FROM dataset) SELECT * FROM x")
    with pytest.raises(SQLValidationError):
        validator.validate(
            "SELECT montant FROM dataset a JOIN dataset b ON a.montant = b.montant"
        )


def test_validates_schema_changes_on_every_call(database) -> None:
    manager, validator = database
    original = validator.validate("SELECT montant FROM dataset")
    manager.register_dataframe(pd.DataFrame({"different": ["x"]}))
    with pytest.raises(SQLValidationError):
        validator.validate(original.sql)
