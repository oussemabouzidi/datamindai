"""Conservative, explainable data-quality anomaly detection."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from typing import Literal

import pandas as pd

from src.ingestion.schema_detector import detect_schema
from src.profiling.profiler import _as_decimal, _is_missing

Severity = Literal["info", "warning", "high"]


@dataclass(frozen=True)
class Anomaly:
    anomaly_type: str
    column: str
    affected_rows: int
    examples: tuple[str, ...]
    severity: Severity
    explanation: str
    recommendation: str


_SCIENTIFIC_NOTATION = re.compile(r"^[+-]?\d+(?:[.,]\d+)?[eE][+-]?\d+$")
_DATE_COLUMN_NAME = re.compile(r"date|datetime|timestamp|periode|period", re.I)
_ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
_DMY_DATE = re.compile(r"\d{2}/\d{2}/\d{4}")


def _date_format(value: str) -> str | None:
    from datetime import datetime

    value = value.strip()
    if _ISO_DATE.fullmatch(value):
        try:
            datetime.strptime(value, "%Y-%m-%d")
            return "AAAA-MM-JJ"
        except ValueError:
            return None
    if _DMY_DATE.fullmatch(value):
        try:
            datetime.strptime(value, "%d/%m/%Y")
            return "JJ/MM/AAAA"
        except ValueError:
            return None

    tokens = value.split("/")
    if len(tokens) > 1 and all(_ISO_DATE.fullmatch(token) for token in tokens):
        return "séquence AAAA-MM-JJ séparée par /" if all(_date_format(token) for token in tokens) else None
    return None


def _sample(values: list[str], limit: int) -> tuple[str, ...]:
    return tuple(dict.fromkeys(values))[:limit]


def _to_number(value: object) -> float | None:
    try:
        number = _as_decimal(value)
        return float(number) if number.is_finite() else None
    except (ValueError, TypeError, ArithmeticError):
        return None


def detect_anomalies(
    dataframe: pd.DataFrame,
    *,
    example_limit: int = 3,
    rare_category_max_frequency: int = 1,
) -> tuple[Anomaly, ...]:
    """Detect review signals; no finding is treated as automatic proof of error."""
    if example_limit < 0 or rare_category_max_frequency < 1:
        raise ValueError("Les limites doivent être positives ou nulles (fréquence rare >= 1).")
    if not dataframe.columns.is_unique:
        raise ValueError("La détection d’anomalies exige des noms de colonnes uniques.")

    anomalies: list[Anomaly] = []
    schema = {column.name: column for column in detect_schema(dataframe)}

    for column_name in dataframe.columns:
        name = str(column_name)
        series = dataframe[column_name]
        values = [value for value in series.tolist() if not _is_missing(value)]
        strings = [str(value) for value in values]
        detected_type = schema[name].logical_type

        if detected_type == "numeric_measure":
            numbers = [number for value in values if (number := _to_number(value)) is not None]
            if len(numbers) >= 4:
                numeric = pd.Series(numbers, dtype="float64")
                q1 = float(numeric.quantile(0.25, interpolation="linear"))
                q3 = float(numeric.quantile(0.75, interpolation="linear"))
                spread = q3 - q1
                lower, upper = q1 - 1.5 * spread, q3 + 1.5 * spread
                outliers = [value for value in values if (number := _to_number(value)) is not None and (number < lower or number > upper)]
                if outliers:
                    anomalies.append(
                        Anomaly(
                            anomaly_type="numeric_iqr_outlier",
                            column=name,
                            affected_rows=len(outliers),
                            examples=_sample([str(value) for value in outliers], example_limit),
                            severity="warning",
                            explanation=(
                                f"Valeur(s) en dehors des bornes IQR [{lower:g}, {upper:g}] "
                                f"(Q1={q1:g}, Q3={q3:g}). C’est un signal statistique, pas une erreur métier établie."
                            ),
                            recommendation="Vérifier les unités, le contexte et la source ; ne pas supprimer automatiquement.",
                        )
                    )

        if detected_type == "identifier" or re.search(r"id|identifiant|siret|siren|rna|code", name, re.I):
            scientific = [value for value in strings if _SCIENTIFIC_NOTATION.fullmatch(value.strip())]
            if scientific:
                anomalies.append(
                    Anomaly(
                        anomaly_type="identifier_scientific_notation",
                        column=name,
                        affected_rows=len(scientific),
                        examples=_sample(scientific, example_limit),
                        severity="warning",
                        explanation="Certaines valeurs d’identifiant sont écrites en notation scientifique, susceptible de masquer une perte de précision ou une conversion antérieure.",
                        recommendation="Comparer à la source officielle ; conserver la chaîne brute et ne pas reconstruire les chiffres.",
                    )
                )

        is_date_column = detected_type in {"date_candidate", "date_sequence_candidate"} or bool(_DATE_COLUMN_NAME.search(name))
        if is_date_column and values:
            parsed_formats = [(str(value), _date_format(str(value))) for value in values]
            invalid = [value for value, fmt in parsed_formats if fmt is None]
            if invalid:
                anomalies.append(
                    Anomaly(
                        anomaly_type="unparseable_date",
                        column=name,
                        affected_rows=len(invalid),
                        examples=_sample(invalid, example_limit),
                        severity="warning",
                        explanation="Une ou plusieurs valeurs ne correspondent pas aux formats de date pris en charge (JJ/MM/AAAA, AAAA-MM-JJ ou séquence ISO séparée par /).",
                        recommendation="Vérifier le format et la sémantique auprès de la source ; garder les valeurs originales.",
                    )
                )
            valid_formats = [fmt for _, fmt in parsed_formats if fmt is not None]
            counts = pd.Series(valid_formats, dtype="string").value_counts()
            if len(counts) > 1:
                dominant = str(counts.index[0])
                minority_values = [value for value, fmt in parsed_formats if fmt is not None and fmt != dominant]
                anomalies.append(
                    Anomaly(
                        anomaly_type="heterogeneous_date_formats",
                        column=name,
                        affected_rows=len(minority_values),
                        examples=_sample(minority_values, example_limit),
                        severity="info",
                        explanation=f"Plusieurs formes valides sont présentes dans la colonne ; la forme majoritaire est « {dominant} ».",
                        recommendation="Documenter chaque format et n’appliquer un parsing qu’après validation de la signification du champ.",
                    )
                )

        if detected_type == "categorical" and values:
            counts = pd.Series(strings, dtype="string").value_counts()
            # Avoid flooding reports with rare labels in near-identifier columns.
            if len(counts) / len(values) <= 0.5:
                rare_values = [str(value) for value, count in counts.items() if int(count) <= rare_category_max_frequency]
                if rare_values:
                    rare_rows = sum(int(counts[value]) for value in rare_values)
                    anomalies.append(
                        Anomaly(
                            anomaly_type="rare_categorical_value",
                            column=name,
                            affected_rows=rare_rows,
                            examples=_sample(rare_values, example_limit),
                            severity="info",
                            explanation="Valeur(s) catégorielle(s) peu fréquente(s). La rareté seule ne signifie pas que la valeur est incorrecte.",
                            recommendation="Vérifier les libellés et le contexte ; ne regrouper les catégories qu’avec une règle métier explicite.",
                        )
                    )

        if detected_type not in {"identifier", "date_candidate", "date_sequence_candidate", "numeric_measure"} and len(values) >= 4:
            numeric_values = [(str(value), _to_number(value)) for value in values]
            parsed = [number for _, number in numeric_values if number is not None]
            ratio = len(parsed) / len(values)
            if 0.5 <= ratio < 1.0:
                invalid_values = [value for value, number in numeric_values if number is None]
                anomalies.append(
                    Anomaly(
                        anomaly_type="potential_type_inconsistency",
                        column=name,
                        affected_rows=len(invalid_values),
                        examples=_sample(invalid_values, example_limit),
                        severity="warning",
                        explanation=f"La majorité des valeurs ({ratio:.0%}) ressemble à un nombre, mais certaines ne peuvent pas être interprétées ainsi.",
                        recommendation="Confirmer le type métier et examiner les valeurs signalées avant toute conversion.",
                    )
                )

    return tuple(anomalies)


def anomalies_to_dict(anomalies: tuple[Anomaly, ...]) -> list[dict[str, object]]:
    """Convert anomaly records to JSON-compatible dictionaries."""
    converted: list[dict[str, object]] = []
    for anomaly in anomalies:
        item = asdict(anomaly)
        item["examples"] = list(anomaly.examples)
        converted.append(item)
    return converted
