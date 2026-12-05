from __future__ import annotations

import pandas as pd

from src.ingestion.schema_detector import detect_schema


def test_infers_identifier_date_measure_category_and_text_without_mutation() -> None:
    frame = pd.DataFrame(
        {
            "idBeneficiaire": ["000123", "000124"],
            "dateConvention": ["20/08/2024", "06/05/2025"],
            "montant": ["12.50", "30"],
            "conditionsVersement": ["UNIQUE", "ECHELONNE"],
            "objet": ["Aide pour sport", "Fonctionnement annuel"],
        }
    )
    before = frame.copy(deep=True)
    schema = {column.name: column for column in detect_schema(frame)}
    assert schema["idBeneficiaire"].logical_type == "identifier"
    assert schema["dateConvention"].logical_type == "date_candidate"
    assert schema["montant"].logical_type == "numeric_measure"
    assert schema["conditionsVersement"].logical_type == "categorical"
    assert schema["objet"].logical_type == "text"
    pd.testing.assert_frame_equal(frame, before)


def test_identifier_that_looks_numeric_is_never_inferred_as_measure() -> None:
    frame = pd.DataFrame({"id_long": ["001234567890123456789", "009876543210987654321"]})
    column = detect_schema(frame)[0]
    assert column.logical_type == "identifier"
    assert column.examples[0].startswith("00")


def test_empty_column_uses_only_low_confidence_name_hint_without_imputation() -> None:
    frame = pd.DataFrame({"rnaBeneficiaire": ["", ""], "dispositifAide": ["", ""]})
    columns = {column.name: column for column in detect_schema(frame)}
    assert columns["rnaBeneficiaire"].logical_type == "identifier"
    assert columns["rnaBeneficiaire"].non_empty_count == 0
    assert columns["rnaBeneficiaire"].distinct_count == 0
    assert columns["dispositifAide"].logical_type == "categorical"
    assert columns["dispositifAide"].confidence < 0.5
