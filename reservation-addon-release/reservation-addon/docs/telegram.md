# Separate Telegram reservation bot

The add-on provides an optional Telegram webhook integration independent of HackyHappy's existing Telegram bot. It does not modify, reuse, or send messages through that existing bot. Telegram is disabled by default.

## Identity and authorization

- Use a new dedicated Telegram bot and a webhook over HTTPS.
- Telegram sends `X-Telegram-Bot-Api-Secret-Token`; the add-on compares it in constant time and rejects missing or invalid values.
- Only private chats are accepted. Group messages, unknown Telegram IDs, and subjects that do not match an authenticated reservation user are ignored.
- `RESERVATION_TELEGRAM_USER_SUBJECTS` explicitly maps numeric Telegram user IDs to reservation subjects, for example `{"123456789":"alice"}`. Each subject must also exist in `RESERVATION_USER_TOKEN_HASHES`, or be the configured legacy `RESERVATION_API_USER_ID`.
- Administrator notification destinations are configured separately in `RESERVATION_TELEGRAM_ADMIN_CHAT_IDS`. A chat ID is not an administrator credential; administrator API actions still require the existing admin bearer token.

Never map a Telegram user to the administrator subject. Do not use usernames as identity, expose bot tokens in logs or source control, or put credentials in callback data.

## Conversation and reservation flow

1. A mapped user sends a reservation request in a private chat.
2. The add-on reuses its conservative reservation analyzer, asks for missing information one field at a time, and stores the intake state in the add-on database.
3. The user sees the parsed summary and must press the explicit confirmation button. The add-on then creates an owner-scoped reservation in `awaiting_admin`; no provider submit, call, payment, or ticketing operation is triggered.
4. Administrator and user status notifications are placed in the database outbox. The separate notification worker sends them and retries transient Telegram delivery errors with a bounded backoff.
5. `/reservations` lists only the mapped user's reservations. `/status <reservation-id>` checks ownership before displaying reservation and available phone-call outcome information. `/cancel` cancels only the in-progress intake, not an already submitted reservation.

Updates are deduplicated by Telegram `update_id`; reservation creation uses a stable idempotency key. Expired intake details are redacted by the worker. The reservation record remains subject to the normal reservation retention policy. The bot does not return Call SIDs or raw speech transcripts.

## Configuration

Set these values in the deployment `.env` before enabling the bot:

```dotenv
RESERVATION_TELEGRAM_ENABLED=true
RESERVATION_TELEGRAM_BOT_TOKEN=
RESERVATION_TELEGRAM_WEBHOOK_SECRET=
RESERVATION_TELEGRAM_USER_SUBJECTS={}
RESERVATION_TELEGRAM_ADMIN_CHAT_IDS=[]
RESERVATION_TELEGRAM_CONVERSATION_TTL_SECONDS=86400
```

The webhook secret must be 32-256 URL-safe characters. Configure the bot's Telegram webhook URL as:

`https://<your-domain>/api/v1/webhooks/telegram`

Set the webhook's `secret_token` to the same secret stored in `RESERVATION_TELEGRAM_WEBHOOK_SECRET`. Use an approved secret manager or an interactive secure procedure to register the webhook; do not paste a bot token into chat, a checked-in file, or a command that records it in shell history. Do not use `getUpdates` at the same time as webhook delivery.

The API acknowledges a verified update after persisting its deduplication record, conversation changes, and outbound messages. Telegram API calls happen only in the notification worker. Delivery failures are retained as sanitized error codes; bot tokens, raw Telegram updates, and HTTP response bodies are not logged.

## Operational boundaries

- Telegram notifications are best-effort asynchronous delivery. A queued notification is not proof that Telegram delivered or that a reservation was accepted by a provider.
- Provider approval and evidence checks remain in the existing admin API. Telegram chat access does not bypass them.
- Live Twilio calls, reservation execution, payments, and rail ticket issuance are not initiated by the Telegram bot.
- Back up the SQLite database and evidence files together. The database contains the outbox and temporary intake state; keep backups encrypted.
