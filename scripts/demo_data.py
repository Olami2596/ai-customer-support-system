"""Deterministic synthetic NexaFlow support data builder.

All customer identities use the reserved .example domain. No real customer data,
Zendesk API calls, or email delivery is involved.
"""
from __future__ import annotations

import random
import re
from datetime import datetime, timedelta, timezone
from typing import Any

CONVERSATION_STATUSES = ("open", "pending", "resolved", "closed")
TICKET_PRIORITIES = ("low", "normal", "high", "urgent")
TICKET_STATUSES = ("open", "in_progress", "pending", "solved", "closed")
CSAT_STATUSES = ("pending", "sent", "submitted", "failed", "sending", "delivery_unknown")
INTENTS = (
    "general_question",
    "complaint",
    "refund_request",
    "technical_issue",
    "billing_issue",
    "account_access",
    "subscription_cancellation",
)

CUSTOMERS = [
    ("Ava", "Bennett"), ("Noah", "Williams"), ("Mia", "Johnson"),
    ("Liam", "Brown"), ("Zara", "Okafor"), ("Ethan", "Davis"),
    ("Amara", "Mensah"), ("Lucas", "Miller"), ("Ivy", "Chen"),
    ("Daniel", "Wilson"), ("Sofia", "Garcia"), ("Oliver", "Taylor"),
    ("Ada", "Eze"), ("Samuel", "Anderson"), ("Layla", "Thomas"),
    ("David", "Moore"), ("Nina", "Patel"), ("James", "Martin"),
    ("Kemi", "Adeyemi"), ("Grace", "Clark"), ("Michael", "Lewis"),
    ("Hana", "Kim"), ("Tobi", "Afolayan"), ("Ella", "Walker"),
    ("Isaac", "Hall"), ("Chloe", "Young"), ("Yusuf", "Bello"),
    ("Maya", "Allen"), ("Leo", "King"), ("Imani", "Scott"),
]

TOPICS: dict[str, dict[str, Any]] = {
    "general_question": {
        "reason": "Product information and plan guidance",
        "first": [
            "Hi, could you explain what is included in the Professional plan?",
            "I am comparing your plans. Can I change plans later if my team grows?",
            "Does NexaFlow support multiple team members on one workspace?",
        ],
        "reply": [
            "The Professional plan is designed for growing teams and includes shared workflows, team collaboration, and expanded usage. You can review the plan details in your account before making a change.",
            "Yes. You can change your subscription as your requirements evolve. The billing page shows the available plans and any changes before you confirm.",
        ],
        "follow": [
            "Thanks. Is there anything I should check before switching?",
            "That helps. Can I invite another teammate after upgrading?",
        ],
    },
    "complaint": {
        "reason": "Customer dissatisfaction requiring support review",
        "first": [
            "I have contacted support about this before and the issue still has not been resolved.",
            "I am disappointed that the service has been unreliable this week.",
            "This has taken much longer than expected and I need someone to look into it.",
        ],
        "reply": [
            "I am sorry this has been frustrating. I will make sure the issue is documented clearly so the support team can review the history.",
            "Thank you for explaining what happened. I understand why this is disappointing, and this needs a closer review by our support team.",
        ],
        "follow": [
            "I would appreciate a proper update rather than having to explain it again.",
            "Please make sure the team understands that this has happened more than once.",
        ],
    },
    "refund_request": {
        "reason": "Refund request requiring billing review",
        "first": [
            "I was charged for the renewal and would like to request a refund.",
            "I cancelled shortly after being billed. Can you review a refund for that payment?",
            "I do not recognise this charge and would like it investigated and refunded if incorrect.",
        ],
        "reply": [
            "I can help document the refund request. The billing team will need to review the transaction and the subscription history before confirming the outcome.",
            "I understand. Refund eligibility depends on the transaction and applicable policy, so I will route the details for a billing review.",
        ],
        "follow": [
            "The charge was made this month. Please let me know what happens next.",
            "I can provide the invoice reference if the billing team needs it.",
        ],
    },
    "technical_issue": {
        "reason": "Technical fault affecting workflow execution",
        "first": [
            "My workflow fails whenever I try to run it, even after refreshing the page.",
            "The dashboard keeps showing an error when I upload a CSV file.",
            "I cannot get the integration to sync with my workspace today.",
        ],
        "reply": [
            "Thanks for reporting this. Please keep the affected workflow name and approximate time of the error available so the technical team can investigate the logs.",
            "I am sorry about the interruption. The issue details have been recorded for troubleshooting, including the action that triggers the error.",
        ],
        "follow": [
            "It started after the latest update. The same steps worked yesterday.",
            "I have tried again in another browser and the problem is still happening.",
        ],
    },
    "billing_issue": {
        "reason": "Billing or payment clarification",
        "first": [
            "My card was charged twice for the same subscription period.",
            "The invoice amount looks different from the price shown when I subscribed.",
            "My payment failed, but my bank notification says the amount was debited.",
        ],
        "reply": [
            "I can see why you would want this checked. Please keep the invoice date and transaction reference handy while the billing team reviews the payment record.",
            "Thanks for flagging the discrepancy. The billing team can compare the invoice with the payment record and clarify any difference.",
        ],
        "follow": [
            "I have the transaction reference and can share it through the secure billing channel.",
            "Please confirm whether my workspace access will be affected while this is reviewed.",
        ],
    },
    "account_access": {
        "reason": "Login or account access problem",
        "first": [
            "I cannot sign in because the password reset link is not arriving.",
            "My team member is locked out of the workspace after enabling two-step verification.",
            "I am being redirected to the login page whenever I open the dashboard.",
        ],
        "reply": [
            "Let's check the account recovery steps first. Please confirm that you are using the email address registered to the workspace and check your spam folder for the reset message.",
            "I understand that being locked out blocks your work. I have captured the sign-in symptoms so the account support team can review them.",
        ],
        "follow": [
            "I checked the spam folder and still cannot find the message.",
            "The issue affects only this workspace account, not my other accounts.",
        ],
    },
    "subscription_cancellation": {
        "reason": "Subscription cancellation and renewal request",
        "first": [
            "I would like to cancel my subscription before the next renewal date.",
            "Please explain how to stop automatic renewal for my workspace.",
            "Our team no longer needs the service. How do I close the subscription?",
        ],
        "reply": [
            "I can guide you through the cancellation settings. Please review the effective date and any remaining access details shown before confirming the change.",
            "Understood. The subscription settings contain the cancellation option and show when the current billing period ends.",
        ],
        "follow": [
            "I want to make sure there will not be another automatic charge.",
            "Will I still be able to access my workspace until the end of the billing period?",
        ],
    },
}

ESCALATION_REASONS = (
    "customer_frustrated",
    "low_confidence",
    "insufficient_retrieval_evidence",
    "response_generation_failed",
    "multiple_customer_issues",
)


def validate_batch_id(batch_id: str) -> str:
    value = batch_id.strip().upper()
    if not re.fullmatch(r"[A-Z0-9][A-Z0-9-]{2,39}", value):
        raise ValueError("batch_id must be 3–40 characters using only letters, numbers, and hyphens.")
    return value


def _iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def build_demo_dataset(
    batch_id: str = "NEXAFLOW-20261229",
    *,
    now: datetime | None = None,
    seed: int = 20261229,
) -> dict[str, list[dict[str, Any]]]:
    """Build 150 conversations, 825 messages, 35 tickets and 60 CSAT rows."""
    batch = validate_batch_id(batch_id)
    rng = random.Random(seed)
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    now = now.astimezone(timezone.utc)
    start = now - timedelta(days=84)

    status_pool = (["resolved"] * 85) + (["closed"] * 20) + (["pending"] * 25) + (["open"] * 20)
    rng.shuffle(status_pool)
    escalated_indices = set(rng.sample(range(150), 35))
    six_message_indices = escalated_indices | set(rng.sample([i for i in range(150) if i not in escalated_indices], 40))
    csat_indices = set(rng.sample([i for i, s in enumerate(status_pool) if s == "resolved"], 60))

    conversations: list[dict[str, Any]] = []
    messages: list[dict[str, Any]] = []
    tickets: list[dict[str, Any]] = []
    csat: list[dict[str, Any]] = []

    ticket_statuses = ["open"] * 7 + ["in_progress"] * 9 + ["pending"] * 10 + ["solved"] * 6 + ["closed"] * 3
    rng.shuffle(ticket_statuses)
    ticket_status_by_index: dict[int, str] = {}
    escalated_order = list(escalated_indices)
    rng.shuffle(escalated_order)
    for idx, ticket_status in zip(escalated_order, ticket_statuses):
        ticket_status_by_index[idx] = ticket_status

    for i in range(150):
        first, last = CUSTOMERS[i % len(CUSTOMERS)]
        customer_name = f"{first} {last}"
        customer_email = f"{first.lower()}.{last.lower()}+{i + 1:03d}@example.com"
        customer_id = f"DEMO-{batch}-CUSTOMER-{i + 1:04d}"
        conversation_id = f"DEMO-{batch}-CONV-{i + 1:04d}"
        intent = INTENTS[(i * 7 + rng.randrange(len(INTENTS))) % len(INTENTS)]
        topic = TOPICS[intent]
        created = start + timedelta(seconds=rng.randint(0, 84 * 24 * 60 * 60))
        updated = min(created + timedelta(hours=rng.randint(1, 96)), now)
        status = status_pool[i]
        is_escalated = i in escalated_indices
        reasons = rng.sample(ESCALATION_REASONS, k=1 if rng.random() < 0.72 else 2) if is_escalated else []
        ticket_number = len(tickets) + 1
        ticket_id = f"DEMO-{batch}-TICKET-{ticket_number:04d}" if is_escalated else ""
        # Both Airtable zendesk_ticket_id columns are Number fields.
        # Use deterministic numeric placeholders; these are not real Zendesk IDs.
        zendesk_id = 900000000 + ticket_number if is_escalated else None
        resolved_at = _iso(updated) if status == "resolved" else None

        conversation_record = {
            "conversation_id": conversation_id,
            "customer_id": customer_id,
            "customer_email": customer_email,
            "customer_name": customer_name,
            "status": status,
            "created_at": _iso(created),
            "updated_at": _iso(updated),
            "intent": intent,
            "escalated": is_escalated,
            "escalation_reasons": "\n".join(reasons),
            "zendesk_ticket_status": ("created" if is_escalated else ""),
        }
        # Omit optional values rather than sending empty strings to typed fields.
        # Airtable rejects an empty string for date and number columns.
        if resolved_at is not None:
            conversation_record["resolved_at"] = resolved_at
        if is_escalated:
            conversation_record["zendesk_ticket_id"] = zendesk_id
        conversations.append(conversation_record)

        opener = rng.choice(topic["first"])
        assistant_one = rng.choice(topic["reply"])
        followup = rng.choice(topic["follow"])
        assistant_two = (
            "I have added that context to the conversation. If the issue remains unresolved, the support team can continue from these details."
            if not is_escalated else
            "I have recorded the additional details and routed the case for a human review. The reference is included in your support record."
        )
        dialogue = [
            ("customer", opener, ""),
            ("assistant", assistant_one, intent),
            ("customer", followup, ""),
            ("assistant", assistant_two, intent),
        ]
        if is_escalated:
            dialogue.append(("agent", "Support team update: the case has been added to the queue for review. We will use the conversation history and the reported symptoms when investigating.", intent))
            dialogue.append(("customer", "Thank you for the update. Please let me know when there is a confirmed resolution.", ""))
        else:
            dialogue.append(("customer", "Thank you for the explanation. I will follow the steps and check the workspace again.", ""))
            if i in six_message_indices:
                dialogue.append(("assistant", "You're welcome. If anything changes, reply here and the team can pick up from this conversation.", intent))
        duration = max(1, int((updated - created).total_seconds()))
        for j, (sender, content, message_intent) in enumerate(dialogue):
            timestamp = created + timedelta(seconds=int(duration * (j + 1) / (len(dialogue) + 1)))
            messages.append({
                "message_id": f"DEMO-{batch}-MSG-{len(messages) + 1:05d}",
                "conversation_id": conversation_id,
                "sender": sender,
                "content": content,
                "intent": message_intent,
                "timestamp": _iso(timestamp),
            })

        if is_escalated:
            ticket_status = ticket_status_by_index[i]
            ticket_reason = "\n".join(reasons) or topic["reason"]
            tickets.append({
                "ticket_id": ticket_id,
                "conversation_id": conversation_id,
                "zendesk_ticket_id": zendesk_id,
                "reason": ticket_reason,
                "priority": rng.choices(TICKET_PRIORITIES, weights=(8, 42, 35, 15), k=1)[0],
                "status": ticket_status,
                "created_at": _iso(created + timedelta(minutes=rng.randint(1, 30))),
            })
            # Match the conversation's Zendesk creation-state field to the service convention.
            conversations[-1]["zendesk_ticket_status"] = "pending" if ticket_status in ("pending", "in_progress") else "created"

        if i in csat_indices:
            rating = rng.choices([1, 2, 3, 4, 5], weights=(3, 7, 15, 35, 40), k=1)[0]
            feedback_by_rating = {
                1: "The issue took too long to resolve and I had to follow up several times.",
                2: "The response was polite, but I still needed more help than expected.",
                3: "The issue was handled adequately, although the process could be clearer.",
                4: "Helpful support and a clear explanation. Thank you.",
                5: "Excellent support. The response was clear and the issue was resolved quickly.",
            }
            csat.append({
                "survey_id": f"DEMO-{batch}-CSAT-{len(csat) + 1:04d}",
                "conversation_id": conversation_id,
                "customer_email": customer_email,
                "rating": rating,
                "feedback": feedback_by_rating[rating],
                "submitted_at": _iso(min(updated + timedelta(hours=rng.randint(1, 72)), now)),
                "survey_status": "submitted",
            })

    # Stable ordering makes previews and tests repeatable.
    return {
        "Conversations": conversations,
        "Messages": messages,
        "Tickets": tickets,
        "CSAT Responses": csat,
    }
