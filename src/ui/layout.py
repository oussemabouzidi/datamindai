"""Shared visual style and session controls for the Streamlit pages."""

from __future__ import annotations

import streamlit as st

from src.database.duckdb_manager import DuckDBManager


def format_count(value: int) -> str:
    return f"{int(value):,}".replace(",", "\u202f")


def format_number(value: float, decimals: int = 2) -> str:
    rendered = f"{float(value):,.{decimals}f}"
    return rendered.replace(",", "\u202f").replace(".", ",")


def apply_theme() -> None:
    st.markdown(
        """
        <style>
        :root {
            color-scheme: dark;
            --dm-bg: #2F3E46;
            --dm-surface: #354F52;
            --dm-accent: #84A98C;
            --dm-accent-deep: #52796F;
            --dm-text: #CAD2C5;
            --dm-heading: #E7EDE3;
            --dm-border: rgba(202, 210, 197, .24);
        }
        .stApp, [data-testid="stAppViewContainer"] { background: var(--dm-bg); color: var(--dm-text); }
        [data-testid="stHeader"] { background: rgba(47, 62, 70, .96); }
        [data-testid="stSidebar"] { background: var(--dm-surface); border-right: 1px solid var(--dm-border); }
        [data-testid="stMain"] { color: var(--dm-text); }
        .block-container { max-width: 1440px; padding-top: 2rem; padding-bottom: 3rem; }

        /* Give all normal copy the light palette color, including chat responses. */
        .stApp p, .stApp label, .stApp li, .stApp small,
        .stApp [data-testid="stCaptionContainer"],
        .stApp [data-testid="stMarkdownContainer"] { color: var(--dm-text); }
        h1, h2, h3, h4, h5, h6 { color: var(--dm-heading); letter-spacing: -.02em; }
        a { color: var(--dm-text); text-decoration-color: var(--dm-accent); text-underline-offset: 2px; }
        code, pre { color: var(--dm-heading); background: #26353C; }

        /* Cards and expandable areas use a quieter surface from the palette. */
        [data-testid="stMetric"], [data-testid="stExpander"] details,
        [data-testid="stChatMessage"] {
            background: var(--dm-surface);
            border: 1px solid var(--dm-border);
            border-radius: 12px;
        }
        [data-testid="stMetric"] { padding: 1rem 1.1rem; }
        [data-testid="stMetricLabel"], [data-testid="stMetricDelta"] { color: var(--dm-text) !important; }
        [data-testid="stMetricValue"] { color: var(--dm-heading) !important; }
        [data-testid="stChatMessage"] { padding: .85rem 1rem; margin-bottom: .65rem; }

        /* Inputs and the upload dropzone stay dark with readable light labels. */
        input:not([type="checkbox"]):not([type="radio"]), textarea,
        [data-baseweb="input"], [data-baseweb="textarea"],
        [data-baseweb="select"] > div, [data-testid="stFileUploaderDropzone"] {
            color: var(--dm-text) !important;
            background-color: var(--dm-bg) !important;
            border-color: var(--dm-accent-deep) !important;
        }
        input::placeholder, textarea::placeholder { color: var(--dm-text) !important; opacity: .72; }
        [data-testid="stFileUploaderDropzone"] {
            background: var(--dm-surface) !important;
            border: 1px dashed var(--dm-accent) !important;
        }
        [data-testid="stFileUploaderDropzone"] * { color: var(--dm-text) !important; }

        /* Force both the button and nested label to use dark ink on the pale fill. */
        .stApp button[kind="primary"],
        .stApp [data-testid="stBaseButton-primary"],
        .stApp [data-testid="stFormSubmitButton"] button {
            color: #2F3E46 !important;
            -webkit-text-fill-color: #2F3E46 !important;
            background: #CAD2C5 !important;
            border: 1px solid #84A98C !important;
            font-weight: 650;
        }
        .stApp button[kind="primary"] *,
        .stApp [data-testid="stBaseButton-primary"] *,
        .stApp [data-testid="stFormSubmitButton"] button * {
            color: #2F3E46 !important;
            -webkit-text-fill-color: #2F3E46 !important;
        }
        .stApp button[kind="primary"]:hover,
        .stApp [data-testid="stBaseButton-primary"]:hover,
        .stApp [data-testid="stFormSubmitButton"] button:hover {
            color: #2F3E46 !important;
            -webkit-text-fill-color: #2F3E46 !important;
            background: #E7EDE3 !important;
            border-color: #84A98C !important;
        }
        button[kind="secondary"], [data-testid="stBaseButton-secondary"] {
            color: var(--dm-text) !important;
            background: var(--dm-surface) !important;
            border: 1px solid var(--dm-accent) !important;
        }
        button[kind="secondary"]:hover, [data-testid="stBaseButton-secondary"]:hover {
            color: var(--dm-heading) !important;
            border-color: var(--dm-text) !important;
        }

        [data-testid="stAlert"] { background: var(--dm-surface); color: var(--dm-text); border-color: var(--dm-accent-deep); }
        [data-testid="stTabs"] button { color: var(--dm-text); }
        [data-testid="stTabs"] button[aria-selected="true"] { color: var(--dm-heading); border-bottom-color: var(--dm-accent); }
        [data-testid="stDataFrame"], [data-testid="stDataEditor"] { border: 1px solid var(--dm-border); border-radius: 8px; }
        :focus-visible { outline: 2px solid var(--dm-accent) !important; outline-offset: 2px; }
        @media (max-width: 720px) { .block-container { padding: 1rem .75rem 2rem; } }
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_sidebar_status() -> None:
    with st.sidebar:
        st.markdown("### DataMind AI")
        st.caption("Analysez vos données, étape par étape.")
        dataframe = st.session_state.get("active_dataframe")
        if dataframe is None:
            st.info("Aucun fichier n’est chargé.")
        else:
            st.success("Fichier chargé")
            st.caption(str(st.session_state.get("dataset_name", "Fichier importé")))
            st.caption(f"{format_count(len(dataframe))} lignes · {format_count(len(dataframe.columns))} colonnes")
        if st.button("Effacer le fichier et les données", width="stretch", help="Efface le jeu chargé, les transformations et l’historique de cette session."):
            manager = st.session_state.get("duckdb_manager")
            if isinstance(manager, DuckDBManager):
                manager.close()
            st.session_state.clear()
            st.rerun()
