from __future__ import annotations

import json

import pandas as pd
import pytest

from src.cleaning.cleaner import CleaningError, CleaningSession, StalePreviewError


def test_duplicate_removal_requires_confirmation_and_is_logged() -> None:
    source = pd.DataFrame({"name": ["A", "A", "B"], "amount": ["1", "1", "2"]})
    session = CleaningSession(source)
    preview = session.preview_drop_exact_duplicates()

    assert preview.before_dataframe.shape == (3, 2)
    assert preview.after_dataframe.shape == (2, 2)
    assert preview.affected_rows == 1
    assert preview.affected_cells == 2
    assert session.transformed_dataframe.shape == (3, 2)

    session.apply(preview, confirmed=False)
    assert session.transformed_dataframe.shape == (3, 2)
    assert session.journal[-1].status == "declined"

    approved_preview = session.preview_drop_exact_duplicates()
    session.apply(approved_preview, confirmed=True)
    assert session.transformed_dataframe.shape == (2, 2)
    assert session.raw_dataframe.shape == (3, 2)
    assert session.journal[-1].status == "applied"
    assert session.journal[-1].affected_rows == 1
    assert session.journal[-1].timestamp_utc.endswith("+00:00")


def test_trim_whitespace_is_previewed_and_identifiers_require_explicit_choice() -> None:
    source = pd.DataFrame({"idBeneficiaire": ["00123 ", "00456"], "name": [" A ", "B"]})
    session = CleaningSession(source)
    with pytest.raises(CleaningError, match="identifiant"):
        session.preview_trim_whitespace()

    preview = session.preview_trim_whitespace(columns=("name",))
    assert preview.affected_rows == 1
    assert preview.affected_cells == 1
    assert preview.after_dataframe.loc[0, "name"] == "A"
    assert session.raw_dataframe.loc[0, "name"] == " A "
    session.apply(preview, confirmed=True)
    assert session.transformed_dataframe.loc[0, "name"] == "A"
    assert session.transformed_dataframe.loc[0, "idBeneficiaire"] == "00123 "

    id_preview = session.preview_trim_whitespace(columns=("idBeneficiaire",), include_identifiers=True)
    assert id_preview.after_dataframe.loc[0, "idBeneficiaire"] == "00123"
    assert id_preview.warnings


def test_numeric_conversion_success_and_failure_preserves_original_column() -> None:
    session = CleaningSession(pd.DataFrame({"amount": ["10.5", "20", ""]}))
    preview = session.preview_convert_type("amount", "number")
    assert preview.can_apply
    session.apply(preview, confirmed=True)
    assert session.transformed_dataframe["amount"].iloc[0] == 10.5
    assert session.transformed_dataframe["amount"].iloc[2] == ""

    failed_session = CleaningSession(pd.DataFrame({"amount": ["10", "unknown", "20"]}))
    failed = failed_session.preview_convert_type("amount", "number")
    assert not failed.can_apply
    assert failed.failed_rows == 1
    assert failed.failed_examples == ("unknown",)
    assert failed.after_dataframe["amount"].tolist() == ["10", "unknown", "20"]
    failed_session.apply(failed, confirmed=True)
    assert failed_session.transformed_dataframe["amount"].tolist() == ["10", "unknown", "20"]
    assert failed_session.journal[-1].status == "rejected"
    assert failed_session.journal[-1].failed_rows == 1
    assert failed_session.journal[-1].errors


def test_identifier_conversion_is_always_blocked() -> None:
    session = CleaningSession(pd.DataFrame({"idBeneficiaire": ["00123", "00456"]}))
    with pytest.raises(CleaningError, match="identifiant"):
        session.preview_convert_type("idBeneficiaire", "number")


def test_dates_require_explicit_format_and_confirmation_for_ambiguous_reference() -> None:
    session = CleaningSession(pd.DataFrame({"referenceDecision": ["25/05/2021", "25/05/2022"]}))
    with pytest.raises(CleaningError, match="ambiguë"):
        session.preview_parse_dates("referenceDecision", date_format="%d/%m/%Y")
    preview = session.preview_parse_dates(
        "referenceDecision",
        date_format="%d/%m/%Y",
        confirm_semantics=True,
    )
    session.apply(preview, confirmed=True)
    assert isinstance(session.transformed_dataframe.loc[0, "referenceDecision"], pd.Timestamp)


def test_mixed_or_ambiguous_date_parse_failure_keeps_every_source_value() -> None:
    source = pd.DataFrame(
        {"datesPeriodeVersement": ["12/11/2025", "2025-09-08/2025-11-17"]}
    )
    session = CleaningSession(source)
    preview = session.preview_parse_dates("datesPeriodeVersement", date_format="%d/%m/%Y")
    assert not preview.can_apply
    assert preview.failed_rows == 1
    assert any("/ n’ont pas été interprétés" in warning for warning in preview.warnings)
    session.apply(preview, confirmed=True)
    assert session.transformed_dataframe.equals(source)


def test_missing_values_require_strategy_and_empty_columns_cannot_be_imputed() -> None:
    session = CleaningSession(pd.DataFrame({"amount": ["10", "", "30"]}))
    preview = session.preview_missing_values("amount", strategy="fill_mean")
    assert preview.affected_rows == 1
    assert preview.affected_cells == 1
    session.apply(preview, confirmed=True)
    assert session.transformed_dataframe.loc[1, "amount"] == 20.0

    empty_session = CleaningSession(pd.DataFrame({"description": ["", ""]}))
    with pytest.raises(CleaningError, match="entièrement vide"):
        empty_session.preview_missing_values("description", strategy="fill_value", fill_value="indéfini")


def test_category_harmonization_requires_preview_and_confirmation() -> None:
    session = CleaningSession(pd.DataFrame({"conditionsVersement": ["UNIQUE", "unique", "UNIQUE"]}))
    preview = session.preview_harmonize_categories("conditionsVersement", {"unique": "UNIQUE"})
    assert preview.affected_rows == 1
    assert session.transformed_dataframe.loc[1, "conditionsVersement"] == "unique"
    session.apply(preview, confirmed=True)
    assert session.transformed_dataframe["conditionsVersement"].tolist() == ["UNIQUE"] * 3


def test_outliers_are_only_flagged_and_not_removed() -> None:
    source = pd.DataFrame({"montant": ["10", "11", "12", "13", "14", "1000"]})
    session = CleaningSession(source)
    preview = session.preview_flag_outliers_iqr("montant")
    assert preview.affected_rows == 1
    assert preview.affected_cells == 0
    assert preview.after_dataframe.equals(source)
    session.apply(preview, confirmed=True)
    assert session.transformed_dataframe.equals(source)
    assert session.journal[-1].status == "reviewed"


def test_restore_raw_and_journal_export() -> None:
    source = pd.DataFrame({"name": ["A", "A", "B"], "amount": ["1", "1", "2"]})
    session = CleaningSession(source)
    preview = session.preview_drop_exact_duplicates()
    session.apply(preview, confirmed=True)
    assert session.transformed_dataframe.shape[0] == 2
    restored = session.restore_raw()
    assert restored.equals(source)
    assert session.raw_dataframe.equals(source)
    assert session.journal[-1].status == "restored"
    assert session.journal[-1].affected_rows == 1
    assert session.journal[-1].affected_cells == 2
    assert json.loads(session.journal_to_json())[-1]["operation"] == "restore_raw"


def test_returned_raw_and_transformed_frames_cannot_mutate_session_state() -> None:
    source = pd.DataFrame({"label": ["original"]})
    session = CleaningSession(source)
    source.loc[0, "label"] = "changed after session creation"
    raw_view = session.raw_dataframe
    raw_view.loc[0, "label"] = "tampered"
    transformed_view = session.transformed_dataframe
    transformed_view.loc[0, "label"] = "also tampered"
    assert session.raw_dataframe.loc[0, "label"] == "original"
    assert session.transformed_dataframe.loc[0, "label"] == "original"


def test_stale_preview_cannot_overwrite_newer_transformation() -> None:
    session = CleaningSession(pd.DataFrame({"name": [" A ", " B "]}))
    first = session.preview_trim_whitespace()
    second = session.preview_trim_whitespace()
    session.apply(first, confirmed=True)
    with pytest.raises(StalePreviewError, match="changé"):
        session.apply(second, confirmed=True)
