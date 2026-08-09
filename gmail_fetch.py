"""
Gmail Module for Friday Assistant.
Fetches unread emails from the past 24 hours and filters/tags emails from configured college domains.
"""

import os
import re
import datetime
from typing import List, Dict, Any, Optional

try:
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build
    from googleapiclient.errors import HttpError
    GOOGLE_LIBS_AVAILABLE = True
except ImportError:
    GOOGLE_LIBS_AVAILABLE = False
    Credentials = None  # type: ignore

# Relax oauthlib scope validation to allow Google API scope aliases/rewrites
os.environ["OAUTHLIB_RELAX_TOKEN_SCOPE"] = "1"

# Unified scopes for Gmail, Google Classroom, and Google Calendar
ALL_SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/classroom.courses.readonly",
    "https://www.googleapis.com/auth/classroom.student-submissions.me.readonly",
    "https://www.googleapis.com/auth/classroom.announcements.readonly",
    "https://www.googleapis.com/auth/classroom.courseworkmaterials.readonly",
    "https://www.googleapis.com/auth/calendar.events",
]


def get_google_credentials(
    credentials_file: str = "credentials.json",
    token_file: str = "token.json",
    scopes: Optional[List[str]] = None,
) -> Optional[Any]:
    """
    Obtains or refreshes Google OAuth2 credentials using local server flow.
    Shares credentials across Gmail and Classroom modules.
    """
    if not GOOGLE_LIBS_AVAILABLE:
        print("[Gmail] Google API client libraries not installed. Please run 'pip install -r requirements.txt'.")
        return None

    if scopes is None:
        scopes = ALL_SCOPES

    creds = None
    if os.path.exists(token_file):
        try:
            creds = Credentials.from_authorized_user_file(token_file, scopes)
        except Exception as e:
            print(f"[Gmail] Warning loading {token_file}: {e}")

    # If there are no valid credentials available, let the user log in.
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            try:
                creds.refresh(Request())
            except Exception as e:
                print(f"[Gmail] Error refreshing OAuth token: {e}")
                creds = None

        if not creds:
            if not os.path.exists(credentials_file):
                print(f"[Gmail] Error: {credentials_file} not found.")
                print("[Gmail] Please download your OAuth Client ID JSON file from Google Cloud Console.")
                return None

            print("[Gmail] Initiating OAuth login flow in browser...")
            flow = InstalledAppFlow.from_client_secrets_file(credentials_file, scopes)
            creds = flow.run_local_server(port=0)

        # Save the credentials for future runs
        try:
            with open(token_file, "w") as token:
                token.write(creds.to_json())
        except Exception as e:
            print(f"[Gmail] Warning: Failed to save token file: {e}")

    return creds


def extract_email_address(from_header: str) -> str:
    """Extracts raw email address from a From header (e.g. 'John Doe <jdoe@college.edu>')."""
    match = re.search(r"<([^>]+)>", from_header)
    if match:
        return match.group(1).lower().strip()
    return from_header.lower().strip()


def extract_domain(email_address: str) -> str:
    """Extracts domain name from email address."""
    if "@" in email_address:
        return email_address.split("@")[-1]
    return ""


def fetch_unread_emails(
    creds: Credentials,
    college_domain: str = "college.edu",
    max_results: int = 25,
) -> List[Dict[str, Any]]:
    """
    Fetches unread emails received in the last 24 hours.
    Filters and tags emails matching the college domain.

    Returns list of dicts:
        - id: str
        - sender: str
        - sender_email: str
        - sender_domain: str
        - subject: str
        - snippet: str
        - date: str
        - is_college_email: bool
    """
    if not creds:
        return []

    results = []
    try:
        service = build("gmail", "v1", credentials=creds)

        # Query unread emails from the last 1 day
        query = "is:unread newer_than:1d"
        response = service.users().messages().list(userId="me", q=query, maxResults=max_results).execute()
        messages = response.get("messages", [])

        if not messages:
            return []

        college_domain_clean = college_domain.lower().strip().lstrip("@")

        for msg_summary in messages:
            msg_id = msg_summary["id"]
            msg = service.users().messages().get(userId="me", id=msg_id, format="full").execute()

            payload = msg.get("payload", {})
            headers = payload.get("headers", [])

            sender = "Unknown Sender"
            subject = "No Subject"
            date_str = ""

            for header in headers:
                name = header.get("name", "").lower()
                val = header.get("value", "")
                if name == "from":
                    sender = val
                elif name == "subject":
                    subject = val
                elif name == "date":
                    date_str = val

            sender_email = extract_email_address(sender)
            sender_domain = extract_domain(sender_email)
            snippet = msg.get("snippet", "")

            # Check if domain matches configured college domain
            is_college = False
            if college_domain_clean:
                is_college = sender_domain == college_domain_clean or sender_domain.endswith("." + college_domain_clean)

            results.append({
                "id": msg_id,
                "sender": sender,
                "sender_email": sender_email,
                "sender_domain": sender_domain,
                "subject": subject,
                "snippet": snippet,
                "date": date_str,
                "is_college_email": is_college,
            })

    except HttpError as error:
        print(f"[Gmail] API HttpError: {error}")
    except Exception as e:
        print(f"[Gmail] Error fetching emails: {e}")

    return results


if __name__ == "__main__":
    # Self-test block when executed directly
    print("[Gmail] Testing gmail_fetch module...")
    credentials = get_google_credentials()
    if credentials:
        emails = fetch_unread_emails(credentials, college_domain="college.edu")
        print(f"[Gmail] Fetched {len(emails)} unread emails.")
        for e in emails:
            tag = "[COLLEGE]" if e["is_college_email"] else "[OTHER]"
            print(f"  {tag} From: {e['sender']} | Subject: {e['subject']}")
