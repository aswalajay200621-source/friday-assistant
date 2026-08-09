"""
Friday Personal Assistant - Main Orchestrator
Ties together Wake Word Listener, Gmail API, Google Classroom API,
ETLab Portal Scraper, Anthropic Claude Summarizer, and Pyttsx3 Text-To-Speech.

Usage:
    python friday.py             # Starts wake-word listener mode ("Hey Friday")
    python friday.py --test      # Runs briefing pipeline directly (no mic required)
    python friday.py --reset-seen# Resets Google Classroom seen items tracker
    python friday.py --reset-etlab# Resets ETLab seen items tracker
"""

import sys
import os
import argparse
from typing import Dict, Any

try:
    import yaml
    HAS_YAML = True
except ImportError:
    HAS_YAML = False

from gmail_fetch import get_google_credentials, fetch_unread_emails
from classroom_fetch import fetch_classroom_updates, save_seen_items
from summarize import generate_summary
from tts import speak_and_print
from listener import listen_for_wakeword

try:
    from etlab_fetch import fetch_etlab_updates
    HAS_ETLAB = True
except ImportError:
    HAS_ETLAB = False

try:
    from calendar_sync import sync_deadlines_to_calendar
    HAS_CALENDAR = True
except ImportError:
    HAS_CALENDAR = False


def load_config(config_path: str = "config.yaml") -> Dict[str, Any]:
    """Loads YAML configuration file."""
    if not os.path.exists(config_path):
        print(f"[Friday] Error: Configuration file '{config_path}' not found.")
        print("[Friday] Creating default config.yaml from template...")
        if os.path.exists("config_template.yaml"):
            import shutil
            shutil.copy("config_template.yaml", "config.yaml")
        else:
            sys.exit(1)

    try:
        with open(config_path, "r", encoding="utf-8") as f:
            if HAS_YAML:
                return yaml.safe_load(f) or {}
            else:
                # Basic fallback key-value / YAML parser for default settings
                print("[Friday] PyYAML not installed. Using fallback parser (run 'pip install -r requirements.txt').")
                config = {}
                for line in f:
                    line = line.strip()
                    if line and not line.startswith("#") and ":" in line:
                        k, v = line.split(":", 1)
                        config[k.strip()] = v.strip().strip('"').strip("'")
                return config
    except Exception as e:
        print(f"[Friday] Error reading configuration file '{config_path}': {e}")
        sys.exit(1)


def run_briefing(config: Dict[str, Any], no_tts: bool = False) -> None:
    """
    Executes the full daily briefing pipeline:
    Gmail Fetch -> Classroom Fetch -> ETLab Fetch -> Anthropic Summarizer -> Speech/Console Output
    """
    print("\n" + "=" * 60)
    print(" [*] RUNNING FRIDAY BRIEFING PIPELINE...")
    print("=" * 60)

    creds_file = config.get("google_credentials_file", "credentials.json")
    token_file = config.get("google_token_file", "token.json")
    college_domain = config.get("college_domain", "college.edu")

    # 1. Obtain Google API Credentials
    print("[1/5] Authenticating with Google APIs...")
    creds = get_google_credentials(credentials_file=creds_file, token_file=token_file)

    # 2. Fetch Gmail data
    gmail_data = []
    if creds:
        print(f"[2/5] Fetching unread emails (Filtering domain: '{college_domain}')...")
        gmail_data = fetch_unread_emails(creds, college_domain=college_domain)
        print(f"      -> Found {len(gmail_data)} unread emails.")
    else:
        print("[2/5] Skipping Gmail fetch (Google credentials unavailable.)")

    # 3. Fetch Google Classroom data
    classroom_data = {
        "active_courses": [],
        "assignments": [],
        "new_assignments_count": 0,
        "due_soon_assignments": [],
        "announcements": [],
        "materials": [],
    }
    if creds:
        classroom_cfg = config.get("classroom", {})
        if not isinstance(classroom_cfg, dict):
            classroom_cfg = {}
        seen_file = classroom_cfg.get("seen_items_file", "seen_items.json")
        due_soon_days = int(classroom_cfg.get("due_soon_days", 3))

        print(f"[3/5] Fetching Google Classroom courses & coursework...")
        classroom_data = fetch_classroom_updates(
            creds,
            seen_file=seen_file,
            due_soon_days=due_soon_days,
            mark_as_seen=True,
        )
        print(f"      -> {len(classroom_data['active_courses'])} active courses.")
        print(f"      -> {classroom_data['new_assignments_count']} new assignments, {len(classroom_data['due_soon_assignments'])} due within {due_soon_days} days.")
    else:
        print("[3/5] Skipping Google Classroom fetch (Google credentials unavailable.)")

    # 4. Fetch ETLab portal data (notices, materials, assignments)
    etlab_data = {
        "new_notices": [],
        "new_materials": [],
        "new_assignments": [],
        "due_soon_assignments": [],
        "error": None,
    }
    etlab_cfg = config.get("etlab", {})
    if not isinstance(etlab_cfg, dict):
        etlab_cfg = {}
    etlab_enabled = etlab_cfg.get("enabled", False)

    if HAS_ETLAB and etlab_enabled:
        etlab_base   = etlab_cfg.get("base_url", "")
        etlab_user   = etlab_cfg.get("username", "")
        etlab_pass   = etlab_cfg.get("password", "")
        etlab_seen   = etlab_cfg.get("seen_items_file", "etlab_seen_items.json")
        if etlab_base and etlab_user and etlab_pass:
            print(f"[4/5] Fetching ETLab portal updates ({etlab_base})...")
            etlab_data = fetch_etlab_updates(
                base_url=etlab_base,
                username=etlab_user,
                password=etlab_pass,
                seen_file=etlab_seen,
                mark_as_seen=True,
            )
            if etlab_data.get("error"):
                print(f"      -> ETLab error: {etlab_data['error']}")
            else:
                print(f"      -> {len(etlab_data['new_notices'])} new notice(s), "
                      f"{len(etlab_data['new_materials'])} new material(s), "
                      f"{len(etlab_data['new_assignments'])} new assignment(s), "
                      f"{len(etlab_data['due_soon_assignments'])} due soon.")
        else:
            print("[4/5] Skipping ETLab fetch (base_url, username or password not set in config.yaml).")
    else:
        print("[4/5] ETLab fetch disabled or etlab_fetch module not available.")

    # 4.5 Sync upcoming deadlines to Google Calendar
    if HAS_CALENDAR and creds:
        try:
            sync_deadlines_to_calendar(creds, classroom_data, etlab_data)
        except Exception as ce:
            print(f"[Calendar] Warning: Failed to sync calendar events: {ce}")

    # 5. Generate summary
    print("[5/5] Generating daily briefing with Claude...")
    anthropic_cfg = config.get("anthropic", {})
    if not isinstance(anthropic_cfg, dict):
        anthropic_cfg = {}
    api_key = anthropic_cfg.get("api_key")
    model = anthropic_cfg.get("model", "claude-3-5-sonnet-20241022")

    briefing_text = generate_summary(
        gmail_data=gmail_data,
        classroom_data=classroom_data,
        etlab_data=etlab_data,
        api_key=api_key,
        model=model,
    )

    # 5. Output via Speech & Console
    tts_cfg = config.get("tts", {})
    if not isinstance(tts_cfg, dict):
        tts_cfg = {}
    tts_cfg_copy = dict(tts_cfg)
    if no_tts:
        tts_cfg_copy["enabled"] = False

    college_emails = [e for e in gmail_data if e.get("is_college_email")]

    # Merge Classroom + ETLab due-soon assignments for the UI card
    classroom_due_soon = classroom_data.get("due_soon_assignments", [])
    etlab_due_soon = etlab_data.get("due_soon_assignments", [])

    deadlines_formatted = []
    for a in classroom_due_soon:
        days = a.get("days_until_due")
        tag = "DUE TODAY" if days == 0 else ("DUE TOMORROW" if days == 1 else f"DUE IN {days} DAYS")
        deadlines_formatted.append({
            "course": a.get("course_name", "COURSE").upper(),
            "title": f"'{a.get('title', '')}'",
            "dueTag": tag,
        })
    for a in etlab_due_soon:
        days = a.get("days_until_due")
        tag = "DUE TODAY" if days == 0 else ("DUE TOMORROW" if days == 1 else f"DUE IN {days} DAYS")
        # Clean up subject code prefix (e.g. B250005/CS310C - DELD -> DELD)
        subj = a.get("subject", "COURSE")
        if " - " in subj:
            subj = subj.split(" - ", 1)[1].strip()
        deadlines_formatted.append({
            "course": subj.upper(),
            "title": f"'{a.get('title', '')}'",
            "dueTag": tag,
        })

    classroom_status = (
        f"{classroom_data.get('new_assignments_count', 0)} new assignment(s) posted."
        if classroom_data.get("new_assignments_count", 0) > 0
        else "No new assignments detected."
    )

    briefing_data = {
        "greetingTitle": "Good morning.",
        "greetingSubtitle": "Here's your status update for Friday.",
        "emailStatus": "No new urgent messages." if not college_emails else f"{len(college_emails)} important email(s)",
        "unreadCount": len(gmail_data),
        "classroomStatus": classroom_status,
        "deadlines": deadlines_formatted,
        "footerStatus": "Briefing Complete"
    }

    speak_and_print(briefing_text, tts_config=tts_cfg_copy, briefing_data=briefing_data)


def main():
    parser = argparse.ArgumentParser(description="Friday - Personal Assistant CLI Tool")
    parser.add_argument(
        "-t", "--test",
        action="store_true",
        help="Run briefing immediately in test mode (bypasses wake word listener)",
    )
    parser.add_argument(
        "-c", "--config",
        default="config.yaml",
        help="Path to configuration YAML file (default: config.yaml)",
    )
    parser.add_argument(
        "--no-tts",
        action="store_true",
        help="Disable text-to-speech output (console text only)",
    )
    parser.add_argument(
        "--reset-seen",
        action="store_true",
        help="Reset seen items tracker for Google Classroom",
    )

    args = parser.parse_args()

    # Load Configuration
    config = load_config(args.config)

    # Reset seen items if requested
    if args.reset_seen:
        classroom_cfg = config.get("classroom", {})
        seen_file = classroom_cfg.get("seen_items_file", "seen_items.json") if isinstance(classroom_cfg, dict) else "seen_items.json"
        save_seen_items({"assignments": set(), "announcements": set(), "materials": set()}, seen_file)
        print(f"[Friday] Reset {seen_file} tracker.")

    # Check execution mode
    porcupine_cfg = config.get("porcupine", {})
    if not isinstance(porcupine_cfg, dict):
        porcupine_cfg = {}
    access_key = porcupine_cfg.get("access_key", "")
    keyword_path = porcupine_cfg.get("keyword_path", "")

    # Run in direct briefing mode if --test is set or if Picovoice key is not configured
    if args.test or not access_key or access_key == "YOUR_PICOVOICE_ACCESS_KEY":
        if not args.test:
            print("[Friday] Note: Picovoice Access Key is not configured in config.yaml.")
            print("[Friday] Falling back to direct CLI test mode.")

        run_briefing(config, no_tts=args.no_tts)
    else:
        # Listener mode
        def wakeword_triggered():
            run_briefing(config, no_tts=args.no_tts)

        success = listen_for_wakeword(
            access_key=access_key,
            keyword_path=keyword_path,
            on_detected=wakeword_triggered,
        )

        if not success:
            print("[Friday] Wake word listener exited. Running direct briefing as fallback...")
            run_briefing(config, no_tts=args.no_tts)


if __name__ == "__main__":
    main()
