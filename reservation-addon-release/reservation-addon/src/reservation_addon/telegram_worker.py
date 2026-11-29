from __future__ import annotations

import asyncio
import logging

from sqlalchemy.orm import sessionmaker

from .config import get_settings
from .db import make_engine
from .services.telegram.client import TelegramBotClient, TelegramDeliveryError
from .services.telegram.outbox import NotificationOutbox
from .services.telegram.reservations import redact_expired_conversations

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")


async def run_worker() -> None:
    settings = get_settings()
    engine = make_engine(settings.database_url)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    client = TelegramBotClient(settings.telegram_bot_token) if settings.telegram_enabled else None
    loop = asyncio.get_running_loop()
    next_redaction = loop.time()
    try:
        while True:
            if loop.time() >= next_redaction:
                with factory() as session:
                    redact_expired_conversations(session)
                    session.commit()
                next_redaction = loop.time() + 3600
            if client is None:
                await asyncio.sleep(30)
                continue
            with factory() as session:
                delivery = NotificationOutbox(session).claim_next()
            if delivery is None:
                await asyncio.sleep(2)
                continue
            try:
                await client.deliver(delivery.action, delivery.payload)
            except TelegramDeliveryError as exc:
                with factory() as session:
                    NotificationOutbox(session).mark_failed(delivery, exc.code)
                logging.warning("Telegram notification delivery failed (%s)", exc.code)
            else:
                with factory() as session:
                    NotificationOutbox(session).mark_sent(delivery.id)
    finally:
        engine.dispose()


if __name__ == "__main__":
    asyncio.run(run_worker())
