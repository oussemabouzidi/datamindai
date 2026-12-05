"""Dynamic dashboard metrics composed from existing profiling and SQL modules."""

from __future__ import annotations

import re
from dataclasses import dataclass

import pandas as pd

from src.database.duckdb_manager import DuckDBManager
from src.database.query_executor import QueryExecutor
from src.database.sql_validator import SQLValidator
from src.ingestion.schema_detector import detect_schema
from src.profiling.profiler import DatasetProfile, profile_dataframe


@dataclass(frozen=True)
class DashboardSnapshot:
    profile: DatasetProfile
    numeric_column: str | None
    total: float | None
    average: float | None
    median: float | None
    distinct_column: str | None
    distinct_count: int | None
    filter_column: str | None
    filter_values: tuple[str, ...]
    category_counts: pd.DataFrame | None
    value_by_category: pd.DataFrame | None


_IDENTIFIER = re.compile(r"(^id|identifiant|siret|siren|rna|code)", re.I)


def _quote_identifier(value: str) -> str:
    return '"' + value.replace('"', '""') + '"'


def _numeric_expression(column: str) -> str:
    quoted = _quote_identifier(column)
    # Input remains untouched; common decimal commas are interpreted only in this query expression.
    return f"TRY_CAST(REPLACE(REPLACE(CAST({quoted} AS VARCHAR), ' ', ''), ',', '.') AS DOUBLE)"


def build_dashboard_snapshot(
    dataframe: pd.DataFrame,
    *,
    filter_column: str | None = None,
    selected_values: tuple[str, ...] = (),
    top_categories: int = 20,
) -> DashboardSnapshot:
    """Calculate dashboard figures from a filtered copy; never mutate session data."""
    if top_categories < 1:
        raise ValueError("top_categories doit être positif.")
    filtered = dataframe.copy(deep=True)
    schemas = detect_schema(filtered)
    eligible_filters = [
        item.name for item in schemas
        if item.logical_type == "categorical"
        and not _IDENTIFIER.search(item.name)
        and item.distinct_count > 1
    ]
    if filter_column not in eligible_filters:
        filter_column = None
        selected_values = ()
    filter_values: tuple[str, ...] = ()
    if filter_column and selected_values:
        filter_values = tuple(value for value in selected_values)
        filtered = filtered.loc[filtered[filter_column].astype("string").isin(filter_values)].copy()

    profile = profile_dataframe(filtered)
    schemas = detect_schema(filtered)
    numeric_columns = [item.name for item in schemas if item.logical_type == "numeric_measure"]
    categories = [
        item.name for item in schemas
        if item.logical_type == "categorical" and not _IDENTIFIER.search(item.name)
    ]
    beneficiary_column = next(
        (column for column in filtered.columns if re.search(r"beneficiaire|recipient", str(column), re.I)),
        None,
    )
    distinct_column = beneficiary_column if beneficiary_column in filtered.columns else (categories[0] if categories else None)
    filter_column_result = filter_column or next(
        (column for column in categories if re.search(r"condition|nature|type|statut|status", column, re.I)),
        categories[0] if categories else None,
    )
    numeric_column = numeric_columns[0] if numeric_columns else None

    total = average = median = None
    distinct_count = int(filtered[distinct_column].nunique(dropna=True)) if distinct_column else None
    category_counts = value_by_category = None

    if filtered.shape[1] == 0:
        return DashboardSnapshot(profile, numeric_column, total, average, median, distinct_column, distinct_count,
                                 filter_column_result, (), None, None)

    manager = DuckDBManager()
    try:
        manager.register_dataframe(filtered)
        validator = SQLValidator(manager)
        executor = QueryExecutor(manager, validator=validator, max_rows=max(top_categories, 100))
        if numeric_column:
            expression = _numeric_expression(numeric_column)
            stats = executor.execute(validator.validate(
                f"SELECT SUM({expression}) AS total, AVG({expression}) AS average, MEDIAN({expression}) AS median FROM dataset"
            ))
            if not stats.empty:
                row = stats.iloc[0]
                total = None if pd.isna(row["total"]) else float(row["total"])
                average = None if pd.isna(row["average"]) else float(row["average"])
                median = None if pd.isna(row["median"]) else float(row["median"])

        if filter_column_result:
            category = _quote_identifier(str(filter_column_result))
            category_counts = executor.execute(validator.validate(
                f"SELECT {category}, COUNT(*) AS nombre FROM dataset GROUP BY {category} ORDER BY nombre DESC LIMIT {top_categories}"
            ))
        if numeric_column and distinct_column:
            category = _quote_identifier(str(distinct_column))
            expression = _numeric_expression(numeric_column)
            value_by_category = executor.execute(validator.validate(
                f"SELECT {category}, SUM({expression}) AS valeur FROM dataset GROUP BY {category} ORDER BY valeur DESC LIMIT {top_categories}"
            ))
    finally:
        manager.close()

    return DashboardSnapshot(
        profile=profile,
        numeric_column=numeric_column,
        total=total,
        average=average,
        median=median,
        distinct_column=str(distinct_column) if distinct_column is not None else None,
        distinct_count=distinct_count,
        filter_column=str(filter_column_result) if filter_column_result is not None else None,
        filter_values=filter_values,
        category_counts=category_counts,
        value_by_category=value_by_category,
    )
