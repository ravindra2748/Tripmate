from pathlib import Path
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter


IGNORED_FILES = {"readme.txt"}


def load_destination_documents(
    data_dir: Path,
    chunk_size: int = 450,
    chunk_overlap: int = 60,
) -> list[Document]:
    if not data_dir.exists():
        raise FileNotFoundError(f"Destination data directory not found: {data_dir}")

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        separators=["\n\n", "\n", ". ", " ", ""],
    )

    chunks: list[Document] = []
    txt_files = sorted(data_dir.glob("*.txt"))

    for file_path in txt_files:
        if file_path.name.lower() in IGNORED_FILES:
            continue

        city = file_path.stem.strip().title()
        raw_text = file_path.read_text(encoding="utf-8").strip()
        if not raw_text:
            continue

        split_texts = splitter.split_text(raw_text)
        for idx, text in enumerate(split_texts):
            # Prefixing with city improves semantic matching for short queries
            enriched_text = f"[Destination: {city}]\n{text}"
            chunks.append(
                Document(
                    page_content=enriched_text,
                    metadata={"city": city.lower(), "source": file_path.name, "chunk_id": idx},
                )
            )

    if not chunks:
        raise ValueError(f"No destination .txt files loaded from {data_dir}")

    return chunks