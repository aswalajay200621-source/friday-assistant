"""
Google Calendar Sync Module for Friday Assistant.
Automatically creates Google Calendar events (with 1-day reminders)
for upcoming academic deadlines from Google Classroom and ETLab.

Tracks synced deadline IDs in calendar_synced.json to avoid duplicate events.
"""

import os
import re
import json
import datetime
from typing import Dict, Any, List, Optional, Set

try:
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    from googleapiclient.errors import HttpError
    GOOGLE_LIBS_AVAILABLE = True
except ImportError:
    GOOGLE_LIBS_AVAILABLE = False
    Credentials = None  # type: ignore

DEFAULT_SYNCED_FILE = "calendar_synced.json"


def load_synced_events(synced_file: str = DEFAULT_SYNCED_FILE) -> Set[str]:
    """Loads set of previously synced deadline IDs from JSON file."""
    if os.path.exists(synced_file):
        try:
            with open(synced_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                return set(data.get("synced_ids", []))
        except Exception as e:
            print(f"[Calendar] Warning loading {synced_file}: {e}")
    return set()


def save_synced_events(synced_set: Set[str], synced_file: str = DEFAULT_SYNCED_FILE) -> None:
    """Saves updated set of synced deadline IDs to JSON file."""
    try:
        data_to_save = {
            "synced_ids": sorted(list(synced_set)),
            "last_updated": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        }
        with open(synced_file, "w", encoding="utf-8") as f:
            json.dump(data_to_save, f, indent=2)
    except Exception as e:
        print(f"[Calendar] Warning saving {synced_file}: {e}")


def _parse_to_date_object(due_date_val: Any) -> Optional[datetime.date]:
    """Helper to parse various due date formats into a datetime.date object."""
    if not due_date_val:
        return None

    if isinstance(due_date_val, datetime.date) and not isinstance(due_date_val, datetime.datetime):
        return due_date_val

    if isinstance(due_date_val, datetime.datetime):
        return due_date_val.date()

    if isinstance(due_date_val, str):
        val = due_date_val.strip()
        # ISO format YYYY-MM-DD
        if re.match(r"^\d{4}-\d{2}-\d{2}$", val):
            try:
                parts = [int(p) for p in val.split("-")]
                return datetime.date(parts[0], parts[1], parts[2])
            except Exception:
                pass

        # ETLab format: "3rd Aug '26 11:59 PM" or "03 Aug 2026"
        try:
            clean = re.sub(r"(\d+)(st|nd|rd|th)", r"\1", val)
            if "'" in clean:
                dt = datetime.datetime.strptime(clean, "%d %b '%y %I:%M %p")
            else:
                dt = datetime.datetime.strptime(clean, "%d %b %Y %I:%M %p")
            return dt.date()
        except Exception:
            pass

    return None


def create_deadline_event(
    creds: Credentials,
    title: str,
    due_date_val: Any,
    source_name: str,
    description: str = "",
) -> Optional[str]:
    """
    Creates a Google Calendar event for a given deadline using Google Calendar API v3.
    Sets a reminder override for 1 day (1440 minutes) before the due date.

    Returns the created event ID or htmlLink on success, or None on failure.
    """
    if not creds or not GOOGLE_LIBS_AVAILABLE:
        print("[Calendar] Google API libraries or credentials unavailable.")
        return None

    date_obj = _parse_to_date_object(due_date_val)
    if not date_obj:
        print(f"[Calendar] Could not parse valid due date from '{due_date_val}' for item '{title}'.")
        return None

    # Google Calendar all-day event dates: end date is EXCLUSIVE (start_date + 1 day)
    start_date_str = date_obj.strftime("%Y-%m-%d")
    end_date_str = (date_obj + datetime.timedelta(days=1)).strftime("%Y-%m-%d")

    summary = f"[{source_name}] {title}"

    event_body = {
        "summary": summary,
        "description": description or f"Academic deadline detected by Friday Assistant from {source_name}.",
        "start": {
            "date": start_date_str,
            "timeZone": "Asia/Kolkata",
        },
        "end": {
            "date": end_date_str,
            "timeZone": "Asia/Kolkata",
        },
        "reminders": {
            "useDefault": False,
            "overrides": [
                {"method": "popup", "minutes": 1440},  # 1 day before
                {"method": "email", "minutes": 1440},  # 1 day before
            ],
        },
    }

    try:
        service = build("calendar", "v3", credentials=creds)
        event = service.events().insert(calendarId="primary", body=event_body).execute()
        event_link = event.get("htmlLink", event.get("id"))
        print(f"[Calendar] Successfully created event: '{summary}' (Due: {start_date_str})")
        return event.get("id", event_link)
    except HttpError as err:
        print(f"[Calendar] Google Calendar API error for '{title}': {err}")
    except Exception as ex:
        print(f"[Calendar] Unexpected error creating event for '{title}': {ex}")

    return None


def sync_deadlines_to_calendar(
    creds: Credentials,
    classroom_data: Dict[str, Any],
    etlab_data: Dict[str, Any],
    synced_file: str = DEFAULT_SYNCED_FILE,
) -> int:
    """
    Scans Classroom and ETLab due-soon assignments and creates Google Calendar events
    for any items that have not yet been synced.

    Returns the number of new events created.
    """
    if not creds:
        print("[Calendar] Google credentials unavailable. Skipping calendar sync.")
        return 0

    synced_ids = load_synced_events(synced_file)
    created_count = 0

    # 1. Process Google Classroom due-soon assignments
    classroom_due_soon = classroom_data.get("due_soon_assignments", [])
    for item in classroom_due_soon:
        item_id = item.get("id")
        if not item_id:
            continue
        sync_key = f"classroom_{item_id}"
        if sync_key in synced_ids:
            continue

        course_name = item.get("course_name", "Classroom")
        title = item.get("title", "Untitled Assignment")
        due_date_str = item.get("due_date_str", "")
        desc = f"Google Classroom Assignment for {course_name}.\nDue: {due_date_str}"

        event_id = create_deadline_event(
            creds=creds,
            title=f"{course_name}: {title}",
            due_date_val=due_date_str,
            source_name="Classroom",
            description=desc,
        )

        if event_id:
            synced_ids.add(sync_key)
            created_count += 1

    # 2. Process ETLab due-soon assignments
    etlab_due_soon = etlab_data.get("due_soon_assignments", [])
    for item in etlab_due_soon:
        item_id = item.get("id")
        if not item_id:
            continue
        sync_key = f"etlab_{item_id}"
        if sync_key in synced_ids:
            continue

        subject = item.get("subject", "ETLab")
        # Clean up subject name if code prefix exists
        if " - " in subject:
            subject = subject.split(" - ", 1)[1].strip()

        title = item.get("title", "Untitled Assignment")
        last_date = item.get("last_date", "")
        desc = f"ETLab Assignment for {subject}.\nDue: {last_date}"

        event_id = create_deadline_event(
            creds=creds,
            title=f"{subject}: {title}",
            due_date_val=last_date,
            source_name="ETLab",
            description=desc,
        )

        if event_id:
            synced_ids.add(sync_key)
            created_count += 1

    # Save updated sync list
    save_synced_events(synced_ids, synced_file)
    print(f"[Calendar] Created {created_count} new deadline event(s).")
    return created_count
