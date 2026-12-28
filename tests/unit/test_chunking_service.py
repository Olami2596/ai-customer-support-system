from app.services.chunking_service import ChunkingService


def test_chunker_preserves_faq_questions():
    document = {
        "filename": "faq.txt",
        "content_hash": "abc123",
        "content": """
1. GENERAL INFORMATION

1.1 What is NexaFlow?
NexaFlow is a business automation platform.

1.2 Who can use NexaFlow?
Individuals and businesses can use NexaFlow.

2. SUBSCRIPTION PLANS

2.1 What plans are available?
Starter and Professional.
""",
    }

    service = ChunkingService()
    chunks = service.chunk_document(document)

    question_ids = {chunk.question_id for chunk in chunks if chunk.question_id}

    assert question_ids == {"1.1", "1.2", "2.1"}
    assert len(chunks) == 3


def test_chunker_preserves_question_context_in_long_answers():
    long_answer = " ".join(["NexaFlow supports business automation."] * 50)

    document = {
        "filename": "faq.txt",
        "content_hash": "abc123",
        "content": (
            "1. GENERAL INFORMATION\n\n" "1.1 What is NexaFlow?\n" f"{long_answer}"
        ),
    }

    service = ChunkingService(max_words=30, overlap_words=5)
    chunks = service.chunk_document(document)

    assert len(chunks) > 1

    for chunk in chunks:
        assert "1.1 What is NexaFlow?" in chunk.text
        assert chunk.question_id == "1.1"


def test_chunk_ids_are_deterministic():
    document = {
        "filename": "faq.txt",
        "content_hash": "abc123",
        "content": (
            "1. GENERAL INFORMATION\n\n"
            "1.1 What is NexaFlow?\n"
            "A business automation platform."
        ),
    }

    service = ChunkingService()

    first = service.chunk_document(document)
    second = service.chunk_document(document)

    assert first[0].chunk_id == second[0].chunk_id


def test_chunker_keeps_section_level_information():
    document = {
        "filename": "faq.txt",
        "content_hash": "abc123",
        "content": (
            "13. IMPORTANT SUPPORT INFORMATION\n\n"
            "Company: NexaFlow\n"
            "Support Channel: Official Support Portal"
        ),
    }

    chunks = ChunkingService().chunk_document(document)

    assert len(chunks) == 1
    assert "Company: NexaFlow" in chunks[0].text
    assert chunks[0].section_title == "Important Support Information"


def test_chunker_recognizes_mixed_case_section_headings():
    document = {
        "filename": "refund_policy.txt",
        "content_hash": "refund123",
        "content": """
NexaFlow Refund Policy

1. Cancellation

Customers can cancel through billing settings.

2. Refund eligibility

Eligible customers can request a refund within 14 days.

3. Refund processing

Processing times depend on the payment provider.
""",
    }

    chunks = ChunkingService().chunk_document(document)

    section_titles = {chunk.section_title for chunk in chunks}

    assert "Cancellation" in section_titles
    assert "Refund Eligibility" in section_titles
    assert "Refund Processing" in section_titles

    assert "General Information" not in section_titles


def test_chunker_assigns_correct_sections_to_chunks():
    document = {
        "filename": "technical_support.pdf",
        "content_hash": "support123",
        "content": """
1. Basic troubleshooting

Check your internet connection.

2. Workflow and integration checks

Verify that your integrations remain authorized.

3. Account security incidents

Change your password if you suspect unauthorized access.
""",
    }

    chunks = ChunkingService().chunk_document(document)

    assert chunks[0].section_title == "Basic Troubleshooting"
    assert chunks[1].section_title == "Workflow And Integration Checks"
    assert chunks[2].section_title == "Account Security Incidents"
