"""RAG matching package.

Exports are loaded lazily so lightweight modules such as
``src.rag.scoring`` (local keyword scoring, used by the evaluation
harness) can be imported without the optional ML/database extras
(sqlalchemy, numpy, sentence-transformers) installed.
"""

from typing import Any

__all__ = [
    "chunk_job",
    "chunk_resume",
    "embed_texts",
    "MatchResult",
    "match_job_for_profile",
]

_LAZY = {
    "chunk_job": ".chunker",
    "chunk_resume": ".chunker",
    "embed_texts": ".embedder",
    "MatchResult": ".matcher",
    "match_job_for_profile": ".matcher",
}


def __getattr__(name: str) -> Any:
    if name in _LAZY:
        from importlib import import_module

        module = import_module(_LAZY[name], __name__)
        return getattr(module, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
