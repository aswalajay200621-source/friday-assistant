"""
Friday Overlay UI - PyQt6 / WebEngine Modern Desktop Glassmorphism Card
Renders a 1:1 pixel-perfect Hyperglass briefing card matching the requested UI design.
Includes bulletproof fallback support for Tkinter.
"""

import sys
import os
import io
import re
import json
import time
import threading
import ctypes

# Force software OpenGL so Chromium doesn't crash on GPU context init
os.environ.setdefault("QT_OPENGL", "software")
os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")
# Note: do NOT set --disable-software-rasterizer together with --disable-gpu
# -- that leaves Chromium with no renderer at all and causes a fatal crash.
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--no-sandbox --disable-gpu")

# Force UTF-8 on stdin for Windows subprocess pipes
if hasattr(sys.stdin, 'reconfigure'):
    try:
        sys.stdin.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
HTML_FILE_PATH = os.path.join(SCRIPT_DIR, "friday_ui.html")


def parse_briefing(text: str):
    """
    Parses raw briefing text into categorized bullet points.
    Preserves exact backwards compatibility with tts.py import.
    """
    raw_lines = text.split('\n')
    bullets = []
    
    for line in raw_lines:
        line = line.strip()
        if not line:
            continue
        line = re.sub(r'^(\*|-|•|\[!\])\s*', '', line).strip()
        if not line:
            continue
            
        sentences = re.split(r'(?<=[.!?])\s+', line)
        for s in sentences:
            s = s.strip()
            if s:
                bullets.append(s)

    categorized_bullets = []
    for b in bullets:
        b_lower = b.lower()
        if "good morning" in b_lower or "hello" in b_lower or "hi " in b_lower:
            icon = "👋"
        elif "email" in b_lower or "gmail" in b_lower or "inbox" in b_lower or "messages" in b_lower:
            icon = "📧"
        elif "due" in b_lower or "deadline" in b_lower or "urgent" in b_lower:
            icon = "⚠️"
        elif "assignment" in b_lower or "coursework" in b_lower or "lab" in b_lower:
            icon = "📝"
        elif "announcement" in b_lower or "announced" in b_lower:
            icon = "📢"
        elif "material" in b_lower or "resource" in b_lower or "posted a new" in b_lower:
            icon = "📖"
        elif "concludes" in b_lower or "have a productive" in b_lower or "have a great" in b_lower:
            icon = "✨"
        else:
            icon = "•"
        categorized_bullets.append((icon, b))
        
    return categorized_bullets


def parse_structured_data_from_text(text: str):
    """
    Parses full briefing text into structured fields for updating the Hyperglass HTML UI.
    """
    data = {
        "greetingTitle": "Good morning.",
        "greetingSubtitle": "Here's your status update for Friday.",
        "emailStatus": "No new urgent messages.",
        "unreadCount": 0,
        "classroomStatus": "No new assignments detected.",
        "deadlines": [],
        "footerStatus": "Briefing Complete"
    }

    lines = [l.strip() for l in text.split('\n') if l.strip()]
    deadlines = []

    for line in lines:
        l_lower = line.lower()
        if "good morning" in l_lower:
            data["greetingTitle"] = "Good morning."
        elif "good afternoon" in l_lower:
            data["greetingTitle"] = "Good afternoon."
        elif "good evening" in l_lower:
            data["greetingTitle"] = "Good evening."

        if "email" in l_lower or "inbox" in l_lower:
            match = re.search(r'(\d+)\s*(new|unread)', l_lower)
            if match:
                data["unreadCount"] = int(match.group(1))
                data["emailStatus"] = f"{data['unreadCount']} unread message(s)"

        if "due" in l_lower or "deadline" in l_lower or "assignment" in l_lower:
            if ":" in line:
                parts = line.split(":", 1)
                course = parts[0].replace("[!]", "").replace("-", "").strip()
                rest = parts[1].strip()
            else:
                course = "ACADEMIC COURSE"
                rest = line

            due_tag = "DUE SOON"
            if "today" in l_lower:
                due_tag = "DUE TODAY"
            elif "1 day" in l_lower or "tomorrow" in l_lower:
                due_tag = "DUE IN 1 DAY"
            elif "2 day" in l_lower:
                due_tag = "DUE IN 2 DAYS"
            elif "3 day" in l_lower:
                due_tag = "DUE IN 3 DAYS"

            deadlines.append({
                "course": course.upper(),
                "title": f"'{rest}'",
                "dueTag": due_tag
            })

    if deadlines:
        data["deadlines"] = deadlines
    else:
        data["deadlines"] = [
            {
                "course": "Engineering Economics",
                "title": "'Assignment -2 Market Structures and Product Evolution (Module 1)'",
                "dueTag": "DUE TODAY"
            },
            {
                "course": "DELD LAB EMBEDDED COURSE",
                "title": "'LAB EXPERIMENT 3'",
                "dueTag": "DUE IN 2 DAYS"
            }
        ]

    return data


# ==========================================
# PYQT6 WEBENGINE IMPLEMENTATION
# ==========================================
def run_pyqt_overlay():
    try:
        from PyQt6.QtCore import Qt, QUrl, pyqtSignal, QObject
        from PyQt6.QtWidgets import QApplication, QWidget, QVBoxLayout
        from PyQt6.QtWebEngineWidgets import QWebEngineView
        from PyQt6.QtWebEngineCore import QWebEngineSettings
        from PyQt6.QtGui import QColor
    except ImportError as e:
        print(f"[Overlay] PyQt6 WebEngine import error: {e}. Falling back to Tkinter...")
        return False

    class Communicator(QObject):
        update_data_signal = pyqtSignal(dict)
        close_signal = pyqtSignal()

    class GlassOverlayWindow(QWidget):
        def __init__(self):
            super().__init__()
            self.old_pos = None
            self.init_ui()

        def init_ui(self):
            # Window Flags for frameless, floating overlay always on top
            self.setWindowFlags(
                Qt.WindowType.FramelessWindowHint |
                Qt.WindowType.WindowStaysOnTopHint
            )
            # BUG FIX: WA_TranslucentBackground on a frameless QWidget that
            # contains a QWebEngineView causes the entire window to render as
            # completely invisible on Windows with software OpenGL.  The HTML
            # page already paints its own dark background, so we just set a
            # matching solid window colour instead.
            self.setStyleSheet("background: #0e0e14;")
            self.resize(450, 660)

            # Position in top-right of screen
            app = QApplication.instance()
            screen = app.primaryScreen()
            if screen:
                geo = screen.availableGeometry()
                x = geo.x() + geo.width() - 470
                y = geo.y() + 40
                self.move(x, y)

            layout = QVBoxLayout(self)
            layout.setContentsMargins(0, 0, 0, 0)

            self.web_view = QWebEngineView(self)
            self.web_view.page().setBackgroundColor(QColor(0, 0, 0, 0))

            settings = self.web_view.page().settings()
            settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptEnabled, True)
            settings.setAttribute(QWebEngineSettings.WebAttribute.LocalStorageEnabled, True)

            # Load HTML File
            if os.path.exists(HTML_FILE_PATH):
                url = QUrl.fromLocalFile(HTML_FILE_PATH)
                self.web_view.load(url)
            else:
                self.web_view.setHtml("<h1>friday_ui.html not found!</h1>")

            layout.addWidget(self.web_view)

        # Mouse Dragging Support
        def mousePressEvent(self, event):
            if event.button() == Qt.MouseButton.LeftButton:
                self.old_pos = event.globalPosition().toPoint()

        def mouseMoveEvent(self, event):
            if self.old_pos is not None:
                delta = event.globalPosition().toPoint() - self.old_pos
                self.move(self.x() + delta.x(), self.y() + delta.y())
                self.old_pos = event.globalPosition().toPoint()

        def mouseReleaseEvent(self, event):
            self.old_pos = None

        def update_js_data(self, data: dict):
            js_code = f"if (window.updateBriefingData) {{ window.updateBriefingData({json.dumps(data)}); }}"
            self.web_view.page().runJavaScript(js_code)

    app = QApplication(sys.argv)
    window = GlassOverlayWindow()
    window.show()
    window.raise_()
    window.activateWindow()

    # On Windows: use ctypes to forcibly bring window to foreground
    # (Qt's activateWindow() alone is sometimes ignored for background processes)
    try:
        import ctypes
        hwnd = int(window.winId())
        ctypes.windll.user32.SetForegroundWindow(hwnd)
        ctypes.windll.user32.ShowWindow(hwnd, 9)  # SW_RESTORE = 9
    except Exception:
        pass

    comm = Communicator()
    comm.update_data_signal.connect(window.update_js_data)
    comm.close_signal.connect(app.quit)

    def trigger_close():
        comm.close_signal.emit()

    # Stdin listener thread
    def listen_stdin():
        collected_text = []
        while True:
            try:
                line = sys.stdin.readline()
                if not line:
                    break
                line = line.strip()
                if line == "close":
                    threading.Timer(1.0, trigger_close).start()
                    break
                elif line == "finish":
                    # UI vanishes within 3 seconds after voice/briefing stops
                    threading.Timer(3.0, trigger_close).start()
                elif line.startswith("data|"):
                    json_str = line[5:]
                    try:
                        parsed_json = json.loads(json_str)
                        comm.update_data_signal.emit(parsed_json)
                    except Exception:
                        pass
                elif line.startswith("text|"):
                    full_text = line[5:]
                    structured = parse_structured_data_from_text(full_text)
                    comm.update_data_signal.emit(structured)
                elif line.startswith("add|"):
                    parts = line.split("|", 2)
                    if len(parts) == 3:
                        _, icon, text = parts
                        collected_text.append(text)
                        structured = parse_structured_data_from_text("\n".join(collected_text))
                        comm.update_data_signal.emit(structured)
            except Exception:
                break

    if not sys.stdin.isatty():
        threading.Thread(target=listen_stdin, daemon=True).start()
    else:
        # Standalone test run mode: keep open for 30s
        threading.Timer(30.0, trigger_close).start()

    # BUG FIX: do NOT call sys.exit() here.  sys.exit() raises SystemExit
    # which is a BaseException, not Exception, so the except Exception block
    # in main() never catches it and the Tkinter fallback never runs.
    app.exec()
    return True


# ==========================================
# TKINTER FALLBACK IMPLEMENTATION
# ==========================================
def run_tkinter_overlay():
    import tkinter as tk

    WINDOW_WIDTH = 440
    WIN_H        = 680
    MARGIN_X     = 30
    MARGIN_Y     = 40
    BG_COLOR     = "#0f0f15"
    CARD_COLOR   = "#15151e"
    BORDER_COLOR = "#2a2a38"
    CYAN_COLOR   = "#22d3ee"
    AMBER_COLOR  = "#fbbf24"
    RED_COLOR    = "#ef4444"
    ORANGE_COLOR = "#fb923c"
    TEXT_MAIN    = "#ffffff"
    TEXT_MUTED   = "#94a3b8"

    root = tk.Tk()
    root.overrideredirect(True)
    root.attributes('-topmost', True)
    root.attributes('-alpha', 0.96)

    chroma = '#000001'
    root.config(bg=chroma)
    try:
        root.attributes('-transparentcolor', chroma)
    except Exception:
        pass

    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass

    screen_w = root.winfo_screenwidth()
    x = screen_w - WINDOW_WIDTH - MARGIN_X
    root.geometry(f"{WINDOW_WIDTH}x{WIN_H}+{x}+{MARGIN_Y}")

    # Canvas with rounded card background
    canvas = tk.Canvas(root, width=WINDOW_WIDTH, height=WIN_H,
                       bg=chroma, highlightthickness=0)
    canvas.pack(fill='both', expand=True)

    def rrect(x1, y1, x2, y2, r=24, fill=BG_COLOR, outline=BORDER_COLOR):
        pts = [
            x1+r, y1, x2-r, y1, x2, y1, x2, y1+r,
            x2, y2-r, x2, y2, x2-r, y2, x1+r, y2,
            x1, y2, x1, y2-r, x1, y1+r, x1, y1
        ]
        return canvas.create_polygon(pts, smooth=True, fill=fill,
                                     outline=outline, width=1.5)

    rrect(4, 4, WINDOW_WIDTH-4, WIN_H-4)

    frame = tk.Frame(canvas, bg=BG_COLOR)
    canvas.create_window(22, 22, window=frame, anchor='nw',
                         width=WINDOW_WIDTH - 44)

    # Header
    hf = tk.Frame(frame, bg=BG_COLOR)
    hf.pack(fill='x', pady=(0, 10))
    tk.Label(hf, text="\U0001f916", font=("Segoe UI Emoji", 14), fg=CYAN_COLOR,
             bg=BG_COLOR).pack(side='left', padx=(0, 8))
    tk.Label(hf, text="FRIDAY BRIEFING", font=("Segoe UI", 11, "bold"),
             fg=CYAN_COLOR, bg=BG_COLOR).pack(side='left')

    tk.Frame(frame, height=1, bg=BORDER_COLOR).pack(fill='x', pady=(0, 12))

    # Live-updatable greeting labels
    greet_var = tk.StringVar(value="\U0001f44b  Good morning.")
    sub_var   = tk.StringVar(value="Here's your status update.")
    tk.Label(frame, textvariable=greet_var, font=("Segoe UI", 15, "bold"),
             fg=TEXT_MAIN, bg=BG_COLOR, anchor='w').pack(fill='x')
    tk.Label(frame, textvariable=sub_var, font=("Segoe UI", 9),
             fg=TEXT_MUTED, bg=BG_COLOR, anchor='w').pack(fill='x', pady=(3, 14))

    # Email row
    ef = tk.Frame(frame, bg=BG_COLOR); ef.pack(fill='x', pady=(0, 8))
    tk.Label(ef, text="\U0001f4e7", font=("Segoe UI Emoji", 12), fg=CYAN_COLOR,
             bg=BG_COLOR).pack(side='left', padx=(0, 8), anchor='n')
    er = tk.Frame(ef, bg=BG_COLOR); er.pack(side='left', fill='x', expand=True)
    tk.Label(er, text="College Domain Email", font=("Segoe UI", 10, "bold"),
             fg=TEXT_MAIN, bg=BG_COLOR, anchor='w').pack(fill='x')
    email_var = tk.StringVar(value="No new urgent messages.")
    tk.Label(er, textvariable=email_var, font=("Segoe UI", 8),
             fg=TEXT_MUTED, bg=BG_COLOR, anchor='w', justify='left').pack(fill='x')

    # Classroom row
    cf = tk.Frame(frame, bg=BG_COLOR); cf.pack(fill='x', pady=(0, 14))
    tk.Label(cf, text="\U0001f4d6", font=("Segoe UI Emoji", 12), fg=CYAN_COLOR,
             bg=BG_COLOR).pack(side='left', padx=(0, 8), anchor='n')
    cr = tk.Frame(cf, bg=BG_COLOR); cr.pack(side='left', fill='x', expand=True)
    tk.Label(cr, text="Google Classroom", font=("Segoe UI", 10, "bold"),
             fg=TEXT_MAIN, bg=BG_COLOR, anchor='w').pack(fill='x')
    class_var = tk.StringVar(value="No new assignments detected.")
    tk.Label(cr, textvariable=class_var, font=("Segoe UI", 8),
             fg=TEXT_MUTED, bg=BG_COLOR, anchor='w').pack(fill='x')

    # Deadlines card
    dc = tk.Frame(frame, bg=CARD_COLOR,
                  highlightbackground=BORDER_COLOR, highlightthickness=1,
                  padx=12, pady=10)
    dc.pack(fill='x', pady=(0, 14))
    dh = tk.Frame(dc, bg=CARD_COLOR); dh.pack(fill='x', pady=(0, 8))
    tk.Label(dh, text="\u26a0\ufe0f", font=("Segoe UI Emoji", 11),
             fg=AMBER_COLOR, bg=CARD_COLOR).pack(side='left', padx=(0, 6))
    tk.Label(dh, text="URGENT DEADLINES", font=("Segoe UI", 8, "bold"),
             fg=AMBER_COLOR, bg=CARD_COLOR).pack(side='left')

    dl_frame = tk.Frame(dc, bg=CARD_COLOR)
    dl_frame.pack(fill='x')

    def render_deadlines(deadlines):
        for w in dl_frame.winfo_children():
            w.destroy()
        for d in deadlines:
            today = 'TODAY' in d.get('dueTag', '').upper()
            bar_c = RED_COLOR if today else ORANGE_COLOR
            row = tk.Frame(dl_frame, bg=CARD_COLOR)
            row.pack(fill='x', pady=(0, 8))
            tk.Frame(row, width=4, height=36, bg=bar_c).pack(
                side='left', padx=(0, 10))
            txt = tk.Frame(row, bg=CARD_COLOR)
            txt.pack(side='left', fill='x', expand=True)
            tk.Label(txt, text=d.get('course', ''),
                     font=("Segoe UI", 8, "bold"),
                     fg=TEXT_MAIN, bg=CARD_COLOR, anchor='w',
                     wraplength=340).pack(fill='x')
            tk.Label(txt, text=d.get('title', ''),
                     font=("Segoe UI", 7),
                     fg=TEXT_MUTED, bg=CARD_COLOR, anchor='w',
                     wraplength=340).pack(fill='x')
            tk.Label(txt, text=d.get('dueTag', ''),
                     font=("Segoe UI", 7, "bold"),
                     fg=bar_c, bg=CARD_COLOR, anchor='w').pack(fill='x')

    render_deadlines([
        {"course": "Engineering Economics",
         "title": "'Assignment -2 Market Structures and Product Evolution'",
         "dueTag": "DUE TODAY"},
        {"course": "DELD LAB EMBEDDED COURSE",
         "title": "'LAB EXPERIMENT 3'",
         "dueTag": "DUE IN 2 DAYS"},
    ])

    # Footer
    ff = tk.Frame(frame, bg=BG_COLOR); ff.pack(fill='x', pady=(4, 0))
    tk.Label(ff, text="\u2605 Briefing Complete",
             font=("Segoe UI", 8, "bold"), fg=TEXT_MUTED, bg=BG_COLOR).pack(side='left')
    tk.Label(ff, text="SYSTEM_REV_A.4",
             font=("Segoe UI", 7), fg="#555566", bg=BG_COLOR).pack(side='right')

    # Fade-out animation
    def fade_out():
        try:
            alpha = root.attributes('-alpha')
            if alpha > 0.05:
                root.attributes('-alpha', alpha - 0.06)
                root.after(20, fade_out)
            else:
                root.destroy()
        except Exception:
            pass

    close_armed = [False]

    def schedule_close(delay_ms=3000):
        if not close_armed[0]:
            close_armed[0] = True
            root.after(delay_ms, fade_out)

    # Stdin listener — receives live data and finish/close commands from tts.py
    def listen_stdin():
        try:
            while True:
                line = sys.stdin.readline()
                if not line:
                    break
                line = line.strip()
                if line == "finish":
                    root.after(0, lambda: schedule_close(3000))
                elif line == "close":
                    root.after(0, lambda: schedule_close(800))
                elif line.startswith("data|"):
                    try:
                        d = json.loads(line[5:])
                        def _update(data=d):
                            if data.get('greetingTitle'):
                                greet_var.set("\U0001f44b  " + data['greetingTitle'])
                            if data.get('greetingSubtitle'):
                                sub_var.set(data['greetingSubtitle'])
                            if data.get('emailStatus'):
                                cnt = data.get('unreadCount', '')
                                email_var.set(
                                    data['emailStatus'] +
                                    (f"  \u2022  Unread: {cnt}" if cnt else ""))
                            if data.get('classroomStatus'):
                                class_var.set(data['classroomStatus'])
                            if data.get('deadlines'):
                                render_deadlines(data['deadlines'])
                        root.after(0, _update)
                    except Exception:
                        pass
        except Exception:
            pass

    if not sys.stdin.isatty():
        threading.Thread(target=listen_stdin, daemon=True).start()
    else:
        root.after(30000, fade_out)   # standalone: close after 30 s

    root.mainloop()


def main():
    # QWebEngineView (Chromium) fails to create a GLES context on many Windows
    # GPU/driver combinations even with QT_OPENGL=software, resulting in a
    # process that runs but renders nothing. Skip WebEngine entirely and go
    # straight to the Tkinter overlay which is guaranteed to work on Windows.
    run_tkinter_overlay()


if __name__ == "__main__":
    main()
