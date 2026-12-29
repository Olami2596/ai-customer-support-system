import time
import hashlib
import logging
import inspect

from app.core.config import settings
from app.schemas.classification import IntentCategory
from app.schemas.support import (
    SourceCitation,
    SupportChatRequest,
    SupportChatResponse,
)
from app.services.classification_service import (
    ClassificationError,
    ClassificationService,
)
from app.services.confidence_service import ConfidenceScorer
from app.services.embedding_service import EmbeddingService
from app.services.frustration_detector import FrustrationDetector
from app.services.response_generation_service import (
    ResponseGenerationService,
)
from app.services.zendesk_service import ZendeskService
from app.integrations.demo_clients import get_demo_zendesk_client
from app.services.conversation_service import (
    ConversationError,
    ConversationService,
)
from app.integrations.pinecone_client import PineconeService

logger = logging.getLogger(__name__)


class SupportServiceError(Exception):
    """Raised when the support workflow cannot safely continue."""


class SupportService:

    def __init__(
        self,
        classifier=None,
        embedder=None,
        pinecone=None,
        response_generator=None,
        confidence_scorer=None,
        frustration_detector=None,
        zendesk=None,
        conversation_service=None,
    ):

        self.classifier = classifier or ClassificationService()
        self.embedder = embedder or EmbeddingService()
        self.pinecone = pinecone or PineconeService()

        self.response_generator = response_generator or ResponseGenerationService()

        self.confidence_scorer = confidence_scorer or ConfidenceScorer()

        self.frustration_detector = frustration_detector or FrustrationDetector()

        self.zendesk = zendesk or (
            get_demo_zendesk_client() if settings.demo_mode else ZendeskService()
        )

        self.conversation_service = conversation_service

        # Enable persistent conversations when Airtable is configured.
        if (
            self.conversation_service is None
            and settings.airtable_api_key
            and settings.airtable_base_id
        ):
            self.conversation_service = ConversationService()

    def _retrieve_sources(
        self,
        message: str,
    ) -> list[dict]:

        query_embedding = self.embedder.embed_query(message)

        results = self.pinecone.search(
            query_embedding=query_embedding,
            top_k=5,
        )

        relevant = [
            result for result in results if float(result.get("score") or 0) >= 0.30
        ]

        sources = []

        for index, result in enumerate(relevant, start=1):
            sources.append(
                {
                    "citation_id": f"S{index}",
                    "id": result.get("id"),
                    "text": result.get("text") or "",
                    "source_filename": (result.get("source_filename") or "Unknown"),
                    "section_title": (result.get("section_title") or "Unknown"),
                    "question_id": result.get("question_id"),
                    "score": float(result.get("score") or 0),
                    "document_hash": result.get("document_hash"),
                }
            )

        return sources

    @staticmethod
    def _idempotency_key(
        request: SupportChatRequest,
        intent: IntentCategory,
    ) -> str:

        if request.request_id:
            return request.request_id

        time_bucket = int(time.time() // 600)

        raw = (
            f"{request.customer_email or 'anonymous'}|"
            f"{intent.value}|"
            f"{request.message.casefold().strip()}|"
            f"{time_bucket}"
        )

        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    @staticmethod
    def _citation_models(
        sources: list[dict],
        used_citations: list[str],
    ) -> list[SourceCitation]:

        selected = [
            source for source in sources if source["citation_id"] in used_citations
        ]

        return [
            SourceCitation(
                citation_id=source["citation_id"],
                source_filename=source["source_filename"],
                section_title=source["section_title"],
                question_id=source["question_id"],
                relevance_score=source["score"],
            )
            for source in selected
        ]

    @staticmethod
    def _normalise_issues(
        classification,
        message: str,
    ) -> list[dict]:

        classified_issues = getattr(
            classification,
            "issues",
            None,
        )

        if classified_issues:
            return [
                {
                    "issue_key": f"I{index}",
                    "intent": issue.intent,
                    "issue_description": getattr(
                        issue,
                        "issue_description",
                        message,
                    ),
                    "search_query": getattr(
                        issue,
                        "search_query",
                        message,
                    ),
                }
                for index, issue in enumerate(
                    classified_issues[:4],
                    start=1,
                )
            ]

        intent = classification.intent

        reason = getattr(
            classification,
            "reason",
            message,
        )

        return [
            {
                "issue_key": "I1",
                "intent": intent,
                "issue_description": reason or message,
                "search_query": message,
            }
        ]

    @staticmethod
    def _contextualize_issue_queries(
        issues: list[dict],
        conversation_history: list[dict] | None = None,
    ) -> list[dict]:
        """
        Add recent conversation context to retrieval queries.

        This helps Pinecone understand follow-up references such as
        'that plan', 'the same issue', and 'that price'.
        """

        if not conversation_history:
            return issues

        context_messages = []

        for turn in conversation_history[-6:]:
            sender = turn.get("sender")
            content = turn.get("content", "")

            if sender not in ("customer", "assistant"):
                continue

            if not isinstance(content, str) or not content.strip():
                continue

            context_messages.append(f"{sender}: {content.strip()[:500]}")

        if not context_messages:
            return issues

        context = "\n".join(context_messages)

        contextualized_issues = []

        for issue in issues:
            updated_issue = dict(issue)

            updated_issue["search_query"] = (
                f"Previous conversation context:\n{context}\n\n"
                f"Current customer question:\n"
                f"{issue['search_query']}"
            )

            contextualized_issues.append(updated_issue)

        return contextualized_issues

    def _retrieve_multi_intent_sources(
        self,
        issues: list[dict],
    ) -> list[dict]:

        merged = {}
        next_citation_number = 1

        for issue in issues:
            intent = issue["intent"]
            query = issue["search_query"]
            issue_key = issue["issue_key"]

            retrieved = self._retrieve_sources(query)

            for source in retrieved:

                if source.get("id"):
                    dedup_key = str(source["id"])
                else:
                    dedup_key = hashlib.sha256(
                        (
                            f"{source['source_filename']}|"
                            f"{source['section_title']}|"
                            f"{source['text']}"
                        ).encode("utf-8")
                    ).hexdigest()

                if dedup_key in merged:
                    existing = merged[dedup_key]

                    if issue_key not in existing["issue_keys"]:
                        existing["issue_keys"].append(issue_key)

                    existing["issue_scores"][issue_key] = source["score"]

                    existing["score"] = max(
                        existing["score"],
                        source["score"],
                    )

                else:
                    source["citation_id"] = f"S{next_citation_number}"

                    source["intents"] = [intent.value]
                    source["issue_keys"] = [issue_key]

                    source["issue_scores"] = {issue_key: source["score"]}

                    merged[dedup_key] = source
                    next_citation_number += 1

        return list(merged.values())

    def _escalate(
        self,
        *,
        request: SupportChatRequest,
        intent: IntentCategory,
        confidence: float,
        frustration_detected: bool,
        reasons: list[str],
        sources: list[dict],
        identified_intents: list[IntentCategory] | None = None,
    ) -> SupportChatResponse:

        ticket_id = None
        ticket_status = "not_configured"

        idempotency_key = self._idempotency_key(
            request,
            intent,
        )

        try:
            ticket_result = self.zendesk.create_escalation_ticket(
                idempotency_key=idempotency_key,
                customer_message=request.message,
                intent=intent.value,
                confidence=confidence,
                escalation_reasons=reasons,
                sources=sources,
                customer_email=request.customer_email,
                customer_name=request.customer_name,
            )

            ticket_status = ticket_result["status"]
            ticket_id = ticket_result.get("ticket_id")

        except Exception:
            logger.exception("Zendesk escalation ticket creation failed.")

            ticket_status = "failed"

        if ticket_status in ("created", "already_exists"):
            message = (
                "I've escalated your request to our support team. "
                f"Your reference number is {ticket_id}."
            )

        elif ticket_status == "pending":
            message = (
                "Your support request is already being processed. "
                "Please wait while the handoff is completed."
            )

        elif ticket_status == "not_configured":
            message = (
                "Your request needs human support. "
                "Automatic ticket creation is not configured in this "
                "environment, so no Zendesk ticket has been created."
            )

        else:
            message = (
                "Your request needs human support, but automatic ticket "
                "creation did not complete. Please try again or contact "
                "your usual support channel."
            )

        return SupportChatResponse(
            status="escalated",
            message=message,
            intent=intent,
            identified_intents=identified_intents or [intent],
            confidence=confidence,
            frustration_detected=frustration_detected,
            escalation_reasons=reasons,
            sources=[
                SourceCitation(
                    citation_id=source["citation_id"],
                    source_filename=source["source_filename"],
                    section_title=source["section_title"],
                    question_id=source["question_id"],
                    relevance_score=source["score"],
                )
                for source in sources
            ],
            zendesk_ticket_id=ticket_id,
            zendesk_ticket_status=ticket_status,
        )

    def _generate_response(
        self,
        *,
        message: str,
        intent: str,
        sources: list[dict],
        conversation_history: list[dict],
    ) -> dict:

        generate = self.response_generator.generate

        parameters = inspect.signature(generate).parameters

        supports_history = "conversation_history" in parameters or any(
            parameter.kind == inspect.Parameter.VAR_KEYWORD
            for parameter in parameters.values()
        )

        kwargs = {
            "message": message,
            "intent": intent,
            "sources": sources,
        }

        if supports_history:
            kwargs["conversation_history"] = conversation_history

        return generate(**kwargs)

    def _process_message(
        self,
        request: SupportChatRequest,
        conversation_history: list[dict] | None = None,
    ) -> SupportChatResponse:

        # 1. Classify the customer message.
        try:
            classification = self.classifier.classify(request.message)

        except ClassificationError as exc:
            raise SupportServiceError(
                "Customer message classification is unavailable."
            ) from exc

        primary_intent = classification.intent

        issues = self._normalise_issues(
            classification,
            request.message,
        )

        issues = self._contextualize_issue_queries(
            issues,
            conversation_history,
        )

        identified_intents = list(dict.fromkeys(issue["intent"] for issue in issues))

        if not issues:
            raise SupportServiceError("No customer issues could be identified.")

        # 2. Detect frustration independently of intent.
        frustration = self.frustration_detector.detect(request.message)

        # 3. Retrieve evidence separately for every issue.
        try:
            sources = self._retrieve_multi_intent_sources(issues)

        except Exception as exc:
            logger.exception("Knowledge retrieval failed.")

            raise SupportServiceError(
                "Knowledge retrieval is temporarily unavailable."
            ) from exc

        reasons = []

        if len(issues) > 1:
            reasons.append("multiple_customer_issues")

        if frustration["is_frustrated"]:
            reasons.append("customer_frustrated")

        if not sources:
            reasons.append("insufficient_retrieval_evidence")

            return self._escalate(
                request=request,
                intent=primary_intent,
                confidence=0.0,
                frustration_detected=frustration["is_frustrated"],
                reasons=reasons,
                sources=[],
                identified_intents=identified_intents,
            )

        # 4. Frustrated customers must be handed over.
        if frustration["is_frustrated"]:
            return self._escalate(
                request=request,
                intent=primary_intent,
                confidence=0.0,
                frustration_detected=True,
                reasons=reasons,
                sources=sources,
                identified_intents=identified_intents,
            )

        # 5. Check evidence coverage for every identified issue.
        issue_sources = {}

        for issue in issues:
            intent_value = issue["intent"].value

            matching_sources = [
                {
                    **source,
                    "score": source["issue_scores"][issue["issue_key"]],
                }
                for source in sources
                if issue["issue_key"] in source["issue_keys"]
            ]

            issue_sources[intent_value] = matching_sources

            if not matching_sources:
                reasons.append(f"insufficient_evidence_for_{intent_value}")

                continue

            top_score = max(source["score"] for source in matching_sources)

            if top_score < 0.35:
                reasons.append("low_retrieval_relevance")

                specific_reason = f"low_retrieval_relevance_for_{intent_value}"

                if specific_reason not in reasons:
                    reasons.append(specific_reason)

        if reasons and any(
            reason.startswith(
                (
                    "insufficient_evidence_for_",
                    "low_retrieval_relevance_for_",
                )
            )
            for reason in reasons
        ):
            return self._escalate(
                request=request,
                intent=primary_intent,
                confidence=0.0,
                frustration_detected=False,
                reasons=reasons,
                sources=sources,
                identified_intents=identified_intents,
            )

        # 6. Generate one response addressing every issue.
        intent_context = "\n".join(
            (f"- {issue['intent'].value}: " f"{issue['issue_description']}")
            for issue in issues
        )

        try:
            generated = self._generate_response(
                message=request.message,
                intent=intent_context,
                sources=sources,
                conversation_history=conversation_history or [],
            )

            if not isinstance(generated, dict):
                raise ValueError("Generated response must be a dictionary.")

            answer = generated.get("answer")
            citations = generated.get("citations")
            provider = generated.get("provider")

            if not isinstance(answer, str) or not answer.strip():
                raise ValueError("Generated answer is missing or empty.")

            if not isinstance(citations, list) or not citations:
                raise ValueError("Generated answer has no valid citations.")

            if provider not in ("gemini", "groq"):
                raise ValueError("Generated response has an invalid provider.")

            allowed_citations = {source["citation_id"] for source in sources}

            if any(
                not isinstance(citation, str) or citation not in allowed_citations
                for citation in citations
            ):
                raise ValueError("Generated response contains invalid citations.")

        except Exception:
            logger.exception("Response generation or validation failed.")

            reasons.append("response_generation_failed")

            return self._escalate(
                request=request,
                intent=primary_intent,
                confidence=0.0,
                frustration_detected=False,
                reasons=reasons,
                sources=sources,
                identified_intents=identified_intents,
            )

        # 7. Score confidence independently for every issue.
        issue_confidences = []

        for issue in issues:
            intent = issue["intent"]

            matching_sources = issue_sources[intent.value]

            matching_citations = [
                citation
                for citation in citations
                if any(source["citation_id"] == citation for source in matching_sources)
            ]

            issue_confidence = self.confidence_scorer.score(
                results=matching_sources,
                citations=matching_citations,
                intent=intent,
            )

            issue_confidences.append(issue_confidence)

        confidence = min(issue_confidences)

        # 8. Apply the escalation threshold.
        if confidence < settings.confidence_threshold:
            reasons.append("low_confidence")

            return self._escalate(
                request=request,
                intent=primary_intent,
                confidence=confidence,
                frustration_detected=False,
                reasons=reasons,
                sources=sources,
                identified_intents=identified_intents,
            )

        # 9. Return the complete grounded answer.
        return SupportChatResponse(
            status="answered",
            message=answer,
            intent=primary_intent,
            identified_intents=identified_intents,
            confidence=confidence,
            frustration_detected=False,
            escalation_reasons=[],
            sources=self._citation_models(
                sources,
                citations,
            ),
            zendesk_ticket_status="not_required",
            llm_provider=provider,
        )

    def handle_message(
        self,
        request: SupportChatRequest,
    ) -> SupportChatResponse:

        # Preserve the original workflow when Airtable is not configured.
        if self.conversation_service is None:
            return self._process_message(request)

        if not request.conversation_id and not request.customer_email:
            logger.info("Anonymous support request: conversation persistence skipped.")
            return self._process_message(request)

        # Existing conversations must always have customer identification.
        if request.conversation_id and not request.customer_email:
            raise SupportServiceError(
                "Customer email is required to continue an existing conversation."
            )

        conversation_service = self.conversation_service

        try:
            # 1. Identify an existing conversation or create a new one.
            if request.conversation_id:

                if not request.customer_email:
                    raise SupportServiceError(
                        "Customer email is required to continue "
                        "an existing conversation."
                    )

                conversation = conversation_service.get_conversation(
                    request.conversation_id,
                    customer_email=request.customer_email,
                )

                if not conversation:
                    raise SupportServiceError(
                        "The requested conversation was not found."
                    )

                conversation_id = request.conversation_id

                # 2. Retrieve history before saving the current message.
                history = conversation_service.get_history(
                    conversation_id,
                    customer_email=request.customer_email,
                )

            else:

                if not request.customer_email:
                    raise SupportServiceError(
                        "Customer email is required when conversation "
                        "persistence is enabled."
                    )

                conversation = conversation_service.create_conversation(
                    customer_email=request.customer_email,
                    customer_name=request.customer_name,
                )

                conversation_id = conversation["conversation_id"]
                history = []

            # 3. Save the current customer message.
            conversation_service.save_message(
                conversation_id=conversation_id,
                sender="customer",
                content=request.message,
                customer_email=request.customer_email,
            )

            # 4. Process the message using previous conversation history.
            response = self._process_message(
                request,
                conversation_history=history,
            )

            # 5. Persist analytics metadata.
            analytics_fields = {
                "intent": response.intent.value,
            }

            if response.status == "escalated":
                analytics_fields.update(
                    {
                        "escalated": True,
                        "escalation_reasons": "\n".join(response.escalation_reasons),
                        "zendesk_ticket_status": (response.zendesk_ticket_status),
                    }
                )

                if response.zendesk_ticket_id is not None:
                    analytics_fields["zendesk_ticket_id"] = response.zendesk_ticket_id

            try:
                analytics_updater = getattr(
                    conversation_service,
                    "update_analytics_fields",
                    None,
                )

                if callable(analytics_updater):
                    analytics_updater(
                        conversation_id,
                        analytics_fields,
                    )

            except ConversationError:
                # Analytics persistence must not interrupt
                # an otherwise successful customer interaction.
                logger.exception("Unable to persist support analytics metadata.")

            # 6. Save the assistant response.
            conversation_service.save_message(
                conversation_id=conversation_id,
                sender="assistant",
                content=response.message,
                intent=response.intent.value,
                customer_email=request.customer_email,
            )

            # 7. Mark successful escalations as pending.
            if response.status == "escalated" and response.zendesk_ticket_status in (
                "created",
                "already_exists",
                "pending",
            ):
                conversation_service.update_status(
                    conversation_id,
                    "pending",
                )

            # 8. Return the conversation ID.
            response.conversation_id = conversation_id

            return response

        except ConversationError as exc:
            logger.exception("Conversation persistence failed.")

            raise SupportServiceError(
                "Unable to access or save this conversation."
            ) from exc
