"""Device time zone is presentation context, never identity or authority."""
from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
import re

HEADER="x-dz-client-timezone"

def valid_timezone(value):
    if not isinstance(value,str) or not re.fullmatch(r"[A-Za-z0-9_+-]+(?:/[A-Za-z0-9_+-]+)*",value) or len(value)>80:
        return None
    if value.startswith(("posix/","right/")) or value in ("localtime","posixrules"):
        return None
    try:
        ZoneInfo(value)
    except (ZoneInfoNotFoundError,ValueError):
        return None
    return value

def clock_guidance(value, *, now=None):
    now=(now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    zone=valid_timezone(value)
    if not zone:
        return ("\nNo valid user timezone was supplied. UTC is the server clock, not the user's assumed local timezone. "
                "If a local date or clock time is material and no timezone is specified, ask rather than assume UTC. "
                "Relative elapsed delays do not need a timezone.")
    local=now.astimezone(ZoneInfo(zone))
    return (f"\nCurrent device timezone: {zone}. Current local date and time: {local.isoformat(timespec='seconds')}. "
            f"Current UTC instant: {now.isoformat(timespec='seconds')}. "
            "Interpret unqualified local dates, today, tomorrow, weekdays and wall-clock times in this timezone unless the user explicitly specifies another. "
            "For calendar scheduling use resolve_local_time to compute the date-specific offset and UTC instant, not the current offset. "
            "Ask about ambiguous repeated times or nonexistent times caused by daylight saving transitions. "
            "Confirm schedules to the user in local time with timezone; the scheduler stores UTC. "
            "For fixed UTC cron, do not promise preservation of local wall-clock time across offset changes. "
            "Admin date filters and UTC reporting buckets remain UTC; distinguish them from local display and use a sufficiently wide UTC window for local-day queries.")

def resolve(local_time, zone):
    zone=valid_timezone(zone)
    if not zone:
        return {"status":"timezone_required"}
    if not isinstance(local_time,str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2})?",local_time):
        return {"status":"invalid_local_time","note":"Use YYYY-MM-DDTHH:MM[:SS] without an offset."}
    try:
        wall=datetime.fromisoformat(local_time)
        tz=ZoneInfo(zone)
        candidates={}
        for fold in (0,1):
            local=wall.replace(tzinfo=tz,fold=fold)
            utc=local.astimezone(timezone.utc)
            if utc.astimezone(tz).replace(tzinfo=None)==wall:
                candidates[utc.isoformat()]={"local":local.isoformat(),"utc":utc.isoformat(),"fold":fold}
        values=list(candidates.values())
        return {"status":"resolved" if len(values)==1 else "ambiguous" if values else "nonexistent",
                "timezone":zone,"candidates":values}
    except (ValueError,OverflowError):
        return {"status":"invalid_local_time"}

def clock_tools(default_zone):
    from langchain_core.tools import tool
    @tool
    def resolve_local_time(local_time: str, timezone_name: str = "") -> dict:
        """Convert a local wall-clock date and time (YYYY-MM-DDTHH:MM[:SS]) to its actual offset and UTC instant. Uses device IANA timezone unless explicitly overridden. Ambiguous or nonexistent local times require clarification."""
        return resolve(local_time,timezone_name or default_zone)
    return [resolve_local_time]
