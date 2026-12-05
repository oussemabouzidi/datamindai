from __future__ import annotations

import json

import pandas as pd
import pytest

from src.profiling.anomaly_detector import anomalies_to_dict, detect_anomalies
from src.profiling.profiler import profile_dataframe, profile_to_json, profile_to_markdown


def test_profile_missing_empty_constant_numeric_and_categories() -> None:
    frame = pd.DataFrame(
        {
            "empty": ["", None, ""],
            "constant": ["x", "x", ""],
            "amount": ["1", "2", ""],
            "condition": ["A", "B", "A"],
        }
    )
    profile = profile_dataframe(frame)
    by_name = {column.name: column for column in profile.columns}
    assert (profile.row_count, profile.column_count) == (3, 4)
    assert profile.missing_cells == 5
    assert profile.completeness_rate == pytest.approx(7 / 12)
    assert profile.exact_duplicate_rows == 0
    assert by_name["empty"].is_entirely_empty
    assert by_name["constant"].is_constant
    assert by_name["amount"].numeric_statistics == {
        "count": 2,
        "min": 1.0,
        "max": 2.0,
        "mean": 1.5,
        "median": 1.5,
        "standard_deviation_sample": pytest.approx(0.7071067811865476),
        "q1": 1.25,
        "q2": 1.5,
        "q3": 1.75,
    }
    assert [(item.value, item.count) for item in by_name["condition"].category_frequencies] == [("A", 2), ("B", 1)]
    assert frame.loc[2, "amount"] == ""


def test_profile_counts_exact_duplicate_rows() -> None:
    frame = pd.DataFrame({"label": ["A", "A", "B"], "number": ["1", "1", "2"]})
    assert profile_dataframe(frame).exact_duplicate_rows == 1


def test_category_frequency_truncation_is_explicit() -> None:
    frame = pd.DataFrame({"condition": ["A", "B", "C", "D"]})
    profile = profile_dataframe(frame, category_limit=2)
    column = profile.columns[0]
    assert len(column.category_frequencies) == 2
    assert column.category_frequencies_truncated
    assert "top 2 sur 4" in profile_to_markdown(profile)


def test_profile_zero_cells_has_undefined_completeness() -> None:
    profile = profile_dataframe(pd.DataFrame())
    assert profile.row_count == 0
    assert profile.column_count == 0
    assert profile.completeness_rate is None


def test_profile_serializes_deterministically_to_json_and_markdown() -> None:
    profile = profile_dataframe(pd.DataFrame({"montant": ["10", "20"]}))
    anomalies = anomalies_to_dict(detect_anomalies(pd.DataFrame({"montant": ["1", "2", "3", "4", "100"]})))
    serialized = profile_to_json(profile, anomalies=anomalies)
    assert json.loads(serialized)["row_count"] == 2
    assert json.loads(serialized)["anomalies"] == anomalies
    assert serialized == profile_to_json(profile, anomalies=anomalies)
    markdown = profile_to_markdown(profile, anomalies=anomalies)
    assert "# Rapport de profilage" in markdown
    assert "complétude" in markdown.lower()
    assert "Anomalies à vérifier" in markdown
