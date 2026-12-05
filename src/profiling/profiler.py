"""Reproducible descriptive profiling for tabular pandas DataFrames."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from decimal import Decimal, InvalidOperation
from typing import Any, Mapping, Sequence

import pandas as pd

from src.ingestion.schema_detector import ColumnSchema, detect_schema


@dataclass(frozen=True)
class CategoryFrequency:
    value: str
    count: int
    proportion: float


@dataclass(frozen=True)
class ColumnProfile:
    name: str
    physical_type: str
    detected_type: str
    row_count: int
    non_missing_count: int
    missing_count: int
    missing_rate: float | None
    distinct_count: int
    examples: tuple[str, ...]
    is_constant: bool
    is_entirely_empty: bool
    numeric_statistics: dict[str, float | int | None] | None
    category_frequencies: tuple[CategoryFrequency, ...]
    category_frequencies_truncated: bool
    type_confidence: float
    type_note: str | None


@dataclass(frozen=True)
class DatasetProfile:
    row_count: int
    column_count: int
    total_cells: int
    missing_cells: int
    missing_rate: float | None
    completeness_rate: float | None
    completeness_formula: str
    exact_duplicate_rows: int
    columns: tuple[ColumnProfile, ...]


def _is_missing(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return value.strip() == ""
    result = pd.isna(value)
    return bool(result) if isinstance(result, (bool, type(pd.NA))) else False


def _as_decimal(value: Any) -> Decimal:
    if isinstance(value, str):
        normalized = value.strip().replace("\u00a0", "").replace(" ", "")
        if "," in normalized and "." not in normalized:
            normalized = normalized.replace(",", ".")
        return Decimal(normalized)
    return Decimal(str(value))


def _non_missing(series: pd.Series) -> list[Any]:
    return [value for value in series.tolist() if not _is_missing(value)]


def _numeric_statistics(values: list[Any]) -> dict[str, float | int | None] | None:
    numbers: list[float] = []
    for value in values:
        try:
            number = _as_decimal(value)
            if not number.is_finite():
                return None
            numbers.append(float(number))
        except (InvalidOperation, ValueError, TypeError, OverflowError):
            return None
    if not numbers:
        return None

    numeric = pd.Series(numbers, dtype="float64")
    return {
        "count": len(numbers),
        "min": float(numeric.min()),
        "max": float(numeric.max()),
        "mean": float(numeric.mean()),
        "median": float(numeric.median()),
        "standard_deviation_sample": float(numeric.std(ddof=1)) if len(numbers) > 1 else None,
        "q1": float(numeric.quantile(0.25, interpolation="linear")),
        "q2": float(numeric.quantile(0.50, interpolation="linear")),
        "q3": float(numeric.quantile(0.75, interpolation="linear")),
    }


def _column_profile(
    series: pd.Series,
    schema: ColumnSchema,
    *,
    example_limit: int,
    category_limit: int,
) -> ColumnProfile:
    values = _non_missing(series)
    missing_count = len(series) - len(values)
    distinct_values = list(dict.fromkeys(values))
    missing_rate = missing_count / len(series) if len(series) else None
    numeric_stats = None
    frequencies: tuple[CategoryFrequency, ...] = ()
    frequencies_truncated = False

    if schema.logical_type == "numeric_measure":
        numeric_stats = _numeric_statistics(values)
    if schema.logical_type == "categorical" and values:
        counts = pd.Series([str(value) for value in values], dtype="string").value_counts()
        frequencies_truncated = len(counts) > category_limit
        frequencies = tuple(
            CategoryFrequency(
                value=str(value),
                count=int(count),
                proportion=float(count / len(values)),
            )
            for value, count in counts.head(category_limit).items()
        )

    return ColumnProfile(
        name=schema.name,
        physical_type=schema.physical_type,
        detected_type=schema.logical_type,
        row_count=len(series),
        non_missing_count=len(values),
        missing_count=missing_count,
        missing_rate=missing_rate,
        distinct_count=len(distinct_values),
        examples=tuple(str(value) for value in distinct_values[:example_limit]),
        is_constant=bool(values) and len(distinct_values) == 1,
        is_entirely_empty=not values,
        numeric_statistics=numeric_stats,
        category_frequencies=frequencies,
        category_frequencies_truncated=frequencies_truncated,
        type_confidence=schema.confidence,
        type_note=schema.note,
    )


def profile_dataframe(
    dataframe: pd.DataFrame,
    *,
    example_limit: int = 3,
    category_limit: int = 20,
) -> DatasetProfile:
    """Calculate descriptive profiles without mutating the supplied DataFrame.

    Empty strings and whitespace-only strings count as missing for quality
    metrics, but are left unchanged in ``dataframe``. Completeness is
    ``(total cells - missing cells) / total cells``. It is undefined for a
    DataFrame with zero cells and is returned as ``None`` in that case.
    """
    if example_limit < 0 or category_limit < 0:
        raise ValueError("Les limites d’exemples et de catégories doivent être positives ou nulles.")
    if not dataframe.columns.is_unique:
        raise ValueError("Le profilage exige des noms de colonnes uniques.")

    schemas = detect_schema(dataframe, example_limit=example_limit)
    column_profiles = tuple(
        _column_profile(
            dataframe[schema.name],
            schema,
            example_limit=example_limit,
            category_limit=category_limit,
        )
        for schema in schemas
    )

    row_count, column_count = dataframe.shape
    total_cells = row_count * column_count
    missing_cells = sum(column.missing_count for column in column_profiles)
    completeness_rate = (total_cells - missing_cells) / total_cells if total_cells else None
    missing_rate = missing_cells / total_cells if total_cells else None
    duplicate_rows = int(dataframe.duplicated(keep="first").sum()) if row_count else 0
    return DatasetProfile(
        row_count=row_count,
        column_count=column_count,
        total_cells=total_cells,
        missing_cells=missing_cells,
        missing_rate=missing_rate,
        completeness_rate=completeness_rate,
        completeness_formula="(nombre total de cellules - cellules manquantes) / nombre total de cellules",
        exact_duplicate_rows=duplicate_rows,
        columns=column_profiles,
    )


def profile_to_dict(profile: DatasetProfile) -> dict[str, Any]:
    """Convert a profile into JSON-compatible Python values."""
    return asdict(profile)


def profile_to_json(
    profile: DatasetProfile,
    *,
    anomalies: Sequence[Mapping[str, Any]] | None = None,
    indent: int = 2,
) -> str:
    """Serialize a profile as deterministic JSON (stable key order)."""
    payload = profile_to_dict(profile)
    if anomalies is not None:
        payload["anomalies"] = [dict(anomaly) for anomaly in anomalies]
    return json.dumps(
        payload,
        ensure_ascii=False,
        indent=indent,
        sort_keys=True,
        allow_nan=False,
    )


def profile_to_markdown(
    profile: DatasetProfile,
    *,
    anomalies: Sequence[Mapping[str, Any]] | None = None,
) -> str:
    """Render a compact human-readable profile report."""
    completeness = "Non défini" if profile.completeness_rate is None else f"{profile.completeness_rate:.2%}"
    missing_rate = "Non défini" if profile.missing_rate is None else f"{profile.missing_rate:.2%}"
    lines = [
        "# Rapport de profilage",
        "",
        f"- Lignes : {profile.row_count}",
        f"- Colonnes : {profile.column_count}",
        f"- Doublons complets : {profile.exact_duplicate_rows}",
        f"- Cellules manquantes : {profile.missing_cells}/{profile.total_cells} ({missing_rate})",
        f"- Complétude : {completeness}",
        f"- Formule : `{profile.completeness_formula}`",
        "",
        "## Colonnes",
        "",
        "| Colonne | Type probable | Manquants | Distincts | Constante | Vide |",
        "|---|---|---:|---:|:---:|:---:|",
    ]
    for column in profile.columns:
        safe_name = column.name.replace("|", "\\|")
        missing = "Non défini" if column.missing_rate is None else f"{column.missing_count} ({column.missing_rate:.1%})"
        lines.append(
            f"| `{safe_name}` | {column.detected_type} | {missing} | {column.distinct_count} "
            f"| {'Oui' if column.is_constant else 'Non'} | {'Oui' if column.is_entirely_empty else 'Non'} |"
        )
        if column.numeric_statistics is not None:
            stats = column.numeric_statistics
            lines.append(
                f"\n  Statistiques : min={stats['min']}, max={stats['max']}, moyenne={stats['mean']}, "
                f"médiane={stats['median']}, écart-type={stats['standard_deviation_sample']}, "
                f"Q1={stats['q1']}, Q2={stats['q2']}, Q3={stats['q3']}."
            )
        if column.category_frequencies:
            formatted = ", ".join(f"{item.value} ({item.count})" for item in column.category_frequencies)
            displayed = len(column.category_frequencies)
            suffix = f" (top {displayed} sur {column.distinct_count})" if column.category_frequencies_truncated else ""
            lines.append(f"\n  Fréquences catégorielles{suffix} : {formatted}.")
    if anomalies is not None:
        lines.extend(
            [
                "",
                "## Anomalies à vérifier",
                "",
                "| Type | Colonne | Lignes concernées | Gravité | Exemples | Explication | Recommandation |",
                "|---|---|---:|---|---|---|---|",
            ]
        )
        if not anomalies:
            lines.append("| Aucune anomalie détectée | — | 0 | — | — | — | — |")
        for anomaly in anomalies:
            fields = [
                str(anomaly.get("anomaly_type", "")),
                str(anomaly.get("column", "")),
                str(anomaly.get("affected_rows", 0)),
                str(anomaly.get("severity", "")),
                ", ".join(str(value) for value in anomaly.get("examples", [])),
                str(anomaly.get("explanation", "")),
                str(anomaly.get("recommendation", "")),
            ]
            safe_fields = [value.replace("|", "\\|").replace("\n", " ") for value in fields]
            lines.append("| " + " | ".join(safe_fields) + " |")
    return "\n".join(lines) + "\n"
