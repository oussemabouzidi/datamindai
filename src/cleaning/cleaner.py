"""Controlled, preview-first cleaning with an immutable raw snapshot."""

from __future__ import annotations

import json
import re
import uuid
from collections import Counter
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from statistics import median
from typing import Any, Literal

import pandas as pd

from src.ingestion.schema_detector import detect_schema


class CleaningError(ValueError):
    """Raised when a requested transformation is unsafe or unsupported."""


class StalePreviewError(CleaningError):
    """Raised when a preview no longer represents the current dataset version."""


@dataclass(frozen=True)
class CleaningPreview:
    preview_id: str
    revision: int
    operation: str
    column: str | None
    parameters: dict[str, Any]
    before_dataframe: pd.DataFrame
    after_dataframe: pd.DataFrame
    affected_rows: int
    affected_cells: int
    affected_row_positions: tuple[int, ...]
    failed_rows: int
    failed_examples: tuple[str, ...]
    warnings: tuple[str, ...]
    errors: tuple[str, ...]
    can_apply: bool


@dataclass(frozen=True)
class OperationLog:
    operation: str
    column: str | None
    parameters: dict[str, Any]
    affected_rows: int
    affected_cells: int
    timestamp_utc: str
    status: Literal["applied", "declined", "rejected", "reviewed", "restored", "no_change"]
    warnings: tuple[str, ...]
    errors: tuple[str, ...]
    failed_rows: int
    failed_examples: tuple[str, ...]


@dataclass(frozen=True)
class _PendingOperation:
    revision: int
    operation: str
    column: str | None
    parameters: dict[str, Any]
    after_dataframe: pd.DataFrame
    affected_rows: int
    affected_cells: int
    affected_row_positions: tuple[int, ...]
    failed_rows: int
    failed_examples: tuple[str, ...]
    warnings: tuple[str, ...]
    errors: tuple[str, ...]
    can_apply: bool
    review_only: bool = False


def _is_missing(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return value.strip() == ""
    result = pd.isna(value)
    return bool(result) if isinstance(result, (bool, type(pd.NA))) else False


def _parse_decimal(value: Any) -> Decimal:
    if isinstance(value, str):
        normalized = value.strip().replace("\u00a0", "").replace(" ", "")
        if "," in normalized and "." not in normalized:
            normalized = normalized.replace(",", ".")
        return Decimal(normalized)
    return Decimal(str(value))


def _changed_cells(before: pd.DataFrame, after: pd.DataFrame) -> tuple[int, int]:
    """Count changed rows/cells by index occurrence, including added/removed rows."""
    def row_keys(index: pd.Index) -> list[tuple[str, str, int]]:
        seen: Counter[tuple[str, str]] = Counter()
        keys: list[tuple[str, str, int]] = []
        for value in index.tolist():
            base = (type(value).__name__, "<missing-index>" if _is_missing(value) else repr(value))
            occurrence = seen[base]
            seen[base] += 1
            keys.append((base[0], base[1], occurrence))
        return keys

    before_keys = row_keys(before.index)
    after_keys = row_keys(after.index)
    before_positions = {key: position for position, key in enumerate(before_keys)}
    after_positions = {key: position for position, key in enumerate(after_keys)}
    common_row_keys = before_positions.keys() & after_positions.keys()
    before_column_positions = {column: position for position, column in enumerate(before.columns)}
    after_column_positions = {column: position for position, column in enumerate(after.columns)}
    common_columns = before_column_positions.keys() & after_column_positions.keys()
    changed_rows = 0
    changed_cells = 0
    for key in common_row_keys:
        row_changed = False
        for column in common_columns:
            left = before.iat[before_positions[key], before_column_positions[column]]
            right = after.iat[after_positions[key], after_column_positions[column]]
            try:
                equal = bool(left == right)
            except (TypeError, ValueError):
                equal = repr(left) == repr(right)
            if not equal:
                changed_cells += 1
                row_changed = True
        if row_changed:
            changed_rows += 1

    unmatched_rows = len(before_positions.keys() ^ after_positions.keys())
    changed_rows += unmatched_rows
    changed_cells += unmatched_rows * max(len(before.columns), len(after.columns))
    changed_cells += len(common_row_keys) * len(before_column_positions.keys() ^ after_column_positions.keys())
    return changed_rows, changed_cells


class CleaningSession:
    """Own raw and transformed snapshots and require explicit approval per change."""

    def __init__(self, dataframe: pd.DataFrame) -> None:
        if not dataframe.columns.is_unique:
            raise CleaningError("Le nettoyage exige des noms de colonnes uniques.")
        self._raw_dataframe = dataframe.copy(deep=True)
        self._transformed_dataframe = dataframe.copy(deep=True)
        self._revision = 0
        self._pending: dict[str, _PendingOperation] = {}
        self._journal: list[OperationLog] = []

    @property
    def raw_dataframe(self) -> pd.DataFrame:
        """Return a copy of the original snapshot; callers cannot mutate session state."""
        return self._raw_dataframe.copy(deep=True)

    @property
    def transformed_dataframe(self) -> pd.DataFrame:
        """Return a copy of the current transformed version."""
        return self._transformed_dataframe.copy(deep=True)

    @property
    def revision(self) -> int:
        return self._revision

    @property
    def journal(self) -> tuple[OperationLog, ...]:
        return tuple(
            OperationLog(
                operation=entry.operation,
                column=entry.column,
                parameters=dict(entry.parameters),
                affected_rows=entry.affected_rows,
                affected_cells=entry.affected_cells,
                timestamp_utc=entry.timestamp_utc,
                status=entry.status,
                warnings=entry.warnings,
                errors=entry.errors,
                failed_rows=entry.failed_rows,
                failed_examples=entry.failed_examples,
            )
            for entry in self._journal
        )

    def journal_to_json(self, *, indent: int = 2) -> str:
        return json.dumps(
            [asdict(entry) for entry in self.journal],
            ensure_ascii=False,
            indent=indent,
            sort_keys=True,
            allow_nan=False,
        )

    def _require_column(self, column: str) -> None:
        if column not in self._transformed_dataframe.columns:
            raise CleaningError(f"La colonne « {column} » n’existe pas dans le dataset.")

    def _schema(self) -> dict[str, str]:
        return {item.name: item.logical_type for item in detect_schema(self._transformed_dataframe)}

    def _create_preview(
        self,
        *,
        operation: str,
        column: str | None,
        parameters: dict[str, Any],
        after_dataframe: pd.DataFrame,
        affected_rows: int,
        affected_cells: int,
        affected_row_positions: tuple[int, ...] = (),
        failed_rows: int = 0,
        failed_examples: tuple[str, ...] = (),
        warnings: tuple[str, ...] = (),
        errors: tuple[str, ...] = (),
        can_apply: bool = True,
        review_only: bool = False,
    ) -> CleaningPreview:
        preview_id = uuid.uuid4().hex
        before = self._transformed_dataframe.copy(deep=True)
        after = after_dataframe.copy(deep=True)
        pending = _PendingOperation(
            revision=self._revision,
            operation=operation,
            column=column,
            parameters=dict(parameters),
            after_dataframe=after,
            affected_rows=affected_rows,
            affected_cells=affected_cells,
            affected_row_positions=affected_row_positions,
            failed_rows=failed_rows,
            failed_examples=failed_examples,
            warnings=warnings,
            errors=errors,
            can_apply=can_apply,
            review_only=review_only,
        )
        self._pending[preview_id] = pending
        return CleaningPreview(
            preview_id=preview_id,
            revision=self._revision,
            operation=operation,
            column=column,
            parameters=dict(parameters),
            before_dataframe=before,
            after_dataframe=after.copy(deep=True),
            affected_rows=affected_rows,
            affected_cells=affected_cells,
            affected_row_positions=affected_row_positions,
            failed_rows=failed_rows,
            failed_examples=failed_examples,
            warnings=warnings,
            errors=errors,
            can_apply=can_apply,
        )

    def _log(
        self,
        pending: _PendingOperation,
        status: Literal["applied", "declined", "rejected", "reviewed", "restored", "no_change"],
    ) -> None:
        self._journal.append(
            OperationLog(
                operation=pending.operation,
                column=pending.column,
                parameters=dict(pending.parameters),
                affected_rows=pending.affected_rows,
                affected_cells=pending.affected_cells,
                timestamp_utc=datetime.now(timezone.utc).isoformat(),
                status=status,
                warnings=pending.warnings,
                errors=pending.errors,
                failed_rows=pending.failed_rows,
                failed_examples=pending.failed_examples,
            )
        )

    def apply(self, preview: CleaningPreview, *, confirmed: bool) -> pd.DataFrame:
        """Apply a current preview only when explicitly confirmed by the caller."""
        pending = self._pending.get(preview.preview_id)
        if pending is None:
            raise StalePreviewError("Cette prévisualisation est inconnue ou a déjà été traitée.")
        if pending.revision != self._revision or preview.revision != self._revision:
            self._pending.pop(preview.preview_id, None)
            raise StalePreviewError("Le dataset a changé depuis la prévisualisation. Recalculez l’aperçu.")
        self._pending.pop(preview.preview_id, None)

        if not confirmed:
            self._log(pending, "declined")
            return self.transformed_dataframe
        if not pending.can_apply:
            self._log(pending, "rejected")
            return self.transformed_dataframe
        if pending.review_only:
            self._log(pending, "reviewed")
            return self.transformed_dataframe

        changed_rows, changed_cells = _changed_cells(self._transformed_dataframe, pending.after_dataframe)
        if changed_rows == 0 and changed_cells == 0:
            self._log(pending, "no_change")
            return self.transformed_dataframe
        self._transformed_dataframe = pending.after_dataframe.copy(deep=True)
        self._revision += 1
        self._log(pending, "applied")
        return self.transformed_dataframe

    def preview_drop_exact_duplicates(self) -> CleaningPreview:
        before = self._transformed_dataframe
        duplicate_mask = before.duplicated(keep="first")
        positions = tuple(int(position) for position, duplicate in enumerate(duplicate_mask.tolist()) if duplicate)
        after = before.loc[~duplicate_mask].copy()
        rows = len(positions)
        return self._create_preview(
            operation="drop_exact_duplicates",
            column=None,
            parameters={"keep": "first"},
            after_dataframe=after,
            affected_rows=rows,
            affected_cells=rows * len(before.columns),
            affected_row_positions=positions,
            warnings=("Les lignes ne seront retirées qu’après confirmation explicite.",) if rows else (),
        )

    def preview_trim_whitespace(
        self,
        *,
        columns: tuple[str, ...] | None = None,
        include_identifiers: bool = False,
    ) -> CleaningPreview:
        before = self._transformed_dataframe
        schema = self._schema()
        selected = list(columns) if columns is not None else [str(c) for c in before.columns]
        for column in selected:
            self._require_column(column)
            if schema[column] == "identifier" and not include_identifiers:
                raise CleaningError(
                    f"« {column} » est détectée comme identifiant. Demandez explicitement include_identifiers=True pour prévisualiser sa normalisation."
                )

        after = before.copy(deep=True)
        changed_positions: set[int] = set()
        changed_cells = 0
        for column in selected:
            for position, value in enumerate(before[column].tolist()):
                if isinstance(value, str):
                    trimmed = value.strip()
                    if trimmed != value:
                        after.iat[position, after.columns.get_loc(column)] = trimmed
                        changed_positions.add(position)
                        changed_cells += 1
        warnings = ()
        if include_identifiers and any(schema[column] == "identifier" for column in selected):
            warnings = ("Un identifiant sélectionné sera modifié uniquement si cette prévisualisation est confirmée.",)
        return self._create_preview(
            operation="trim_whitespace",
            column=",".join(selected) if selected else None,
            parameters={"columns": selected, "include_identifiers": include_identifiers},
            after_dataframe=after,
            affected_rows=len(changed_positions),
            affected_cells=changed_cells,
            affected_row_positions=tuple(sorted(changed_positions)),
            warnings=warnings,
        )

    def preview_convert_type(self, column: str, target_type: Literal["number", "integer", "category"]) -> CleaningPreview:
        self._require_column(column)
        schema_type = self._schema()[column]
        if schema_type == "identifier":
            raise CleaningError("La conversion d’un identifiant est interdite ; ses valeurs doivent rester des chaînes.")
        if target_type not in {"number", "integer", "category"}:
            raise CleaningError("Types acceptés : number, integer ou category. Utilisez preview_parse_dates pour une date.")

        before = self._transformed_dataframe
        original = before[column].tolist()
        after = before.copy(deep=True)
        failed_positions: list[int] = []
        converted: list[Any] = []

        if target_type in {"number", "integer"}:
            for position, value in enumerate(original):
                if _is_missing(value):
                    converted.append(value)
                    continue
                try:
                    number = _parse_decimal(value)
                    if not number.is_finite() or (target_type == "integer" and number != number.to_integral_value()):
                        raise InvalidOperation
                    converted.append(int(number) if target_type == "integer" else float(number))
                except (InvalidOperation, ValueError, TypeError, OverflowError):
                    failed_positions.append(position)
                    converted.append(value)
        else:
            converted = [value if _is_missing(value) else str(value) for value in original]

        errors: tuple[str, ...] = ()
        warnings: tuple[str, ...] = ()
        can_apply = True
        if failed_positions:
            errors = (
                f"Conversion annulée : {len(failed_positions)} valeur(s) ne respectent pas le type {target_type}. Aucune valeur de cette colonne ne sera modifiée.",
            )
            warnings = ("Les valeurs brutes sont toutes conservées tant qu’une conversion complète n’est pas possible.",)
            can_apply = False
            converted = original
        elif target_type == "category":
            after[column] = pd.Categorical(converted)
        else:
            after[column] = pd.Series(converted, index=before.index)

        changed_rows, changed_cells = _changed_cells(before[[column]], after[[column]])
        return self._create_preview(
            operation="convert_type",
            column=column,
            parameters={"target_type": target_type},
            after_dataframe=after,
            affected_rows=changed_rows,
            affected_cells=changed_cells,
            affected_row_positions=tuple(failed_positions),
            failed_rows=len(failed_positions),
            failed_examples=tuple(str(original[position]) for position in failed_positions[:5]),
            warnings=warnings,
            errors=errors,
            can_apply=can_apply,
        )

    def preview_parse_dates(
        self,
        column: str,
        *,
        date_format: str,
        confirm_semantics: bool = False,
    ) -> CleaningPreview:
        self._require_column(column)
        if not date_format.strip():
            raise CleaningError("Un format explicite, par exemple %d/%m/%Y, est requis pour parser les dates.")
        if self._schema()[column] == "identifier":
            raise CleaningError("Un identifiant ne peut pas être converti en date.")
        if re.search(r"reference|decision", column, re.I) and not confirm_semantics:
            raise CleaningError(
                f"La signification de « {column} » est ambiguë. Confirmez explicitement sa sémantique de date avant le parsing."
            )

        before = self._transformed_dataframe
        values = before[column].tolist()
        converted: list[Any] = []
        failed_positions: list[int] = []
        for position, value in enumerate(values):
            if _is_missing(value):
                converted.append(value)
                continue
            try:
                converted.append(pd.to_datetime(value, format=date_format, errors="raise"))
            except (ValueError, TypeError, OverflowError):
                failed_positions.append(position)
                converted.append(value)

        after = before.copy(deep=True)
        errors: tuple[str, ...] = ()
        warnings: tuple[str, ...] = ()
        can_apply = True
        if failed_positions:
            errors = (
                f"Parsing annulé : {len(failed_positions)} valeur(s) ne correspondent pas au format {date_format}. La colonne entière reste inchangée.",
            )
            warnings = (
                "Les séparateurs / n’ont pas été interprétés comme des séparateurs de dates multiples.",
                "Toutes les valeurs brutes sont conservées car le format ou la sémantique ne sont pas établis pour chaque ligne.",
            )
            can_apply = False
        else:
            after[column] = pd.Series(converted, index=before.index, dtype=object)

        changed_rows, changed_cells = _changed_cells(before[[column]], after[[column]])
        return self._create_preview(
            operation="parse_dates",
            column=column,
            parameters={"date_format": date_format, "confirm_semantics": confirm_semantics},
            after_dataframe=after,
            affected_rows=changed_rows,
            affected_cells=changed_cells,
            affected_row_positions=tuple(failed_positions),
            failed_rows=len(failed_positions),
            failed_examples=tuple(str(values[position]) for position in failed_positions[:5]),
            warnings=warnings,
            errors=errors,
            can_apply=can_apply,
        )

    def preview_missing_values(
        self,
        column: str,
        *,
        strategy: Literal["drop_rows", "fill_value", "fill_mean", "fill_median", "fill_mode"],
        fill_value: Any = None,
    ) -> CleaningPreview:
        self._require_column(column)
        allowed_strategies = {"drop_rows", "fill_value", "fill_mean", "fill_median", "fill_mode"}
        if strategy not in allowed_strategies:
            raise CleaningError("Stratégie non reconnue pour les valeurs manquantes.")
        schema_type = self._schema()[column]
        if schema_type == "identifier":
            raise CleaningError("Le traitement automatique des valeurs manquantes d’un identifiant est interdit.")
        before = self._transformed_dataframe
        series = before[column]
        missing_mask = series.map(_is_missing)
        positions = tuple(int(position) for position, missing in enumerate(missing_mask.tolist()) if missing)
        after = before.copy(deep=True)
        warnings: tuple[str, ...] = ()

        if strategy == "drop_rows":
            after = before.loc[~missing_mask].copy()
            cells = len(positions) * len(before.columns)
        elif not positions:
            cells = 0
            warnings = ("Aucune valeur manquante à traiter dans cette colonne.",)
        else:
            nonmissing = [value for value in series.tolist() if not _is_missing(value)]
            if not nonmissing:
                raise CleaningError("Cette colonne est entièrement vide : aucune valeur ne peut servir à une imputation.")
            if strategy == "fill_value":
                if _is_missing(fill_value):
                    raise CleaningError("La stratégie fill_value exige une valeur de remplacement explicite et non vide.")
                replacement = fill_value
            elif strategy in {"fill_mean", "fill_median"}:
                if schema_type != "numeric_measure":
                    raise CleaningError("La moyenne ou la médiane ne s’applique qu’à une mesure numérique détectée.")
                try:
                    numeric_values = [_parse_decimal(value) for value in nonmissing]
                    if not all(value.is_finite() for value in numeric_values):
                        raise InvalidOperation
                except (InvalidOperation, ValueError, TypeError) as exc:
                    raise CleaningError("Les valeurs observées ne permettent pas un calcul numérique fiable.") from exc
                replacement_number = (
                    sum(numeric_values, Decimal(0)) / Decimal(len(numeric_values))
                    if strategy == "fill_mean"
                    else Decimal(str(median(numeric_values)))
                )
                replacement = float(replacement_number)
            elif strategy == "fill_mode":
                counts = Counter(nonmissing)
                replacement = next(value for value in nonmissing if counts[value] == max(counts.values()))
            else:
                raise CleaningError("Stratégie non reconnue pour les valeurs manquantes.")
            # Pandas nullable/Arrow string columns reject a numeric fill value.
            # Use object storage for this explicitly approved mixed-source result.
            after[column] = after[column].astype(object)
            after.loc[missing_mask, column] = replacement
            cells = len(positions)

        if len(positions) == len(before) and strategy == "drop_rows":
            warnings = ("Cette opération retirerait toutes les lignes ; inspectez soigneusement l’aperçu avant confirmation.",)
        return self._create_preview(
            operation="handle_missing_values",
            column=column,
            parameters={"strategy": strategy, "fill_value": fill_value if strategy == "fill_value" else None},
            after_dataframe=after,
            affected_rows=len(positions),
            affected_cells=cells,
            affected_row_positions=positions,
            warnings=warnings,
        )

    def preview_harmonize_categories(self, column: str, mapping: dict[str, str]) -> CleaningPreview:
        self._require_column(column)
        schema_type = self._schema()[column]
        if schema_type == "identifier":
            raise CleaningError("Une colonne identifiant ne peut pas être harmonisée comme une catégorie.")
        if schema_type != "categorical":
            raise CleaningError(f"La colonne « {column} » est détectée comme {schema_type}, pas comme catégorielle.")
        if not mapping:
            raise CleaningError("La table de correspondance est vide.")
        if any(not isinstance(source, str) or not source.strip() for source in mapping):
            raise CleaningError("Chaque catégorie source doit être une chaîne non vide.")
        if any(not isinstance(target, str) or not target.strip() for target in mapping.values()):
            raise CleaningError("Chaque catégorie cible doit être une chaîne non vide.")

        before = self._transformed_dataframe
        present_values = {str(value) for value in before[column].tolist() if not _is_missing(value)}
        unknown = sorted(set(mapping) - present_values)
        if unknown:
            raise CleaningError(f"Catégorie(s) source absente(s) : {', '.join(unknown)}.")
        after = before.copy(deep=True)
        changed_positions: set[int] = set()
        changed_cells = 0
        for position, value in enumerate(before[column].tolist()):
            if isinstance(value, str) and value in mapping and value != mapping[value]:
                after.iat[position, after.columns.get_loc(column)] = mapping[value]
                changed_positions.add(position)
                changed_cells += 1
        return self._create_preview(
            operation="harmonize_categories",
            column=column,
            parameters={"mapping": dict(mapping)},
            after_dataframe=after,
            affected_rows=len(changed_positions),
            affected_cells=changed_cells,
            affected_row_positions=tuple(sorted(changed_positions)),
            warnings=("La correspondance est appliquée uniquement après confirmation de cet aperçu.",),
        )

    def preview_flag_outliers_iqr(self, column: str) -> CleaningPreview:
        self._require_column(column)
        if self._schema()[column] != "numeric_measure":
            raise CleaningError("Le contrôle IQR s’applique uniquement à une mesure numérique détectée.")
        before = self._transformed_dataframe
        values: list[float | None] = [_to_float_or_none(value) if not _is_missing(value) else None for value in before[column].tolist()]
        numeric_values = [value for value in values if value is not None]
        positions: tuple[int, ...] = ()
        warnings: tuple[str, ...] = ()
        if len(numeric_values) < 4:
            warnings = ("Au moins quatre valeurs numériques sont nécessaires pour le signal IQR.",)
        else:
            numeric = pd.Series(numeric_values, dtype="float64")
            q1 = float(numeric.quantile(0.25, interpolation="linear"))
            q3 = float(numeric.quantile(0.75, interpolation="linear"))
            spread = q3 - q1
            lower, upper = q1 - 1.5 * spread, q3 + 1.5 * spread
            positions = tuple(
                position for position, value in enumerate(values) if value is not None and (value < lower or value > upper)
            )
            warnings = (
                f"Signal statistique IQR avec bornes [{lower:g}, {upper:g}] ; aucune valeur ne sera supprimée ou modifiée.",
            )
        return self._create_preview(
            operation="flag_outliers_iqr",
            column=column,
            parameters={"method": "IQR", "multiplier": 1.5},
            after_dataframe=before.copy(deep=True),
            affected_rows=len(positions),
            affected_cells=0,
            affected_row_positions=positions,
            warnings=warnings,
            review_only=True,
        )

    def restore_raw(self) -> pd.DataFrame:
        """Restore the transformed dataset from the immutable raw snapshot."""
        before = self._transformed_dataframe
        rows, cells = _changed_cells(before, self._raw_dataframe)
        self._transformed_dataframe = self._raw_dataframe.copy(deep=True)
        self._revision += 1
        self._pending.clear()
        entry = _PendingOperation(
            revision=self._revision,
            operation="restore_raw",
            column=None,
            parameters={},
            after_dataframe=self._raw_dataframe.copy(deep=True),
            affected_rows=rows,
            affected_cells=cells,
            affected_row_positions=(),
            failed_rows=0,
            failed_examples=(),
            warnings=("La version transformée a été remplacée par la copie brute immuable.",),
            errors=(),
            can_apply=True,
        )
        self._log(entry, "restored")
        return self.transformed_dataframe


def _to_float_or_none(value: Any) -> float | None:
    try:
        number = _parse_decimal(value)
        return float(number) if number.is_finite() else None
    except (InvalidOperation, ValueError, TypeError, OverflowError):
        return None
