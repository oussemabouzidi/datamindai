"""Conservative Plotly Express chart selection for SQL result DataFrames."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from pandas.api.types import (
    is_bool_dtype,
    is_datetime64_any_dtype,
    is_numeric_dtype,
    is_object_dtype,
    is_string_dtype,
)


ChartType = Literal["bar", "line", "scatter", "histogram", "pie"]
ChartChoice = ChartType | Literal["none", "auto"] | None


@dataclass(frozen=True)
class ResultTypes:
    numeric: tuple[str, ...]
    dates: tuple[str, ...]
    categories: tuple[str, ...]
    empty: tuple[str, ...]


@dataclass(frozen=True)
class ChartBuildResult:
    figure: go.Figure | None
    chart_type: str | None
    detected_types: ResultTypes
    explanation: str
    x_column: str | None = None
    y_column: str | None = None
    omitted_categories: int = 0
    excluded_null_rows: int = 0


_ALLOWED_CHARTS = {"bar", "line", "scatter", "histogram", "pie"}


def _is_date_series(series: pd.Series) -> bool:
    if is_datetime64_any_dtype(series.dtype):
        return True
    values = series.dropna()
    if values.empty or is_string_dtype(series.dtype) or is_numeric_dtype(series.dtype):
        return False
    return all(isinstance(value, (date, datetime, pd.Timestamp)) for value in values)


def detect_result_types(dataframe: pd.DataFrame) -> ResultTypes:
    """Classify result columns by physical values/dtypes, never their names."""
    numeric: list[str] = []
    dates: list[str] = []
    categories: list[str] = []
    empty: list[str] = []
    for name in dataframe.columns:
        series = dataframe[name]
        if series.isna().all():
            empty.append(str(name))
        elif _is_date_series(series):
            dates.append(str(name))
        elif is_numeric_dtype(series.dtype) and not is_bool_dtype(series.dtype):
            numeric.append(str(name))
        elif is_bool_dtype(series.dtype) or is_object_dtype(series.dtype) or is_string_dtype(series.dtype):
            categories.append(str(name))
    return ResultTypes(tuple(numeric), tuple(dates), tuple(categories), tuple(empty))


def _pie_is_meaningful(dataframe: pd.DataFrame, category: str, measure: str) -> bool:
    values = pd.to_numeric(dataframe[measure], errors="coerce").dropna()
    categories = dataframe[category].dropna().nunique()
    return bool(
        1 < categories <= 5
        and not values.empty
        and (values >= 0).all()
        and float(values.sum()) > 0
    )


def _select_chart(dataframe: pd.DataFrame, types: ResultTypes, preferred: str | None) -> tuple[str | None, str]:
    if preferred in _ALLOWED_CHARTS:
        if preferred == "line" and len(types.dates) == 1 and len(types.numeric) == 1 and not types.categories:
            return preferred, "Type proposé compatible avec une colonne date native et une mesure numérique."
        if preferred == "scatter" and len(types.numeric) >= 2:
            return preferred, "Type proposé compatible avec au moins deux mesures numériques."
        if preferred == "histogram" and len(types.numeric) == 1:
            return preferred, "Type proposé compatible avec une mesure numérique."
        if preferred in {"bar", "pie"} and len(types.categories) == 1 and len(types.numeric) == 1:
            category, measure = types.categories[0], types.numeric[0]
            if preferred == "pie" and not _pie_is_meaningful(dataframe, category, measure):
                return None, "Le diagramme circulaire n’est pas pertinent pour des valeurs négatives, nulles ou trop nombreuses."
            return preferred, "Type proposé compatible avec une catégorie et une mesure numérique."

    if len(types.dates) == 1 and len(types.numeric) == 1 and not types.categories:
        return "line", "Série chronologique : une colonne de date typée et une mesure numérique."
    if len(types.categories) == 1 and len(types.numeric) == 1 and not types.dates:
        category, measure = types.categories[0], types.numeric[0]
        if _pie_is_meaningful(dataframe, category, measure):
            return "pie", "Parts positives réparties sur cinq catégories ou moins."
        return "bar", "Comparaison d’une mesure numérique par catégorie."
    if len(types.numeric) == 2 and not types.categories and not types.dates:
        return "scatter", "Relation descriptive entre deux mesures numériques."
    if len(types.numeric) == 1 and not types.categories and not types.dates:
        return "histogram", "Distribution d’une variable numérique unique."
    return None, "Les résultats sont vides, ambigus ou ne correspondent pas à un graphique sûr. Le tableau reste la sortie principale."


def generate_chart(
    dataframe: pd.DataFrame,
    *,
    suggested_type: str | None = None,
    override: ChartChoice = "auto",
    title: str | None = None,
    x_label: str | None = None,
    y_label: str | None = None,
    units: str | None = None,
    max_categories: int = 20,
) -> ChartBuildResult:
    """Build a chart strictly from a query result, without re-aggregating it.

    `override` may be ``auto``, ``none`` or a compatible chart type. The SQL
    result itself is only reduced for chart rendering when category count is
    above the visible-category cap; this is reported in the returned result.
    """
    if max_categories < 2:
        raise ValueError("max_categories doit être supérieur ou égal à 2.")
    types = detect_result_types(dataframe)
    if dataframe.empty:
        return ChartBuildResult(None, None, types, "Aucun résultat SQL à représenter.")
    if override == "none":
        return ChartBuildResult(None, None, types, "Affichage en tableau demandé.")
    if override not in (None, "auto") and override not in _ALLOWED_CHARTS:
        raise ValueError("Type de graphique non pris en charge.")

    requested = override if isinstance(override, str) and override in _ALLOWED_CHARTS else suggested_type
    chart_type, explanation = _select_chart(dataframe, types, requested)
    if isinstance(override, str) and override not in {"auto", "none"} and chart_type != override:
        return ChartBuildResult(None, None, types, "Le type choisi ne convient pas aux types et valeurs des résultats SQL.")
    if chart_type is None:
        return ChartBuildResult(None, None, types, explanation)

    frame = dataframe.copy(deep=True)
    omitted = 0
    excluded_null_rows = 0
    x_column: str | None = None
    y_column: str | None = None
    chart_title = title or "Résultats de la requête SQL"
    y_axis_label = y_label or "Valeur calculée par SQL"
    if units:
        y_axis_label = f"{y_axis_label} ({units})"

    try:
        if chart_type in {"bar", "pie"}:
            x_column, y_column = types.categories[0], types.numeric[0]
            required = [x_column, y_column]
            excluded_null_rows = int(frame[required].isna().any(axis=1).sum())
            frame = frame.dropna(subset=required)
            if frame.empty:
                return ChartBuildResult(None, None, types, "Aucune ligne complète pour les axes du graphique.", x_column, y_column, excluded_null_rows=excluded_null_rows)
            distinct_count = frame[x_column].nunique()
            if frame[x_column].duplicated().any():
                return ChartBuildResult(None, None, types, "Plusieurs mesures partagent une catégorie ; aucune agrégation n’a été inventée.", x_column, y_column, excluded_null_rows=excluded_null_rows)
            if chart_type == "pie" and (distinct_count > 5 or not _pie_is_meaningful(frame, x_column, y_column)):
                return ChartBuildResult(None, None, types, "Les parts ne sont pas interprétables pour ces résultats ; aucun graphique circulaire n’est forcé.", x_column, y_column, excluded_null_rows=excluded_null_rows)
            if chart_type == "bar" and distinct_count > max_categories:
                frame = frame.nlargest(max_categories, columns=y_column)
                omitted = distinct_count - frame[x_column].nunique()
                chart_title = f"{chart_title} — {max_categories} catégories affichées sur {distinct_count}"
            chart_title = title or f"{y_column} par {x_column}"
            if omitted:
                chart_title = f"{chart_title} — top {max_categories} sur {distinct_count}"
            if chart_type == "bar":
                figure = px.bar(
                    frame,
                    x=x_column,
                    y=y_column,
                    title=chart_title,
                    labels={x_column: x_label or x_column, y_column: y_axis_label},
                )
            else:
                figure = px.pie(
                    frame,
                    names=x_column,
                    values=y_column,
                    title=chart_title,
                    labels={x_column: x_label or x_column, y_column: y_axis_label},
                    hole=0.35,
                )
        elif chart_type == "line":
            x_column, y_column = types.dates[0], types.numeric[0]
            excluded_null_rows = int(frame[[x_column, y_column]].isna().any(axis=1).sum())
            frame = frame.dropna(subset=[x_column, y_column]).sort_values(x_column)
            if frame.empty:
                return ChartBuildResult(None, None, types, "Aucune paire date-mesure complète.", x_column, y_column, excluded_null_rows=excluded_null_rows)
            if frame[x_column].duplicated().any():
                return ChartBuildResult(None, None, types, "Plusieurs mesures partagent des dates ; aucune agrégation temporelle n’a été inventée.", x_column, y_column, excluded_null_rows=excluded_null_rows)
            figure = px.line(frame, x=x_column, y=y_column, markers=True, title=title or f"{y_column} selon {x_column}", labels={x_column: x_label or x_column, y_column: y_axis_label})
        elif chart_type == "scatter":
            x_column, y_column = types.numeric[:2]
            excluded_null_rows = int(frame[[x_column, y_column]].isna().any(axis=1).sum())
            frame = frame.dropna(subset=[x_column, y_column])
            if frame.empty:
                return ChartBuildResult(None, None, types, "Aucune paire numérique complète.", x_column, y_column, excluded_null_rows=excluded_null_rows)
            figure = px.scatter(frame, x=x_column, y=y_column, title=title or f"{y_column} selon {x_column}", labels={x_column: x_label or x_column, y_column: y_label or y_column})
        else:
            x_column = types.numeric[0]
            excluded_null_rows = int(frame[x_column].isna().sum())
            frame = frame.dropna(subset=[x_column])
            if frame.empty:
                return ChartBuildResult(None, None, types, "Aucune valeur numérique non nulle à distribuer.", x_column, excluded_null_rows=excluded_null_rows)
            figure = px.histogram(frame, x=x_column, title=title or f"Distribution de {x_column}", labels={x_column: x_label or f"{x_column}{f' ({units})' if units else ''}"})

        figure.update_layout(
            title_x=0.02,
            xaxis_title=x_label or x_column,
            yaxis_title=("Nombre de résultats" if chart_type == "histogram" else y_axis_label if chart_type != "pie" else None),
            legend_title_text=x_label or x_column if chart_type == "pie" else None,
            colorway=["#84A98C", "#CAD2C5", "#52796F", "#A3B18A", "#E7EDE3"],
            paper_bgcolor="#2F3E46",
            plot_bgcolor="#354F52",
            font={"color": "#CAD2C5"},
            title_font={"color": "#E7EDE3"},
        )
        figure.update_xaxes(gridcolor="rgba(202, 210, 197, .14)", zerolinecolor="rgba(202, 210, 197, .28)")
        figure.update_yaxes(gridcolor="rgba(202, 210, 197, .14)", zerolinecolor="rgba(202, 210, 197, .28)")
        if chart_type == "pie":
            figure.update_traces(textposition="inside", textinfo="label+percent")
        if excluded_null_rows:
            explanation += f" {excluded_null_rows} ligne(s) avec valeur(s) nulle(s) ignorée(s) dans le graphique ; le tableau SQL reste inchangé."
        if omitted:
            explanation += f" Affichage limité aux {max_categories} catégories aux valeurs les plus élevées ; le tableau SQL reste complet."
        explanation += " Les valeurs représentées sont celles renvoyées par SQL ; aucun recalcul ni regroupement n’est effectué."
        return ChartBuildResult(figure, chart_type, types, explanation, x_column, y_column, omitted, excluded_null_rows)
    except (KeyError, TypeError, ValueError, ArithmeticError) as exc:
        return ChartBuildResult(None, None, types, "Les colonnes de résultat ne permettent pas de construire ce graphique sans ambiguïté.")
