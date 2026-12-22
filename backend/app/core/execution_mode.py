"""Execution mode for this platform. Real-broker order placement is disabled.

REAL_BROKER_ORDERS_ENABLED is a code constant, not an environment setting, so configuration
cannot switch real orders on. Enabling them would be a code change that goes through review.
"""

REAL_BROKER_ORDERS_ENABLED: bool = False
REAL_BROKER_BLOCK_MESSAGE = (
    "Real broker order placement is disabled: this platform is paper trading only."
)


def assert_real_orders_allowed() -> None:
    """Raise before any real broker order can be sent."""
    if not REAL_BROKER_ORDERS_ENABLED:
        raise PermissionError(REAL_BROKER_BLOCK_MESSAGE)
