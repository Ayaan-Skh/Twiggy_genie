"""Pure functions for restaurant open_now (IST) and order status simulation."""

from datetime import datetime, time, timedelta, timezone
from typing import Any

# Fixed UTC+05:30 offset for IST (avoids OS tzdata quirks on Windows).
IST = timezone(timedelta(hours=5, minutes=30))

STATUS_SEQUENCE = (
    "PLACED",
    "ACCEPTED",
    "PREPARING",
    "OUT_FOR_DELIVERY",
    "DELIVERED",
)


def _get(obj: Any, key: str, default: Any = None) -> Any:
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def _parse_time(value: Any) -> time:
    if isinstance(value, time):
        return value
    text = str(value).strip()
    parts = text.split(":")
    return time(hour=int(parts[0]), minute=int(parts[1]))


def open_now(restaurant: Any, now_ist: datetime | None = None) -> bool:
    """Return True if restaurant open_hours include now_ist (handles midnight crossover)."""
    if not _get(restaurant, "is_open", True):
        return False

    if now_ist is None:
        current = datetime.now(IST)
    elif now_ist.tzinfo is None:
        current = now_ist.replace(tzinfo=IST)
    else:
        current = now_ist.astimezone(IST)

    opens_at = _get(restaurant, "opens_at")
    closes_at = _get(restaurant, "closes_at")

    if opens_at is None or closes_at is None:
        open_hours = str(_get(restaurant, "open_hours", "")).strip()
        if "-" not in open_hours:
            return True
        start_s, end_s = open_hours.split("-", 1)
        opens_at = _parse_time(start_s)
        closes_at = _parse_time(end_s)
    else:
        opens_at = _parse_time(opens_at)
        closes_at = _parse_time(closes_at)

    now_t = current.timetz().replace(tzinfo=None)

    if opens_at <= closes_at:
        return opens_at <= now_t < closes_at
    # Midnight crossover, e.g. 18:00-02:00.
    return now_t >= opens_at or now_t < closes_at


def status_at(order: Any, now: datetime | None = None) -> dict[str, Any]:
    """Compute order status from timestamps (no background worker needed).

    Timeline in simulated minutes (real_seconds * sim_speed / 60):
      PLACED: 0 -> ACCEPTED: 1 -> PREPARING: 3 -> OUT_FOR_DELIVERY: 3 + prep -> DELIVERED: eta
    """
    placed_at: datetime = _get(order, "placed_at")
    if placed_at.tzinfo is None:
        placed_at = placed_at.replace(tzinfo=timezone.utc)

    if now is None:
        current = datetime.now(timezone.utc)
    elif now.tzinfo is None:
        current = now.replace(tzinfo=timezone.utc)
    else:
        current = now.astimezone(timezone.utc)

    sim_speed = max(int(_get(order, "sim_speed", 6)), 1)
    prep_minutes = int(_get(order, "prep_minutes", 0))
    eta_minutes = max(int(_get(order, "eta_minutes", prep_minutes + 5)), 1)
    cancelled_at = _get(order, "cancelled_at")

    out_for_delivery_min = min(3 + prep_minutes, eta_minutes)
    milestones = [
        ("PLACED", 0.0),
        ("ACCEPTED", 1.0),
        ("PREPARING", 3.0),
        ("OUT_FOR_DELIVERY", float(out_for_delivery_min)),
        ("DELIVERED", float(eta_minutes)),
    ]

    elapsed_real_s = max((current - placed_at).total_seconds(), 0.0)
    sim_min = elapsed_real_s * sim_speed / 60.0

    timeline: list[dict[str, str]] = []
    for label, sim_offset in milestones:
        real_offset_s = sim_offset * 60.0 / sim_speed
        at_dt = placed_at + timedelta(seconds=real_offset_s)
        timeline.append({"status": label, "at": at_dt.isoformat()})

    if cancelled_at is not None:
        if cancelled_at.tzinfo is None:
            cancelled_at = cancelled_at.replace(tzinfo=timezone.utc)
        timeline.append({"status": "CANCELLED", "at": cancelled_at.isoformat()})
        return {
            "status": "CANCELLED",
            "timeline": timeline,
            "eta_remaining_minutes": 0,
            "can_cancel": False,
        }

    status = "PLACED"
    for label, sim_offset in milestones:
        if sim_min >= sim_offset:
            status = label

    remaining_sim_min = max(eta_minutes - sim_min, 0.0)
    eta_remaining = int(round(remaining_sim_min)) if status != "DELIVERED" else 0
    can_cancel = status in ("PLACED", "ACCEPTED")

    return {
        "status": status,
        "timeline": timeline,
        "eta_remaining_minutes": eta_remaining,
        "can_cancel": can_cancel,
    }
