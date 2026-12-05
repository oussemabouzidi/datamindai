"""Exploratory dashboard composed from profiling, DuckDB, and chart modules."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from src.dashboard.dashboard_service import build_dashboard_snapshot
from src.database.duckdb_manager import DatabaseError
from src.ingestion.schema_detector import detect_schema
from src.ui.layout import apply_theme, format_number, render_sidebar_status
from src.visualization.chart_generator import generate_chart


apply_theme()
render_sidebar_status()
st.title("Tableau de bord")

dataframe = st.session_state.get("active_dataframe")
if not isinstance(dataframe, pd.DataFrame):
    st.info("Aucun fichier n’est chargé. Ouvrez « Accueil / Import » pour commencer.")
    st.stop()

st.caption(
    f"Fichier analysé : {st.session_state.get('dataset_name', 'fichier chargé')} · "
    f"Version des données : {st.session_state.get('dataset_revision', 0)}"
)

schema = detect_schema(dataframe)
filter_columns = [
    item.name for item in schema
    if item.logical_type == "categorical" and item.distinct_count > 1
]
filter_column = None
selected_values: tuple[str, ...] = ()
with st.expander("Filtres", expanded=False):
    if filter_columns:
        selected_name = st.selectbox("Filtrer par catégorie", ["Aucun"] + filter_columns)
        if selected_name != "Aucun":
            filter_column = selected_name
            options = sorted(
                str(value) for value in dataframe[filter_column].dropna().unique()
            )
            chosen = st.multiselect("Valeurs à inclure", options)
            if chosen:
                selected_values = tuple(chosen)
            else:
                filter_column = None
                st.caption("Aucune sélection : toutes les catégories restent incluses.")
    else:
        st.caption("Aucune colonne catégorielle adaptée au filtrage n’a été détectée.")

try:
    snapshot = build_dashboard_snapshot(
        dataframe,
        filter_column=filter_column,
        selected_values=selected_values,
    )
except (DatabaseError, ValueError) as error:
    st.error(f"Le dashboard n’a pas pu être calculé : {error}")
    st.stop()

profile = snapshot.profile
st.caption(
    f"Vue affichée : {profile.row_count:,} lignes · filtres actifs : "
    f"{filter_column or 'aucun'}"
)

completeness = "Non disponible" if profile.completeness_rate is None else f"{profile.completeness_rate:.1%}"
missing = "Non disponible" if profile.missing_rate is None else f"{profile.missing_rate:.1%}"
kpi_columns = st.columns(4)
kpi_columns[0].metric("Lignes", f"{profile.row_count:,}")
kpi_columns[1].metric("Colonnes", f"{profile.column_count:,}")
kpi_columns[2].metric("Complétude", completeness, help=profile.completeness_formula)
kpi_columns[3].metric("Doublons exacts", f"{profile.exact_duplicate_rows:,}")

if snapshot.numeric_column:
    numeric_kpis = st.columns(3)
    total_label = f"Total · {snapshot.numeric_column}"
    numeric_kpis[0].metric(total_label, "Non disponible" if snapshot.total is None else format_number(snapshot.total))
    numeric_kpis[1].metric(f"Moyenne · {snapshot.numeric_column}", "Non disponible" if snapshot.average is None else format_number(snapshot.average))
    numeric_kpis[2].metric(f"Médiane · {snapshot.numeric_column}", "Non disponible" if snapshot.median is None else format_number(snapshot.median))
else:
    st.info("Aucune mesure numérique probable : les indicateurs de montant ne sont pas disponibles.")

if snapshot.distinct_column:
    st.caption(
        f"Valeurs distinctes de {snapshot.distinct_column} : "
        f"{snapshot.distinct_count if snapshot.distinct_count is not None else 'Non disponible'}"
    )
if profile.missing_cells:
    st.caption(f"Cellules manquantes : {profile.missing_cells:,} ({missing}).")

left, right = st.columns(2)
if snapshot.value_by_category is not None and not snapshot.value_by_category.empty:
    chart = generate_chart(
        snapshot.value_by_category,
        title=f"{snapshot.numeric_column} par {snapshot.distinct_column}",
        y_label=f"Somme de {snapshot.numeric_column}",
    )
    if chart.figure is not None:
        left.plotly_chart(chart.figure, width="stretch")
    else:
        left.info("Aucun graphique pertinent pour la répartition des mesures.")
else:
    left.info("La répartition des montants par catégorie n’est pas disponible pour ce fichier.")

if snapshot.category_counts is not None and not snapshot.category_counts.empty:
    chart = generate_chart(
        snapshot.category_counts,
        title=f"Nombre de lignes par {snapshot.filter_column}",
        y_label="Nombre de lignes",
    )
    if chart.figure is not None:
        right.plotly_chart(chart.figure, width="stretch")
    else:
        right.info("Aucun graphique pertinent pour la distribution catégorielle.")
else:
    right.info("Aucune distribution catégorielle n’est disponible.")

st.caption("Les indicateurs suivent la version des données et les filtres choisis. Les identifiants ne sont pas utilisés comme des montants.")
