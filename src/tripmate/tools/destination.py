import time
from langchain_core.tools import tool
from tripmate.config import settings
from tripmate.logger import get_logger, log_event
from tripmate.rag.vector_store import DestinationVectorStore

logger = get_logger("tripmate.tools.destination", settings.log_level)

_vector_store: DestinationVectorStore | None = None


def get_vector_store() -> DestinationVectorStore:
    global _vector_store
    if _vector_store is None:
        _vector_store = DestinationVectorStore(
            data_dir=settings.data_dir,
            embedding_model=settings.embedding_model,
            chunk_size=settings.rag_chunk_size,
            chunk_overlap=settings.rag_chunk_overlap,
        )
    return _vector_store


@tool
def search_destination_guide(query: str) -> list[str]:
    """Search the TripMate destination knowledge base for travel guides covering
    visa/entry requirements, best time to visit, local customs, packing tips,
    and safety notes for supported cities (Bangkok, Barcelona, Reykjavik, Tokyo).

    Args:
        query: A natural-language question or topic including the city name if known.
    """
    start = time.perf_counter()
    cleaned_query = (query or "").strip()

    if not cleaned_query:
        log_event(logger, "tool_validation_error", level="WARNING", tool="search_destination_guide", error="Empty query")
        return ["ERROR: Query cannot be empty. Please provide a destination or travel topic."]

    try:
        store = get_vector_store()
        chunks = store.search(cleaned_query, k=settings.rag_top_k)
        latency_ms = round((time.perf_counter() - start) * 1000, 2)

        if not chunks:
            supported = ", ".join(c.title() for c in store.supported_cities)
            msg = (
                f"No relevant destination guide information found for '{cleaned_query}'. "
                f"Currently supported destinations are: {supported}."
            )
            log_event(
                logger,
                "tool_call_complete",
                tool="search_destination_guide",
                args={"query": cleaned_query},
                matches=0,
                latency_ms=latency_ms,
            )
            return [msg]

        log_event(
            logger,
            "tool_call_complete",
            tool="search_destination_guide",
            args={"query": cleaned_query},
            matches=len(chunks),
            latency_ms=latency_ms,
        )
        return chunks

    except Exception as exc:
        log_event(
            logger,
            "tool_call_error",
            level="ERROR",
            tool="search_destination_guide",
            args={"query": cleaned_query},
            error=str(exc),
        )
        return [f"ERROR: Failed to search destination guide: {exc}"]