from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any


ALLOWED_DECISIONS = {"kept", "action_needed", "digest_and_trash"}


@dataclass
class AttachmentContext:
    filename: str
    mime_type: str
    size: int
    text_sample: str = ""
    data_url: str = ""


@dataclass
class MessageContext:
    message_id: str
    thread_id: str
    sender: str
    subject: str
    snippet: str
    body_text: str
    has_attachments: bool
    is_reply_thread: bool
    received_at: str = ""
    labels: list[str] = field(default_factory=list)
    attachments: list[AttachmentContext] = field(default_factory=list)


@dataclass(frozen=True)
class HistoricalMatchedEmail:
    message_id: str
    sender: str
    subject: str
    received_at: str
    thread_id: str = ""


@dataclass(frozen=True)
class HistoricalReceivedDateMatch:
    year: int
    messages: tuple[HistoricalMatchedEmail, ...]

    @property
    def matched_count(self) -> int:
        return len(self.messages)

    @property
    def message_ids(self) -> tuple[str, ...]:
        return tuple(message.message_id for message in self.messages)


@dataclass(frozen=True)
class HistoricalReviewWorkItem:
    message_id: str
    received_date: str


@dataclass
class ClassificationResult:
    decision: str
    confidence: float
    reason: str
    summary: str
    protection_hits: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.decision not in ALLOWED_DECISIONS:
            raise ValueError(f"Invalid decision: {self.decision}")


@dataclass(frozen=True)
class HistoricalEmailReview:
    message_id: str
    year: int
    sender: str
    subject: str
    received_at: str
    previous_label: str
    proposed_label: str
    confidence: float
    status: str
    reason: str
    context: MessageContext | None = field(default=None, compare=False)
    result: ClassificationResult | None = field(default=None, compare=False)
    original_decision_label_ids: tuple[str, ...] = ()


@dataclass
class AuditRecord:
    timestamp: str
    received_at: str
    sender: str
    subject: str
    decision: str
    confidence: float
    reason: str
    summary: str
    action_taken: str
    protection_hits: list[str]
    thread_id: str
    message_id: str
    error: str = ""

    @classmethod
    def create(
        cls,
        context: MessageContext,
        result: ClassificationResult,
        action_taken: str,
        error: str = "",
    ) -> "AuditRecord":
        return cls(
            timestamp=datetime.now(timezone.utc).isoformat(),
            received_at=context.received_at,
            sender=context.sender,
            subject=context.subject,
            decision=result.decision,
            confidence=result.confidence,
            reason=result.reason,
            summary=result.summary,
            action_taken=action_taken,
            protection_hits=result.protection_hits,
            thread_id=context.thread_id,
            message_id=context.message_id,
            error=error,
        )

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)
