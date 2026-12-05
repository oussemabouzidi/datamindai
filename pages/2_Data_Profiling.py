"""Dataset schema, quality profile, and anomaly review page."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from src.profiling.anomaly_detector import anomalies_to_dict, detect_anomalies
from src.profiling.profiler import profile_dataframe, profile_to_json, profile_to_markdown
from src.ui.layout import apply_theme, render_sidebar_status


apply_theme()
render_sidebar_status()
st.title("Profil des données")

dataframe = st.session_state.get("active_dataframe")
if not isinstance(dataframe, pd.DataFrame):
    st.info("Aucun fichier n’est chargé. Ouvrez « Accueil / Import » pour examiner la qualité des données.")
    st.stop()

st.caption(
    f"Fichier : {st.session_state.get('dataset_name', 'fichier chargé')} · "
    f"Version analysée : {st.session_state.get('dataset_revision', 0)}"
)
profile = profile_dataframe(dataframe)
anomalies = anomalies_to_dict(detect_anomalies(dataframe))

summary = st.columns(5)
summary[0].metric("Lignes", f"{profile.row_count:,}")
summary[1].metric("Colonnes", f"{profile.column_count:,}")
summary[2].metric("Cellules manquantes", f"{profile.missing_cells:,}")
summary[3].metric("Doublons exacts", f"{profile.exact_duplicate_rows:,}")
summary[4].metric(
    "Complétude",
    "Non définie" if profile.completeness_rate is None else f"{profile.completeness_rate:.1%}",
)
st.caption(f"Formule : `{profile.completeness_formula}`")

columns_tab, quality_tab, anomaly_tab, report_tab = st.tabs(
    ("Schéma et types", "Valeurs manquantes", "Anomalies et recommandations", "Exporter le rapport")
)

with columns_tab:
    columns_frame = pd.DataFrame(
        [
            {
                "Colonne": item.name,
                "Type physique": item.physical_type,
                "Type probable": item.detected_type,
                "Confiance": item.type_confidence,
                "Valeurs distinctes": item.distinct_count,
                "Constante": item.is_constant,
                "Entièrement vide": item.is_entirely_empty,
                "Exemples": " · ".join(item.examples),
                "Note": item.type_note or "",
            }
            for item in profile.columns
        ]
    )
    st.dataframe(columns_frame, width="stretch", hide_index=True)
    numeric = [item for item in profile.columns if item.numeric_statistics is not None]
    if numeric:
        st.markdown("#### Statistiques numériques descriptives")
        rows = [{"Colonne": item.name, **item.numeric_statistics} for item in numeric]
        st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)
    else:
        st.info("Aucune colonne numérique n’a été détectée sans conversion de données.")

with quality_tab:
    missing_frame = pd.DataFrame(
        [
            {
                "Colonne": item.name,
                "Valeurs manquantes": item.missing_count,
                "Taux manquant": item.missing_rate,
                "Valeurs renseignées": item.non_missing_count,
                "Entièrement vide": item.is_entirely_empty,
            }
            for item in profile.columns
        ]
    ).sort_values("Valeurs manquantes", ascending=False)
    st.dataframe(missing_frame, width="stretch", hide_index=True)
    st.caption("Les cellules vides ou contenant seulement des espaces sont comptées comme manquantes. Les données d’origine ne sont pas modifiées.")
    categorical = [item for item in profile.columns if item.category_frequencies]
    if categorical:
        selected = st.selectbox("Fréquences catégorielles", [item.name for item in categorical])
        item = next(column for column in categorical if column.name == selected)
        st.dataframe(
            pd.DataFrame([frequency.__dict__ for frequency in item.category_frequencies]),
            width="stretch",
            hide_index=True,
        )
        if item.category_frequencies_truncated:
            st.caption(f"Fréquences limitées aux catégories les plus fréquentes sur {item.distinct_count}.")

with anomaly_tab:
    if anomalies:
        anomaly_frame = pd.DataFrame(
            [
                {
                    "Signal": item["anomaly_type"],
                    "Colonne": item["column"],
                    "Lignes concernées": item["affected_rows"],
                    "Gravité indicative": item["severity"],
                    "Exemples": " · ".join(str(value) for value in item["examples"]),
                    "Explication": item["explanation"],
                    "Recommandation": item["recommendation"],
                }
                for item in anomalies
            ]
        )
        st.dataframe(anomaly_frame, width="stretch", hide_index=True)
        st.caption("Une anomalie détectée est un signal de vérification, pas une erreur métier établie.")
    else:
        st.success("Aucun signal d’anomalie n’a été produit par les règles actuelles.")

with report_tab:
    report_json = profile_to_json(profile, anomalies=anomalies)
    report_markdown = profile_to_markdown(profile, anomalies=anomalies)
    json_col, markdown_col = st.columns(2)
    json_col.download_button(
        "Télécharger JSON", report_json, "rapport_profilage.json", "application/json", width="stretch"
    )
    markdown_col.download_button(
        "Télécharger Markdown", report_markdown, "rapport_profilage.md", "text/markdown", width="stretch"
    )
