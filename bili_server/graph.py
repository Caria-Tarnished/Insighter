from typing import Any

from langchain_core.documents import Document
from typing_extensions import TypedDict


class GraphState(TypedDict, total=False):
    """State passed between the retrieve and generate workflow nodes."""

    input: str
    generation: str
    documents: list[Document]
    sources: list[dict[str, Any]]
    retrieval_error: str
