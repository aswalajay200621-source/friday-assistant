"""
Google Classroom Module for Friday Assistant.
Fetches active courses, coursework (assignments), announcements, and course materials.
Tracks seen items in seen_items.json so each briefing highlights NEW items since last run,
and flags assignments due within the next 3 days.
"""

import os
import json
import datetime
from typing import List, Dict, Any, Set, Tuple, Optional

try:
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    from googleapiclient.errors import HttpError
    GOOGLE_LIBS_AVAILABLE = True
except ImportError:
    GOOGLE_LIBS_AVAILABLE = False
    Credentials = None  # type: ignore


def load_seen_items(seen_file: str = "seen_items.json") -> Dict[str, Any]:
    """Loads previously seen item IDs from JSON file."""
    if os.path.exists(seen_file):
        try:
            with open(seen_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                return {
                    "assignments": set(data.get("assignments", [])),
                    "announcements": set(data.get("announcements", [])),
                    "materials": set(data.get("materials", [])),
                }
        except Exception as e:
            print(f"[Classroom] Warning loading {seen_file}: {e}")

    return {"assignments": set(), "announcements": set(), "materials": set()}


def save_seen_items(seen_data: Dict[str, Set[str]], seen_file: str = "seen_items.json") -> None:
    """Saves updated seen item IDs to JSON file."""
    try:
        data_to_save = {
            "assignments": sorted(list(seen_data["assignments"])),
            "announcements": sorted(list(seen_data["announcements"])),
            "materials": sorted(list(seen_data["materials"])),
            "last_updated": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        }
        with open(seen_file, "w", encoding="utf-8") as f:
            json.dump(data_to_save, f, indent=2)
    except Exception as e:
        print(f"[Classroom] Warning saving {seen_file}: {e}")


def parse_due_date(due_date_dict: Optional[Dict[str, int]], due_time_dict: Optional[Dict[str, int]]) -> Optional[datetime.date]:
    """Converts Classroom API dueDate dictionary into a datetime.date object."""
    if not due_date_dict:
        return None
    try:
        year = due_date_dict.get("year")
        month = due_date_dict.get("month")
        day = due_date_dict.get("day")
        if year and month and day:
            return datetime.date(year, month, day)
    except Exception:
        pass
    return None


def fetch_classroom_updates(
    creds: Credentials,
    seen_file: str = "seen_items.json",
    due_soon_days: int = 3,
    mark_as_seen: bool = True,
) -> Dict[str, Any]:
    """
    Fetches Google Classroom active courses, assignments, announcements, and materials.

    Returns dict containing:
        - active_courses: List[dict]
        - assignments: List[dict] (with keys: id, course_name, title, due_date_str, days_until_due, due_soon, is_new)
        - new_assignments_count: int
        - due_soon_assignments: List[dict]
        - announcements: List[dict] (with keys: id, course_name, text, creation_time, is_new)
        - materials: List[dict] (with keys: id, course_name, title, is_new)
    """
    empty_result = {
        "active_courses": [],
        "assignments": [],
        "new_assignments_count": 0,
        "due_soon_assignments": [],
        "announcements": [],
        "materials": [],
    }

    if not creds or not GOOGLE_LIBS_AVAILABLE:
        return empty_result

    seen_items = load_seen_items(seen_file)
    new_seen_assignments = set(seen_items["assignments"])
    new_seen_announcements = set(seen_items["announcements"])
    new_seen_materials = set(seen_items["materials"])

    today = datetime.date.today()

    courses_list = []
    assignments_list = []
    announcements_list = []
    materials_list = []

    try:
        service = build("classroom", "v1", credentials=creds)

        # 1. Fetch active courses
        courses_resp = service.courses().list(courseStates=["ACTIVE"]).execute()
        raw_courses = courses_resp.get("courses", [])

        for c in raw_courses:
            course_id = c["id"]
            course_name = c.get("name", "Unnamed Course")
            courses_list.append({"id": course_id, "name": course_name, "section": c.get("section", "")})

            # 2. Fetch CourseWork (assignments)
            try:
                cw_resp = service.courses().courseWork().list(courseId=course_id).execute()
                for cw in cw_resp.get("courseWork", []):
                    item_id = cw["id"]
                    title = cw.get("title", "Untitled Assignment")
                    description = cw.get("description", "")
                    due_date_dict = cw.get("dueDate")
                    due_time_dict = cw.get("dueTime")

                    due_date_obj = parse_due_date(due_date_dict, due_time_dict)
                    due_date_str = due_date_obj.strftime("%Y-%m-%d") if due_date_obj else "No Due Date"

                    days_until_due = None
                    due_soon = False
                    if due_date_obj:
                        days_until_due = (due_date_obj - today).days
                        if 0 <= days_until_due <= due_soon_days:
                            due_soon = True

                    is_new = item_id not in seen_items["assignments"]
                    new_seen_assignments.add(item_id)

                    assignments_list.append({
                        "id": item_id,
                        "course_id": course_id,
                        "course_name": course_name,
                        "title": title,
                        "description": description,
                        "due_date_str": due_date_str,
                        "days_until_due": days_until_due,
                        "due_soon": due_soon,
                        "is_new": is_new,
                    })
            except HttpError as err:
                print(f"[Classroom] Could not fetch coursework for course '{course_name}': {err}")

            # 3. Fetch Announcements
            try:
                ann_resp = service.courses().announcements().list(courseId=course_id).execute()
                for ann in ann_resp.get("announcements", []):
                    item_id = ann["id"]
                    text = ann.get("text", "")
                    creation_time = ann.get("creationTime", "")

                    is_new = item_id not in seen_items["announcements"]
                    new_seen_announcements.add(item_id)

                    announcements_list.append({
                        "id": item_id,
                        "course_id": course_id,
                        "course_name": course_name,
                        "text": text[:300] + ("..." if len(text) > 300 else ""),
                        "creation_time": creation_time,
                        "is_new": is_new,
                    })
            except HttpError as err:
                print(f"[Classroom] Could not fetch announcements for course '{course_name}': {err}")

            # 4. Fetch CourseWork Materials
            try:
                mat_resp = service.courses().courseWorkMaterials().list(courseId=course_id).execute()
                for mat in mat_resp.get("courseWorkMaterial", []):
                    item_id = mat["id"]
                    title = mat.get("title", "Untitled Material")
                    creation_time = mat.get("creationTime", "")

                    is_new = item_id not in seen_items["materials"]
                    new_seen_materials.add(item_id)

                    materials_list.append({
                        "id": item_id,
                        "course_id": course_id,
                        "course_name": course_name,
                        "title": title,
                        "creation_time": creation_time,
                        "is_new": is_new,
                    })
            except HttpError as err:
                print(f"[Classroom] Could not fetch materials for course '{course_name}': {err}")

        # Update seen items on disk if requested
        if mark_as_seen:
            save_seen_items(
                {
                    "assignments": new_seen_assignments,
                    "announcements": new_seen_announcements,
                    "materials": new_seen_materials,
                },
                seen_file,
            )

    except HttpError as error:
        print(f"[Classroom] API HttpError: {error}")
    except Exception as e:
        print(f"[Classroom] Error fetching classroom updates: {e}")

    new_assignments = [a for a in assignments_list if a["is_new"]]
    due_soon_assignments = [a for a in assignments_list if a["due_soon"]]

    return {
        "active_courses": courses_list,
        "assignments": assignments_list,
        "new_assignments_count": len(new_assignments),
        "due_soon_assignments": due_soon_assignments,
        "announcements": announcements_list,
        "materials": materials_list,
    }


if __name__ == "__main__":
    print("[Classroom] Testing classroom_fetch module...")
    from gmail_fetch import get_google_credentials
    credentials = get_google_credentials()
    if credentials:
        data = fetch_classroom_updates(credentials, mark_as_seen=False)
        print(f"[Classroom] Found {len(data['active_courses'])} active courses.")
        print(f"[Classroom] Assignments found: {len(data['assignments'])} (New: {data['new_assignments_count']}, Due Soon: {len(data['due_soon_assignments'])})")
