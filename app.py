"""
Workplace – Desktop-App für Windows.

Startet den lokalen Server (server.py), öffnet das Hauptfenster und das
Schwebefenster, legt das Symbol unten rechts in die Taskleiste, registriert
die Tastenkürzel und zeigt Erinnerungen als Windows-Meldungen.

Start ohne Fenster (Autostart):  pythonw app.py --hidden
"""
import faulthandler
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import traceback
from pathlib import Path

if sys.platform == "darwin":       # auf dem Mac übernimmt app_mac.py (Menüleiste, Spickzettel, Tastenkürzel ohne Windows-Schnittstellen)
    sys.argv[0] = str(Path(__file__).resolve().with_name("app_mac.py"))
    import runpy
    runpy.run_path(sys.argv[0], run_name="__main__")
    sys.exit(0)

APP_DIR = Path(__file__).resolve().parent
LOCAL = Path(os.environ.get("LOCALAPPDATA") or Path.home())
if "BRIEFING_DATA" not in os.environ:
    # ab 2.0.37 heißt der Datenordner „Workplace“. Kommt das Update über den Update-Knopf, zieht die App ihn beim Start um
    # (umbenennen, nichts löschen); klappt das nicht, bleibt der alte Ordner in Gebrauch.
    _new, _old = LOCAL / "Workplace", LOCAL / "Briefing Cockpit"
    if not _new.exists() and _old.exists():
        try:
            _old.rename(_new)
        except OSError:
            _new = _old
    os.environ["BRIEFING_DATA"] = str(_new)
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")      # Spracherkennung: unnötige Warnungen im Protokoll vermeiden
DATA_DIR = Path(os.environ["BRIEFING_DATA"])
(DATA_DIR / "logs").mkdir(parents=True, exist_ok=True)

# pythonw hat keine Konsole: alles ins Protokoll schreiben
_log = open(DATA_DIR / "logs" / "app.log", "a", encoding="utf-8", buffering=1)
sys.stdout = sys.stderr = _log
print("\n==== Start %s, Version %s ====" % (time.strftime("%Y-%m-%d %H:%M:%S"),
      (APP_DIR / "version.txt").read_text(encoding="utf-8").strip() if (APP_DIR / "version.txt").exists() else "dev"))
faulthandler.dump_traceback_later(90, file=_log)      # bleibt der Start stehen, steht im Protokoll, an welcher Stelle; after_start hebt es auf
sys.path.insert(0, str(APP_DIR))

import ctypes                     # noqa: E402
from ctypes import wintypes       # noqa: E402

user32, kernel32, shell32 = ctypes.windll.user32, ctypes.windll.kernel32, ctypes.windll.shell32
AUMID = "Workplace.Desktop"
NO_WINDOW = 0x08000000
ICON = APP_DIR / "assets" / "icon.ico"
FLOAT_TITLE = "work/place · Schwebefenster"
MAIN_TITLE = "work/place"


def msgbox(text, title="work/place"):
    user32.MessageBoxW(None, text, title, 0x40)


# ----------------------------------------------------------------- nur eine Instanz
def single_instance():
    for _ in range(40 if "--restart" in sys.argv else 1):
        h = kernel32.CreateMutexW(None, False, "WorkplaceDesktopApp")
        if kernel32.GetLastError() != 183:           # ERROR_ALREADY_EXISTS
            return h
        kernel32.CloseHandle(h)
        time.sleep(0.5)
    # läuft schon: das vorhandene Fenster nach vorn holen
    try:
        import urllib.request
        cfg = json.loads((DATA_DIR / "config.json").read_text(encoding="utf-8-sig"))
        rq = urllib.request.Request("http://127.0.0.1:%d/api/app" % int(cfg.get("port", 8765)),
                                    data=json.dumps({"action": "show_main"}).encode(),
                                    headers={"X-Cockpit": "1", "Content-Type": "application/json"})
        urllib.request.urlopen(rq, timeout=5)
    except Exception:
        pass
    sys.exit(0)


_mutex = single_instance()
try:
    shell32.SetCurrentProcessExplicitAppUserModelID(AUMID)
except Exception:
    pass

import server as S               # noqa: E402
import dokfenster                # noqa: E402
import webview                   # noqa: E402


# Englische Oberfläche: Taskleisten-Menü und Windows-Meldungen (die Seiten übersetzt web/i18n)
_EN = {"Version %s liegt bereit. Ich installiere sie jetzt, die App startet neu.": "Version %s is ready. Installing it now, the app will restart.", "Installiert ist %s, das ist die neueste Version.": "%s is installed, that is the latest version.", "Schwebefenster zeigen oder ausblenden": "Show or hide floating window", "Workplace öffnen\tStrg+Alt+C": "Open Workplace\tCtrl+Alt+C", "Aufnahme starten\tStrg+Alt+Leer": "Start recording\tCtrl+Alt+Space", "Gedanke festhalten\tStrg+Alt+N": "Capture a thought\tCtrl+Alt+N", "Klicks gehen durch das Schwebefenster": "Clicks pass through the floating window", "Vorbereitung": "Preparation", "Heute jetzt vorbereiten": "Prepare today now", "Nächsten Arbeitstag schon vorbereiten": "Prepare next working day now", "Nicht stören": "Do not disturb", "  (an)": "  (on)", "1 Stunde": "1 hour", "Bis morgen früh": "Until tomorrow morning", "Aus": "Off", "Neu laden": "Reload", "Nach Update suchen": "Check for update", "Einstellungen": "Settings", "Beenden": "Quit", "Jetzt einsprechen": "Dictate now", "Nicht nötig": "Not needed", "Anmelden": "Sign in", "Öffnen": "Open", "Vorbereitung gestartet": "Preparation started", "Update verfügbar": "Update available", "Update nicht geprüft": "Update not checked", "GitHub ist gerade nicht erreichbar. Bitte die Internetverbindung prüfen und später noch einmal versuchen.": "GitHub cannot be reached right now. Please check the internet connection and try again later.", "GitHub nimmt gerade keine weiteren Anfragen an. Bitte in einer Stunde noch einmal versuchen.": "GitHub is not accepting any more requests right now. Please try again in an hour.", "Das Paket von GitHub ist unvollständig oder beschädigt. Es wurde nichts verändert. Bitte noch einmal versuchen.": "The package from GitHub is incomplete or damaged. Nothing was changed. Please try again.", "Das Update wird gerade schon geladen.": "The update is already being downloaded.", "Kein Update": "No update", "Update fehlgeschlagen": "Update failed"}


def T(s):
    try:
        return _EN.get(s, s) if S.ui_lang() == "en" else s
    except Exception:
        return s

STATE = {"quitting": False, "float_visible": False, "float_docked": False, "hidden_by_meeting": False,
         "float_size": (330, 470), "level": None, "hotkeys": {}}
main_win = float_win = tray = None


# ----------------------------------------------------------------- Fenster-Hilfen
def hwnd_of(win, title):
    try:
        return int(win.native.Handle.ToInt64())
    except Exception:
        return user32.FindWindowW(None, title) or None


def scale():
    try:
        return user32.GetDpiForSystem() / 96.0
    except Exception:
        return 1.0


def work_area():
    r = wintypes.RECT()
    user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(r), 0)
    s = scale()
    return r.left / s, r.top / s, r.right / s, r.bottom / s


def apply_float_flags():
    A = S.load_cfg()["app"]
    h = hwnd_of(float_win, FLOAT_TITLE)
    if not h:
        return
    try:   # unsichtbar beim Bildschirmteilen (Windows 10 2004 und neuer)
        user32.SetWindowDisplayAffinity(h, 0x11 if A["float_hide_share"] else 0)
    except Exception as ex:
        print("Anzeige-Schutz:", ex)
    GWL_EXSTYLE, WS_EX_LAYERED, WS_EX_TRANSPARENT, WS_EX_TOOLWINDOW = -20, 0x80000, 0x20, 0x80
    st0 = user32.GetWindowLongW(h, GWL_EXSTYLE)
    st = st0 | WS_EX_TOOLWINDOW                                               # kein eigener Knopf in der Taskleiste
    if A["float_clickthrough"]:
        if not st0 & WS_EX_LAYERED:
            STATE["layered_added"] = True
        st |= WS_EX_LAYERED | WS_EX_TRANSPARENT
    else:
        st &= ~WS_EX_TRANSPARENT
        if STATE.get("layered_added"):
            st &= ~WS_EX_LAYERED
            STATE["layered_added"] = False
    if st != st0:
        user32.SetWindowLongW(h, GWL_EXSTYLE, st)
        user32.SetWindowPos(h, None, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0004 | 0x0010 | 0x0020)
    set_alpha(A["float_opacity"])
    try:   # runde Ecken wie bei Windows 11
        pref = ctypes.c_int(2)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(h, 33, ctypes.byref(pref), 4)
    except Exception:
        pass


def apply_main_flags():
    """Hauptfenster beim Bildschirmteilen unsichtbar (Einstellung main_hide_share, Standard an)."""
    try:
        h = hwnd_of(main_win, MAIN_TITLE)
        if h:
            user32.SetWindowDisplayAffinity(h, 0x11 if S.load_cfg()["app"].get("main_hide_share", True) else 0)
    except Exception as ex:
        print("Anzeige-Schutz Hauptfenster:", ex)


def set_alpha(a):
    """Durchsicht des Schwebefensters über die Fensterdeckkraft (0,35 bis 1)."""
    h = hwnd_of(float_win, FLOAT_TITLE)
    if not h:
        return
    a = max(0.35, min(1.0, float(a)))
    GWL_EXSTYLE, WS_EX_LAYERED = -20, 0x80000
    st = user32.GetWindowLongW(h, GWL_EXSTYLE)
    if a >= 0.995 and not S.load_cfg()["app"]["float_clickthrough"]:
        if st & WS_EX_LAYERED:
            user32.SetWindowLongW(h, GWL_EXSTYLE, st & ~WS_EX_LAYERED)
        return
    if not st & WS_EX_LAYERED:
        user32.SetWindowLongW(h, GWL_EXSTYLE, st | WS_EX_LAYERED)
    user32.SetLayeredWindowAttributes(h, 0, int(a * 255), 2)                       # LWA_ALPHA


def bring_to_front(win, title):
    try:
        win.show()
        win.restore()
        h = hwnd_of(win, title)
        if h:
            user32.ShowWindow(h, 9)
            user32.SetForegroundWindow(h)
    except Exception:
        traceback.print_exc()


# ----------------------------------------------------------------- Hooks für den Server
def show_main(arg=None):
    print("Hauptfenster zeigen", arg or "")
    bring_to_front(main_win, MAIN_TITLE)
    if not STATE.get("maximized_once"):
        STATE["maximized_once"] = True
        try:
            main_win.maximize()
        except Exception:
            pass
    if arg:
        try:
            main_win.evaluate_js("window.nav && nav(%s)" % json.dumps(str(arg)))
        except Exception:
            traceback.print_exc()


def _rect(h, client=False):
    r = wintypes.RECT()
    (user32.GetClientRect if client else user32.GetWindowRect)(h, ctypes.byref(r))
    return r


def _work_area_raw():
    r = wintypes.RECT()
    user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(r), 0)
    return r


def _place(h, w, hh, docked):
    """Setzt Größe (und beim Andocken die Lage) direkt in Fensterpixeln, unabhängig von der Skalierung."""
    if docked:
        wa = _work_area_raw()
        m = int(12 * STATE.get("fy", 1))
        x, y = wa.right - w - m, wa.bottom - hh - m
        STATE["docking"] = True
        threading.Timer(0.8, lambda: STATE.update(docking=False)).start()
    else:
        r = _rect(h)
        x, y = r.left, r.top
    user32.SetWindowPos(h, None, int(x), int(y), int(w), int(hh), 0x0004 | 0x0010)     # SWP_NOZORDER | SWP_NOACTIVATE


def float_dock():
    h = hwnd_of(float_win, FLOAT_TITLE)
    if not h:
        return
    r = _rect(h)
    STATE["float_docked"] = True
    _place(h, r.right - r.left, r.bottom - r.top, True)
    print("Schwebefenster angedockt", (r.right - r.left, r.bottom - r.top))


def show_float(mode=None):
    if mode == "dock" or not STATE["float_visible"] and mode != "free":
        A = S.load_cfg()["app"]
        px, py = A.get("float_px"), A.get("float_py")
        h = hwnd_of(float_win, FLOAT_TITLE)
        if mode == "dock" or px is None or not h or not visible_point(px + 40, py + 10):
            float_dock()
        else:
            user32.SetWindowPos(h, None, int(px), int(py), 0, 0, 0x0001 | 0x0004 | 0x0010)
            STATE["float_docked"] = False
    float_win.show()
    print("Schwebefenster gezeigt, Modus", mode, "Fenster", hwnd_of(float_win, FLOAT_TITLE))
    STATE["float_visible"], STATE["hidden_by_meeting"] = True, False
    apply_float_flags()
    try:   # Höhe nach dem Einblenden neu messen (sonst bleibt der untere Rand manchmal abgeschnitten)
        float_win.evaluate_js("window.sizeNow && sizeNow()")
    except Exception:
        pass
    if mode in ("capture", "rec"):
        float_win.evaluate_js("window.fl && fl(%s)" % json.dumps(mode))


def toggle_float(arg=None):
    if STATE["float_visible"]:
        float_win.hide()
        STATE["float_visible"] = False
    else:
        show_float("dock" if arg == "dock" else None)


def hover_watch():
    """Spickzettel voll sichtbar, solange die Maus darüber ist. Windows meldet das Darüberfahren dem
    Fenster sonst erst nach einem Klick; deshalb prüft die App selbst alle 0,15 Sekunden die Mausposition."""
    inside_before, op, op_t = None, 0.82, 0.0
    while not STATE["quitting"]:
        time.sleep(0.15)
        try:
            if not STATE["float_visible"]:
                inside_before = None
                continue
            if time.time() - op_t > 5:
                op, op_t = float(S.load_cfg()["app"]["float_opacity"]), time.time()
            if op >= 0.995:
                continue
            h = hwnd_of(float_win, FLOAT_TITLE)
            if not h:
                continue
            pt, r = wintypes.POINT(), _rect(h)
            user32.GetCursorPos(ctypes.byref(pt))
            inside = r.left <= pt.x < r.right and r.top <= pt.y < r.bottom
            if inside != inside_before:
                set_alpha(1.0 if inside else op)
                inside_before = inside
        except Exception:
            time.sleep(2)


def float_opacity(v):
    try:
        set_alpha(v)
    except Exception:
        traceback.print_exc()


def float_hover(on):
    try:
        set_alpha(1.0 if on else S.load_cfg()["app"]["float_opacity"])
    except Exception:
        pass


def float_flags(flags):
    apply_float_flags()
    if "float_compact" in flags:
        try:
            float_win.evaluate_js("window.setCompact && setCompact(%s, true)" % ("true" if flags["float_compact"] else "false"))
        except Exception:
            pass
    update_menu()


def float_size(arg):
    """Höhe nach Inhalt. Die Seite meldet ihre Maße in CSS-Pixeln, das Fenster rechnet in echte Pixel um."""
    h = hwnd_of(float_win, FLOAT_TITLE)
    if not h:
        return
    try:
        css_h, iw, ih = float(arg["h"]), float(arg.get("iw") or 0), float(arg.get("ih") or 0)
    except Exception:
        return
    c = _rect(h, client=True)
    s0 = scale()
    fx = (c.right / iw) if iw else s0
    fy = (c.bottom / ih) if ih else s0
    # Mitten in einer Größenänderung passen Fenstergröße und gemeldete Seitengröße nicht zusammen (Faktor 24 oder 0,2):
    # dann gilt die Bildschirm-Skalierung, sonst springt das Fenster hin und her
    fx = fx if 0.8 * s0 <= fx <= 1.25 * s0 else s0
    fy = fy if 0.8 * s0 <= fy <= 1.25 * s0 else s0
    STATE["fy"] = fy
    want_w, want_h = int(340 * fx + 0.5), max(30, min(int(950 * fy), int(css_h * fy + 0.5)))
    r = _rect(h)
    if (r.right - r.left, r.bottom - r.top) == (want_w, want_h):
        return
    _place(h, want_w, want_h, STATE["float_docked"])
    for t in (0.25, 1.2):
        threading.Timer(t, float_repaint).start()
    print("Schwebefenster Größe", (want_w, want_h), "Faktor", round(fx, 3), round(fy, 3))


def float_repaint():
    """Nach einer Größenänderung zeichnet Windows ein halb durchsichtiges Fenster manchmal nicht neu: der neue
    Bereich unten bleibt leer, bis die Maus darüberfährt. Daher hier dasselbe wie beim Darüberfahren:
    Durchsicht kurz neu setzen und das Fenster komplett neu zeichnen lassen."""
    try:
        h = hwnd_of(float_win, FLOAT_TITLE)
        if not h:
            return
        GWL_EXSTYLE, WS_EX_LAYERED = -20, 0x80000
        st = user32.GetWindowLongW(h, GWL_EXSTYLE)
        if st & WS_EX_LAYERED:
            a = ctypes.c_ubyte(255)
            user32.GetLayeredWindowAttributes(h, None, ctypes.byref(a), None)
            user32.SetWindowLongW(h, GWL_EXSTYLE, st & ~WS_EX_LAYERED)
            user32.SetWindowLongW(h, GWL_EXSTYLE, st | WS_EX_LAYERED)
            user32.SetLayeredWindowAttributes(h, 0, int(a.value) or 209, 2)
        user32.RedrawWindow(h, None, None, 0x0001 | 0x0080 | 0x0100 | 0x0400)   # INVALIDATE | ALLCHILDREN | UPDATENOW | FRAME
    except Exception:
        pass


def visible_point(x, y):
    """Liegt der Punkt (Fensterpixel) auf einem angeschlossenen Bildschirm?"""
    return bool(user32.MonitorFromPoint(wintypes.POINT(int(x), int(y)), 0))


def float_drag(arg=None):
    """Zieht das Schwebefenster mit der Maus, in echten Fensterpixeln (unabhängig von der Skalierung)."""
    if STATE.get("dragging"):
        return
    h = hwnd_of(float_win, FLOAT_TITLE)
    if not h:
        return
    STATE["dragging"] = True

    def run():
        try:
            p0 = wintypes.POINT()
            user32.GetCursorPos(ctypes.byref(p0))
            r0 = _rect(h)
            moved = False
            while user32.GetAsyncKeyState(0x01) & 0x8000:
                p = wintypes.POINT()
                user32.GetCursorPos(ctypes.byref(p))
                dx, dy = p.x - p0.x, p.y - p0.y
                if dx or dy:
                    moved = True
                    user32.SetWindowPos(h, None, r0.left + dx, r0.top + dy, 0, 0, 0x0001 | 0x0004 | 0x0010)
                time.sleep(0.012)
            if moved:
                r = _rect(h)
                STATE["float_docked"] = False
                S.save_cfg_patch({"float_px": r.left, "float_py": r.top, "float_x": None, "float_y": None})
                print("Schwebefenster verschoben nach", (r.left, r.top))
        except Exception:
            traceback.print_exc()
        finally:
            STATE["dragging"] = False
    threading.Thread(target=run, daemon=True).start()


def on_float_moved(x, y):
    pass   # Position merkt sich float_drag in Fensterpixeln


# ----------------------------------------------------------------- Meldungen
_toaster = None


def setup_toasts():
    global _toaster
    try:
        import winreg
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, "SOFTWARE\\Classes\\AppUserModelId\\" + AUMID) as k:
            winreg.SetValueEx(k, "DisplayName", 0, winreg.REG_SZ, "work/place")
            winreg.SetValueEx(k, "IconUri", 0, winreg.REG_SZ, str(ICON))
        from windows_toasts import InteractableWindowsToaster
        _toaster = InteractableWindowsToaster("work/place", AUMID)
    except Exception as ex:
        print("Windows-Meldungen nicht verfügbar, nutze einfache Meldungen:", ex)
        _toaster = None


def notify(title, body, action=""):
    tag = {}

    def handle(args=None):
        a = getattr(args, "arguments", None) or ""
        if not a or a == tag.get("t"):     # Klick auf die Meldung selbst
            a = action
        if a == "dismiss":
            return
        if a.startswith("rec:"):
            if a.startswith("rec:nach:"):
                show_main(a)
            else:
                show_float("rec")
        elif a == "login":
            try:
                S.claude_login()
            except Exception as ex:
                print(ex)
        else:
            show_main(a or None)
    if _toaster:
        try:
            from windows_toasts import Toast, ToastButton
            t = Toast([title, body], on_activated=handle)
            tag["t"] = t.tag
            if action.startswith("rec:"):
                t.AddAction(ToastButton(T("Jetzt einsprechen"), action))
                t.AddAction(ToastButton(T("Nicht nötig"), "dismiss"))
            elif action == "login":
                t.AddAction(ToastButton(T("Anmelden"), "login"))
            elif action:
                t.AddAction(ToastButton(T("Öffnen"), action))
            _toaster.show_toast(t)
            return
        except Exception:
            traceback.print_exc()
    try:
        tray.notify(body[:250], title[:60])
    except Exception:
        traceback.print_exc()


# ----------------------------------------------------------------- Taskleisten-Symbol
import pystray                   # noqa: E402
import icons                     # noqa: E402


def status_changed(amp=None):
    try:
        level = "bl" if S.REC.state == "recording" else (amp or S.ampel())["level"]
        title = (amp or S.ampel())["title"]
        if tray and level != STATE["level"]:
            tray.icon = icons.make(level, 64)
            STATE["level"] = level
        if tray:
            tray.title = ("Workplace · Aufnahme läuft" if level == "bl" else "Workplace · " + title)[:120]
    except Exception:
        traceback.print_exc()


def dnd(mode):
    def f(icon=None, item=None):
        import datetime as dt
        until = None
        if mode == "1h":
            until = (dt.datetime.now() + dt.timedelta(hours=1)).isoformat(timespec="minutes")
        elif mode == "morning":
            until = dt.datetime.combine(dt.date.today() + dt.timedelta(days=1), dt.time(7, 0)).isoformat(timespec="minutes")
        S.state_update(lambda st: st.__setitem__("dnd_until", until))
        update_menu()
    return f


def prep_day(which):
    def f(icon=None, item=None):
        import datetime as dt
        d = dt.date.today() if which == "today" else S.c.next_workday(dt.date.today())
        S.state_update(lambda st: st.__setitem__("force_days", sorted(set(st.get("force_days", []) + [d.isoformat()]))[-10:]))
        cfg = S.load_cfg()
        S.tick_preps(dict(cfg, app=dict(cfg["app"], prep_from="00:00", prep_until="23:59")), S._ui["data"], dt.datetime.now())
        notify(T("Vorbereitung gestartet"), ("The AI is preparing %s." if S.ui_lang() == "en" else "Die KI bereitet %s vor.") % (("today" if S.ui_lang() == "en" else "heute") if which == "today" else d.strftime("%d.%m.")))
    return f


def toggle_click(icon=None, item=None):
    A = S.load_cfg()["app"]
    S.save_cfg_patch({"float_clickthrough": not A["float_clickthrough"]})
    apply_float_flags()
    update_menu()


def build_menu():
    st = S.state_get()
    M = pystray.MenuItem
    return pystray.Menu(
        M(T("Schwebefenster zeigen oder ausblenden"), lambda i, it: toggle_float("dock"), default=True),
        M(T("Workplace öffnen\tStrg+Alt+C"), lambda i, it: show_main()),
        M(T("Aufnahme starten\tStrg+Alt+Leer"), lambda i, it: show_float("rec")),
        M(T("Gedanke festhalten\tStrg+Alt+N"), lambda i, it: show_float("capture")),
        pystray.Menu.SEPARATOR,
        M(T("Klicks gehen durch das Schwebefenster"), toggle_click, checked=lambda it: S.load_cfg()["app"]["float_clickthrough"]),
        pystray.Menu.SEPARATOR,
        M(T("Vorbereitung"), pystray.Menu(M(T("Heute jetzt vorbereiten"), prep_day("today")),
                                       M(T("Nächsten Arbeitstag schon vorbereiten"), prep_day("next")))),
        M(T("Nicht stören") + (T("  (an)") if st.get("dnd_until") else ""), pystray.Menu(
            M(T("1 Stunde"), dnd("1h")), M(T("Bis morgen früh"), dnd("morning")), M(T("Aus"), dnd("off")))),
        pystray.Menu.SEPARATOR,
        M(T("Neu laden"), lambda i, it: restart()),
        M(T("Nach Update suchen"), lambda i, it: check_update()),
        M(T("Einstellungen"), lambda i, it: show_main("settings")),
        M(T("Beenden"), lambda i, it: quit_app()),
    )


def update_menu():
    try:
        tray.menu = build_menu()
        tray.update_menu()
    except Exception:
        pass


def check_update():
    u = S.update_check()
    if u["newer"]:
        notify(T("Update verfügbar"), (T("Version %s liegt bereit. Ich installiere sie jetzt, die App startet neu.")) % u["available"])
        try:
            folder = S.update_folder(u)
        except Exception as ex:
            traceback.print_exc()
            notify(T("Update fehlgeschlagen"), T(str(ex))[:200])
            return
        apply_update(folder)
    elif u.get("error"):
        notify(T("Update nicht geprüft"), T(u["error"]))
    else:
        notify(T("Kein Update"), (T("Installiert ist %s, das ist die neueste Version.")) % u["installed"])


# ----------------------------------------------------------------- Tastenkürzel
HOTKEYS = {1: (0x0002 | 0x0001, 0x20, "Strg+Alt+Leertaste", lambda: show_float("rec")),
           2: (0x0002 | 0x0001, 0x4E, "Strg+Alt+N", lambda: show_float("capture")),
           3: (0x0002 | 0x0001, 0x43, "Strg+Alt+C", lambda: show_main()),
           4: (0x0002 | 0x0001, 0x48, "Strg+Alt+H", lambda: toggle_float())}
_hk_thread = {"id": None}


def hotkey_loop():
    _hk_thread["id"] = kernel32.GetCurrentThreadId()
    res = {}
    for i, (mod, vk, name, _) in HOTKEYS.items():
        ok = user32.RegisterHotKey(None, i, mod | 0x4000, vk)       # MOD_NOREPEAT
        res[name] = True if ok else "belegt von einem anderen Programm"
    STATE["hotkeys"] = res
    msg = wintypes.MSG()
    while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
        if msg.message == 0x0312 and msg.wParam in HOTKEYS:        # WM_HOTKEY
            try:
                threading.Thread(target=HOTKEYS[msg.wParam][3], daemon=True).start()
            except Exception:
                traceback.print_exc()
    for i in HOTKEYS:
        user32.UnregisterHotKey(None, i)
    STATE["hotkeys"] = {}


def hotkeys(on):
    if on and not _hk_thread["id"]:
        threading.Thread(target=hotkey_loop, daemon=True).start()
    elif not on and _hk_thread["id"]:
        user32.PostThreadMessageW(_hk_thread["id"], 0x0012, 0, 0)  # WM_QUIT
        _hk_thread["id"] = None


# ----------------------------------------------------------------- Autostart, Update, Neustart, Beenden
STARTUP = Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup" / "Workplace.lnk"
STARTUP_BC = STARTUP.with_name("Briefing Cockpit.lnk")    # Name bis 2.0.36


def pythonw():
    p = Path(sys.executable)
    w = p.with_name("pythonw.exe")
    return str(w if w.exists() else p)


STARTER = APP_DIR / "Workplace.exe"   # eigener Starter (install.ps1 baut ihn aus starter/Workplace.cs)


def set_autostart(on):
    if on:
        if STARTER.exists():
            tgt, args = STARTER, "--hidden"
        else:
            tgt, args = pythonw(), '\"%s\" --hidden' % (APP_DIR / "app.py")
        ps = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut('%s');$s.TargetPath='%s';$s.Arguments='%s';"
              "$s.WorkingDirectory='%s';$s.IconLocation='%s';$s.Save()") % (STARTUP, tgt, args, APP_DIR, ICON)
        subprocess.run(["powershell", "-NoProfile", "-Command", ps], creationflags=NO_WINDOW, timeout=30)
        if STARTUP_BC.exists():
            STARTUP_BC.unlink()
    else:
        for p in (STARTUP, STARTUP_BC):
            if p.exists():
                p.unlink()


def restart():
    cmd = [str(STARTER), "--restart"] if STARTER.exists() else [pythonw(), str(APP_DIR / "app.py"), "--restart"]
    subprocess.Popen(cmd, cwd=str(APP_DIR), creationflags=NO_WINDOW)
    quit_app()


def apply_update(src):
    src = Path(src)
    try:
        req_old = (APP_DIR / "requirements.txt").read_text(encoding="utf-8") if (APP_DIR / "requirements.txt").exists() else ""
        stamp = time.strftime("%Y%m%d-%H%M%S")
        bak = DATA_DIR / "backup" / ("programm-" + stamp)
        n = 1
        while bak.exists():
            n += 1
            bak = DATA_DIR / "backup" / ("programm-%s-%d" % (stamp, n))
        skip = (".venv", "__pycache__", ".git", ".githooks", ".github", "config.json", "aliases.json", "state.json",
                "data", "logs", "backup", "models", "UMZUG.txt")
        shutil.copytree(APP_DIR, bak, ignore=shutil.ignore_patterns(".venv", "__pycache__", ".git"))
        try:
            for item in src.iterdir():
                if item.name in skip:
                    continue
                dst = APP_DIR / item.name
                if item.is_dir():
                    shutil.copytree(item, dst, dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__", ".git"))
                else:
                    shutil.copy2(item, dst)
        except Exception:
            # halbes Update zurückrollen: Programmdateien aus der Sicherung wiederherstellen
            for item in bak.iterdir():
                dst = APP_DIR / item.name
                try:
                    if item.is_dir():
                        shutil.copytree(item, dst, dirs_exist_ok=True)
                    else:
                        shutil.copy2(item, dst)
                except Exception:
                    traceback.print_exc()
            raise
        req_new = (APP_DIR / "requirements.txt").read_text(encoding="utf-8") if (APP_DIR / "requirements.txt").exists() else ""
        if req_new != req_old:
            subprocess.run([str(Path(sys.executable).with_name("python.exe")), "-m", "pip", "install", "-q", "-r",
                            str(APP_DIR / "requirements.txt")], creationflags=NO_WINDOW, timeout=1800)
        print("Update eingespielt aus", src, "Sicherung:", bak)
        S.github_update.cleanup(DATA_DIR)      # geladenes Paket wird nicht mehr gebraucht
    except Exception as ex:
        traceback.print_exc()
        notify(T("Update fehlgeschlagen"), str(ex)[:200])
        return
    restart()


def quit_app(*a):
    STATE["quitting"] = True
    EDITOR.vor_dem_beenden()
    PROJECT.vor_dem_beenden()
    try:
        hotkeys(False)
    except Exception:
        pass
    try:
        tray.stop()
    except Exception:
        pass
    try:
        for w in list(webview.windows):
            w.destroy()
    except Exception:
        pass
    threading.Timer(1.5, lambda: os._exit(0)).start()


def settings_changed(cfg):
    if bool(cfg["app"].get("avatar_icon", True)) != bool(STATE.get("face_icon")):
        STATE["face_icon"] = bool(cfg["app"].get("avatar_icon", True))
        threading.Thread(target=apply_icons, daemon=True).start()
    apply_float_flags()
    apply_main_flags()
    EDITOR._zeigen()
    PROJECT._zeigen()
    apply_zoom()
    hotkeys(cfg["app"].get("hotkeys_on", True))
    update_menu()


# ----------------------------------------------------------------- Besprechungen: Schwebefenster ausblenden
def meeting_watch():
    import datetime as dt
    while not STATE["quitting"]:
        time.sleep(30)
        try:
            A = S.load_cfg()["app"]
            busy = S.in_meeting(S._ui["data"], dt.datetime.now())
            if A["float_hide_meeting"] and busy and STATE["float_visible"]:
                float_win.hide()
                STATE["float_visible"], STATE["hidden_by_meeting"] = False, True
            elif STATE["hidden_by_meeting"] and not busy:
                show_float()
        except Exception:
            traceback.print_exc()


# ----------------------------------------------------------------- Start
def on_closing_main():
    if STATE["quitting"]:
        return True
    threading.Thread(target=main_win.hide, daemon=True).start()     # Schließen heißt nur ausblenden
    return False


def on_closing_float():
    if STATE["quitting"]:
        return True
    threading.Thread(target=float_win.hide, daemon=True).start()
    STATE["float_visible"] = False
    return False


def promote_tray_icon():
    """Windows 11 versteckt neue Symbole im Überlauf. Unser Symbol soll dauerhaft sichtbar sein."""
    import winreg
    try:   # der tatsächliche Prozess (bei einer venv startet Windows die pythonw.exe der Python-Installation)
        k32 = ctypes.windll.kernel32
        k32.OpenProcess.restype = wintypes.HANDLE
        h = k32.OpenProcess(0x1000, False, os.getpid())
        buf, n = ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024)
        k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n))
        k32.CloseHandle(h)
        me = buf.value.lower() or pythonw().lower()
    except Exception:
        me = pythonw().lower()
    print("Taskleisten-Symbol gehört zu", me)
    for _ in range(12):
        time.sleep(5)
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Control Panel\NotifyIconSettings") as root:
                i = 0
                while True:
                    try:
                        sub = winreg.EnumKey(root, i)
                    except OSError:
                        break
                    i += 1
                    with winreg.OpenKey(root, sub, 0, winreg.KEY_READ | winreg.KEY_SET_VALUE) as k:
                        try:
                            path = winreg.QueryValueEx(k, "ExecutablePath")[0].lower()
                        except OSError:
                            continue
                        if path == me or path == pythonw().lower():
                            winreg.SetValueEx(k, "IsPromoted", 0, winreg.REG_DWORD, 1)
                            print("Taskleisten-Symbol dauerhaft sichtbar gemacht")
                            return
        except OSError:
            pass


def face_on():
    f = DATA_DIR / "gesicht.png"
    try:
        return f if S.load_cfg()["app"].get("avatar_icon", True) and f.exists() else None
    except Exception:
        return None


def apply_icons():
    """Gesicht (Avatar/Foto) oder Logo als Symbol: Taskleiste, Alt+Tab, Tray."""
    f = face_on()
    icons.set_face(f)
    ico = ICON
    if f:
        try:
            ico = DATA_DIR / "gesicht.ico"
            icons.write_ico(ico)
        except Exception as ex:
            print("Gesichts-Symbol:", ex)
            ico = ICON
    try:
        user32.LoadImageW.restype = wintypes.HANDLE
        user32.LoadImageW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT, ctypes.c_int, ctypes.c_int, wintypes.UINT]
        user32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        big = user32.LoadImageW(None, str(ico), 1, 48, 48, 0x10)
        small = user32.LoadImageW(None, str(ico), 1, 16, 16, 0x10)
        for w, title in ((main_win, MAIN_TITLE), (float_win, FLOAT_TITLE)):
            h = hwnd_of(w, title)
            if h:
                user32.SendMessageW(h, 0x0080, 1, big)
                user32.SendMessageW(h, 0x0080, 0, small)
    except Exception as ex:
        print("Fenster-Symbol:", ex)
    if tray:
        STATE["level"] = None
        status_changed()


def after_start():
    apply_icons()
    A = S.load_cfg()["app"]
    time.sleep(1.5)
    if A["float_on_start"]:
        show_float()
    else:   # durchsichtige Fenster zeigt pywebview beim Laden kurz an; dann wieder ausblenden
        float_win.hide()
        STATE["float_visible"] = False
    apply_float_flags()
    apply_main_flags()
    hotkeys(A.get("hotkeys_on", True))
    threading.Thread(target=meeting_watch, daemon=True).start()
    threading.Thread(target=hover_watch, daemon=True).start()
    threading.Thread(target=promote_tray_icon, daemon=True).start()
    status_changed()
    faulthandler.cancel_dump_traceback_later()


def pick_folder(start=""):
    """Windows-Dialog „Ordner auswählen“ im Hauptfenster. Gibt den Pfad oder None zurück."""
    kind = getattr(getattr(webview, "FileDialog", None), "FOLDER", None) or webview.FOLDER_DIALOG
    try:
        r = main_win.create_file_dialog(kind, directory=start if start and os.path.isdir(start) else "")
    except Exception:
        traceback.print_exc()
        return None
    return (r[0] if isinstance(r, (list, tuple)) else r) or None


# ---------------------------------------------------------------- Editor in eigenem Fenster (ab 2.0.87: ein Fenster für alle Dokumente)
def _editor_neu(url, titel):
    return zoomed(webview.create_window(titel, url, width=1440, height=900, min_size=(980, 620), text_select=True, background_color="#F4F7FB"))


def _editor_vorn(w):
    bring_to_front(w, dokfenster.PROJECT_TITLE if w is PROJECT.fenster else dokfenster.TITEL)


def _editor_schutz(w, zeigen=False):
    """Beim Bildschirmteilen unsichtbar wie das Hauptfenster (gleiche Einstellung), außer solange eine Präsentation läuft."""
    h = hwnd_of(w, dokfenster.PROJECT_TITLE if w is PROJECT.fenster else dokfenster.TITEL)
    if h:
        user32.SetWindowDisplayAffinity(h, 0x11 if not zeigen and S.load_cfg()["app"].get("main_hide_share", True) else 0)


EDITOR = dokfenster.Editorfenster(_editor_neu, _editor_vorn, lambda: S.load_cfg()["port"], lambda: STATE["quitting"], _editor_schutz)
PROJECT = dokfenster.ProjectWindow(_editor_neu, _editor_vorn, lambda: S.load_cfg()["port"], lambda: STATE["quitting"], _editor_schutz)


# ---------------------------------------------------------------- Größe der Oberfläche (ab 2.23.0): der Zoom von WebView2, damit Umbrüche und Mauspositionen stimmen
def zoom_window(win):
    try:
        from System import Action
        view = win.native.webview

        def run():
            try:
                want = S.load_cfg()["app"]["ui_zoom"] / 100.0
                if abs(view.ZoomFactor - want) > 0.001:
                    view.ZoomFactor = want
                    print("Größe der Oberfläche: %d %%" % round(view.ZoomFactor * 100))
            except Exception:
                traceback.print_exc()
        win.native.BeginInvoke(Action(run))         # gehört in den Thread des Fensters
    except Exception:
        traceback.print_exc()


def zoomed(win):
    """Neues Fenster gleich in der gespeicherten Größe zeigen, auch nach jedem Neuladen."""
    win.events.shown += lambda *a: zoom_window(win)
    win.events.loaded += lambda *a: zoom_window(win)
    return win


def apply_zoom():
    for w in (main_win, EDITOR.fenster, PROJECT.fenster):
        if w is not None:
            zoom_window(w)


def main():
    global main_win, float_win, tray
    for k, f in {"show_main": show_main, "toggle_float": toggle_float, "show_float": show_float, "notify": notify,
                 "float_opacity": float_opacity, "float_flags": float_flags, "float_size": float_size,
                 "float_hover": float_hover, "float_drag": float_drag, "quit": quit_app,
                 "reload": lambda a=None: restart(), "settings_changed": settings_changed, "status_changed": status_changed,
                 "set_autostart": set_autostart, "apply_update": apply_update,
                 "icon_changed": lambda: threading.Thread(target=apply_icons, daemon=True).start()}.items():
        S.HOOKS[k] = f
    S.HOOKS["autostart_state"] = lambda: STARTUP.exists() or STARTUP_BC.exists()
    S.HOOKS["hotkeys_state"] = lambda: STATE["hotkeys"]
    S.HOOKS["pick_folder"] = pick_folder
    S.HOOKS["zoom"] = apply_zoom
    S.HOOKS["doc_window"] = EDITOR.oeffnen
    S.HOOKS["doc_window_close"] = EDITOR.schliessen
    S.HOOKS["doc_full"] = EDITOR.vollbild
    S.HOOKS["project_window"] = PROJECT.open
    S.HOOKS["project_full"] = PROJECT.vollbild
    try:
        srv, url = S.start_server()
    except OSError:
        msgbox("Die Adresse 127.0.0.1:%s ist belegt. Läuft die App schon? Bitte beenden und die App neu starten."
               % S.load_cfg()["port"])
        sys.exit(1)
    setup_toasts()
    hidden = "--hidden" in sys.argv and not S.release_notes_pending()      # nach einem Update einmal mit Fenster, darin stehen die Neuerungen
    STATE["maximized_once"] = not hidden
    main_win = webview.create_window(MAIN_TITLE, url, width=1440, height=900, min_size=(1100, 680), hidden=hidden,
                                     maximized=not hidden, text_select=True, background_color="#F1F6FA")
    l, t, r, b = work_area()
    fx, fy = int(r - 352), int(t + 16)      # vorläufig; die gemerkte Lage setzt show_float in Fensterpixeln
    float_win = webview.create_window(FLOAT_TITLE, url + "/float", width=340, height=470, x=fx, y=fy, frameless=True,
                                      easy_drag=False, on_top=True, transparent=False, resizable=True, hidden=True, min_size=(120, 30),
                                      shadow=True, background_color="#F8FBFF")
    zoomed(main_win)
    main_win.events.closing += on_closing_main
    float_win.events.closing += on_closing_float
    float_win.events.moved += on_float_moved
    STATE["face_icon"] = bool(S.load_cfg()["app"].get("avatar_icon", True))
    icons.set_face(face_on())
    tray = pystray.Icon("Workplace", icons.make("gr", 64), "work/place", build_menu())

    def tray_ready(icon):
        icon.visible = True
        print("Taskleisten-Symbol aktiv")
    tray.run_detached(tray_ready)
    webview.start(after_start, private_mode=False, storage_path=str(DATA_DIR / "webview"))
    quit_app()


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception:
        traceback.print_exc()
        msgbox("Workplace konnte nicht starten. Details stehen in\n%s" % (DATA_DIR / "logs" / "app.log"))
