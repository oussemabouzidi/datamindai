"""In-memory DuckDB lifecycle and controlled dataset registration."""

from __future__ import annotations

import threading
from dataclasses import dataclass
from typing import Any

import duckdb
import pandas as pd


class DatabaseError(RuntimeError):
    """Safe, user-facing database lifecycle or registration failure."""


class DatabaseExecutionError(DatabaseError):
    """A validated read query failed inside DuckDB."""


class QueryTimeoutError(DatabaseExecutionError):
    """A running DuckDB query exceeded its execution time budget."""


@dataclass(frozen=True)
class SchemaColumn:
    name: str
    data_type: str
    nullable: bool


class DuckDBManager:
    """Own a single in-memory connection and the active table named ``dataset``."""

    TABLE_NAME = "dataset"
    _IMPORT_VIEW = "_datamind_import_dataframe"

    def __init__(self) -> None:
        try:
            self._connection = duckdb.connect(
                database=":memory:",
                config={"enable_external_access": False},
            )
        except duckdb.Error as exc:
            raise DatabaseError("Impossible d’initialiser la base analytique en mémoire.") from exc
        self._lock = threading.RLock()
        self._closed = False
        self._has_dataset = False

    @property
    def has_dataset(self) -> bool:
        self._ensure_open()
        return self._has_dataset

    def _ensure_open(self) -> None:
        if self._closed:
            raise DatabaseError("La connexion DuckDB est déjà fermée.")

    def register_dataframe(self, dataframe: pd.DataFrame) -> tuple[SchemaColumn, ...]:
        """Replace the active table atomically; source DataFrame remains untouched."""
        self._ensure_open()
        if dataframe.shape[1] == 0:
            raise DatabaseError("Le dataset doit contenir au moins une colonne.")
        if not dataframe.columns.is_unique:
            raise DatabaseError("Les noms de colonnes du dataset doivent être uniques.")
        if any(not str(column).strip() for column in dataframe.columns):
            raise DatabaseError("Les noms de colonnes vides ne peuvent pas être enregistrés dans DuckDB.")

        with self._lock:
            try:
                self._connection.register(self._IMPORT_VIEW, dataframe)
                self._connection.execute("BEGIN TRANSACTION")
                self._connection.execute(f'DROP TABLE IF EXISTS "{self.TABLE_NAME}"')
                self._connection.execute(
                    f'CREATE TABLE "{self.TABLE_NAME}" AS SELECT * FROM "{self._IMPORT_VIEW}"'
                )
                self._connection.execute("COMMIT")
                self._has_dataset = True
            except Exception as exc:
                try:
                    self._connection.execute("ROLLBACK")
                except duckdb.Error:
                    pass
                raise DatabaseError("Le dataset n’a pas pu être enregistré dans DuckDB.") from exc
            finally:
                try:
                    self._connection.unregister(self._IMPORT_VIEW)
                except duckdb.Error:
                    pass
        return self.get_schema()

    def get_schema(self) -> tuple[SchemaColumn, ...]:
        """Return column names and DuckDB physical types for the active table."""
        self._ensure_open()
        if not self._has_dataset:
            raise DatabaseError("Aucun dataset n’est actuellement enregistré dans DuckDB.")
        with self._lock:
            try:
                rows = self._connection.execute(
                    """
                    SELECT column_name, data_type, is_nullable
                    FROM information_schema.columns
                    WHERE table_schema = 'main' AND table_name = ?
                    ORDER BY ordinal_position
                    """,
                    [self.TABLE_NAME],
                ).fetchall()
            except duckdb.Error as exc:
                raise DatabaseError("Le schéma du dataset n’a pas pu être lu.") from exc
        return tuple(
            SchemaColumn(name=str(name), data_type=str(data_type), nullable=str(nullable).upper() == "YES")
            for name, data_type, nullable in rows
        )

    def _execute_read_dataframe(self, sql: str, *, timeout_seconds: float) -> pd.DataFrame:
        """Internal query primitive; public callers must go through QueryExecutor."""
        self._ensure_open()
        if timeout_seconds <= 0:
            raise ValueError("timeout_seconds doit être strictement positif.")
        interrupted = threading.Event()

        def interrupt_connection() -> None:
            interrupted.set()
            try:
                self._connection.interrupt()
            except duckdb.Error:
                pass

        timer = threading.Timer(timeout_seconds, interrupt_connection)
        timer.daemon = True
        with self._lock:
            timer.start()
            try:
                return self._connection.execute(sql).fetchdf()
            except duckdb.Error as exc:
                if interrupted.is_set():
                    raise QueryTimeoutError("La requête a dépassé le temps maximal autorisé.") from exc
                raise DatabaseExecutionError("DuckDB n’a pas pu exécuter la requête validée.") from exc
            finally:
                timer.cancel()
                timer.join(timeout=min(timeout_seconds, 0.1))

    def close(self) -> None:
        """Close the connection. Repeated calls are safe."""
        if self._closed:
            return
        with self._lock:
            if not self._closed:
                try:
                    self._connection.close()
                except duckdb.Error as exc:
                    raise DatabaseError("La connexion DuckDB n’a pas pu être fermée proprement.") from exc
                finally:
                    self._closed = True
                    self._has_dataset = False

    def __enter__(self) -> DuckDBManager:
        self._ensure_open()
        return self

    def __exit__(self, exc_type: Any, exc_value: Any, traceback: Any) -> None:
        self.close()
