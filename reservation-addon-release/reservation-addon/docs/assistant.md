# AI assistant reservation workflow

This add-on exposes an authenticated assistant API. The existing OpenWebUI tools and installer are not changed. `src/reservation_addon/openwebui_tools/reservation_assistant.py` is an optional OpenWebUI `Tools` module that an administrator can register manually after reviewing the URL and per-user token settings.

## Conversation flow

1. Call `POST /api/v1/assistant/reservations/analyze` with the user text and any information collected in later turns.
2. The server detects one of hotel, restaurant, hospital, KTX/Korail, or SRT and extracts clear dates (including supported relative dates and weekdays), times, rail routes, and party sizes. It does not invent contact information. The analysis response includes an `intake_form` with the parsed request, missing information, optional search-source metadata, an unconfirmed user state, and an unknown cost unless a verified amount exists. The service adapter performs strict validation after all required fields are present.
3. Ask the user for each `missing_fields` value. Submit the collected values to `analyze` again.
4. Read the returned `summary` to the user and wait for explicit approval.
5. Only after approval call `POST /api/v1/assistant/reservations` with `confirmed: true`, the exact analyzed details, and a stable `idempotency_key` for retries.
6. The response is a request in `awaiting_admin`, not a confirmed external booking. The stored intake form records that the user confirmed the request, keeps any selected contact candidate marked unverified, and does not infer a cost. No provider API, telephone call, or payment is triggered.

The create endpoint independently reruns type detection, required-field checks, adapter validation, and existing `ReservationCreate` validation. Ownership is set from the authenticated principal. An omitted/false confirmation is rejected, and reuse of an idempotency key with different content conflicts.

## Assistant API

- `POST /api/v1/assistant/reservations/analyze` — authenticated, stateless parsing and missing-field response; does not write to the database.
- `POST /api/v1/assistant/reservations` — authenticated confirmed request creation; returns `awaiting_admin` and creates the existing event history entry.
- `GET /api/v1/assistant/reservations` — owner-scoped list.
- `GET /api/v1/assistant/reservations/{id}` — owner-scoped details, with evidence metadata removed.
- `GET /api/v1/assistant/reservations/{id}/status` — owner-scoped booking and approval status.
- `GET /api/v1/assistant/reservations/{id}/events` — owner-scoped filtered history; internal notes and evidence hashes are omitted.
- `GET /api/v1/assistant/reservations/{id}/phone-call` — owner-scoped call outcome, availability, any explicit provider confirmation, evidence/review state, and next action. The Call SID and speech transcript are not returned.
- `POST /api/v1/assistant/reservations/{id}/cancel-request` — owner-scoped cancellation request; does not claim cancellation completion.

The OpenWebUI module only calls these owner-scoped routes. OpenWebUI supplies its authenticated user record through the hidden `__user__` argument. The tool reads the user's `UserValves` model (not a tool-call argument), sends that user's token as Bearer auth, and sends the server-provided OpenWebUI ID in `X-OpenWebUI-User-ID`. The add-on requires an explicit mapping in `RESERVATION_OPENWEBUI_USER_SUBJECTS` and rejects requests unless that ID maps to the bearer token's authenticated reservation subject. A user cannot switch the ID through model-generated tool arguments. User tokens remain SHA-256 hashes in `RESERVATION_USER_TOKEN_HASHES`; never configure an admin token in the regular reservation tool.

The create tool also requests a native OpenWebUI confirmation dialog showing the analyzed request. If the user rejects it, the browser session is unavailable, or confirmation returns an error, no create API call is made. The add-on URL is configured in admin Tool Valves and each user's token in their masked User Valves. OpenWebUI stores user valve settings; the checked-in HackyHappy installer does not currently configure `ENABLE_VALVE_ENCRYPTION`. Do not enter production tokens into User Valves until the operator has reviewed and enabled appropriate at-rest encryption for the deployed OpenWebUI version. Tool registration and settings remain a manual OpenWebUI administrator action.

The parser is intentionally conservative. It is not an LLM client and does not guess ambiguous names, contact information, date ranges, or hotel preferences. OpenWebUI's existing model can conduct the dialogue and provide later user-supplied values to the analyzer. The current telephone dialogue is also a deterministic state machine, not a live generative voice model. Korean, English, Japanese, and Chinese prompt/locale selection is stored in the approved call plan; ambiguous speech never counts as booking confirmation.

## Separate Telegram bot

The add-on can also accept private-chat requests through its own optional Telegram bot. This integration is separate from the existing HackyHappy Telegram system. It requires an explicit Telegram-user-to-reservation-subject mapping, a webhook secret, and an administrator chat destination. The bot reuses the analyzer and reservation ownership rules, obtains explicit user confirmation, and creates only an `awaiting_admin` request. Notifications are queued for the standalone worker; they are not sent synchronously by the API. Setup and security details are in [`telegram.md`](telegram.md).

## Approved telephone reservation

The add-on can request a call only after an administrator approves a verified business number and the exact call-plan snapshot. Approval expires after the configured `RESERVATION_TWILIO_APPROVAL_MAX_AGE_SECONDS` (24 hours by default); an expired approval must be requested and decided again before a call can be queued. A reservation can have only one call attempt, so failures and unknown outcomes never trigger automatic redial.

The business explicitly hears that the caller is an AI reservation assistant. Only approved reservation details are spoken; payment credentials, passwords, and verification codes are prohibited. The call result is stored separately from reservation status. Even an explicit provider confirmation remains pending evidence review until the existing reservation evidence flow verifies it. Recordings and raw speech are not persisted.
