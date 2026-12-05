"""Session-scoped dataset lifecycle helpers."""

from __future__ import annotations

from typing import Any

import pandas as pd

from src.cleaning.cleaner import CleaningSession
from src.database.duckdb_manager import DatabaseError, DuckDBManager


_DATASET_KEYS = (
    "raw_dataframe", "active_dataframe", "cleaning_session", "dataset_name",
    "import_metadata", "ai_history", "ai_pending_question", "ai_last_response",
    "cleaning_preview", "dataset_revision",
)


def install_dataset(session_state: Any, dataframe: pd.DataFrame, metadata: Any) -> tuple[DuckDBManager, tuple]:
    """Install a new dataset only after a new in-memory DuckDB table succeeds."""
    new_manager = DuckDBManager()
    try:
        schema = new_manager.register_dataframe(dataframe)
    except DatabaseError:
        new_manager.close()
        raise

    old_manager = session_state.get("duckdb_manager")
    if isinstance(old_manager, DuckDBManager):
        old_manager.close()
    for key in _DATASET_KEYS:
        session_state.pop(key, None)
    session_state["duckdb_manager"] = new_manager
    session_state["raw_dataframe"] = dataframe.copy(deep=True)
    session_state["active_dataframe"] = dataframe.copy(deep=True)
    session_state["cleaning_session"] = CleaningSession(dataframe)
    session_state["dataset_name"] = metadata.file_name
    session_state["import_metadata"] = metadata
    session_state["ai_history"] = []
    session_state["dataset_revision"] = 0
    return new_manager, schema


def sync_cleaning_revision(session_state: Any) -> None:
    """Publish an explicitly approved cleaning version as the active SQL dataset."""
    manager = session_state.get("duckdb_manager")
    cleaning = session_state.get("cleaning_session")
    if not isinstance(manager, DuckDBManager) or not isinstance(cleaning, CleaningSession):
        raise DatabaseError("La session de dataset active n’est pas disponible.")
    dataframe = cleaning.transformed_dataframe
    manager.register_dataframe(dataframe)
    session_state["active_dataframe"] = dataframe.copy(deep=True)
    session_state["dataset_revision"] = cleaning.revision
    session_state.pop("ai_history", None)
    session_state["ai_history"] = []
    session_state.pop("ai_last_response", None)


def clear_dataset(session_state: Any) -> None:
    manager = session_state.get("duckdb_manager")
    if isinstance(manager, DuckDBManager):
        manager.close()
    session_state.clear()
