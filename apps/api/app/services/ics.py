"""
ICS (iCalendar) file generator for booking confirmations.
"""
from datetime import datetime


def fmt(dt: datetime) -> str:
    """Format datetime to UTC Zulu format (YYYYMMDDTHHMMSSZ)."""
    return dt.strftime("%Y%m%dT%H%M%SZ")


def make_ics(uid: str, title: str, start_utc: datetime, end_utc: datetime) -> bytes:
    """
    Generate ICS (iCalendar) file content for a booking.
    
    Args:
        uid: Unique identifier for the event
        title: Event title/summary
        start_utc: Event start time in UTC
        end_utc: Event end time in UTC
        
    Returns:
        bytes: ICS file content
    """
    ics_content = f"""BEGIN:VCALENDAR
VERSION:2.0
PRODID:-//SetarehAval//Barber//EN
BEGIN:VEVENT
UID:{uid}
SUMMARY:{title}
DTSTART:{fmt(start_utc)}
DTEND:{fmt(end_utc)}
END:VEVENT
END:VCALENDAR"""
    
    return ics_content.encode('utf-8')
