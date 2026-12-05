from __future__ import annotations

import pandas as pd
import pytest

from src.database.duckdb_manager import DatabaseError, DuckDBManager
from src.ingestion.file_loader import load_dataset


def test_registers_dataframe_and_exposes_real_schema_without_mutating_source() -> None:
    source = pd.DataFrame({"idBeneficiaire": ["00123", "00456"], "montant": ["12.5", "30"]})
    before = source.copy(deep=True)
    with DuckDBManager() as manager:
        schema = manager.register_dataframe(source)
        assert manager.has_dataset
        assert [(column.name, column.data_type) for column in schema] == [
            ("idBeneficiaire", "VARCHAR"),
            ("montant", "VARCHAR"),
        ]
        pd.testing.assert_frame_equal(source, before)


def test_reimport_replaces_dataset_and_schema() -> None:
    manager = DuckDBManager()
    try:
        manager.register_dataframe(pd.DataFrame({"old": [1, 2]}))
        schema = manager.register_dataframe(pd.DataFrame({"new": ["a"]}))
        assert [column.name for column in schema] == ["new"]
    finally:
        manager.close()


def test_rejects_duplicate_or_empty_column_names() -> None:
    manager = DuckDBManager()
    try:
        with pytest.raises(DatabaseError, match="uniques"):
            manager.register_dataframe(pd.DataFrame([[1, 2]], columns=["x", "x"]))
        with pytest.raises(DatabaseError, match="vides"):
            manager.register_dataframe(pd.DataFrame([[1]], columns=[""]))
    finally:
        manager.close()


def test_registers_real_dataset_and_preserves_identifier_text() -> None:
    from pathlib import Path

    path = Path(__file__).resolve().parents[1] / "fichier-subvdeg-2025-au-format-data-gouv.csv"
    dataframe, _ = load_dataset(path)
    manager = DuckDBManager()
    try:
        schema = manager.register_dataframe(dataframe)
        assert len(schema) == 16
        assert next(column for column in schema if column.name == "idBeneficiaire").data_type == "VARCHAR"
        row = manager._execute_read_dataframe(
            'SELECT "idBeneficiaire" FROM dataset LIMIT 1',
            timeout_seconds=2,
        )
        assert row.iloc[0, 0] == "3,17428E+13"
    finally:
        manager.close()


def test_closed_manager_rejects_operations_and_close_is_idempotent() -> None:
    manager = DuckDBManager()
    manager.close()
    manager.close()
    with pytest.raises(DatabaseError, match="fermée"):
        manager.get_schema()
