from pathlib import Path

from app.services.document_processor import DocumentProcessor
from app.services.chunking_service import ChunkingService
from app.services.embedding_service import EmbeddingService
from app.integrations.pinecone_client import PineconeService

KNOWLEDGE_BASE_DIR = Path("data/knowledge_base")


def main():
    processor = DocumentProcessor()
    chunker = ChunkingService()
    embedder = EmbeddingService()
    pinecone = PineconeService()

    supported_extensions = {".pdf", ".docx", ".txt"}

    files = [
        path
        for path in KNOWLEDGE_BASE_DIR.iterdir()
        if path.is_file() and path.suffix.lower() in supported_extensions
    ]

    if not files:
        print("No supported knowledge-base documents found.")
        return

    # Create or connect to the Pinecone index.
    pinecone.ensure_index()

    total_chunks = 0

    for file_path in files:
        print(f"\nProcessing: {file_path.name}")

        try:
            processed = processor.process_document(file_path)

            chunks = chunker.chunk_document(processed)

            if not chunks:
                print("No chunks generated. Skipping.")
                continue

            embeddings = embedder.embed_texts([chunk.text for chunk in chunks])

            uploaded = pinecone.upsert_chunks(chunks, embeddings)

            total_chunks += uploaded

            print(f"Extracted characters: {processed['character_count']}")
            print(f"Chunks generated: {len(chunks)}")
            print(f"Chunks submitted to Pinecone: {uploaded}")

        except Exception as exc:
            print(f"Failed to process {file_path.name}: {exc}")

    print("\nKnowledge ingestion completed.")
    print(f"Total chunks submitted: {total_chunks}")


if __name__ == "__main__":
    main()
