"""Business hours where the recipient is. The big outreach products send 8 to 5 local time, on weekdays."""
import datetime as dt
from zoneinfo import ZoneInfo

EASTERN, CENTRAL, MOUNTAIN, PACIFIC = "America/New_York", "America/Chicago", "America/Denver", "America/Los_Angeles"
STATES = {EASTERN: "CT DC DE FL GA IN KY MA MD ME MI NC NH NJ NY OH PA RI SC VA VT WV", CENTRAL: "AL AR IA IL KS LA MN MO MS ND NE OK SD TN TX WI",
          MOUNTAIN: "CO ID MT NM UT WY", "America/Phoenix": "AZ", PACIFIC: "CA NV OR WA", "America/Anchorage": "AK", "Pacific/Honolulu": "HI"}
ZONE = {s: z for z, names in STATES.items() for s in names.split()}
OPEN, CLOSE = 8, 17


def open_now(state, now):
    """True in business hours there. With no known state, it must be business hours on both coasts."""
    zones = [ZONE[state]] if state in ZONE else [EASTERN, PACIFIC]
    local = [now.astimezone(ZoneInfo(z)) for z in zones]
    return all(t.weekday() < 5 and OPEN <= t.hour < CLOSE for t in local)


def share(room, now):
    """How many of today's remaining emails to send in this hour, so they are spread until 5 PM Pacific."""
    close = now.astimezone(ZoneInfo(PACIFIC)).replace(hour=CLOSE, minute=0, second=0, microsecond=0)
    hours = max(1, -(-(close - now) // dt.timedelta(hours=1)))
    return -(-room // hours)
