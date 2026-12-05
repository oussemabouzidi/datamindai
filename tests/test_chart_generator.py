from __future__ import annotations

from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from src.database.duckdb_manager import DuckDBManager
from src.database.query_executor import QueryExecutor
from src.database.sql_validator import SQLValidator
from src.ingestion.file_loader import load_dataset
from src.visualization.chart_generator import detect_result_types, generate_chart


def test_builds_bar_chart_from_query_result_without_reaggregation() -> None:
    results = pd.DataFrame({"group": ["A", "B"], "total": [10, 5]})
    chart = generate_chart(results, override="bar", title="Total", y_label="Montant", units="EUR")
    assert chart.chart_type == "bar"
    assert chart.figure is not None
    assert list(chart.figure.data[0].y) == [10, 5]
    assert chart.figure.layout.title.text == "Total"
    assert "EUR" in chart.figure.layout.yaxis.title.text
    assert "aucun recalcul" in chart.explanation


def test_selects_pie_for_few_nonnegative_categories_and_allows_bar_override() -> None:
    results = pd.DataFrame({"condition": ["unique", "échelonné"], "count": [4, 9]})
    automatic = generate_chart(results)
    assert automatic.chart_type == "pie"
    assert automatic.figure is not None
    assert list(automatic.figure.data[0].values) == [4, 9]

    overridden = generate_chart(results, override="bar")
    assert overridden.chart_type == "bar"


def test_rejects_pie_when_negative_or_too_many_categories() -> None:
    negative = pd.DataFrame({"name": ["A", "B"], "value": [-1, 2]})
    assert generate_chart(negative, override="pie").figure is None
    many = pd.DataFrame({"name": [f"g{i}" for i in range(6)], "value": range(1, 7)})
    assert generate_chart(many, override="pie").figure is None


def test_selects_line_only_for_native_datetime_values() -> None:
    results = pd.DataFrame(
        {"anything_named_date": pd.to_datetime(["2025-01-01", "2025-02-01"]), "value": [2, 3]}
    )
    chart = generate_chart(results)
    assert chart.chart_type == "line"
    assert chart.figure is not None

    text_dates = pd.DataFrame({"date": ["2025-01-01", "2025-02-01"], "value": [2, 3]})
    assert "date" not in detect_result_types(text_dates).dates
    assert generate_chart(text_dates, override="line").figure is None


def test_selects_scatter_and_histogram() -> None:
    scatter = generate_chart(pd.DataFrame({"x": [1, 2], "y": [4, 5]}))
    assert scatter.chart_type == "scatter"
    assert scatter.figure is not None

    histogram = generate_chart(pd.DataFrame({"value": [1.0, 2.0, 2.0]}))
    assert histogram.chart_type == "histogram"
    assert histogram.figure is not None
    assert histogram.figure.layout.yaxis.title.text == "Nombre de résultats"


def test_empty_null_complex_and_override_none_do_not_force_a_chart() -> None:
    assert generate_chart(pd.DataFrame()).figure is None
    assert generate_chart(pd.DataFrame({"all_null": [None, None]})).figure is None
    complex_result = pd.DataFrame({"a": ["x"], "b": ["y"], "m": [1]})
    assert generate_chart(complex_result).figure is None
    assert generate_chart(pd.DataFrame({"x": [1, 2]}), override="none").figure is None
    with pytest.raises(ValueError, match="Type de graphique"):
        generate_chart(pd.DataFrame({"x": [1, 2]}), override="heatmap")  # type: ignore[arg-type]


def test_category_limit_and_null_rows_are_reported() -> None:
    results = pd.DataFrame({"category": [f"g{i}" for i in range(25)] + [None], "value": list(range(25)) + [9]})
    chart = generate_chart(results, max_categories=10)
    assert chart.chart_type == "bar"
    assert chart.figure is not None
    assert len(chart.figure.data[0].x) == 10
    assert chart.omitted_categories == 15
    assert chart.excluded_null_rows == 1
    assert "tableau SQL reste complet" in chart.explanation


def test_duplicate_x_values_are_not_aggregated_silently() -> None:
    result = pd.DataFrame({"category": ["A", "A"], "measure": [2, 3]})
    assert generate_chart(result, override="bar").figure is None
    dates = pd.DataFrame({"when": [date(2025, 1, 1), date(2025, 1, 1)], "value": [2, 3]})
    assert generate_chart(dates, override="line").figure is None


def test_chart_is_built_from_actual_query_executor_result() -> None:
    csv_path = Path(__file__).resolve().parents[1] / "fichier-subvdeg-2025-au-format-data-gouv.csv"
    source, _ = load_dataset(csv_path)
    manager = DuckDBManager()
    manager.register_dataframe(source)
    validator = SQLValidator(manager)
    try:
        result = QueryExecutor(manager, validator=validator).execute(
            validator.validate(
                "SELECT nomBeneficiaire, SUM(TRY_CAST(montant AS DOUBLE)) AS montant_total "
                "FROM dataset GROUP BY nomBeneficiaire ORDER BY montant_total DESC"
            )
        )
        chart = generate_chart(result)
        assert chart.figure is not None
        assert chart.chart_type == "bar"
        assert list(chart.figure.data[0].x) == result["nomBeneficiaire"].tolist()
        assert list(chart.figure.data[0].y) == result["montant_total"].tolist()
    finally:
        manager.close()
