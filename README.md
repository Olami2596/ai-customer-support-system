# AI Customer Support Automation System

An AI-powered customer support platform for **NexaFlow**, a fictional SaaS company. The system combines intent classification, retrieval-augmented generation (RAG), confidence evaluation, automated escalation, conversation management, customer satisfaction surveys, and support analytics.

The project demonstrates how AI can automate routine customer support while recognising situations that require human intervention.

## Features

### Intelligent customer support

- Classifies incoming customer messages by intent.
- Retrieves relevant information from a knowledge base using semantic search.
- Generates context-grounded responses using Google Gemini, with Groq as a fallback provider.
- Evaluates response confidence and retrieval relevance.
- Returns source citations for generated answers.
- Detects customer frustration and escalates conversations when necessary.
- Avoids generating unsupported answers when retrieval evidence is insufficient.

### Conversation and escalation management

- Maintains conversation records and message history.
- Tracks conversation status and escalation metadata.
- Integrates with Zendesk for support ticket creation.
- Supports agent-driven conversation resolution.
- Uses idempotency safeguards in the simulated Zendesk integration.

### Customer satisfaction

- Automatically issues customer satisfaction (CSAT) surveys when conversations are resolved.
- Generates secure, expiring survey links.
- Collects customer ratings and optional feedback.
- Tracks survey delivery and submission status.
- Supports survey retry workflows.

### Analytics and reporting

- Tracks conversation volume, ticket volume, resolution rate, escalation rate, and average CSAT.
- Analyses daily support activity.
- Compares weekly performance with the previous reporting period.
- Identifies common customer intents and escalation reasons.
- Generates operational insights and downloadable Markdown reports.
- Supports automated weekly email reporting.

### Administration dashboard

A Streamlit administration dashboard provides:

- Support performance overview.
- Conversation activity analytics.
- Escalation analysis.
- Customer satisfaction metrics.
- Weekly performance reports.

## Architecture

The application follows a modular monolithic architecture.

```text
                    CUSTOMER
                       |
                       v
                STREAMLIT / API
                       |
                       v
                 FASTAPI BACKEND
                       |
          +------------+------------+
          |            |            |
          v            v            v
     CLASSIFICATION  CONVERSATION  FRUSTRATION
       SERVICE       MANAGEMENT    DETECTOR
          |
          v
       RETRIEVAL
          |
          v
       PINECONE
     VECTOR DATABASE
          |
          v
    CONFIDENCE SCORER
          |
      +---+---+
      |       |
      v       v
   ANSWER   ESCALATION
      |       |
      v       v
    GEMINI  ZENDESK
      |
      v
   CUSTOMER

          +----------------------+
          |                      |
          v                      v
      AIRTABLE                 CSAT
   DATA PERSISTENCE          SERVICE
          |                      |
          v                      v
     ANALYTICS               RESEND
          |
          v
   WEEKLY REPORTING
          |
          v
   STREAMLIT DASHBOARD
```

## Technology Stack

| Component                | Technology            |
| ------------------------ | --------------------- |
| Backend API              | Python, FastAPI       |
| Administration dashboard | Streamlit             |
| Primary LLM              | Google Gemini         |
| Fallback LLM             | Groq                  |
| Embeddings               | Sentence Transformers |
| Vector database          | Pinecone              |
| Data persistence         | Airtable              |
| Ticket management        | Zendesk               |
| Email delivery           | Resend                |
| Scheduling               | APScheduler           |
| Data validation          | Pydantic              |
| Testing                  | Pytest                |

## Project Structure

```
ai-customer-support-system/
|
|-- app/
|   |-- api/
|   |   |-- routes/
|   |-- core/
|   |-- integrations/
|   |-- schemas/
|   |-- services/
|
|-- dashboard/
|   |-- app.py
|   |-- api_client.py
|   |-- styles.py
|
|-- data/
|   |-- knowledge_base/
|
|-- scripts/
|
|-- tests/
|   |-- integration/
|   |-- scenarios/
|   |-- unit/
|
|-- .streamlit/
|   |-- config.toml
|
|-- .env.example
|-- .gitignore
|-- requirements.txt
|-- README.md
```

## Getting Started

### 1. Requirements

- Python 3.12 or later.
- Git.
- Access to the external services required by your chosen configuration.
- API credentials for the AI provider, Pinecone, and Airtable.

### 2. Clone the repository

```bash
git clone https://github.com/Olami2596/ai-customer-support-system.git
cd ai-customer-support-system
```

### 3. Create a virtual environment

Windows PowerShell:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

### 4. Install dependencies

```powershell
python -m pip install -r requirements.txt
```

### 5. Configure environment variables

Create your local environment file:

```powershell
Copy-Item .env.example .env
```

Open `.env` and configure the credentials required for your environment.

Important variables include:

| Variable                     | Purpose                                                  |
| ---------------------------- | -------------------------------------------------------- |
| `GEMINI_API_KEY`           | Primary AI provider                                      |
| `GROQ_API_KEY`             | Fallback AI provider                                     |
| `PINECONE_API_KEY`         | Vector database access                                   |
| `AIRTABLE_API_KEY`         | Data persistence                                         |
| `AIRTABLE_BASE_ID`         | Airtable application base                                |
| `SUPPORT_AGENT_API_KEY`    | Protects agent and reporting endpoints                   |
| `SECRET_KEY`               | Signs CSAT survey tokens                                 |
| `DEMO_MODE`                | Enables simulated external ticket and email integrations |
| `REPORT_SCHEDULER_ENABLED` | Controls automated weekly reporting                      |

Refer to `.env.example` for the complete configuration.

**Never commit your `.env` file or expose API credentials in source code.**

## Running the Application

The backend and dashboard run as separate local processes.

### 1. Start FastAPI

```powershell
python -m uvicorn app.main:app --reload
```

Backend:

`http://127.0.0.1:8000`

Interactive API documentation:

`http://127.0.0.1:8000/docs`

Health check:

`http://127.0.0.1:8000/api/v1/health`

### 2. Start the Streamlit dashboard

Open another PowerShell terminal, activate the virtual environment, and run:

```powershell
python -m streamlit run dashboard/app.py
```

Dashboard:

`http://localhost:8501`

Enter the FastAPI base URL and the configured support-agent API key in the dashboard sidebar to connect.

## API Overview

| Method | Endpoint                                                     | Description                           |
| ------ | ------------------------------------------------------------ | ------------------------------------- |
| POST   | `/api/v1/chat`                                             | Process a customer support message    |
| PATCH  | `/api/v1/agent/conversations/{conversation_id}/status`     | Update conversation status            |
| POST   | `/api/v1/agent/conversations/{conversation_id}/csat/retry` | Retry a CSAT survey                   |
| GET    | `/api/v1/analytics/summary`                                | Retrieve support analytics            |
| GET    | `/api/v1/reports/weekly`                                   | Generate a weekly performance report  |
| GET    | `/api/v1/csat/form`                                        | Display a customer satisfaction form  |
| POST   | `/api/v1/csat/submit`                                      | Submit customer satisfaction feedback |
| GET    | `/api/v1/health`                                           | Check API health                      |

Agent, analytics, and reporting endpoints require the `X-Agent-API-Key` header.

## Demo Mode

The project includes simulated integrations for portfolio demonstrations.

When `DEMO_MODE=true`:

- Zendesk escalation tickets are simulated locally.
- Resend email operations are captured by an in-memory demo email client.
- The weekly reporting scheduler does not start.
- No real Zendesk tickets or emails are created by these simulated integrations.

Demo integration state is process-local and resets when the FastAPI application restarts. These adapters are intended for demonstration and testing, not as replacements for production integrations.

The application still requires the appropriate AI, vector database, and data persistence services for the corresponding live workflows.

## Testing

The project uses Pytest for unit, integration, and scenario testing.

Run the complete test suite:

```powershell
python -m pytest -q
```

The latest verified test run completed successfully:

```text
224 passed in 63.03s
```

## Known Limitations

- The simulated Zendesk and Resend clients store their state in application memory.
- The dashboard presents aggregate conversation activity rather than individual conversation transcripts.
- Weekly resolution-rate calculations use the current status of conversations created during the reporting period, not necessarily the date on which each conversation was resolved.
- Escalation reporting uses stored conversation-level metadata rather than a complete event history.
- Automated report scheduling is an in-process scheduler and requires appropriate configuration when used outside demo mode.

## Project Status

The system includes:

- Knowledge-base ingestion and retrieval.
- Intelligent query classification.
- RAG response generation.
- Confidence-based escalation.
- Frustration detection.
- Conversation management.
- CSAT survey workflows.
- Support analytics.
- Weekly performance reporting.
- Automated reporting infrastructure.
- Streamlit administration dashboard.
- Simulated integrations for safe local demonstrations.

The project is being prepared as a locally executable, testable portfolio demonstration. Production deployment is not part of the current delivery scope.
