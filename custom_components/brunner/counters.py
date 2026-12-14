"""Plausibility guard for the OCR'd energy counters.

The energy dashboard reads ``total_increasing`` sensors and treats any drop as a
meter reset, adding the whole new value again. A single OCR misread (a dropped
digit, ``866`` -> ``86``, or an extra one, ``866`` -> ``8668``) would therefore
put a large spike in the statistics forever. This module rejects readings that a
real meter can't produce, keeping the last good value instead.

Kept free of Home Assistant imports so it can be unit-tested standalone.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

# Upper bound on how fast a counter can grow: well above what a BWP 13 (or its
# heat output) does, so genuine readings always pass, a stray extra digit doesn't.
MAX_KW = 30.0
# Slack for readings taken close together and the counters' 0.1/1 kWh steps.
SLACK_KWH = 2.0
# A daily counter that drops is a midnight reset only if it restarts near zero.
DAILY_RESET_MAX_KWH = 3.0


@dataclass(frozen=True)
class Counter:
    key: str
    daily: bool  # resets at the panel's midnight ("Heute"), else lifetime


COUNTERS: tuple[Counter, ...] = (
    Counter("bwp_energy_today", daily=True),
    Counter("bwp_energy_total", daily=False),
    Counter("bwp_heat_today", daily=True),
)


def guard_counters(
    new: dict[str, object],
    prev: dict[str, object] | None,
    prev_time: datetime | None,
    now: datetime,
) -> list[str]:
    """Replace implausible counter readings in ``new`` with the previous value.

    ``prev_time``/``now`` should be local time (the panel's "today" follows
    the local clock). Returns the keys that were rejected, for logging.
    """
    if not prev or prev_time is None:
        return []
    hours = max((now - prev_time).total_seconds() / 3600.0, 0.0)
    max_rise = MAX_KW * hours + SLACK_KWH
    new_day = now.date() != prev_time.date()
    rejected: list[str] = []
    for c in COUNTERS:
        cur, old = new.get(c.key), prev.get(c.key)
        if cur is None and isinstance(old, (int, float)):
            # Screen not read this time: hold the last value rather than
            # flapping the energy sensor to unknown.
            new[c.key] = old
            continue
        if not isinstance(cur, (int, float)) or not isinstance(old, (int, float)):
            continue
        if cur >= old:
            ok = cur - old <= max_rise
        elif c.daily:
            # A drop is only plausible as the midnight reset.
            ok = new_day and cur <= DAILY_RESET_MAX_KWH + MAX_KW * hours
        else:
            ok = False  # a lifetime meter never goes down
        if not ok:
            new[c.key] = old
            rejected.append(c.key)
    return rejected
