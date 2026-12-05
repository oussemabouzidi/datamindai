from __future__ import annotations

from pathlib import Path

import pandas as pd

from src.ingestion.file_loader import load_dataset
from src.profiling.anomaly_detector import detect_anomalies


def test_detects_iqr_outlier_without_calling_it_an_error() -> None:
    frame = pd.DataFrame({"montant": ["10", "11", "12", "13", "14", "1000"]})
    anomalies = detect_anomalies(frame)
    outlier = next(item for item in anomalies if item.anomaly_type == "numeric_iqr_outlier")
    assert outlier.affected_rows == 1
    assert outlier.examples == ("1000",)
    assert outlier.severity == "warning"
    assert "pas une erreur métier" in outlier.explanation
    assert "ne pas supprimer" in outlier.recommendation


def test_detects_invalid_and_heterogeneous_dates() -> None:
    frame = pd.DataFrame({"dateConvention": ["01/02/2025", "2025-03-04", "31/02/2025", "bad"]})
    anomalies = detect_anomalies(frame)
    by_type = {item.anomaly_type: item for item in anomalies}
    assert by_type["unparseable_date"].affected_rows == 2
    assert by_type["heterogeneous_date_formats"].affected_rows == 1


def test_detects_scientific_identifier_and_rare_category() -> None:
    frame = pd.DataFrame(
        {
            "idBeneficiaire": ["1.234E+13", "12345678901234", "9.876E+13", "99999999999999"],
            "conditionVersement": ["A", "A", "A", "B"],
        }
    )
    anomalies = detect_anomalies(frame)
    by_type = {item.anomaly_type: item for item in anomalies}
    assert by_type["identifier_scientific_notation"].affected_rows == 2
    assert by_type["rare_categorical_value"].examples == ("B",)


def test_detects_potential_numeric_type_inconsistency() -> None:
    frame = pd.DataFrame({"amount_text": ["1", "2", "3", "unknown"]})
    anomaly = next(item for item in detect_anomalies(frame) if item.anomaly_type == "potential_type_inconsistency")
    assert anomaly.affected_rows == 1
    assert anomaly.examples == ("unknown",)


def test_real_dataset_profile_signals() -> None:
    path = Path(__file__).resolve().parents[1] / "fichier-subvdeg-2025-au-format-data-gouv.csv"
    dataframe, _ = load_dataset(path)
    before = dataframe.copy(deep=True)
    anomalies = detect_anomalies(dataframe)
    by_key = {(item.anomaly_type, item.column): item for item in anomalies}
    assert by_key[("numeric_iqr_outlier", "montant")].examples == ("1314950",)
    assert by_key[("identifier_scientific_notation", "idAttribuant")].affected_rows == 13
    assert by_key[("identifier_scientific_notation", "idBeneficiaire")].affected_rows == 12
    assert by_key[("heterogeneous_date_formats", "datesPeriodeVersement")].affected_rows == 4
    pd.testing.assert_frame_equal(dataframe, before)
