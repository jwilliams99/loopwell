"""Explicit shipment transitions and simulated permissions."""

TRANSITIONS = {
    "staged": {"dispatch": "in_transit", "cancel": "cancelled"},
    "in_transit": {"deliver": "delivered"},
    "delivered": {},
    "cancelled": {},
}
DENSITIES = ("comfortable", "compact")


class Conflict(ValueError):
    """A command is stale or redundant."""


def transition(state: str, event: str) -> str:
    try:
        return TRANSITIONS[state][event]
    except KeyError as exc:
        raise ValueError("invalid transition") from exc


def allowed(account, action):
    if action in ("read", "reset", "preferences"):
        return True
    return action in ("keys", "export", "shipment") and account.role == "dispatcher"
