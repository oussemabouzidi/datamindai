"""Load CSV and XLSX data without silently changing source values."""

from __future__ import annotations

import csv
import io
from zipfile import BadZipFile
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

import pandas as pd


class IngestionError(ValueError):
    """Base exception for errors that can be explained to an uploader."""


class UnsupportedFileError(IngestionError):
    """Raised when the filename extension is not supported."""


class EmptyFileError(IngestionError):
    """Raised when a file has no usable tabular data."""


class MalformedFileError(IngestionError):
    """Raised when the file cannot be interpreted as a rectangular table."""


@dataclass(frozen=True)
class ImportMetadata:
    """Facts about the import operation, not inferred business meaning."""

    file_name: str
    file_type: str
    encoding: str | None
    delimiter: str | None
    sheet_name: str | None
    sheet_names: tuple[str, ...]
    row_count: int
    column_count: int
    columns: tuple[str, ...]
    warnings: tuple[str, ...] = ()


def _read_source(source: str | Path | BinaryIO) -> tuple[str, bytes]:
    if isinstance(source, (str, Path)):
        path = Path(source)
        if not path.exists() or not path.is_file():
            raise IngestionError(f"Le fichier « {path.name} » est introuvable.")
        return path.name, path.read_bytes()

    name = getattr(source, "name", "fichier_sans_nom")
    if hasattr(source, "seek"):
        try:
            source.seek(0)
        except (OSError, ValueError):
            pass
    payload = source.read()
    if isinstance(payload, str):
        payload = payload.encode("utf-8")
    if not isinstance(payload, bytes):
        raise IngestionError("Le contenu du fichier n’a pas pu être lu comme des octets.")
    return Path(str(name)).name, payload


def _decode_csv(payload: bytes) -> tuple[str, str]:
    encodings = ("utf-8-sig", "utf-8", "cp1252") if payload.startswith(b"\xef\xbb\xbf") else ("utf-8", "cp1252")
    for encoding in encodings:
        try:
            return payload.decode(encoding), encoding
        except UnicodeDecodeError:
            continue
    # CP1252 decodes every byte except a few undefined code points; keep a clear error.
    raise MalformedFileError(
        "L’encodage du CSV n’est pas reconnu. Enregistrez-le en UTF-8 ou Windows-1252."
    )


def _detect_delimiter(text: str) -> str:
    sample = text[:8192]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=";,\t")
        return dialect.delimiter
    except csv.Error:
        first_line = next((line for line in text.splitlines() if line.strip()), "")
        counts = {candidate: first_line.count(candidate) for candidate in (";", ",", "\t")}
        delimiter, count = max(counts.items(), key=lambda item: item[1])
        if count == 0:
            return ","  # A one-column CSV has no observable delimiter.
        return delimiter


def _validate_csv(text: str, delimiter: str) -> list[str]:
    try:
        records = list(csv.reader(io.StringIO(text, newline=""), delimiter=delimiter, strict=True))
    except csv.Error as exc:
        raise MalformedFileError(f"Le CSV contient des guillemets ou des lignes mal formés : {exc}") from exc

    records = [record for record in records if record and any(cell.strip() for cell in record)]
    if not records:
        raise EmptyFileError("Le fichier CSV est vide ou ne contient aucune ligne exploitable.")

    header = records[0]
    if not header or any(not value.strip() for value in header):
        raise MalformedFileError("La ligne d’en-tête contient un nom de colonne vide.")
    if len(set(header)) != len(header):
        raise MalformedFileError("La ligne d’en-tête contient des noms de colonnes en double.")

    expected_width = len(header)
    for line_number, record in enumerate(records[1:], start=2):
        if len(record) != expected_width:
            raise MalformedFileError(
                f"La ligne {line_number} contient {len(record)} champ(s), "
                f"mais l’en-tête en définit {expected_width}. Vérifiez le séparateur et les guillemets."
            )
    if len(records) == 1:
        raise EmptyFileError("Le CSV contient un en-tête, mais aucune ligne de données.")
    return header


def _load_csv(payload: bytes, delimiter: str | None) -> tuple[pd.DataFrame, str, str]:
    if not payload:
        raise EmptyFileError("Le fichier CSV est vide.")
    text, encoding = _decode_csv(payload)
    chosen_delimiter = delimiter or _detect_delimiter(text)
    if chosen_delimiter not in {",", ";", "\t"}:
        raise IngestionError("Le séparateur doit être une virgule, un point-virgule ou une tabulation.")
    header = _validate_csv(text, chosen_delimiter)
    try:
        dataframe = pd.read_csv(
            io.StringIO(text),
            sep=chosen_delimiter,
            dtype=str,
            keep_default_na=False,
            na_filter=False,
            skip_blank_lines=True,
            on_bad_lines="error",
        )
    except (pd.errors.ParserError, pd.errors.EmptyDataError, ValueError) as exc:
        raise MalformedFileError(f"Le CSV n’a pas pu être lu : {exc}") from exc
    if list(dataframe.columns) != header:
        raise MalformedFileError("Les colonnes interprétées ne correspondent pas à l’en-tête CSV.")
    if dataframe.empty or dataframe.shape[1] == 0:
        raise EmptyFileError("Le CSV ne contient aucune ligne de données exploitable.")
    return dataframe, encoding, chosen_delimiter


def get_excel_sheet_names(source: str | Path | BinaryIO) -> tuple[str, ...]:
    """Return workbook sheet names so a caller can offer an explicit choice."""
    file_name, payload = _read_source(source)
    if Path(file_name).suffix.lower() != ".xlsx":
        raise UnsupportedFileError("La sélection de feuille est disponible uniquement pour les fichiers .xlsx.")
    if not payload:
        raise EmptyFileError("Le classeur Excel est vide.")
    try:
        workbook = pd.ExcelFile(io.BytesIO(payload), engine="openpyxl")
        return tuple(workbook.sheet_names)
    except (BadZipFile, ImportError, ValueError, OSError) as exc:
        raise MalformedFileError(f"Le classeur Excel n’a pas pu être ouvert : {exc}") from exc


def load_dataset(
    source: str | Path | BinaryIO,
    *,
    delimiter: str | None = None,
    sheet_name: str | int | None = None,
) -> tuple[pd.DataFrame, ImportMetadata]:
    """Load a CSV or XLSX as raw values and return import metadata.

    CSV cells are always strings; missing cells remain empty strings. For XLSX,
    values are read as strings where possible. Excel cells already stored as
    numeric identifiers may have lost leading zeros or precision before import.
    """
    file_name, payload = _read_source(source)
    extension = Path(file_name).suffix.lower()
    if extension not in {".csv", ".xlsx"}:
        raise UnsupportedFileError("Format non pris en charge. Choisissez un fichier .csv ou .xlsx.")
    if not payload:
        raise EmptyFileError("Le fichier fourni est vide.")

    if extension == ".csv":
        if sheet_name is not None:
            raise IngestionError("Le choix d’une feuille ne s’applique pas à un fichier CSV.")
        dataframe, encoding, chosen_delimiter = _load_csv(payload, delimiter)
        metadata = ImportMetadata(
            file_name=file_name,
            file_type="csv",
            encoding=encoding,
            delimiter=chosen_delimiter,
            sheet_name=None,
            sheet_names=(),
            row_count=len(dataframe),
            column_count=len(dataframe.columns),
            columns=tuple(str(column) for column in dataframe.columns),
        )
        return dataframe, metadata

    if delimiter is not None:
        raise IngestionError("Le choix d’un séparateur ne s’applique pas à un fichier Excel.")
    try:
        workbook = pd.ExcelFile(io.BytesIO(payload), engine="openpyxl")
        sheet_names = tuple(workbook.sheet_names)
        if not sheet_names:
            raise EmptyFileError("Le classeur Excel ne contient aucune feuille.")
        selected_sheet: str | int = sheet_name if sheet_name is not None else sheet_names[0]
        if isinstance(selected_sheet, str) and selected_sheet not in sheet_names:
            raise IngestionError(
                f"La feuille « {selected_sheet} » n’existe pas. Feuilles disponibles : {', '.join(sheet_names)}."
            )
        if isinstance(selected_sheet, int) and not 0 <= selected_sheet < len(sheet_names):
            raise IngestionError(f"L’index de feuille doit être compris entre 0 et {len(sheet_names) - 1}.")
        dataframe = pd.read_excel(
            workbook,
            sheet_name=selected_sheet,
            dtype=str,
            keep_default_na=False,
        )
    except IngestionError:
        raise
    except (BadZipFile, ImportError, ValueError, OSError, pd.errors.ParserError) as exc:
        raise MalformedFileError(f"Le classeur Excel n’a pas pu être lu : {exc}") from exc

    if dataframe.empty or dataframe.shape[1] == 0:
        raise EmptyFileError("La feuille Excel sélectionnée ne contient aucune ligne tabulaire.")
    if any(not str(column).strip() for column in dataframe.columns):
        raise MalformedFileError("La feuille Excel contient un nom de colonne vide.")
    if not dataframe.columns.is_unique:
        raise MalformedFileError("La feuille Excel contient des noms de colonnes en double.")

    selected_sheet_name = sheet_names[selected_sheet] if isinstance(selected_sheet, int) else selected_sheet
    metadata = ImportMetadata(
        file_name=file_name,
        file_type="xlsx",
        encoding=None,
        delimiter=None,
        sheet_name=selected_sheet_name,
        sheet_names=sheet_names,
        row_count=len(dataframe),
        column_count=len(dataframe.columns),
        columns=tuple(str(column) for column in dataframe.columns),
        warnings=(
            "Les cellules Excel stockées comme nombres peuvent avoir déjà perdu des zéros initiaux ou de la précision.",
        ),
    )
    return dataframe, metadata
