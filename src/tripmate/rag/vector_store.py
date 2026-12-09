from pathlib import Path
from langchain_community.vectorstores import FAISS
from langchain_huggingface import HuggingFaceEmbeddings
from tripmate.rag.loader import load_destination_documents


class DestinationVectorStore:
    def __init__(
        self,
        data_dir: Path,
        embedding_model: str = "all-MiniLM-L6-v2",
        chunk_size: int = 450,
        chunk_overlap: int = 60,
    ) -> None:
        self.embeddings = HuggingFaceEmbeddings(model_name=embedding_model)
        docs = load_destination_documents(data_dir, chunk_size, chunk_overlap)
        self.supported_cities = sorted({d.metadata["city"] for d in docs})
        self.store = FAISS.from_documents(docs, self.embeddings)

    def search(self, query: str, k: int = 4, score_threshold: float = 1.65) -> list[str]:
        """Return relevant chunks; filters out weak matches using L2 distance."""
        results = self.store.similarity_search_with_score(query, k=k)
        filtered = [doc.page_content for doc, score in results if score <= score_threshold]
        return filtered