from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from sqlalchemy import and_, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ...persistence.models import NotificationOutboxRow


@dataclass(frozen=True)
class NotificationDelivery:
    id: str
    action: str
    chat_id: str
    payload: dict
    attempt: int


class NotificationOutbox:
    MAX_ATTEMPTS = 8
    LEASE_SECONDS = 90

    def __init__(self, session: Session):
        self.session = session

    def enqueue(
        self,
        event_key: str,
        recipients: list[str],
        text: str,
        *,
        reply_markup: dict | None = None,
    ) -> None:
        for chat_id in dict.fromkeys(recipients):
            payload: dict = {"chat_id": chat_id, "text": text}
            if reply_markup is not None:
                payload["reply_markup"] = reply_markup
            existing = self.session.scalar(
                select(NotificationOutboxRow.id).where(
                    NotificationOutboxRow.event_key == event_key,
                    NotificationOutboxRow.recipient_chat_id == chat_id,
                    NotificationOutboxRow.action == "send_message",
                )
            )
            if existing is not None:
                continue
            row = NotificationOutboxRow(
                id=str(uuid4()),
                event_key=event_key,
                action="send_message",
                recipient_chat_id=chat_id,
                payload=payload,
                status="pending",
                attempts=0,
                available_at=datetime.now(timezone.utc),
            )
            try:
                with self.session.begin_nested():
                    self.session.add(row)
                    self.session.flush()
            except IntegrityError:
                continue

    def enqueue_callback_answer(self, event_key: str, callback_query_id: str, text: str) -> None:
        payload = {"callback_query_id": callback_query_id, "text": text}
        existing = self.session.scalar(
            select(NotificationOutboxRow.id).where(
                NotificationOutboxRow.event_key == event_key,
                NotificationOutboxRow.action == "answer_callback_query",
            )
        )
        if existing is not None:
            return
        try:
            with self.session.begin_nested():
                self.session.add(
                    NotificationOutboxRow(
                        id=str(uuid4()),
                        event_key=event_key,
                        action="answer_callback_query",
                        recipient_chat_id="",
                        payload=payload,
                        status="pending",
                        attempts=0,
                        available_at=datetime.now(timezone.utc),
                    )
                )
                self.session.flush()
        except IntegrityError:
            return

    def claim_next(self, now: datetime | None = None) -> NotificationDelivery | None:
        now = now or datetime.now(timezone.utc)
        self.session.execute(
            update(NotificationOutboxRow)
            .where(
                NotificationOutboxRow.status.in_(("pending", "retry", "sending")),
                NotificationOutboxRow.attempts >= self.MAX_ATTEMPTS,
            )
            .values(
                status="failed",
                lease_until=None,
                last_error_code="retry_limit_reached",
            )
        )
        self.session.commit()
        eligible = or_(
            and_(
                NotificationOutboxRow.status.in_(("pending", "retry")),
                NotificationOutboxRow.available_at <= now,
            ),
            and_(
                NotificationOutboxRow.status == "sending",
                NotificationOutboxRow.lease_until <= now,
            ),
        )
        row = self.session.scalar(
            select(NotificationOutboxRow)
            .where(eligible, NotificationOutboxRow.attempts < self.MAX_ATTEMPTS)
            .order_by(NotificationOutboxRow.created_at, NotificationOutboxRow.id)
            .limit(1)
        )
        if row is None:
            return None
        result = self.session.execute(
            update(NotificationOutboxRow)
            .where(NotificationOutboxRow.id == row.id, eligible)
            .values(
                status="sending",
                attempts=NotificationOutboxRow.attempts + 1,
                lease_until=now + timedelta(seconds=self.LEASE_SECONDS),
            )
        )
        if result.rowcount != 1:
            self.session.rollback()
            return None
        delivery = NotificationDelivery(
            id=row.id,
            action=row.action,
            chat_id=row.recipient_chat_id,
            payload=dict(row.payload),
            attempt=row.attempts + 1,
        )
        self.session.commit()
        return delivery

    def mark_sent(self, delivery_id: str, now: datetime | None = None) -> None:
        self.session.execute(
            update(NotificationOutboxRow)
            .where(NotificationOutboxRow.id == delivery_id, NotificationOutboxRow.status == "sending")
            .values(
                status="sent",
                sent_at=now or datetime.now(timezone.utc),
                lease_until=None,
                last_error_code=None,
                payload={},
            )
        )
        self.session.commit()

    def mark_failed(
        self,
        delivery: NotificationDelivery,
        error_code: str,
        now: datetime | None = None,
    ) -> None:
        now = now or datetime.now(timezone.utc)
        exhausted = delivery.attempt >= self.MAX_ATTEMPTS
        delay = min(3600, 2 ** min(delivery.attempt, 11))
        values = {
            "status": "failed" if exhausted else "retry",
            "available_at": now + timedelta(seconds=delay),
            "lease_until": None,
            "last_error_code": error_code[:80],
        }
        if exhausted:
            values["payload"] = {}
        self.session.execute(
            update(NotificationOutboxRow)
            .where(NotificationOutboxRow.id == delivery.id, NotificationOutboxRow.status == "sending")
            .values(**values)
        )
        self.session.commit()
