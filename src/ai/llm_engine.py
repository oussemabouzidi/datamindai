"""Provider abstraction and Groq chat-completion client."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Protocol, Sequence

from dotenv import load_dotenv


class LLMError(RuntimeError):
    """Safe provider failure suitable for display to an application user."""


class LLMConfigurationError(LLMError):
    """Provider configuration is incomplete or unsupported."""


class LanguageModel(Protocol):
    """Minimal interface that can also be implemented by a future Ollama adapter."""

    def generate_json(self, messages: Sequence[dict[str, str]]) -> str: ...


@dataclass(frozen=True)
class LLMSettings:
    provider: str
    api_key: str | None
    model: str
    timeout_seconds: float

    @classmethod
    def from_environment(cls) -> LLMSettings:
        load_dotenv(override=False)
        provider = os.getenv("LLM_PROVIDER", "groq").strip().lower()
        model = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b").strip()
        try:
            timeout = float(os.getenv("LLM_TIMEOUT_SECONDS", "30"))
        except ValueError as exc:
            raise LLMConfigurationError("LLM_TIMEOUT_SECONDS doit être un nombre positif.") from exc
        if timeout <= 0 or timeout > 300:
            raise LLMConfigurationError("LLM_TIMEOUT_SECONDS doit être compris entre 0 et 300.")
        return cls(provider, os.getenv("GROQ_API_KEY"), model, timeout)


class GroqEngine:
    """Synchronous Groq adapter. The key is never included in logs or errors."""

    def __init__(self, *, api_key: str, model: str, timeout_seconds: float = 30.0) -> None:
        if not api_key.strip():
            raise LLMConfigurationError(
                "Clé API absente : configurez GROQ_API_KEY dans votre fichier .env local."
            )
        try:
            from groq import Groq
        except ImportError as exc:
            raise LLMConfigurationError(
                "Le client Groq n’est pas installé. Installez les dépendances de requirements.txt."
            ) from exc
        self._model = model
        try:
            self._client = Groq(api_key=api_key, timeout=timeout_seconds, max_retries=0)
        except Exception as exc:
            raise LLMConfigurationError("Le client Groq n’a pas pu être configuré.") from exc

    def generate_json(self, messages: Sequence[dict[str, str]]) -> str:
        try:
            response = self._client.chat.completions.create(
                model=self._model,
                messages=list(messages),
                temperature=0,
                max_completion_tokens=1200,
                response_format={"type": "json_object"},
                reasoning_format="hidden",
            )
            content = response.choices[0].message.content
            if not isinstance(content, str) or not content.strip():
                raise LLMError("Le fournisseur n’a renvoyé aucun contenu exploitable.")
            return content
        except LLMError:
            raise
        except Exception as exc:
            status = getattr(exc, "status_code", None)
            if status == 401:
                message = "Authentification Groq refusée ; vérifiez GROQ_API_KEY."
            elif status == 429:
                message = "Quota ou limite de requêtes Groq atteint ; réessayez plus tard."
            elif status == 400:
                message = "Groq a refusé le format de requête ou de réponse. Vérifiez le modèle configuré."
            elif status in (408, 504) or exc.__class__.__name__.lower().endswith("timeout"):
                message = "Le délai de réponse du fournisseur Groq est dépassé."
            elif status is not None and status >= 500:
                message = "Le service Groq est momentanément indisponible."
            else:
                message = "Impossible de joindre le fournisseur Groq. Vérifiez la connexion et la configuration."
            raise LLMError(message) from exc


def create_llm_engine(settings: LLMSettings | None = None) -> LanguageModel:
    """Build the configured provider, or fail clearly when no key is configured."""
    config = settings or LLMSettings.from_environment()
    if config.provider == "groq":
        if not config.api_key:
            raise LLMConfigurationError(
                "Aucune clé API configurée. Ajoutez GROQ_API_KEY dans .env pour activer l’assistant."
            )
        return GroqEngine(
            api_key=config.api_key,
            model=config.model,
            timeout_seconds=config.timeout_seconds,
        )
    if config.provider == "ollama":
        raise LLMConfigurationError(
            "Le fournisseur Ollama est réservé à une extension ultérieure ; Groq est le fournisseur disponible."
        )
    raise LLMConfigurationError("LLM_PROVIDER doit être « groq ».")
