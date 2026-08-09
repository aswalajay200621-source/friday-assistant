"""
Summarizer Module for Friday Assistant.
Calls Anthropic Claude API to generate a conversational, spoken-style daily brief.
Includes offline fallback generation if API key is missing or unavailable.
"""

import os
from typing import Dict, Any, List, Optional
try:
    import anthropic
    ANTHROPIC_AVAILABLE = True
except ImportError:
    ANTHROPIC_AVAILABLE = False


def build_prompt_context(
    gmail_data: List[Dict[str, Any]],
    classroom_data: Dict[str, Any],
    etlab_data: Optional[Dict[str, Any]] = None,
) -> str:
    """Formats raw Gmail, Google Classroom, and ETLab data into a clean context prompt for Claude."""

    # Separate college emails from general emails
    college_emails = [e for e in gmail_data if e.get("is_college_email")]
    other_emails = [e for e in gmail_data if not e.get("is_college_email")]

    # Extract Classroom highlights
    courses = classroom_data.get("active_courses", [])
    assignments = classroom_data.get("assignments", [])
    new_assignments = [a for a in assignments if a.get("is_new")]
    due_soon_assignments = [a for a in assignments if a.get("due_soon")]
    
    announcements = classroom_data.get("announcements", [])
    new_announcements = [a for a in announcements if a.get("is_new")]

    materials = classroom_data.get("materials", [])
    new_materials = [m for m in materials if m.get("is_new")]

    lines = []
    lines.append("=== EMAIL SUMMARY (PAST 24 HOURS) ===")
    lines.append(f"Total Unread Emails: {len(gmail_data)}")
    lines.append(f"Important College Emails ({len(college_emails)}):")
    if college_emails:
        for e in college_emails:
            lines.append(f"  - From: {e['sender']} | Subject: {e['subject']} | Snippet: {e['snippet']}")
    else:
        lines.append("  - None")

    if other_emails:
        lines.append(f"Other Unread Emails ({len(other_emails)}):")
        for e in other_emails[:5]:  # Limit to 5
            lines.append(f"  - From: {e['sender']} | Subject: {e['subject']}")

    lines.append("\n=== GOOGLE CLASSROOM SUMMARY ===")
    lines.append(f"Active Courses Enrolled: {len(courses)}")
    for c in courses:
        lines.append(f"  - {c['name']}")

    lines.append(f"\nNEW Assignments Posted ({len(new_assignments)}):")
    if new_assignments:
        for a in new_assignments:
            lines.append(f"  - [{a['course_name']}] {a['title']} (Due: {a['due_date_str']})")
    else:
        lines.append("  - None")

    lines.append(f"\nUPCOMING Deadlines in Next 3 Days ({len(due_soon_assignments)}):")
    if due_soon_assignments:
        for a in due_soon_assignments:
            days_str = f"in {a['days_until_due']} days" if a['days_until_due'] is not None else "soon"
            if a['days_until_due'] == 0:
                days_str = "TODAY!"
            elif a['days_until_due'] == 1:
                days_str = "TOMORROW!"
            lines.append(f"  - [{a['course_name']}] {a['title']} -> Due: {a['due_date_str']} ({days_str})")
    else:
        lines.append("  - No urgent deadlines coming up within 3 days.")

    lines.append(f"\nNEW Announcements ({len(new_announcements)}):")
    if new_announcements:
        for ann in new_announcements[:3]:
            lines.append(f"  - [{ann['course_name']}] {ann['text']}")
    else:
        lines.append("  - None")

    lines.append(f"\nNEW Course Materials ({len(new_materials)}):")
    if new_materials:
        for m in new_materials[:3]:
            lines.append(f"  - [{m['course_name']}] {m['title']}")
    else:
        lines.append("  - None")

    # ETLab section
    if etlab_data:
        new_notices   = etlab_data.get("new_notices", [])
        new_materials_etlab = etlab_data.get("new_materials", [])
        new_asgn_etlab = etlab_data.get("new_assignments", [])
        due_soon_etlab = etlab_data.get("due_soon_assignments", [])

        lines.append("\n=== ETLAB COLLEGE PORTAL SUMMARY ===")

        lines.append(f"\nNEW College Notices ({len(new_notices)}):")
        if new_notices:
            for n in new_notices[:5]:
                lines.append(f"  - [{n.get('added_at', '')}] {n.get('title', '')}: {n.get('content', '')[:100]}")
        else:
            lines.append("  - No new notices.")

        lines.append(f"\nNEW Study Materials Uploaded ({len(new_materials_etlab)}):")
        if new_materials_etlab:
            for m in new_materials_etlab[:5]:
                lines.append(f"  - [{m.get('added_on', '')}] {m.get('subject', '')} | {m.get('title', '')} ({m.get('module', '')})")
        else:
            lines.append("  - No new study materials.")

        lines.append(f"\nNEW ETLab Assignments ({len(new_asgn_etlab)}):")
        if new_asgn_etlab:
            for a in new_asgn_etlab[:5]:
                lines.append(f"  - {a.get('subject', '')} | {a.get('title', '')} (Due: {a.get('last_date', '')})")
        else:
            lines.append("  - No new assignments.")

        lines.append(f"\nETLab Urgent Deadlines (Next 3 Days) ({len(due_soon_etlab)}):")
        if due_soon_etlab:
            for a in due_soon_etlab:
                days = a.get('days_until_due')
                days_str = "TODAY!" if days == 0 else ("TOMORROW!" if days == 1 else f"in {days} days")
                lines.append(f"  - {a.get('subject', '')} | {a.get('title', '')} -> Due {days_str}")
        else:
            lines.append("  - No ETLab assignments due in the next 3 days.")

    return "\n".join(lines)


def generate_offline_brief(
    gmail_data: List[Dict[str, Any]],
    classroom_data: Dict[str, Any],
    etlab_data: Optional[Dict[str, Any]] = None,
) -> str:
    """Generates a structured daily brief without calling Anthropic API (offline fallback)."""
    college_emails = [e for e in gmail_data if e.get("is_college_email")]
    assignments = classroom_data.get("assignments", [])
    new_assignments = [a for a in assignments if a.get("is_new")]
    due_soon = [a for a in assignments if a.get("due_soon")]
    new_announcements = [a for a in classroom_data.get("announcements", []) if a.get("is_new")]

    parts = ["Good morning! Here is your Friday daily briefing.\n"]

    # Email section
    if college_emails:
        parts.append(f"You have {len(college_emails)} important email(s) from your college domain:")
        for e in college_emails:
            parts.append(f"  - {e['sender']}: '{e['subject']}'")
    else:
        parts.append("You have no new important emails from your college domain.")

    if gmail_data:
        parts.append(f"Total unread inbox messages: {len(gmail_data)}.")

    # Classroom section
    parts.append("\nGoogle Classroom Updates:")
    if new_assignments:
        parts.append(f"  - {len(new_assignments)} new assignment(s) have been posted.")
        for a in new_assignments:
            parts.append(f"    - {a['course_name']}: {a['title']} (Due {a['due_date_str']})")
    else:
        parts.append("  - No new assignments posted since last check.")

    if due_soon:
        parts.append(f"\n[!] Urgent Deadlines (Next 3 Days):")
        for a in due_soon:
            due_txt = "TODAY" if a['days_until_due'] == 0 else f"in {a['days_until_due']} day(s)"
            parts.append(f"  - {a['course_name']}: '{a['title']}' is due {due_txt}!")
    else:
        parts.append("  - No assignments are due in the next 3 days.")

    if new_announcements:
        parts.append(f"\n  - {len(new_announcements)} new class announcement(s) posted.")

    # ETLab section
    if etlab_data:
        etlab_notices  = etlab_data.get("new_notices", [])
        etlab_mats     = etlab_data.get("new_materials", [])
        etlab_due_soon = etlab_data.get("due_soon_assignments", [])
        etlab_new_asgn = etlab_data.get("new_assignments", [])

        parts.append("\nETLab College Portal Updates:")

        if etlab_notices:
            parts.append(f"  - {len(etlab_notices)} new college notice(s):")
            for n in etlab_notices[:3]:
                parts.append(f"    - {n.get('title', '')}: {n.get('content', '')[:80]}")
        else:
            parts.append("  - No new college notices.")

        if etlab_mats:
            parts.append(f"  - {len(etlab_mats)} new study material(s) uploaded by faculty.")
            for m in etlab_mats[:3]:
                parts.append(f"    - {m.get('subject', '')}: {m.get('title', '')}")

        if etlab_new_asgn:
            parts.append(f"  - {len(etlab_new_asgn)} new ETLab assignment(s):")
            for a in etlab_new_asgn:
                parts.append(f"    - {a.get('subject', '')}: '{a.get('title', '')}' (Due: {a.get('last_date', '')})")

        if etlab_due_soon:
            parts.append(f"\n[!] ETLab Urgent Deadlines (Next 3 Days):")
            for a in etlab_due_soon:
                days = a.get('days_until_due')
                due_txt = "TODAY" if days == 0 else f"in {days} day(s)"
                parts.append(f"  - {a['subject'].split(' - ')[-1].strip()}: '{a['title']}' is due {due_txt}!")

    parts.append("\nThat concludes your briefing. Have a productive day!")
    return "\n".join(parts)


def generate_summary(
    gmail_data: List[Dict[str, Any]],
    classroom_data: Dict[str, Any],
    etlab_data: Optional[Dict[str, Any]] = None,
    api_key: Optional[str] = None,
    model: str = "claude-3-5-sonnet-20241022",
) -> str:
    """
    Generates conversational spoken briefing using Claude API.
    Falls back to offline generator if API key is missing or invalid.
    """
    if not ANTHROPIC_AVAILABLE:
        print("[Summarizer] anthropic package not installed. Using offline fallback summary.")
        return generate_offline_brief(gmail_data, classroom_data, etlab_data=etlab_data)

    # Resolve API Key
    effective_api_key = api_key
    if not effective_api_key or effective_api_key == "YOUR_ANTHROPIC_API_KEY":
        effective_api_key = os.environ.get("ANTHROPIC_API_KEY")

    if not effective_api_key:
        print("[Summarizer] Anthropic API key not provided or configured. Using offline fallback summary.")
        return generate_offline_brief(gmail_data, classroom_data, etlab_data=etlab_data)

    context_str = build_prompt_context(gmail_data, classroom_data, etlab_data=etlab_data)

    system_prompt = (
        "You are Friday, an intelligent, personal assistant CLI companion for a student. "
        "Your task is to take structured raw data about recent emails, Google Classroom updates, "
        "and ETLab college portal updates, then compose a warm, conversational, natural spoken daily brief. "
        "IMPORTANT RULES:\n"
        "1. Speak naturally as if talking directly to your user (e.g. 'Good morning! You have 2 new emails...').\n"
        "2. Keep it concise, engaging, and easy to follow when read out loud by text-to-speech.\n"
        "3. Do NOT use markdown tables, complex code blocks, or unnatural formatting symbols.\n"
        "4. Clearly highlight: high priority college emails, new assignments, urgent due dates (next 3 days), "
        "new college notices from ETLab, and new study materials uploaded by faculty.\n"
        "5. End with an encouraging closing."
    )

    user_prompt = f"Here is today's raw update data:\n\n{context_str}\n\nPlease generate Friday's daily briefing:"

    try:
        client = anthropic.Anthropic(api_key=effective_api_key)
        response = client.messages.create(
            model=model,
            max_tokens=800,
            system=system_prompt,
            messages=[{"role": "user", "content": user_prompt}],
        )
        briefing_text = response.content[0].text.strip()
        return briefing_text

    except Exception as e:
        print(f"[Summarizer] Anthropic API call failed ({e}). Falling back to offline generator.")
        return generate_offline_brief(gmail_data, classroom_data, etlab_data=etlab_data)


if __name__ == "__main__":
    print("[Summarizer] Testing summarize module...")
    mock_gmail = [
        {"sender": "Professor Smith <psmith@college.edu>", "subject": "Exam Scope", "snippet": "Chapter 4 details", "is_college_email": True},
        {"sender": "Newsletter <news@service.com>", "subject": "Weekly Update", "snippet": "Click here", "is_college_email": False},
    ]
    mock_classroom = {
        "active_courses": [{"name": "CS101 Computer Science"}],
        "assignments": [{"course_name": "CS101", "title": "Lab 3", "due_date_str": "2026-08-05", "days_until_due": 2, "due_soon": True, "is_new": True}],
        "announcements": [],
        "materials": [],
    }
    brief = generate_summary(mock_gmail, mock_classroom)
    print("\n--- GENERATED BRIEF ---")
    print(brief)
