"""Session-scoped conversation page for validated Text-to-SQL analysis."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from src.ai.llm_engine import (
    LLMConfigurationError,
    LLMError,
    LLMSettings,
    create_llm_engine,
)
from src.ai.result_summarizer import SummaryError, summarize_results
from src.ai.text_to_sql import AssistantStatus, TextToSQLService, TextToSQLError
from src.database.duckdb_manager import DuckDBManager
from src.ingestion.schema_detector import detect_schema
from src.ui.layout import apply_theme, render_sidebar_status
from src.visualization.chart_generator import generate_chart


apply_theme()
render_sidebar_status()
st.title("Assistant IA")
st.write("Posez une question sur le fichier chargé. Vous pourrez consulter la requête, son statut et les résultats qui justifient la réponse.")

dataframe = st.session_state.get("active_dataframe")
manager = st.session_state.get("duckdb_manager")
if not isinstance(dataframe, pd.DataFrame) or not isinstance(manager, DuckDBManager):
    st.info("Aucun fichier n’est chargé. Ouvrez « Accueil / Import » pour commencer une analyse avec l’assistant.")
    st.stop()

try:
    settings = LLMSettings.from_environment()
except LLMConfigurationError as error:
    settings = None
    st.warning(f"Configuration Groq invalide : {error}")

if settings is None or not settings.api_key:
    st.warning("L’assistant IA n’est pas configuré. Copiez `.env.example` vers `.env`, puis ajoutez votre clé Groq dans `GROQ_API_KEY`.")
else:
    st.caption(
        f"Assistant connecté à Groq · Modèle : {settings.model}. "
        "Le fichier reste en mémoire pendant cette session ; votre question, le schéma et un petit échantillon de données sont envoyés à Groq pour produire la réponse."
    )

columns = {item.name: item for item in detect_schema(dataframe)}
numeric = [name for name, item in columns.items() if item.logical_type == "numeric_measure"]
categories = [
    name for name, item in columns.items()
    if item.logical_type == "categorical" and item.distinct_count > 1
]
suggestions: list[str] = []
if numeric:
    suggestions.append(f"Quelle est la moyenne de {numeric[0]} ?")
if categories and numeric:
    suggestions.append(f"Comment {numeric[0]} se répartit-il selon {categories[0]} ?")
if categories:
    suggestions.append(f"Combien de valeurs distinctes contient {categories[0]} ?")
if not suggestions:
    suggestions.append("Combien de lignes contient le fichier ?")

st.markdown("**Exemples de questions**")
suggestion_columns = st.columns(min(3, len(suggestions)))
for index, suggestion in enumerate(suggestions[:3]):
    if suggestion_columns[index].button(suggestion, key=f"suggestion_{index}", width="stretch"):
        st.session_state["ai_pending_question"] = suggestion

question = st.chat_input("Ex. : quel est le montant total des aides ?", max_chars=2_000)
pending_question = st.session_state.pop("ai_pending_question", None)
question = question or pending_question

history = st.session_state.setdefault("ai_history", [])
if question:
    entry: dict[str, object] = {"question": question, "status": "error"}
    try:
        model = create_llm_engine(settings)
        answer = TextToSQLService(manager, dataframe, model).ask(question)
        entry.update(
            {
                "status": answer.status.value,
                "sql": answer.sql,
                "explanation": answer.explanation,
                "clarification_question": answer.clarification_question,
                "chart_type": answer.chart_type,
                "results": answer.results,
                "execution_info": answer.execution_info,
            }
        )
        if answer.status == AssistantStatus.READY and answer.results is not None and answer.sql:
            missing_columns = [
                str(column)
                for column in dataframe.columns
                if dataframe[column].isna().all()
                or dataframe[column].astype("string").str.strip().eq("").all()
            ]
            limits = [
                "Les résultats décrivent uniquement le fichier chargé et ne peuvent pas être généralisés à une population plus large.",
                "Une analyse descriptive ne permet pas d’établir une causalité.",
            ]
            if (
                "nomAttribuant" in dataframe.columns
                and dataframe["nomAttribuant"].nunique(dropna=True) == 1
                and str(dataframe["nomAttribuant"].dropna().iloc[0]).strip().upper() == "COMMUNE DE MANOSQUE"
            ):
                limits.append(
                    f"Le fichier de la COMMUNE DE MANOSQUE ne contient que {len(dataframe)} lignes et ne permet pas de généraliser à toutes les associations françaises."
                )
            try:
                summary = summarize_results(
                    model,
                    question=question,
                    validated_sql=answer.sql,
                    execution_status="succeeded",
                    results=answer.results,
                    metadata={
                        "dataset_name": st.session_state.get("dataset_name", "fichier chargé"),
                        "dataset_row_count": len(dataframe),
                        "fully_missing_columns": missing_columns,
                        "result_truncated": bool(
                            answer.execution_info and answer.execution_info.result_truncated
                        ),
                    },
                    limits=limits,
                )
                entry["summary"] = {
                    "direct_answer": summary.direct_answer,
                    "main_findings": summary.main_findings,
                    "interpretation": summary.interpretation,
                    "limitations": summary.limitations,
                    "follow_up_question": summary.follow_up_question,
                    "verified": summary.verified,
                    "removed_claims": summary.removed_claims,
                }
            except SummaryError as error:
                entry["summary_error"] = str(error)
    except (LLMConfigurationError, LLMError, TextToSQLError, ValueError) as error:
        entry["explanation"] = str(error)
    history.append(entry)
    st.session_state["ai_history"] = history[-20:]

history = st.session_state.get("ai_history", [])
if history:
    clear_col, _ = st.columns([1, 5])
    if clear_col.button("Effacer la conversation"):
        st.session_state["ai_history"] = []
        st.rerun()

for index, entry in enumerate(history):
    with st.chat_message("user"):
        st.write(entry["question"])
    with st.chat_message("assistant"):
        status = entry.get("status")
        if status == AssistantStatus.READY.value:
            st.markdown(f"**{entry.get('explanation', 'Analyse exécutée.')}**")
            st.caption("Statut : requête validée, exécutée et bornée par DuckDB.")
            with st.expander("Consulter le SQL validé", expanded=False):
                st.code(entry.get("sql") or "", language="sql")
            results = entry.get("results")
            if isinstance(results, pd.DataFrame):
                st.dataframe(results, width="stretch", hide_index=True)
                st.download_button(
                    "Télécharger le résultat CSV",
                    results.to_csv(index=False).encode("utf-8-sig"),
                    file_name=f"resultat_analyse_{index + 1}.csv",
                    mime="text/csv",
                    key=f"download_result_{index}",
                )
                chart_choice = st.selectbox(
                    "Graphique",
                    ("auto", "none", "bar", "pie", "line", "scatter", "histogram"),
                    format_func=lambda value: {
                        "auto": "Automatique",
                        "none": "Aucun",
                        "bar": "Barres",
                        "pie": "Secteurs",
                        "line": "Courbe",
                        "scatter": "Nuage de points",
                        "histogram": "Histogramme",
                    }[value],
                    key=f"chart_choice_{index}",
                )
                chart = generate_chart(
                    results,
                    suggested_type=entry.get("chart_type"),
                    override=chart_choice,
                    title="Résultats SQL",
                )
                if chart.figure is not None:
                    st.plotly_chart(chart.figure, width="stretch", key=f"chart_{index}")
                st.caption(chart.explanation)

                summary = entry.get("summary")
                if isinstance(summary, dict):
                    st.markdown("#### Synthèse IA")
                    st.write(summary["direct_answer"])
                    if summary["main_findings"]:
                        for finding in summary["main_findings"]:
                            st.markdown(f"- {finding}")
                    st.write(summary["interpretation"])
                    if summary["limitations"]:
                        with st.expander("Limites de l’analyse", expanded=False):
                            for limitation in summary["limitations"]:
                                st.markdown(f"- {limitation}")
                    if summary["follow_up_question"]:
                        st.caption(f"À explorer ensuite : {summary['follow_up_question']}")
                    if summary["verified"]:
                        st.caption("Vérification des chiffres : toutes les valeurs affichées concordent avec les résultats ou métadonnées transmis.")
                    else:
                        st.warning("Des affirmations non vérifiables ont été écartées ou reformulées. Le tableau SQL reste la référence.")
                elif entry.get("summary_error"):
                    st.warning(str(entry["summary_error"]))
        elif status == AssistantStatus.CLARIFICATION_NEEDED.value:
            st.info(str(entry.get("explanation", "Une précision est nécessaire.")))
            st.write(entry.get("clarification_question"))
            st.caption("Statut : clarification requise · aucune requête exécutée.")
        elif status == AssistantStatus.VALIDATION_REJECTED.value:
            st.error(str(entry.get("explanation", "La requête a été rejetée.")))
            st.caption("Statut : rejetée par le validateur · aucune requête exécutée.")
            if entry.get("sql"):
                with st.expander("Consulter la proposition rejetée"):
                    st.code(str(entry["sql"]), language="sql")
        elif status == AssistantStatus.OUT_OF_SCOPE.value:
            st.info(str(entry.get("explanation", "Cette demande ne porte pas sur l’analyse du fichier chargé.")))
        elif status == AssistantStatus.REJECTED_REQUEST.value:
            st.warning(str(entry.get("explanation", "Les demandes de modification ne sont pas exécutées.")))
        else:
            st.error(str(entry.get("explanation", "L’analyse n’a pas pu être effectuée.")))
