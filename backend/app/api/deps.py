"""Shared dependencies. Tests override these to avoid models and network access."""
from app.db.session import get_session
from app.services.library import Library, get_library
from app.services.llm import LLMRouter, get_router

__all__ = ["get_session", "get_library", "get_router", "Library", "LLMRouter"]
