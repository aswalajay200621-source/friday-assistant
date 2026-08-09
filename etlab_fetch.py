"""
ETLab Scraper Module for Friday Assistant.
Logs into the college ETLab portal (https://mits.etlab.app) using credentials
from config.yaml and scrapes:
  - Student Notices (noticeboard)
  - Study Materials
  - Assignments (due dates)

Uses a local seen_items JSON file (same pattern as classroom_fetch.py) so only
NEW items since last run are reported.

All network requests are wrapped in try/except so scraping failures are non-fatal.
"""

import os
import json
import hashlib
import logging
from datetime import datetime
from typing import Dict, Any, List, Optional

try:
    import requests
    from bs4 import BeautifulSoup
    REQUESTS_AVAILABLE = True
except ImportError:
    REQUESTS_AVAILABLE = False

logger = logging.getLogger(__name__)

# ─── Default paths ───────────────────────────────────────────────────────────
DEFAULT_SEEN_FILE = "etlab_seen_items.json"

# ─── Seen-Items Helpers (same pattern as classroom_fetch.py) ─────────────────

def _load_seen_items(seen_file: str) -> Dict[str, set]:
    """Loads previously-seen item IDs from disk."""
    if not os.path.exists(seen_file):
        return {"notices": set(), "materials": set(), "assignments": set()}
    try:
        with open(seen_file, "r", encoding="utf-8") as f:
            raw = json.load(f)
        return {
            "notices":     set(raw.get("notices", [])),
            "materials":   set(raw.get("materials", [])),
            "assignments": set(raw.get("assignments", [])),
        }
    except Exception as e:
        logger.warning(f"[ETLab] Could not load seen items: {e}")
        return {"notices": set(), "materials": set(), "assignments": set()}


def _save_seen_items(seen: Dict[str, set], seen_file: str) -> None:
    """Saves seen item IDs back to disk."""
    try:
        with open(seen_file, "w", encoding="utf-8") as f:
            json.dump(
                {k: list(v) for k, v in seen.items()},
                f, indent=2
            )
    except Exception as e:
        logger.warning(f"[ETLab] Could not save seen items: {e}")


def _make_id(*parts: str) -> str:
    """Creates a stable unique ID from string parts."""
    combined = "|".join(str(p).strip() for p in parts)
    return hashlib.md5(combined.encode("utf-8")).hexdigest()


# ─── Session / Login ─────────────────────────────────────────────────────────

def _create_session(base_url: str, username: str, password: str, retries: int = 2) -> Optional["requests.Session"]:
    """
    Opens a requests Session, fetches the login page (to set cookies),
    then POSTs the login form.

    Returns the authenticated Session on success, or None on failure.
    ETLab uses Yii framework. Login form fields: LoginForm[username], LoginForm[password].
    No CSRF hidden input – only the YII_CSRF_TOKEN cookie (set automatically by GET).
    Retries up to `retries` times on timeout/connection errors.
    """
    if not REQUESTS_AVAILABLE:
        print("[ETLab] 'requests' or 'beautifulsoup4' not installed. Run: pip install requests beautifulsoup4 lxml")
        return None

    login_url = f"{base_url.rstrip('/')}/user/login"

    for attempt in range(1, retries + 2):
        s = requests.Session()
        s.headers.update({"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})
        try:
            # Step 1: GET to initialise CSRF cookie
            r_get = s.get(login_url, timeout=12)
            r_get.raise_for_status()
        except requests.exceptions.Timeout:
            if attempt <= retries:
                print(f"[ETLab] Login page GET timed out (attempt {attempt}/{retries+1}), retrying...")
                continue
            print(f"[ETLab] Could not reach login page after {retries+1} attempts (timeout).")
            return None
        except Exception as e:
            print(f"[ETLab] Could not reach login page at {login_url}: {e}")
            return None

        try:
            # Step 2: POST credentials
            payload = {
                "LoginForm[username]": username,
                "LoginForm[password]": password,
            }
            r_post = s.post(login_url, data=payload, timeout=12, allow_redirects=True)
        except requests.exceptions.Timeout:
            if attempt <= retries:
                print(f"[ETLab] Login POST timed out (attempt {attempt}/{retries+1}), retrying...")
                continue
            print(f"[ETLab] Login POST failed after {retries+1} attempts (timeout).")
            return None
        except Exception as e:
            print(f"[ETLab] Login POST failed: {e}")
            return None

        # Verify login succeeded: should redirect away from /user/login and contain logout link
        if "logout" in r_post.text.lower() and r_post.url != login_url:
            print(f"[ETLab] Login successful. Dashboard: {r_post.url}")
            return s

    print(f"[ETLab] Login failed (stayed on login page or no logout link). Check credentials/URL in config.yaml.")
    return None


# ─── Scraper Functions ────────────────────────────────────────────────────────

def _fetch_notices(s: "requests.Session", base_url: str) -> List[Dict[str, Any]]:
    """
    Scrapes the student notice board (/user/StudentNotice).
    Table headers: Title | Content | Document | Created By | Added At
    """
    url = f"{base_url.rstrip('/')}/user/StudentNotice"
    notices = []
    try:
        r = s.get(url, timeout=15)
        r.raise_for_status()
        soup = BeautifulSoup(r.text, "lxml")
        table = soup.find("table")
        if not table:
            return notices

        for row in table.find_all("tr"):
            cells = row.find_all("td")
            if len(cells) < 4:
                continue
            title   = cells[0].get_text(strip=True)
            content = cells[1].get_text(separator=" ", strip=True)
            doc_link = ""
            a_tag = cells[2].find("a", href=True)
            if a_tag:
                doc_link = base_url.rstrip("/") + a_tag["href"]
            created_by = cells[3].get_text(strip=True)
            added_at   = cells[4].get_text(strip=True) if len(cells) > 4 else ""

            if not title:
                continue

            notices.append({
                "title":      title,
                "content":    content,
                "doc_link":   doc_link,
                "created_by": created_by,
                "added_at":   added_at,
                "id":         _make_id(title, added_at),
            })
    except Exception as e:
        print(f"[ETLab] Error fetching notices: {e}")
    return notices


def _fetch_materials(s: "requests.Session", base_url: str) -> List[Dict[str, Any]]:
    """
    Scrapes study materials (/student/materials).
    Table headers: Subject | Semester | Title | Module | Details | Link | File | Added On
    """
    url = f"{base_url.rstrip('/')}/student/materials"
    materials = []
    try:
        r = s.get(url, timeout=15)
        r.raise_for_status()
        soup = BeautifulSoup(r.text, "lxml")
        table = soup.find("table")
        if not table:
            return materials

        for row in table.find_all("tr"):
            cells = row.find_all("td")
            if len(cells) < 7:
                continue
            subject  = cells[0].get_text(strip=True)
            semester = cells[1].get_text(strip=True)
            title    = cells[2].get_text(strip=True)
            module   = cells[3].get_text(strip=True)
            details  = cells[4].get_text(separator=" ", strip=True)
            # cells[5] = link (usually "No File"), cells[6] = file download, cells[7] = added_on
            file_link = ""
            a_tag = cells[6].find("a", href=True) if len(cells) > 6 else None
            if a_tag:
                file_link = base_url.rstrip("/") + a_tag["href"]
            added_on = cells[7].get_text(strip=True) if len(cells) > 7 else ""

            if not subject or not title:
                continue

            materials.append({
                "subject":   subject,
                "semester":  semester,
                "title":     title,
                "module":    module,
                "details":   details,
                "file_link": file_link,
                "added_on":  added_on,
                "id":        _make_id(subject, title, module, added_on),
            })
    except Exception as e:
        print(f"[ETLab] Error fetching materials: {e}")
    return materials


def _fetch_assignments(s: "requests.Session", base_url: str) -> List[Dict[str, Any]]:
    """
    Scrapes assignments (/student/assignments).
    Table headers: Subject | Semester | Title | Issued On | Last Date | Status
    """
    url = f"{base_url.rstrip('/')}/student/assignments"
    assignments = []
    try:
        r = s.get(url, timeout=15)
        r.raise_for_status()
        soup = BeautifulSoup(r.text, "lxml")
        table = soup.find("table")
        if not table:
            return assignments

        for row in table.find_all("tr"):
            cells = row.find_all("td")
            if len(cells) < 5:
                continue
            subject   = cells[0].get_text(strip=True)
            semester  = cells[1].get_text(strip=True)
            title     = cells[2].get_text(strip=True)
            issued_on = cells[3].get_text(strip=True)
            last_date = cells[4].get_text(strip=True)
            status    = cells[5].get_text(strip=True) if len(cells) > 5 else ""

            if not subject or not title:
                continue

            # Parse due date for days_until_due calculation
            days_until_due = None
            try:
                # ETLab format: "3rd Aug '26 11:59 PM"
                # Normalize ordinal suffix and parse
                import re
                clean = re.sub(r'(\d+)(st|nd|rd|th)', r'\1', last_date)
                dt = datetime.strptime(clean, "%d %b '%y %I:%M %p")
                days_until_due = (dt.date() - datetime.now().date()).days
            except Exception:
                pass

            assignments.append({
                "subject":        subject,
                "semester":       semester,
                "title":          title,
                "issued_on":      issued_on,
                "last_date":      last_date,
                "status":         status,
                "days_until_due": days_until_due,
                "due_soon":       days_until_due is not None and 0 <= days_until_due <= 3,
                "id":             _make_id(subject, title, issued_on),
            })
    except Exception as e:
        print(f"[ETLab] Error fetching assignments: {e}")
    return assignments


# ─── Main Public Function ─────────────────────────────────────────────────────

def fetch_etlab_updates(
    base_url: str,
    username: str,
    password: str,
    seen_file: str = DEFAULT_SEEN_FILE,
    mark_as_seen: bool = True,
) -> Dict[str, Any]:
    """
    Logs into ETLab and returns a dict of NEW notices, materials, and assignments
    since the last run. Uses a local seen-items file to avoid re-reporting old items.

    Returns:
    {
        "new_notices":         [...],
        "new_materials":       [...],
        "new_assignments":     [...],
        "due_soon_assignments":[...],   # due in 0–3 days (may overlap with new_assignments)
        "error":               str|None,
    }
    """
    result: Dict[str, Any] = {
        "new_notices":          [],
        "new_materials":        [],
        "new_assignments":      [],
        "due_soon_assignments": [],
        "error":                None,
    }

    if not REQUESTS_AVAILABLE:
        result["error"] = "Missing packages: pip install requests beautifulsoup4 lxml"
        return result

    # Login
    session = _create_session(base_url, username, password)
    if session is None:
        result["error"] = "ETLab login failed. Check credentials and base URL in config.yaml."
        return result

    # Load seen items
    seen = _load_seen_items(seen_file)

    # ── Notices ────────────────────────────────────────────────────────────────
    notices = _fetch_notices(session, base_url)
    for n in notices:
        if n["id"] not in seen["notices"]:
            result["new_notices"].append(n)
            seen["notices"].add(n["id"])

    # ── Materials ──────────────────────────────────────────────────────────────
    materials = _fetch_materials(session, base_url)
    for m in materials:
        if m["id"] not in seen["materials"]:
            result["new_materials"].append(m)
            seen["materials"].add(m["id"])

    # ── Assignments ────────────────────────────────────────────────────────────
    assignments = _fetch_assignments(session, base_url)
    for a in assignments:
        if a["id"] not in seen["assignments"]:
            result["new_assignments"].append(a)
            seen["assignments"].add(a["id"])
        # Always report due-soon regardless of seen status (upcoming deadlines)
        if a["due_soon"]:
            result["due_soon_assignments"].append(a)

    # Save updated seen items
    if mark_as_seen:
        _save_seen_items(seen, seen_file)

    print(f"[ETLab] Found {len(result['new_notices'])} new notice(s), "
          f"{len(result['new_materials'])} new material(s), "
          f"{len(result['new_assignments'])} new assignment(s), "
          f"{len(result['due_soon_assignments'])} due-soon assignment(s).")

    return result


# ─── Standalone Test ──────────────────────────────────────────────────────────

if __name__ == "__main__":
    import yaml, os, sys

    config_path = os.path.join(os.path.dirname(__file__), "config.yaml")
    try:
        with open(config_path, "r", encoding="utf-8") as f:
            config = yaml.safe_load(f)
    except Exception as e:
        print(f"[ETLab] Could not load config.yaml: {e}")
        sys.exit(1)

    etlab_cfg = config.get("etlab", {})
    base_url  = etlab_cfg.get("base_url", "")
    username  = etlab_cfg.get("username", "")
    password  = etlab_cfg.get("password", "")
    seen_file = etlab_cfg.get("seen_items_file", DEFAULT_SEEN_FILE)

    if not base_url or not username or not password:
        print("[ETLab] Missing etlab config in config.yaml (base_url, username, password).")
        sys.exit(1)

    data = fetch_etlab_updates(base_url, username, password, seen_file=seen_file, mark_as_seen=False)

    print("\n=== NEW NOTICES ===")
    for n in data["new_notices"]:
        print(f"  [{n['added_at']}] {n['title']}: {n['content'][:80]}...")

    print("\n=== NEW MATERIALS ===")
    for m in data["new_materials"][:10]:
        print(f"  [{m['added_on']}] {m['subject']} | {m['title']} ({m['module']})")

    print("\n=== NEW ASSIGNMENTS ===")
    for a in data["new_assignments"]:
        print(f"  [{a['last_date']}] {a['subject']} | {a['title']}")

    print("\n=== DUE SOON (next 3 days) ===")
    for a in data["due_soon_assignments"]:
        days = a['days_until_due']
        tag = "TODAY" if days == 0 else f"in {days} day(s)"
        print(f"  {a['subject']} | {a['title']} -> due {tag}")

    if data["error"]:
        print("\n[ETLab] Error:", data["error"])
