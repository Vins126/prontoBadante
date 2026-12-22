"""Errors of the operator's steps on a match, each with its HTTP status."""


class MatchNotFoundError(LookupError):
    """The match or selected candidate does not exist (HTTP 404)."""


class MatchTransitionConflictError(ValueError):
    """The requested transition is forbidden by the state machine (HTTP 409)."""


class MatchOutcomeValidationError(ValueError):
    """A free-text note or message failed validation (HTTP 422)."""


class MatchMailDeliveryError(RuntimeError):
    """Proposal email could not be delivered (HTTP 503)."""
