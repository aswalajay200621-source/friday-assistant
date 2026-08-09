"""
Wake Word Listener Module for Friday Assistant.
Uses Picovoice Porcupine and PvRecorder to listen for the custom wake word "Hey Friday".
Provides fallback handling if audio device or credentials are not configured.
"""

import os
import sys
from typing import Optional, Callable

try:
    import pvporcupine
    import pvrecorder
    PORCUPINE_AVAILABLE = True
except ImportError:
    PORCUPINE_AVAILABLE = False


def listen_for_wakeword(
    access_key: str,
    keyword_path: Optional[str] = None,
    on_detected: Optional[Callable[[], None]] = None,
    sensitivity: float = 0.5,
) -> bool:
    """
    Listens continuously via microphone for the wake word using Picovoice Porcupine.
    Calls `on_detected` function when wake word is heard.

    Returns True if wake word was detected and callback completed.
    Returns False if listener was aborted or failed.
    """
    if not PORCUPINE_AVAILABLE:
        print("[Listener] Error: 'pvporcupine' or 'pvrecorder' library not installed.")
        print("[Listener] Please run: pip install pvporcupine pvrecorder")
        return False

    if not access_key or access_key == "YOUR_PICOVOICE_ACCESS_KEY":
        print("[Listener] Error: Picovoice Access Key is not configured in config.yaml.")
        print("[Listener] Obtain a free Access Key at https://console.picovoice.ai/")
        return False

    porcupine = None
    recorder = None

    try:
        if keyword_path and os.path.exists(keyword_path):
            print(f"[Listener] Loading custom wake word model from: {keyword_path}")
            porcupine = pvporcupine.create(
                access_key=access_key,
                keyword_paths=[keyword_path],
                sensitivities=[sensitivity],
            )
        else:
            print("[Listener] Custom keyword file not specified or found. Using built-in keyword 'porcupine'...")
            porcupine = pvporcupine.create(
                access_key=access_key,
                keywords=["porcupine"],
                sensitivities=[sensitivity],
            )

        recorder = pvrecorder.PvRecorder(
            frame_length=porcupine.frame_length,
            device_index=-1,  # Default microphone
        )
        recorder.start()

        print("\n" + "=" * 60)
        print(" [*] FRIDAY IS LISTENING FOR WAKE WORD...")
        print(" (Say 'Hey Friday' / 'Porcupine' to trigger briefing, or Ctrl+C to exit)")
        print("=" * 60 + "\n")

        while True:
            pcm = recorder.read()
            keyword_index = porcupine.process(pcm)

            if keyword_index >= 0:
                print("\n[!] Wake word detected! Triggering Friday daily briefing...")
                if on_detected:
                    on_detected()
                return True

    except KeyboardInterrupt:
        print("\n[Listener] Listening stopped by user.")
        return False
    except Exception as e:
        print(f"[Listener] Error during wake word detection: {e}")
        return False
    finally:
        if recorder is not None:
            recorder.stop()
            recorder.delete()
        if porcupine is not None:
            porcupine.delete()


if __name__ == "__main__":
    print("[Listener] Testing listener module...")
    def sample_callback():
        print(">>> Callback executed successfully!")

    listen_for_wakeword(
        access_key="YOUR_PICOVOICE_ACCESS_KEY",
        on_detected=sample_callback,
    )
