from .models import ReservationStatus


ALLOWED_TRANSITIONS: dict[ReservationStatus, set[ReservationStatus]] = {
    ReservationStatus.DRAFT: {
        ReservationStatus.SEARCHED,
        ReservationStatus.AWAITING_ADMIN,
        ReservationStatus.CANCEL_REQUESTED,
    },
    ReservationStatus.SEARCHED: {ReservationStatus.AWAITING_ADMIN, ReservationStatus.FAILED},
    ReservationStatus.AWAITING_ADMIN: {
        ReservationStatus.SUBMITTED,
        ReservationStatus.FAILED,
        ReservationStatus.CANCEL_REQUESTED,
    },
    ReservationStatus.SUBMITTED: {
        ReservationStatus.PENDING_CONFIRMATION,
        ReservationStatus.UNKNOWN,
        ReservationStatus.FAILED,
    },
    ReservationStatus.PENDING_CONFIRMATION: {
        ReservationStatus.CONFIRMED,
        ReservationStatus.UNKNOWN,
        ReservationStatus.FAILED,
    },
    ReservationStatus.CONFIRMED: {ReservationStatus.CANCEL_REQUESTED},
    ReservationStatus.CANCEL_REQUESTED: {
        ReservationStatus.CANCELLED,
        ReservationStatus.UNKNOWN,
    },
    ReservationStatus.UNKNOWN: {
        ReservationStatus.PENDING_CONFIRMATION,
        ReservationStatus.CONFIRMED,
        ReservationStatus.FAILED,
        ReservationStatus.CANCELLED,
    },
    ReservationStatus.FAILED: set(),
    ReservationStatus.CANCELLED: set(),
}


def can_transition(current: ReservationStatus, target: ReservationStatus) -> bool:
    if target == ReservationStatus.CONFIRMED:
        return False  # Confirmation is only available through evidence registration.
    if target == ReservationStatus.CANCELLED:
        return False  # Cancellation also requires explicit evidence.
    return target in ALLOWED_TRANSITIONS[current]
