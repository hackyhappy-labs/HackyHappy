# Reservation Add-on User Guide

## Request a reservation in OpenWebUI

An administrator must register the add-on tool and configure its API URL and per-user authentication. Set only your own issued user token in your User Valves. Never enter an administrator token or Telegram Bridge token there. Once configured, request a reservation naturally in a conversation.

Supported request types:

- **Hotel:** property, check-in/check-out dates, rooms/guests, budget
- **Restaurant:** venue, date/time, party size, reserver details
- **Hospital:** facility, preferred date/time, department
- **KTX/Korail:** origin, destination, date/time, passengers, seat preference
- **SRT:** origin, destination, date/time, passengers, seat preference

The tool asks follow-up questions for missing or ambiguous information. Review the displayed summary and explicitly confirm before the add-on records the request. Search results are informational candidates and do not guarantee availability.

## Status, reservation ID, and history

After user confirmation, a request is normally created in `awaiting_admin` status. Its `reservation_id` is an internal add-on identifier, not a hotel, restaurant, hospital, or railway provider reservation number. A provider reservation number can exist only after an external provider confirms a booking.

The tool can show your own requests, details, status, and history. Direct API access is also scoped to the authenticated owner. There is no separate report/export feature at this time; the event-history API exposes request status changes.

## Changes and cancellation

Requests can be edited only while in `draft`. A cancellation request can be recorded for supported states and appears as `cancel_requested`; this does not mean an external provider has completed a cancellation. Completion requires administrator review and verified evidence. The Telegram draft-cancel button cannot cancel a request already submitted for review.

## Telegram notifications

The add-on provides a Bridge API contract for reuse of the existing HackyHappy Telegram bot. It does not require users to create another bot or provide a webhook or Telegram token. The main Bridge implementation is not included in this add-on repository, so Telegram messaging must not be considered active until the main Bridge is separately implemented and validated. Telegram user IDs must be explicitly mapped to reservation owners. Chat access does not grant administrator privileges.

## Security and limitations

- Do not paste authentication tokens into chats, prompts, logs, documents, or screenshots.
- The server checks user mappings and reservation ownership. You cannot view another user's requests.
- External booking submission, payment, ticket issuance, and live seat/availability checks are not implemented.
- A request can reach `confirmed` only after administrator processing and server verification of evidence. A call or search result alone cannot confirm a reservation.
- Verify actual booking progress and any provider reservation number through the provider's official channel.

