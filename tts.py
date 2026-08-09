"""
Text-To-Speech (TTS) & Desktop UI Launcher Module for Friday Assistant.
Uses pyttsx3 for offline voice synthesis while displaying the modern Hyperglass briefing overlay UI.
"""

import sys
import time
import json
import subprocess
from typing import Dict, Any, Optional

# Ensure Qt Software OpenGL rendering on Windows
import os
os.environ["QT_OPENGL"] = "software"
os.environ["QTWEBENGINE_DISABLE_SANDBOX"] = "1"

try:
    import pyttsx3
    PYTTSX3_AVAILABLE = True
except ImportError:
    PYTTSX3_AVAILABLE = False


def speak_text(text: str, rate: int = 180, volume: float = 1.0) -> bool:
    """
    Speaks the given text using pyttsx3 offline engine.
    Returns True if successful, False if failed.
    """
    if not PYTTSX3_AVAILABLE:
        print("[TTS] pyttsx3 library not installed. Speech disabled.")
        return False

    try:
        engine = pyttsx3.init()
        engine.setProperty("rate", rate)
        engine.setProperty("volume", volume)

        # Try to select a female voice (e.g. Zira, Hazel, female)
        try:
            if hasattr(engine, 'getProperty'):
                voices = engine.getProperty('voices')
            else:
                voices = engine.getVoices()

            selected_voice = None
            for voice in voices:
                name = getattr(voice, 'name', '') or ''
                voice_id = getattr(voice, 'id', '') or ''
                gender = getattr(voice, 'gender', '') or ''
                
                search_targets = [name.lower(), voice_id.lower(), str(gender).lower()]
                if any(any(term in target for term in ["zira", "hazel", "female"]) for target in search_targets):
                    selected_voice = voice
                    break

            if selected_voice:
                engine.setProperty('voice', selected_voice.id)
            else:
                print("\n[TTS] Note: Using default system voice.")
        except Exception as ve:
            print(f"[TTS] Warning: Voice configuration note: {ve}")

        engine.say(text)
        engine.runAndWait()
        engine.stop()
        return True
    except Exception as e:
        print(f"[TTS] Warning: Text-to-speech error: {e}")
        return False


def speak_and_print(text: str, tts_config: Optional[Dict[str, Any]] = None, briefing_data: Optional[Dict[str, Any]] = None) -> None:
    """
    Displays the briefing text in console, pops up the modern Hyperglass UI overlay box,
    and speaks the briefing aloud if TTS is enabled.
    """
    if tts_config is None:
        tts_config = {"enabled": True, "rate": 180, "volume": 1.0}

    enabled = tts_config.get("enabled", True)
    rate = tts_config.get("rate", 180)
    volume = tts_config.get("volume", 1.0)

    header = "+" + "-" * 60 + "+"
    footer = "+" + "-" * 60 + "+"

    print("\n" + header)
    print("  [+] FRIDAY DAILY BRIEFING")
    print(header)
    print(text)
    print(footer + "\n")

    # 1. ALWAYS launch the Desktop Overlay UI box so it is visible to the user
    overlay_proc = None
    try:
        import os
        script_dir = os.path.dirname(os.path.abspath(__file__))
        overlay_script = os.path.join(script_dir, "overlay_ui.py")

        kwargs = dict(
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            encoding='utf-8',
            errors='replace',
        )
        if sys.platform == "win32":
            kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP

        overlay_proc = subprocess.Popen(
            [sys.executable, "-u", overlay_script],
            **kwargs
        )
        time.sleep(1.2)



        # Send structured json data to the UI box
        if overlay_proc and overlay_proc.poll() is None:
            if briefing_data:
                try:
                    overlay_proc.stdin.write(f"data|{json.dumps(briefing_data)}\n")
                    overlay_proc.stdin.flush()
                except Exception as e:
                    print(f"[Overlay] Error sending json data: {e}")
            else:
                try:
                    overlay_proc.stdin.write(f"text|{text}\n")
                    overlay_proc.stdin.flush()
                except Exception:
                    pass
    except Exception as oe:
        print(f"[Overlay] Warning: Could not launch desktop overlay UI: {oe}")

    # 2. Parse bullets for speech
    try:
        from overlay_ui import parse_briefing
        bullets = parse_briefing(text)
    except ImportError:
        bullets = [("•", line.strip()) for line in text.split('\n') if line.strip()]

    # 3. Speak aloud if TTS is enabled
    if enabled:
        print("[TTS] Speaking briefing aloud... (Press Ctrl+C to skip audio)")
        try:
            for icon, bullet_text in bullets:
                # Update UI active sentence if proc is alive
                if overlay_proc and overlay_proc.poll() is None:
                    try:
                        overlay_proc.stdin.write(f"add|{icon}|{bullet_text}\n")
                        overlay_proc.stdin.flush()
                    except Exception:
                        pass
                
                speak_text(bullet_text, rate=rate, volume=volume)
        except KeyboardInterrupt:
            print("\n[TTS] Audio playback skipped by user.")

    # 4. Keep UI box open comfortably so user can view it
    if overlay_proc and overlay_proc.poll() is None:
        try:
            overlay_proc.stdin.write("finish\n")
            overlay_proc.stdin.flush()
        except Exception:
            pass


if __name__ == "__main__":
    print("[TTS] Testing tts module...")
    sample_text = "Good morning! I am Friday, your personal assistant. All systems are operational."
    speak_and_print(sample_text, {"enabled": True, "rate": 180, "volume": 1.0})
