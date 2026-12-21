"""Paper-only rule prototype. Not connected to the existing historical backtest.

Provisional session windows from the proposed user setup; max 3 entries
across all strategies per session. A future executor must reserve a slot
atomically before each entry and keep exits available outside sessions.

News comparison: callers may pass calendar events they are permitted to use.
No Forex Factory data is collected, copied, persisted or republished here.
"""
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

WINDOWS = (
    ("LONDON", "Europe/London", time(8), time(12)),
    ("NEW_YORK", "America/New_York", time(9,30), time(11,30)),
)
MAX_ENTRIES = 3
NEWS_REFERENCE = "https://www.forexfactory.com/calendar"
NEWS_MINUTES = 15

def session_id(at):
    if at.tzinfo is None or at.utcoffset() is None:
        raise ValueError("timezone-aware timestamp required")
    for name, zone, start, end in WINDOWS:
        loc=at.astimezone(ZoneInfo(zone))
        if loc.weekday() < 5 and start <= loc.time() < end:
            return f"{name}:{loc.date().isoformat()}"
    return None

def may_enter(at, filled_entries):
    """filled_entries is an iterable of timestamps, shared across every bot."""
    session=session_id(at)
    if session is None: return False
    return sum(session_id(x)==session for x in filled_entries) < MAX_ENTRIES

def compare_news(at, events):
    """Classify nearby events without a trade veto or use of future releases.
    Each permitted event: timezone-aware scheduled_at, currency, impact.
    Event schedule/impact must have been known at the decision timestamp.
    """
    if at.tzinfo is None or at.utcoffset() is None:
        raise ValueError("timezone-aware timestamp required")
    matches=[]
    for event in events:
        t=event["scheduled_at"]
        if t.tzinfo is None or t.utcoffset() is None:
            continue
        if event["currency"].upper() not in ("USD","GBP","EUR"): continue
        if event["impact"].lower() not in ("high","medium"): continue
        delta=(at-t).total_seconds()/60
        if abs(delta)<=NEWS_MINUTES:
            matches.append({"currency":event["currency"],"impact":event["impact"],"minutes_from_release":round(delta,1)})
    return matches

if __name__=="__main__":
    utc=timezone.utc
    day=datetime(2026,12,21,8,0,tzinfo=utc)
    assert session_id(day)=="LONDON:2026-12-21"
    assert may_enter(day,[day,day+timedelta(minutes=1)])
    assert not may_enter(day+timedelta(minutes=5),[day,day+timedelta(minutes=1),day+timedelta(minutes=2)])
    ny=datetime(2026,12,21,14,30,tzinfo=utc)
    assert session_id(ny)=="NEW_YORK:2026-12-21"
    assert may_enter(ny,[day]*3)
    assert session_id(datetime(2026,7,6,13,30,tzinfo=utc))=="NEW_YORK:2026-07-06"
    assert session_id(datetime(2026,7,6,7,0,tzinfo=utc))=="LONDON:2026-07-06"
    assert session_id(day+timedelta(days=5)) is None
    assert compare_news(ny,[{"scheduled_at":ny+timedelta(minutes=10),"currency":"USD","impact":"high"}])[0]["minutes_from_release"]==-10
    print("Session/news comparison rule tests passed; not connected to execution.")
