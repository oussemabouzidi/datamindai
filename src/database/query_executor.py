"""Execute revalidated read queries with result and time bounds."""

from __future__ import annotations

import time
from dataclasses import dataclass

import pandas as pd
import sqlglot
from sqlglot import exp

from src.database.duckdb_manager import (
    DatabaseExecutionError,
    DuckDBManager,
    QueryTimeoutError,
)
from src.database.sql_validator import SQLValidationError, SQLValidator, ValidatedQuery


class QueryExecutionError(RuntimeError):
    """Safe query failure suitable for display in the application."""


@dataclass(frozen=True)
class ExecutionInfo:
    rows_returned: int
    result_truncated: bool
    elapsed_seconds: float
    max_rows: int
    timeout_seconds: float


class QueryExecutor:
    """Only execute a query after validating it again against the active schema."""

    def __init__(
        self,
        manager: DuckDBManager,
        *,
        validator: SQLValidator | None = None,
        max_rows: int = 1_000,
        timeout_seconds: float = 5.0,
    ) -> None:
        if max_rows < 1:
            raise ValueError("max_rows doit être supérieur ou égal à 1.")
        if timeout_seconds <= 0:
            raise ValueError("timeout_seconds doit être strictement positif.")
        self._manager = manager
        self._validator = validator or SQLValidator(manager)
        self._max_rows = max_rows
        self._timeout_seconds = timeout_seconds
        self._last_execution_info: ExecutionInfo | None = None

    @property
    def last_execution_info(self) -> ExecutionInfo | None:
        return self._last_execution_info

    def execute(self, validated_query: ValidatedQuery) -> pd.DataFrame:
        """Execute a validated query and return at most ``max_rows`` records.

        The supplied validation token is not trusted by itself: its SQL is
        parsed, authorized and column-checked again immediately before execution.
        """
        if not isinstance(validated_query, ValidatedQuery):
            raise QueryExecutionError("La requête doit d’abord passer la validation SQL.")
        started = time.perf_counter()
        try:
            current_schema_query = self._validator.validate(validated_query.sql)
        except SQLValidationError as exc:
            raise QueryExecutionError("La validation SQL a échoué ; la requête n’a pas été exécutée.") from exc

        if current_schema_query.schema_fingerprint != validated_query.schema_fingerprint:
            raise QueryExecutionError("Le schéma du dataset a changé ; validez de nouveau la requête.")

        try:
            parsed = sqlglot.parse_one(current_schema_query.sql, read="duckdb")
            wrapped = (
                exp.select("*")
                .from_(parsed.subquery(alias="_datamind_limited_result"))
                .limit(self._max_rows + 1)
            )
            bounded_sql = wrapped.sql(dialect="duckdb", pretty=False)
            dataframe = self._manager._execute_read_dataframe(
                bounded_sql,
                timeout_seconds=self._timeout_seconds,
            )
        except QueryTimeoutError as exc:
            self._last_execution_info = ExecutionInfo(
                rows_returned=0,
                result_truncated=False,
                elapsed_seconds=time.perf_counter() - started,
                max_rows=self._max_rows,
                timeout_seconds=self._timeout_seconds,
            )
            raise QueryExecutionError(
                f"La requête a dépassé la limite de {self._timeout_seconds:g} seconde(s)."
            ) from exc
        except DatabaseExecutionError as exc:
            raise QueryExecutionError(
                "DuckDB n’a pas pu exécuter cette requête validée. Vérifiez les types et les expressions utilisés."
            ) from exc
        except Exception as exc:
            # Do not return parser internals, paths, or connection details.
            raise QueryExecutionError("La requête validée n’a pas pu être exécutée.") from exc

        truncated = len(dataframe) > self._max_rows
        if truncated:
            dataframe = dataframe.iloc[: self._max_rows].copy()
        elapsed = time.perf_counter() - started
        self._last_execution_info = ExecutionInfo(
            rows_returned=len(dataframe),
            result_truncated=truncated,
            elapsed_seconds=elapsed,
            max_rows=self._max_rows,
            timeout_seconds=self._timeout_seconds,
        )
        return dataframe
