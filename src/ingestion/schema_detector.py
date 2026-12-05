"""Conservative column-type inference that never mutates source data."""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
import pandas as pd


@dataclass(frozen=True)
class ColumnSchema:
    """Probable logical type and basic observations for one source column."""

    name: str
    logical_type: str
    physical_type: str
    non_empty_count: int
    distinct_count: int
    examples: tuple[str, ...]
    confidence: float
    note: str | None = None


_IDENTIFIER_NAME = re.compile(r"(^id|identifiant|siret|siren|rna|(^|_)code)", re.I)
_DATE_FORMATS = ("%d/%m/%Y", "%Y-%m-%d", "%Y-%m-%d %H:%M:%S", "%d/%m/%Y %H:%M:%S")
_CATEGORY_NAME = re.compile(r"nom|nature|condition|notification|dispositif|type|statut|categorie", re.I)
_TEXT_NAME = re.compile(r"objet|description|commentaire|libelle|texte|adresse", re.I)


def _is_identifier(name: str) -> bool:
    normalized = re.sub(r"[^a-zA-Z0-9_ ]", "", name)
    return bool(_IDENTIFIER_NAME.search(normalized))


def _non_empty_values(series: pd.Series) -> list[str]:
    values: list[str] = []
    for value in series.tolist():
        if value is None or (not isinstance(value, str) and pd.isna(value)):
            continue
        text = str(value)
        if text.strip():
            values.append(text)
    return values


def _parse_decimal(value: str) -> Decimal:
    normalized = value.strip().replace(" ", "").replace("\u00a0", "")
    if "," in normalized and "." not in normalized:
        normalized = normalized.replace(",", ".")
    return Decimal(normalized)


def _matches_date(value: str) -> bool:
    from datetime import datetime

    for date_format in _DATE_FORMATS:
        try:
            datetime.strptime(value.strip(), date_format)
            return True
        except ValueError:
            continue
    return False


def _matches_date_sequence(value: str) -> bool:
    # Accept ISO dates joined by slash; do not split day/month dates this way.
    tokens = value.split("/")
    return len(tokens) > 1 and all(re.fullmatch(r"\d{4}-\d{2}-\d{2}", token) for token in tokens)


def _classify(name: str, values: list[str]) -> tuple[str, float, str | None]:
    if _is_identifier(name):
        return "identifier", 0.99, "Conservé comme identifiant textuel ; aucune conversion numérique."
    if not values:
        if _CATEGORY_NAME.search(name):
            return "categorical", 0.3, "Colonne vide ; catégorie suggérée par le nom uniquement, à confirmer."
        if _TEXT_NAME.search(name):
            return "text", 0.3, "Colonne vide ; texte suggéré par le nom uniquement, à confirmer."
        return "unknown", 0.0, "Colonne entièrement vide : type impossible à inférer."

    date_matches = sum(_matches_date(value) for value in values)
    sequence_matches = sum(_matches_date_sequence(value) for value in values)
    if date_matches == len(values):
        return "date_candidate", 0.9, "Format date reconnu ; la sémantique métier doit être confirmée."
    if sequence_matches == len(values):
        return "date_sequence_candidate", 0.85, "Séquence de dates ISO textuelle ; valeur source non transformée."
    if date_matches + sequence_matches == len(values):
        return (
            "date_sequence_candidate",
            0.8,
            "Formats de dates seuls et séquences mélangés ; valeur source non transformée.",
        )

    numeric_matches = 0
    for value in values:
        try:
            number = _parse_decimal(value)
            if number.is_finite():
                numeric_matches += 1
        except (InvalidOperation, ValueError):
            pass
    if numeric_matches == len(values):
        return "numeric_measure", 0.95, "Valeurs numériques analysables ; la colonne source reste inchangée."

    if _TEXT_NAME.search(name):
        return "text", 0.9, "Champ textuel identifié par son nom ; contenu conservé tel quel."

    distinct_count = len(set(values))
    if _CATEGORY_NAME.search(name) or (distinct_count <= 20 and distinct_count / len(values) <= 0.5):
        return "categorical", 0.8, "Valeurs traitées comme catégories probables, sans normalisation."
    return "text", 0.75, "Texte conservé tel quel ; type inféré à partir des valeurs observées."


def detect_schema(dataframe: pd.DataFrame, *, example_limit: int = 3) -> tuple[ColumnSchema, ...]:
    """Infer probable logical types without changing ``dataframe``.

    Identifiers are recognized before any numeric/date inference and are never
    parsed as numbers. Date-shaped names/values receive a candidate type only;
    the original column remains untouched and business semantics are not assumed.
    """
    if example_limit < 0:
        raise ValueError("example_limit doit être positif ou nul.")
    result: list[ColumnSchema] = []
    for column in dataframe.columns:
        name = str(column)
        series = dataframe[column]
        values = _non_empty_values(series)
        logical_type, confidence, note = _classify(name, values)
        examples = tuple(dict.fromkeys(values))[:example_limit]
        result.append(
            ColumnSchema(
                name=name,
                logical_type=logical_type,
                physical_type=str(series.dtype),
                non_empty_count=len(values),
                distinct_count=len(set(values)),
                examples=examples,
                confidence=confidence,
                note=note,
            )
        )
    return tuple(result)
