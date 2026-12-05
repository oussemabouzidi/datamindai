from __future__ import annotations

from io import BytesIO

import pandas as pd
import pytest

from src.ingestion.file_loader import (
    EmptyFileError,
    MalformedFileError,
    UnsupportedFileError,
    get_excel_sheet_names,
    load_dataset,
)


def upload(name: str, content: bytes) -> BytesIO:
    file_obj = BytesIO(content)
    file_obj.name = name  # type: ignore[attr-defined]
    return file_obj


def test_reads_semicolon_csv_and_preserves_empty_values() -> None:
    frame, metadata = load_dataset(upload("sample.csv", "id;name\n001;A\n002;\n".encode()))
    assert metadata.delimiter == ";"
    assert metadata.row_count == 2
    assert frame["id"].tolist() == ["001", "002"]
    assert frame["name"].tolist() == ["A", ""]


def test_reads_comma_csv_and_long_identifier_as_text() -> None:
    frame, metadata = load_dataset(upload("sample.csv", b"id,name\n000123456789012345678,Alpha\n"))
    assert metadata.delimiter == ","
    assert frame.loc[0, "id"] == "000123456789012345678"
    assert isinstance(frame.loc[0, "id"], str)


def test_detects_utf8_and_utf8_sig() -> None:
    regular = upload("utf8.csv", "nom;ville\nÉcole;Manosque\n".encode("utf-8"))
    regular_frame, regular_meta = load_dataset(regular)
    assert regular_meta.encoding == "utf-8"
    assert regular_frame.loc[0, "ville"] == "Manosque"

    bom = upload("utf8bom.csv", b"\xef\xbb\xbfnom;ville\nEcole;Manosque\n")
    _, bom_meta = load_dataset(bom)
    assert bom_meta.encoding == "utf-8-sig"


def test_reads_cp1252_csv() -> None:
    frame, metadata = load_dataset(upload("cp1252.csv", "nom;modalite\nÉcole;ÉCHELONNÉ\n".encode("cp1252")))
    assert metadata.encoding == "cp1252"
    assert frame.loc[0, "nom"] == "École"
    assert frame.loc[0, "modalite"] == "ÉCHELONNÉ"


@pytest.mark.parametrize("content", [b"", b"a;b\n"])
def test_rejects_empty_csv(content: bytes) -> None:
    with pytest.raises(EmptyFileError):
        load_dataset(upload("empty.csv", content))


@pytest.mark.parametrize(
    "content",
    [
        b"a;b\n1;2;3\n",
        b'a;b\n1;"unterminated\n',
        b"a;a\n1;2\n",
        b"a;;c\n1;2;3\n",
    ],
)
def test_rejects_malformed_csv(content: bytes) -> None:
    with pytest.raises(MalformedFileError):
        load_dataset(upload("malformed.csv", content))


def test_rejects_unsupported_file_type() -> None:
    with pytest.raises(UnsupportedFileError):
        load_dataset(upload("data.json", b'{"a":1}'))


def test_rejects_malformed_xlsx() -> None:
    pytest.importorskip("openpyxl")
    with pytest.raises(MalformedFileError):
        load_dataset(upload("broken.xlsx", b"not an Excel workbook"))


def test_excel_sheet_selection_and_identifiers() -> None:
    openpyxl = pytest.importorskip("openpyxl")
    from openpyxl import Workbook

    workbook = Workbook()
    first = workbook.active
    first.title = "Accueil"
    first.append(["idBeneficiaire", "label"])
    first.append(["000123", "premier"])
    second = workbook.create_sheet("Autre")
    second.append(["idBeneficiaire", "label"])
    second.append(["999999999999999", "second"])
    stream = BytesIO()
    workbook.save(stream)

    source = upload("multi.xlsx", stream.getvalue())
    assert get_excel_sheet_names(source) == ("Accueil", "Autre")
    frame, metadata = load_dataset(source, sheet_name="Autre")
    assert metadata.sheet_name == "Autre"
    assert frame.loc[0, "idBeneficiaire"] == "999999999999999"
    assert isinstance(frame.loc[0, "idBeneficiaire"], str)


def test_real_csv_integration() -> None:
    from pathlib import Path

    path = Path(__file__).resolve().parents[1] / "fichier-subvdeg-2025-au-format-data-gouv.csv"
    frame, metadata = load_dataset(path)
    assert frame.shape == (13, 16)
    assert metadata.encoding == "cp1252"
    assert metadata.delimiter == ";"
    assert metadata.columns == (
        "nomAttribuant",
        "idAttribuant",
        "dateConvention",
        "referenceDecision",
        "nomBeneficiaire",
        "idBeneficiaire",
        "rnaBeneficiaire",
        "objet",
        "montant",
        "nature",
        "conditionsVersement",
        "datesPeriodeVersement",
        "idRAE",
        "notificationUE",
        "pourcentageSubvention",
        "dispositifAide",
    )
    assert frame.loc[0, "idAttribuant"] == "2,10401E+13"
    assert frame.loc[0, "montant"] == "52575.32"
    assert frame["rnaBeneficiaire"].eq("").all()

    from src.ingestion.schema_detector import detect_schema

    inferred = {column.name: column.logical_type for column in detect_schema(frame)}
    assert inferred["idAttribuant"] == "identifier"
    assert inferred["idBeneficiaire"] == "identifier"
    assert inferred["montant"] == "numeric_measure"
    assert inferred["dateConvention"] == "date_candidate"
    assert inferred["referenceDecision"] == "date_candidate"
    assert inferred["datesPeriodeVersement"] == "date_sequence_candidate"
