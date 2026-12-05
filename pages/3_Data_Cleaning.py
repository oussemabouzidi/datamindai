"""Controlled cleaning page: preview first, then explicit user approval."""

from __future__ import annotations

from dataclasses import asdict

import pandas as pd
import streamlit as st

from src.cleaning.cleaner import CleaningError, CleaningPreview, CleaningSession
from src.database.duckdb_manager import DatabaseError
from src.ingestion.schema_detector import detect_schema
from src.ui.layout import apply_theme, render_sidebar_status
from src.ui.session_state import sync_cleaning_revision


apply_theme()
render_sidebar_status()
st.title("Nettoyage des données")
session = st.session_state.get("cleaning_session")
if not isinstance(session, CleaningSession):
    st.info("Aucun fichier n’est chargé. Importez un fichier depuis « Accueil / Import » pour accéder au nettoyage.")
    st.stop()

st.caption(
    f"Fichier : {st.session_state.get('dataset_name', 'fichier importé')} · "
    f"Version transformée : {session.transformed_dataframe.shape[0]} lignes × "
    f"{session.transformed_dataframe.shape[1]} colonnes · version {session.revision}"
)

working = session.transformed_dataframe
schema = {item.name: item for item in detect_schema(working)}
columns = [str(column) for column in working.columns]
identifier_columns = [name for name, item in schema.items() if item.logical_type == "identifier"]
numeric_columns = [name for name, item in schema.items() if item.logical_type == "numeric_measure"]
category_columns = [name for name, item in schema.items() if item.logical_type == "categorical"]
available_actions = [
    "Supprimer les doublons exacts",
    "Normaliser les espaces",
    "Convertir un type",
    "Traiter les valeurs manquantes",
    "Harmoniser des catégories",
    "Parser une date",
    "Signaler les valeurs aberrantes (IQR)",
]
action = st.selectbox("Opération à prévisualiser", available_actions)

if action == "Supprimer les doublons exacts":
    if st.button("Prévisualiser la suppression des doublons"):
        st.session_state["cleaning_preview"] = session.preview_drop_exact_duplicates()

elif action == "Normaliser les espaces":
    trim_candidates = [name for name in columns if name not in identifier_columns]
    selected = st.multiselect("Colonnes à examiner", trim_candidates, default=trim_candidates)
    include_ids = st.checkbox("Inclure des identifiants (à vérifier soigneusement)", value=False)
    if include_ids:
        selected_ids = st.multiselect("Identifiants explicitement sélectionnés", identifier_columns)
        selected.extend(name for name in selected_ids if name not in selected)
    if st.button("Prévisualiser la normalisation"):
        try:
            st.session_state["cleaning_preview"] = session.preview_trim_whitespace(
                columns=tuple(selected),
                include_identifiers=include_ids,
            )
        except CleaningError as error:
            st.error(str(error))

elif action == "Convertir un type":
    candidates = [name for name in columns if name not in identifier_columns]
    if candidates:
        column = st.selectbox("Colonne", candidates)
        target = st.selectbox("Type cible", ("number", "integer", "category"))
        if st.button("Prévisualiser la conversion"):
            try:
                st.session_state["cleaning_preview"] = session.preview_convert_type(column, target)  # type: ignore[arg-type]
            except CleaningError as error:
                st.error(str(error))
    else:
        st.info("Aucune colonne non-identifiant n’est disponible pour cette conversion.")

elif action == "Traiter les valeurs manquantes":
    candidates = [name for name in columns if name not in identifier_columns]
    if candidates:
        column = st.selectbox("Colonne à traiter", candidates)
        strategy = st.selectbox(
            "Stratégie explicite",
            ("drop_rows", "fill_value", "fill_mean", "fill_median", "fill_mode"),
            format_func=lambda value: {
                "drop_rows": "Supprimer les lignes manquantes",
                "fill_value": "Remplacer par une valeur choisie",
                "fill_mean": "Remplacer par la moyenne (mesure numérique)",
                "fill_median": "Remplacer par la médiane (mesure numérique)",
                "fill_mode": "Remplacer par le mode",
            }[value],
        )
        fill_value = st.text_input("Valeur de remplacement", key="cleaning_fill_value") if strategy == "fill_value" else None
        if st.button("Prévisualiser le traitement"):
            try:
                st.session_state["cleaning_preview"] = session.preview_missing_values(
                    column,
                    strategy=strategy,  # type: ignore[arg-type]
                    fill_value=fill_value,
                )
            except CleaningError as error:
                st.error(str(error))
    else:
        st.info("Aucune colonne non-identifiant n’est disponible pour ce traitement.")

elif action == "Harmoniser des catégories":
    if category_columns:
        column = st.selectbox("Colonne catégorielle", category_columns)
        source_values = [str(value) for value in working[column].dropna().unique() if str(value).strip()]
        mapping_frame = pd.DataFrame({"catégorie source": source_values, "nouvelle catégorie": source_values})
        edited_mapping = st.data_editor(mapping_frame, hide_index=True, width="stretch", key="category_mapping")
        if st.button("Prévisualiser l’harmonisation"):
            mapping = {
                str(row["catégorie source"]): str(row["nouvelle catégorie"])
                for _, row in edited_mapping.iterrows()
                if str(row["catégorie source"]) != str(row["nouvelle catégorie"])
            }
            try:
                st.session_state["cleaning_preview"] = session.preview_harmonize_categories(column, mapping)
            except CleaningError as error:
                st.error(str(error))
    else:
        st.info("Aucune colonne catégorielle n’a été détectée.")

elif action == "Parser une date":
    candidates = [name for name in columns if name not in identifier_columns]
    if candidates:
        column = st.selectbox("Colonne date candidate", candidates)
        date_format = st.text_input("Format exact à appliquer", value="%d/%m/%Y", help="Exemple : %d/%m/%Y")
        confirm_semantics = st.checkbox("Je confirme que cette colonne représente bien une date métier")
        if st.button("Prévisualiser le parsing"):
            try:
                st.session_state["cleaning_preview"] = session.preview_parse_dates(
                    column,
                    date_format=date_format,
                    confirm_semantics=confirm_semantics,
                )
            except CleaningError as error:
                st.error(str(error))

elif action == "Signaler les valeurs aberrantes (IQR)":
    if numeric_columns:
        column = st.selectbox("Mesure numérique", numeric_columns)
        if st.button("Calculer le signal IQR"):
            try:
                st.session_state["cleaning_preview"] = session.preview_flag_outliers_iqr(column)
            except CleaningError as error:
                st.error(str(error))
    else:
        st.info("Aucune mesure numérique n’a été détectée.")

preview = st.session_state.get("cleaning_preview")
if isinstance(preview, CleaningPreview):
    st.divider()
    st.subheader("Prévisualisation avant / après")
    st.write(
        f"Opération : **{preview.operation}** · lignes concernées : **{preview.affected_rows}** · "
        f"cellules concernées : **{preview.affected_cells}**"
    )
    if preview.failed_rows:
        st.warning(f"Échecs de conversion : {preview.failed_rows}. Exemples : {', '.join(preview.failed_examples)}")
    for warning in preview.warnings:
        st.warning(warning)
    for error in preview.errors:
        st.error(error)
    before_col, after_col = st.columns(2)
    before_col.caption("Avant")
    before_col.dataframe(preview.before_dataframe.head(20), width="stretch")
    after_col.caption("Après proposé")
    after_col.dataframe(preview.after_dataframe.head(20), width="stretch")

    approve_col, decline_col = st.columns(2)
    if approve_col.button("Confirmer et appliquer", type="primary", disabled=not preview.can_apply):
        try:
            session.apply(preview, confirmed=True)
            sync_cleaning_revision(st.session_state)
            st.session_state.pop("cleaning_preview", None)
            st.rerun()
        except (CleaningError, DatabaseError) as error:
            st.error(f"La transformation n’a pas pu être publiée : {error}")
    if decline_col.button("Refuser cette transformation"):
        session.apply(preview, confirmed=False)
        st.session_state.pop("cleaning_preview", None)
        st.rerun()

st.divider()
st.subheader("Journal des opérations")
journal = session.journal
if journal:
    st.dataframe(pd.DataFrame([asdict(entry) for entry in journal]), width="stretch", hide_index=True)
    st.download_button(
        "Télécharger le journal JSON",
        data=session.journal_to_json(),
        file_name="journal_nettoyage.json",
        mime="application/json",
    )
else:
    st.caption("Aucune transformation n’a encore été acceptée ou refusée.")

if st.button("Restaurer la version brute", help="Remplace la version transformée par la copie initiale préservée."):
    try:
        session.restore_raw()
        sync_cleaning_revision(st.session_state)
        st.session_state.pop("cleaning_preview", None)
        st.rerun()
    except (CleaningError, DatabaseError) as error:
        st.error(f"La restauration n’a pas pu être publiée : {error}")
