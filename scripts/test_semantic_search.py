from app.services.embedding_service import EmbeddingService
from app.integrations.pinecone_client import PineconeService

TEST_QUERIES = [
    "How much does the Professional subscription cost?",
    "I forgot my password and cannot log in.",
    "I want to cancel my subscription and get my money back.",
    "My workflow is running slowly. How can I fix it?",
    "What should I do if someone accesses my account without permission?",
    "Am I eligible for a refund within 14 days of my initial purchase?",
    "What is NexaFlow's refund policy for subscription renewal payments?",
]


def main():
    embedder = EmbeddingService()
    pinecone = PineconeService()

    pinecone.ensure_index()

    for query in TEST_QUERIES:
        print("\n" + "=" * 80)
        print(f"CUSTOMER QUESTION: {query}")
        print("=" * 80)

        query_embedding = embedder.embed_query(query)

        results = pinecone.search(
            query_embedding=query_embedding,
            top_k=5,
        )

        if not results:
            print("No matching documents found.")
            continue

        for position, result in enumerate(results, start=1):
            print(f"\nResult {position}")
            print(f"Score: {result['score']}")
            print(f"Source: {result['source_filename']}")
            print(f"Section: {result['section_title']}")
            print(f"Question ID: {result['question_id']}")
            print(f"Content:\n{result['text']}")


if __name__ == "__main__":
    main()
