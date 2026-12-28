
# AI Customer Support Automation System

## 1. Project Overview

An AI-powered customer support system that uses RAG,
LLMs and business integrations to automate customer
support while escalating uncertain or sensitive cases
to human support agents.

## 2. Architecture Style

Modular Monolithic Architecture.

The application will use FastAPI as its central
orchestration layer, with independent modules for
classification, retrieval, response generation,
conversation management, escalation and integrations.

## 3. Technology Stack

- Language: Python
- Backend: FastAPI
- Frontend: Streamlit
- Primary LLM: Google Gemini
- Fallback LLM: Groq
- Embeddings: Sentence Transformers
- Vector Database: Pinecone
- Conversation Storage: Airtable
- Ticket Management: Zendesk
- Email: Resend
- Scheduler: APScheduler
- Testing: Pytest
- Deployment: Railway
- Version Control: Git and GitHub

## 4. Main Application Components

1. API Layer
2. Conversation Manager
3. Intent Classifier
4. Emotion Detection
5. Knowledge Base Ingestion
6. Retrieval Engine
7. Response Generator
8. Confidence Evaluator
9. Escalation Manager
10. Zendesk Integration
11. CSAT Manager
12. Analytics Manager
13. Reporting Scheduler
14. Monitoring and Logging

## 5. Customer Message Data Flow

1. Customer submits a message.
2. FastAPI validates the request.
3. Conversation Manager retrieves conversation history.
4. Intent Classifier identifies customer intent.
5. Emotion Detection identifies frustration.
6. Retrieval Engine searches Pinecone.
7. Response Generator generates an answer.
8. Confidence Evaluator checks answer quality.
9. Escalation Manager decides whether human intervention
   is necessary.
10. Zendesk creates a support ticket when required.
11. Conversation Manager persists the interaction.
12. The response or escalation notification is returned.

## 6. External Integrations

- Gemini API: Primary LLM.
- Groq API: Fallback LLM.
- Pinecone: Vector storage and semantic retrieval.
- Airtable: Conversation and CSAT records.
- Zendesk: Human support tickets.
- Resend: Customer survey emails.

## 7. Escalation Rules

Escalate when:

- Confidence score is below 0.7.
- Customer emotion is classified as frustrated.
- No sufficiently relevant knowledge is retrieved.
- The issue requires human authorization.
- A critical system failure prevents safe resolution.

## 8. Error Handling

- Retry transient failures.
- Use exponential backoff.
- Implement request timeouts.
- Validate LLM responses with Pydantic.
- Prevent duplicate tickets using idempotency.
- Log integration failures.
- Preserve unresolved escalation requests.

## 9. Monitoring

Track:

- Request volume.
- Response latency.
- LLM provider failures.
- Retrieval quality.
- Escalation rate.
- Ticket creation failures.
- Resolution rate.
- Customer satisfaction.

## 10. Security

- Store API keys in environment variables.
- Never commit secrets to GitHub.
- Validate and sanitize user inputs.
- Protect against prompt injection.
- Minimize sensitive customer data sent to LLM providers.
- Restrict administrative endpoints.
- Apply authentication and authorization.

## 11. Future Improvements

- PostgreSQL migration.
- Advanced hybrid retrieval and reranking.
- Multi-language support.
- Human agent dashboard.
- Advanced RAG evaluation.
- Automated conversation quality assessment.

## 12. API Design

POST /api/v1/chat

- Submit a customer message.

GET /api/v1/conversations/{id}

- Retrieve conversation information.

GET /api/v1/conversations/{id}/history

- Retrieve conversation messages.

POST /api/v1/knowledge/upload

- Upload knowledge-base documents.

GET /api/v1/knowledge

- List indexed documents.

DELETE /api/v1/knowledge/{id}

- Remove an indexed document.

POST /api/v1/tickets

- Create support tickets.

GET /api/v1/tickets/{id}

- Retrieve ticket details.

POST /api/v1/csat

- Submit customer satisfaction feedback.

GET /api/v1/analytics/summary

- Retrieve support performance metrics.

GET /api/v1/health

- Application health check.

## 13. Database Design

Airtable will contain four main tables:

1. Conversations
2. Messages
3. Tickets
4. CSAT Responses

Conversations have a one-to-many relationship with Messages.

Conversations can also have associated Tickets and CSAT Responses.

Pinecone will independently store knowledge-base
embeddings and document metadata.

## 14. Escalation Decision Rules

Escalate conversations when:

- Confidence score is below 0.7.
- Customer emotion indicates frustration.
- Relevant knowledge cannot be retrieved.
- Human authorization is required.
- Critical technical failures prevent safe resolution.

Duplicate ticket creation must be prevented through
idempotency controls.

## 15. Reliability and Observability

The system will implement:

- Structured application logging.
- Request correlation IDs.
- API timeouts.
- Exponential backoff.
- Controlled retries.
- LLM provider fallback.
- Idempotent ticket creation.
- Health checks.
- Error tracking.
- Performance metrics.

## 16. Deployment Architecture

The application will be deployed using Railway.

FastAPI will provide the backend API.

Streamlit will provide the customer and admin interfaces.

External services will be accessed through securely
configured environment variables.

Production deployment will require authentication,
HTTPS and appropriate access controls.

## 17. Future Architecture Improvements

- PostgreSQL for scalable relational storage.
- Redis for caching and distributed task coordination.
- Background task processing for document ingestion,
  email delivery and reporting.
- Advanced RAG evaluation and reranking.
- Multi-language customer support.
