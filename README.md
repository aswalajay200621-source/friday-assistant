# 🤖 Friday - Personal Assistant CLI Tool

**Friday** is a Python CLI personal assistant companion that listens for a wake word ("Hey Friday"), fetches unread emails from your college domain via Gmail API, gathers active Google Classroom assignments and announcements, generates a conversational daily briefing using Anthropic's Claude AI, and speaks it aloud using offline text-to-speech.

---

## 🌟 Features

1. **Wake Word Listener (`listener.py`)**
   - Microsecond wake-word detection powered by Picovoice Porcupine.
   - Listens for `"Hey Friday"` (or fallback default keyword).
   - Direct CLI test mode (`python friday.py --test`) for running without a microphone.

2. **Gmail Integration (`gmail_fetch.py`)**
   - Connects to Gmail API via OAuth2 (installed application flow).
   - Queries unread emails from the past 24 hours.
   - Filters and tags emails matching your configured college domain (e.g., `college.edu`).

3. **Google Classroom Module (`classroom_fetch.py`)**
   - Connects to Google Classroom API sharing the same OAuth credentials.
   - Fetches active courses, coursework (assignments), announcements, and course materials.
   - Tracks seen items locally in `seen_items.json` so each run highlights **NEW** updates since your last check.
   - Flags assignments due within the next **3 days**.

4. **Claude AI Daily Summarizer (`summarize.py`)**
   - Passes Gmail and Classroom data to Anthropic's `claude-3-5-sonnet` model.
   - Generates a warm, conversational, spoken-style daily brief.
   - Includes offline fallback generator if the API key is not configured.

5. **Text-To-Speech Output (`tts.py`)**
   - Uses offline `pyttsx3` voice engine to read the briefing aloud.
   - Prints styled text to the console simultaneously.

---

## 📁 File Structure

```
friday_assistant/
├── config.yaml              # Local configuration (domain, API keys, paths)
├── config_template.yaml     # Template configuration file
├── requirements.txt         # Required Python packages
├── README.md                # Setup & usage documentation
├── gmail_fetch.py           # Gmail API & domain filter module
├── classroom_fetch.py       # Google Classroom API & state tracking module
├── summarize.py             # Anthropic Claude briefing summarizer
├── tts.py                   # Pyttsx3 Text-To-Speech engine
├── listener.py              # Picovoice Porcupine wake word listener
└── friday.py                # Main orchestrator CLI application
```

---

## 🚀 Quick Setup Guide

### 1. Prerequisites & Installation

Ensure you have Python 3.8+ installed. Clone or copy the project files, then install dependencies:

```bash
pip install -r requirements.txt
```

---

### 2. Setting Up Google Cloud Credentials (Gmail & Classroom APIs)

You need to obtain an OAuth 2.0 `credentials.json` file from Google Cloud Console:

1. Go to the [Google Cloud Console](https://console.cloud.google.com/).
2. Create a new project (e.g., `Friday-Assistant`).
3. Enable Required APIs:
   - Search for **Gmail API** and click **Enable**.
   - Search for **Google Classroom API** and click **Enable**.
4. Configure the OAuth Consent Screen:
   - Go to **APIs & Services** > **OAuth consent screen**.
   - Select **External** (or Internal if using Google Workspace) and click **Create**.
   - Fill in app name (e.g., `Friday Assistant`) and your email address.
   - Under **Test users**, add your Gmail address (Crucial while the app is in testing status!).
5. Create OAuth Credentials:
   - Go to **APIs & Services** > **Credentials**.
   - Click **Create Credentials** > **OAuth client ID**.
   - Set Application type to **Desktop app**.
   - Name it `Friday Desktop Client` and click **Create**.
   - Click **Download JSON** on the created credential.
   - Rename the downloaded file to `credentials.json` and place it in the `friday_assistant` root directory.

*Note: On your first run, a browser window will open asking you to sign in and grant permissions. A `token.json` file will be generated locally to cache your login.*

---

### 3. Anthropic API Key (Claude Summarizer)

1. Sign up or log into [Anthropic Console](https://console.anthropic.com/).
2. Generate an API Key.
3. Add your key to `config.yaml`:
   ```yaml
   anthropic:
     api_key: "sk-ant-api..."
   ```
   *(Alternatively, set the environment variable `export ANTHROPIC_API_KEY="sk-ant-api..."`)*

---

### 4. Picovoice Porcupine Access Key (Wake Word Listener)

1. Create a free account at [Picovoice Console](https://console.picovoice.ai/).
2. Copy your **AccessKey**.
3. (Optional) Create a custom wake word `"Hey Friday"` in the Picovoice Console for your target OS (Windows/Mac/Linux) and download the `.ppn` file into the project folder.
4. Add the AccessKey and `.ppn` file path to `config.yaml`:
   ```yaml
   porcupine:
     access_key: "YOUR_PICOVOICE_ACCESS_KEY"
     keyword_path: "Hey-Friday_en_windows_v3_0_0.ppn"  # Leave empty to use default keyword
   ```

---

## ⚙️ Configuration (`config.yaml`)

Edit `config.yaml` to customize your setup:

```yaml
college_domain: "college.edu"      # Your university email domain filter

google_credentials_file: "credentials.json"
google_token_file: "token.json"

anthropic:
  api_key: "YOUR_ANTHROPIC_API_KEY"
  model: "claude-3-5-sonnet-20241022"

porcupine:
  access_key: "YOUR_PICOVOICE_ACCESS_KEY"
  keyword_path: ""

tts:
  enabled: true
  rate: 175        # Words per minute
  volume: 1.0

classroom:
  seen_items_file: "seen_items.json"
  due_soon_days: 3
```

---

## 💻 Usage Commands

### Run Wake-Word Listener Mode
Listens on your microphone for `"Hey Friday"`. When triggered, automatically runs your daily brief:
```bash
python friday.py
```

### Run Direct Test Mode (No Mic / Skipping Listener)
Runs the daily briefing immediately without waiting for wake word:
```bash
python friday.py --test
```

### Disable Text-To-Speech (Console Output Only)
```bash
python friday.py --test --no-tts
```

### Reset Google Classroom Seen Tracker
Resets `seen_items.json` so all assignments/announcements are treated as new:
```bash
python friday.py --reset-seen
```

---

## 🛡️ Privacy & Security

- All OAuth tokens (`token.json`) and credentials (`credentials.json`) are stored locally on your machine.
- No third-party servers outside of official Google and Anthropic APIs receive your data.
- Never commit `credentials.json` or `token.json` to public repositories.
