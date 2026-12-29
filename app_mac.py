"""
Workplace – Desktop-Hülle für macOS.

Gegenstück zu app.py (Windows): startet den lokalen Server (server.py), öffnet das Hauptfenster
und den Spickzettel (rahmenloses Fenster, immer oben), legt ein Symbol in die Menüleiste,
registriert die Tastenkürzel ⌃⌥ Leertaste / N / C / H und zeigt Erinnerungen als Mitteilungen.

Programm: ~/Applications/Workplace.app (legt install.sh an), Daten: ~/Library/Application Support/Workplace
Start ohne Fenster (Autostart):  python app_mac.py --hidden
"""
import ctypes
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

APP_DIR = Path(__file__).resolve().parent
HOME = Path.home()
os.environ.setdefault("BRIEFING_DATA", str(HOME / "Library" / "Application Support" / "Workplace"))
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
# Aus dem Finder gestartete Programme sehen den PATH des Terminals nicht: Orte für KI-Programm, Node und LibreOffice ergänzen
_extra = [str(HOME / ".local" / "bin"), str(HOME / ".claude" / "local"), "/opt/homebrew/bin", "/usr/local/bin",
          str(HOME / ".npm-global" / "bin"), "/Applications/LibreOffice.app/Contents/MacOS"]
os.environ["PATH"] = os.pathsep.join([p for p in _extra if p not in os.environ.get("PATH", "")] + [os.environ.get("PATH", "")])
DATA_DIR = Path(os.environ["BRIEFING_DATA"])
(DATA_DIR / "logs").mkdir(parents=True, exist_ok=True)

_log = open(DATA_DIR / "logs" / "app.log", "a", encoding="utf-8", buffering=1)
if "--konsole" not in sys.argv:
    sys.stdout = sys.stderr = _log
print("\n==== Start (macOS) %s, Version %s ====" % (time.strftime("%Y-%m-%d %H:%M:%S"),
      (APP_DIR / "version.txt").read_text(encoding="utf-8").strip() if (APP_DIR / "version.txt").exists() else "dev"))
faulthandler.dump_traceback_later(90, file=_log)      # bleibt der Start stehen, steht im Protokoll, an welcher Stelle; after_start hebt es auf
sys.path.insert(0, str(APP_DIR))

FLOAT_TITLE = "work/place · Spickzettel"
MAIN_TITLE = "work/place"
BUNDLE = os.environ.get("WORKPLACE_BUNDLE", "")          # Pfad zu Workplace.app, setzt der Starter im App-Paket
LAUNCH_AGENT = HOME / "Library" / "LaunchAgents" / "de.workplace.app.plist"


# ----------------------------------------------------------------- nur eine Instanz
def single_instance():
    import fcntl
    f = open(DATA_DIR / "app.lock", "w")
    for _ in range(40 if "--restart" in sys.argv else 1):
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return f
        except OSError:
            time.sleep(0.5)
    try:   # läuft schon: das vorhandene Fenster nach vorn holen
        import urllib.request
        cfg = json.loads((DATA_DIR / "config.json").read_text(encoding="utf-8-sig"))
        rq = urllib.request.Request("http://127.0.0.1:%d/api/app" % int(cfg.get("port", 8765)),
                                    data=json.dumps({"action": "show_main"}).encode(),
                                    headers={"X-Cockpit": "1", "Content-Type": "application/json"})
        urllib.request.urlopen(rq, timeout=5)
    except Exception:
        pass
    sys.exit(0)


if __name__ == "__main__":
    _lock = single_instance()

import server as S               # noqa: E402
import dokfenster                # noqa: E402
import webview                   # noqa: E402

try:                             # AppKit kommt mit pywebview (pyobjc); ohne läuft die App, nur ohne Menüleiste und Tastenkürzel
    import AppKit
    from Foundation import NSObject
    from PyObjCTools import AppHelper
except Exception as _ex:         # noqa: F841
    AppKit = NSObject = AppHelper = None

_EN = {"Spickzettel zeigen oder ausblenden": "Show or hide cheat sheet", "Workplace öffnen": "Open Workplace",
       "Aufnahme starten": "Start recording", "Gedanke festhalten": "Capture a thought", "Heute jetzt vorbereiten": "Prepare today now",
       "Nächsten Arbeitstag vorbereiten": "Prepare next working day", "Nicht stören: 1 Stunde": "Do not disturb: 1 hour",
       "Nicht stören: bis morgen früh": "Do not disturb: until tomorrow morning", "Nicht stören aus": "Do not disturb off",
       "Neu laden": "Reload", "Nach Update suchen": "Check for update", "Einstellungen": "Settings", "Beenden": "Quit",
       "Vorbereitung gestartet": "Preparation started", "Update verfügbar": "Update available", "Update nicht geprüft": "Update not checked", "GitHub ist gerade nicht erreichbar. Bitte die Internetverbindung prüfen und später noch einmal versuchen.": "GitHub cannot be reached right now. Please check the internet connection and try again later.", "GitHub nimmt gerade keine weiteren Anfragen an. Bitte in einer Stunde noch einmal versuchen.": "GitHub is not accepting any more requests right now. Please try again in an hour.", "Das Paket von GitHub ist unvollständig oder beschädigt. Es wurde nichts verändert. Bitte noch einmal versuchen.": "The package from GitHub is incomplete or damaged. Nothing was changed. Please try again.", "Das Update wird gerade schon geladen.": "The update is already being downloaded.",
       "Kein Update": "No update", "Update fehlgeschlagen": "Update failed",
       "Version %s liegt bereit. Ich installiere sie jetzt, die App startet neu.": "Version %s is ready. Installing it now, the app will restart.",
       "Installiert ist %s, das ist die neueste Version.": "%s is installed, that is the latest version."}


def T(s):
    try:
        return _EN.get(s, s) if S.ui_lang() == "en" else s
    except Exception:
        return s


STATE = {"quitting": False, "float_visible": False, "float_docked": True, "hidden_by_meeting": False, "level": None, "hotkeys": {}}
main_win = float_win = None
_keep = []                        # Verweise auf Objective-C-Objekte, damit Python sie nicht freigibt


def on_main(fn, *a):
    """AppKit-Aufrufe gehören in den Haupt-Thread."""
    if AppHelper:
        AppHelper.callAfter(lambda: _safe(fn, *a))
    else:
        _safe(fn, *a)


def _safe(fn, *a):
    try:
        fn(*a)
    except Exception:
        traceback.print_exc()


def nswin(win):
    try:
        n = win.native
        return n if hasattr(n, "setAlphaValue_") else getattr(n, "window", lambda: None)()
    except Exception:
        return None


# ----------------------------------------------------------------- Fenster
def js_later(win, code):
    """JavaScript im Fenster ausführen, ohne zu warten (evaluate_js wartet sonst, bis die Seite geladen ist)."""
    threading.Thread(target=lambda: _safe(win.evaluate_js, code), daemon=True).start()


def show_main(arg=None):
    print("Hauptfenster zeigen", arg or "")
    try:
        main_win.show()
        main_win.restore()
    except Exception:
        traceback.print_exc()
    if AppKit:
        on_main(lambda: AppKit.NSApp.activateIgnoringOtherApps_(True))
    if arg:
        js_later(main_win, "window.nav && nav(%s)" % json.dumps(str(arg)))


def screen_size():
    try:
        s = webview.screens[0]
        return int(s.width), int(s.height)
    except Exception:
        return 1440, 900


def float_dock():
    w, _ = screen_size()
    STATE["float_docked"] = True
    float_win.move(w - 352, 36)            # oben rechts, unter der Menüleiste


def show_float(mode=None):
    if mode == "dock" or not STATE["float_visible"] and mode != "free":
        A = S.load_cfg()["app"]
        px, py = A.get("float_mx"), A.get("float_my")
        w, h = screen_size()
        if mode == "dock" or px is None or not (0 <= px < w - 40 and 0 <= py < h - 20):
            float_dock()
        else:
            float_win.move(int(px), int(py))
            STATE["float_docked"] = False
    float_win.show()
    STATE["float_visible"], STATE["hidden_by_meeting"] = True, False
    apply_float_flags()
    js_later(float_win, "window.sizeNow && sizeNow()")
    if mode in ("capture", "rec"):
        js_later(float_win, "window.fl && fl(%s)" % json.dumps(mode))


def toggle_float(arg=None):
    if STATE["float_visible"]:
        float_win.hide()
        STATE["float_visible"] = False
    else:
        show_float("dock" if arg == "dock" else None)


def set_alpha(a):
    a = max(0.35, min(1.0, float(a)))
    n = nswin(float_win)
    if n:
        on_main(n.setAlphaValue_, a)


def apply_float_flags():
    A = S.load_cfg()["app"]
    n = nswin(float_win)
    if not n:
        return

    def run():
        n.setSharingType_(0 if A["float_hide_share"] else 1)          # NSWindowSharingNone: beim Bildschirmteilen unsichtbar
        n.setIgnoresMouseEvents_(bool(A["float_clickthrough"]))
        n.setLevel_(3)                                                 # NSFloatingWindowLevel: über normalen Fenstern
        n.setCollectionBehavior_(1 << 0 | 1 << 8)                      # auf allen Schreibtischen, auch neben Vollbild-Apps
        n.setAlphaValue_(max(0.35, min(1.0, float(A["float_opacity"]))))
    on_main(run)


def apply_main_flags():
    n = nswin(main_win)
    if n:
        on_main(n.setSharingType_, 0 if S.load_cfg()["app"].get("main_hide_share", True) else 1)


def hover_watch():
    """Spickzettel voll sichtbar, solange die Maus darüber ist."""
    inside_before, op, op_t = None, 0.82, 0.0
    while not STATE["quitting"]:
        time.sleep(0.15)
        try:
            if not STATE["float_visible"] or not AppKit:
                inside_before = None
                continue
            if time.time() - op_t > 5:
                op, op_t = float(S.load_cfg()["app"]["float_opacity"]), time.time()
            if op >= 0.995:
                continue
            n = nswin(float_win)
            if not n:
                continue
            p, f = AppKit.NSEvent.mouseLocation(), n.frame()
            inside = f.origin.x <= p.x < f.origin.x + f.size.width and f.origin.y <= p.y < f.origin.y + f.size.height
            if inside != inside_before:
                set_alpha(1.0 if inside else op)
                inside_before = inside
        except Exception:
            time.sleep(2)


def float_opacity(v):
    set_alpha(v)


def float_hover(on):
    set_alpha(1.0 if on else S.load_cfg()["app"]["float_opacity"])


def float_flags(flags):
    apply_float_flags()
    if "float_compact" in flags:
        js_later(float_win, "window.setCompact && setCompact(%s, true)" % ("true" if flags["float_compact"] else "false"))


def float_size(arg):
    """Höhe nach Inhalt. macOS rechnet in Punkten wie die Seite (CSS-Pixel), daher ohne Umrechnung."""
    try:
        css_h = float(arg["h"])
    except Exception:
        return
    want_h = max(30, min(950, int(css_h + 0.5)))
    if STATE.get("float_h") == want_h:
        return
    STATE["float_h"] = want_h
    float_win.resize(340, want_h)


def float_drag(arg=None):
    """Zieht den Spickzettel mit der Maus (Aufruf beim Drücken auf die Titelzeile)."""
    if STATE.get("dragging") or not AppKit:
        return
    STATE["dragging"] = True

    def run():
        try:
            p0, x0, y0 = AppKit.NSEvent.mouseLocation(), float_win.x, float_win.y
            moved = False
            while AppKit.NSEvent.pressedMouseButtons() & 1:
                p = AppKit.NSEvent.mouseLocation()
                dx, dy = p.x - p0.x, p0.y - p.y          # Cocoa zählt y von unten, das Fenster von oben
                if abs(dx) + abs(dy) >= 1:
                    moved = True
                    float_win.move(int(x0 + dx), int(y0 + dy))
                time.sleep(0.012)
            if moved:
                STATE["float_docked"] = False
                S.save_cfg_patch({"float_mx": float_win.x, "float_my": float_win.y})
        except Exception:
            traceback.print_exc()
        finally:
            STATE["dragging"] = False
    threading.Thread(target=run, daemon=True).start()


# ----------------------------------------------------------------- Mitteilungen
def notify(title, body, action=""):
    """Mitteilung in der Mitteilungszentrale. Knöpfe wie unter Windows gibt es hier nicht; ein Klick öffnet nichts."""
    script = "display notification %s with title %s" % (json.dumps(str(body)[:250]), json.dumps(str(title)[:60]))
    try:
        subprocess.Popen(["osascript", "-e", script])
    except Exception:
        traceback.print_exc()


# ----------------------------------------------------------------- Menüleiste
ACTIONS = {}


def _menu_items():
    import datetime as dt

    def dnd(mode):
        def f():
            until = None
            if mode == "1h":
                until = (dt.datetime.now() + dt.timedelta(hours=1)).isoformat(timespec="minutes")
            elif mode == "morning":
                until = dt.datetime.combine(dt.date.today() + dt.timedelta(days=1), dt.time(7, 0)).isoformat(timespec="minutes")
            S.state_update(lambda st: st.__setitem__("dnd_until", until))
        return f

    def prep(which):
        def f():
            d = dt.date.today() if which == "today" else S.c.next_workday(dt.date.today())
            S.state_update(lambda st: st.__setitem__("force_days", sorted(set(st.get("force_days", []) + [d.isoformat()]))[-10:]))
            cfg = S.load_cfg()
            S.tick_preps(dict(cfg, app=dict(cfg["app"], prep_from="00:00", prep_until="23:59")), S._ui["data"], dt.datetime.now())
            notify(T("Vorbereitung gestartet"), d.strftime("%d.%m."))
        return f
    return [("Spickzettel zeigen oder ausblenden", "", lambda: toggle_float("dock")),
            ("Workplace öffnen", "", show_main),
            ("Aufnahme starten", "", lambda: show_float("rec")),
            ("Gedanke festhalten", "", lambda: show_float("capture")),
            None,
            ("Heute jetzt vorbereiten", "", prep("today")),
            ("Nächsten Arbeitstag vorbereiten", "", prep("next")),
            ("Nicht stören: 1 Stunde", "", dnd("1h")),
            ("Nicht stören: bis morgen früh", "", dnd("morning")),
            ("Nicht stören aus", "", dnd("off")),
            None,
            ("Neu laden", "", restart),
            ("Nach Update suchen", "", check_update),
            ("Einstellungen", ",", lambda: show_main("settings")),
            ("Beenden", "q", quit_app)]


if NSObject is not None:
    class WorkplaceMenuTarget(NSObject):
        def act_(self, sender):
            fn = ACTIONS.get(int(sender.tag()))
            if fn:
                threading.Thread(target=lambda: _safe(fn), daemon=True).start()
else:
    WorkplaceMenuTarget = None


def menubar_icon_path(level):
    import icons
    p = DATA_DIR / ("menueleiste-%s.png" % level)
    try:
        icons.make(level, 44).save(p)
    except Exception:
        traceback.print_exc()
    return p


def build_statusbar():
    if not AppKit or not WorkplaceMenuTarget:
        return
    item = AppKit.NSStatusBar.systemStatusBar().statusItemWithLength_(-1)       # NSVariableStatusItemLength
    target = WorkplaceMenuTarget.alloc().init()
    menu = AppKit.NSMenu.alloc().init()
    for i, it in enumerate(_menu_items()):
        if it is None:
            menu.addItem_(AppKit.NSMenuItem.separatorItem())
            continue
        label, key, fn = it
        mi = AppKit.NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(T(label), "act:", "")
        mi.setTarget_(target)
        mi.setTag_(i)
        ACTIONS[i] = fn
        menu.addItem_(mi)
    item.setMenu_(menu)
    _keep.extend([item, target, menu])
    STATE["status_item"] = item
    status_changed()
    print("Menüleisten-Symbol aktiv")


def status_changed(amp=None):
    try:
        level = "bl" if S.REC.state == "recording" else (amp or S.ampel())["level"]
        title = (amp or S.ampel())["title"]
        item = STATE.get("status_item")
        if not item or level == STATE["level"]:
            return
        STATE["level"] = level
        p = menubar_icon_path(level)

        def run():
            img = AppKit.NSImage.alloc().initWithContentsOfFile_(str(p))
            if img:
                img.setSize_((18, 18))
                item.button().setImage_(img)
            item.button().setToolTip_(("Workplace · Aufnahme läuft" if level == "bl" else "Workplace · " + title)[:120])
        on_main(run)
    except Exception:
        traceback.print_exc()


# ----------------------------------------------------------------- Tastenkürzel ⌃⌥ Leertaste / N / C / H
CTRL, OPT, CMD, SHIFT = 1 << 18, 1 << 19, 1 << 20, 1 << 17
HOTKEYS = {49: ("⌃⌥ Leertaste", lambda: show_float("rec")), 45: ("⌃⌥N", lambda: show_float("capture")),
           8: ("⌃⌥C", lambda: show_main()), 4: ("⌃⌥H", lambda: toggle_float())}
_monitors = []


def ax_trusted():
    """Hat Workplace die Freigabe „Bedienungshilfen“? Ohne sie sieht macOS keine Tastenkürzel außerhalb der App."""
    try:
        lib = ctypes.cdll.LoadLibrary("/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices")
        lib.AXIsProcessTrusted.restype = ctypes.c_bool
        return bool(lib.AXIsProcessTrusted())
    except Exception:
        return False


def _on_key(ev):
    try:
        f = int(ev.modifierFlags())
        if f & CTRL and f & OPT and not f & CMD and not f & SHIFT and int(ev.keyCode()) in HOTKEYS:
            threading.Thread(target=lambda: _safe(HOTKEYS[int(ev.keyCode())][1]), daemon=True).start()
            return True
    except Exception:
        traceback.print_exc()
    return False


def hotkeys(on):
    if not AppKit:
        STATE["hotkeys"] = {n: "nicht verfügbar" for n, _ in HOTKEYS.values()}
        return

    def run():
        for m in _monitors:
            AppKit.NSEvent.removeMonitor_(m)
        _monitors.clear()
        if not on:
            STATE["hotkeys"] = {}
            return
        mask = 1 << 10                                                  # NSEventMaskKeyDown
        _monitors.append(AppKit.NSEvent.addGlobalMonitorForEventsMatchingMask_handler_(mask, _on_key))

        def local(ev):
            return None if _on_key(ev) else ev
        _monitors.append(AppKit.NSEvent.addLocalMonitorForEventsMatchingMask_handler_(mask, local))
        ok = ax_trusted()
        STATE["hotkeys"] = {n: True if ok else "braucht die Freigabe unter Systemeinstellungen › Datenschutz & Sicherheit › Bedienungshilfen"
                            for n, _ in HOTKEYS.values()}
        if not ok and not S.state_get().get("mac_ax_asked"):
            S.state_update(lambda st: st.__setitem__("mac_ax_asked", True))
            subprocess.Popen(["open", "x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility"])
    on_main(run)


# ----------------------------------------------------------------- Autostart, Update, Neustart, Beenden
def start_cmd(*args):
    if BUNDLE and Path(BUNDLE).exists():
        return ["open", "-n", BUNDLE, "--args"] + list(args)
    return [sys.executable, str(APP_DIR / "app_mac.py")] + list(args)


def set_autostart(on):
    if on:
        LAUNCH_AGENT.parent.mkdir(parents=True, exist_ok=True)
        args = "".join("<string>%s</string>" % a.replace("&", "&amp;").replace("<", "&lt;") for a in start_cmd("--hidden"))
        LAUNCH_AGENT.write_text('<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" '
                                '"http://www.apple.com/DTDs/PropertyList-1.0.dtd">\n<plist version="1.0"><dict>'
                                '<key>Label</key><string>de.workplace.app</string><key>ProgramArguments</key><array>%s</array>'
                                '<key>RunAtLoad</key><true/></dict></plist>\n' % args, encoding="utf-8")
    elif LAUNCH_AGENT.exists():
        # kein Löschen: Autostart-Eintrag umbenennen, macOS lädt nur *.plist
        LAUNCH_AGENT.rename(LAUNCH_AGENT.with_suffix(".plist.aus"))


def restart():
    subprocess.Popen(start_cmd("--restart"), cwd=str(APP_DIR))
    quit_app()


def apply_update(src):
    src = Path(src)
    try:
        req_old = (APP_DIR / "requirements.txt").read_text(encoding="utf-8") if (APP_DIR / "requirements.txt").exists() else ""
        stamp = time.strftime("%Y%m%d-%H%M%S")
        bak = DATA_DIR / "backup" / ("programm-" + stamp)
        shutil.copytree(APP_DIR, bak, ignore=shutil.ignore_patterns(".venv", "venv", "__pycache__", ".git"))
        skip = (".venv", "venv", "__pycache__", ".git", ".githooks", ".github", "config.json", "aliases.json", "state.json",
                "data", "logs", "backup", "models", "UMZUG.txt")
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
            for item in bak.iterdir():       # halbes Update zurückrollen
                dst = APP_DIR / item.name
                try:
                    shutil.copytree(item, dst, dirs_exist_ok=True) if item.is_dir() else shutil.copy2(item, dst)
                except Exception:
                    traceback.print_exc()
            raise
        req_new = (APP_DIR / "requirements.txt").read_text(encoding="utf-8") if (APP_DIR / "requirements.txt").exists() else ""
        if req_new != req_old:
            subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-r", str(APP_DIR / "requirements.txt")], timeout=1800)
        print("Update eingespielt aus", src, "Sicherung:", bak)
        S.github_update.cleanup(DATA_DIR)      # geladenes Paket wird nicht mehr gebraucht
    except Exception as ex:
        traceback.print_exc()
        notify(T("Update fehlgeschlagen"), str(ex)[:200])
        return
    restart()


def check_update():
    u = S.update_check()
    if u["newer"]:
        notify(T("Update verfügbar"), T("Version %s liegt bereit. Ich installiere sie jetzt, die App startet neu.") % u["available"])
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
        notify(T("Kein Update"), T("Installiert ist %s, das ist die neueste Version.") % u["installed"])


def quit_app(*a):
    STATE["quitting"] = True
    EDITOR.vor_dem_beenden()
    PROJECT.vor_dem_beenden()
    try:
        for w in list(webview.windows):
            w.destroy()
    except Exception:
        pass
    threading.Timer(1.5, lambda: os._exit(0)).start()


def settings_changed(cfg):
    apply_float_flags()
    apply_main_flags()
    EDITOR._zeigen()
    PROJECT._zeigen()
    apply_zoom()
    hotkeys(cfg["app"].get("hotkeys_on", True))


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
    threading.Thread(target=main_win.hide, daemon=True).start()     # Schließen heißt nur ausblenden; Beenden über die Menüleiste
    return False


def on_closing_float():
    if STATE["quitting"]:
        return True
    threading.Thread(target=float_win.hide, daemon=True).start()
    STATE["float_visible"] = False
    return False


def dock_reopen():
    """Klick auf das Symbol im Dock holt das Hauptfenster zurück (pywebview kennt das sonst nicht)."""
    try:
        import objc
        from webview.platforms import cocoa

        def reopen(self, app, flag):
            threading.Thread(target=show_main, daemon=True).start()
            return True
        objc.classAddMethods(cocoa.BrowserView.AppDelegate, [objc.selector(
            reopen, selector=b"applicationShouldHandleReopen:hasVisibleWindows:", signature=b"Z@:@Z")])
    except Exception as ex:
        print("Dock-Klick:", ex)


def pick_folder(start=""):
    kind = getattr(getattr(webview, "FileDialog", None), "FOLDER", None) or webview.FOLDER_DIALOG
    try:
        r = main_win.create_file_dialog(kind, directory=start if start and os.path.isdir(start) else "")
    except Exception:
        traceback.print_exc()
        return None
    return (r[0] if isinstance(r, (list, tuple)) else r) or None


def after_start():
    A = S.load_cfg()["app"]
    on_main(build_statusbar)
    time.sleep(1.5)
    if A["float_on_start"]:
        show_float()
    else:
        float_win.hide()
        STATE["float_visible"] = False
    apply_float_flags()
    apply_main_flags()
    hotkeys(A.get("hotkeys_on", True))
    threading.Thread(target=meeting_watch, daemon=True).start()
    threading.Thread(target=hover_watch, daemon=True).start()
    faulthandler.cancel_dump_traceback_later()


# ---------------------------------------------------------------- Editor in eigenem Fenster (ab 2.0.87: ein Fenster für alle Dokumente)
def _editor_neu(url, titel):
    return zoomed(webview.create_window(titel, url, width=1440, height=900, min_size=(980, 620), text_select=True, background_color="#F4F7FB"))


def _editor_vorn(w):
    w.show()
    w.restore()
    if AppKit:
        on_main(lambda: AppKit.NSApp.activateIgnoringOtherApps_(True))


def _editor_schutz(w, zeigen=False):
    """Beim Bildschirmteilen unsichtbar wie das Hauptfenster (gleiche Einstellung), außer solange eine Präsentation läuft."""
    n = nswin(w)
    if n:
        on_main(n.setSharingType_, 0 if not zeigen and S.load_cfg()["app"].get("main_hide_share", True) else 1)


def _editor_raus(w):
    """Vollbild über den grünen Knopf verlassen: pywebview merkt sich sonst weiter „im Vollbild“ und das nächste Umschalten scheitert."""
    try:
        from webview.platforms.cocoa import BrowserView
        BrowserView.instances[w.uid].is_fullscreen = False
    except Exception:
        traceback.print_exc()


EDITOR = dokfenster.Editorfenster(_editor_neu, _editor_vorn, lambda: S.load_cfg()["port"], lambda: STATE["quitting"], _editor_schutz,
                                   ausblende_pause=1.2, verlassen=_editor_raus)      # Vollbild ist auf dem Mac ein eigener Schreibtisch, der Wechsel zurück dauert

PROJECT = dokfenster.ProjectWindow(_editor_neu, _editor_vorn, lambda: S.load_cfg()["port"], lambda: STATE["quitting"], _editor_schutz)


# ---------------------------------------------------------------- Größe der Oberfläche (ab 2.23.0): der Zoom von WebKit (ab macOS 11)
def zoom_window(win):
    def run():
        from webview.platforms.cocoa import BrowserView
        b = BrowserView.instances.get(win.uid)
        if b is None or not b.webview.respondsToSelector_("setPageZoom:"):
            return
        want = S.load_cfg()["app"]["ui_zoom"] / 100.0
        if abs(b.webview.pageZoom() - want) > 0.001:
            b.webview.setPageZoom_(want)
            print("Größe der Oberfläche: %d %%" % round(b.webview.pageZoom() * 100))
    on_main(run)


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
    global main_win, float_win
    for k, f in {"show_main": show_main, "toggle_float": toggle_float, "show_float": show_float, "notify": notify,
                 "float_opacity": float_opacity, "float_flags": float_flags, "float_size": float_size,
                 "float_hover": float_hover, "float_drag": float_drag, "quit": quit_app,
                 "reload": lambda a=None: restart(), "settings_changed": settings_changed, "status_changed": status_changed,
                 "set_autostart": set_autostart, "apply_update": apply_update, "icon_changed": lambda: None}.items():
        S.HOOKS[k] = f
    S.HOOKS["autostart_state"] = lambda: LAUNCH_AGENT.exists()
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
        notify("work/place", "Die Adresse 127.0.0.1:%s ist belegt. Läuft die App schon?" % S.load_cfg()["port"])
        sys.exit(1)
    hidden = "--hidden" in sys.argv and not S.release_notes_pending()      # nach einem Update einmal mit Fenster, darin stehen die Neuerungen
    w, h = screen_size()
    main_win = webview.create_window(MAIN_TITLE, url, width=min(1440, w), height=min(900, h - 40), min_size=(1100, 680),
                                     hidden=hidden, text_select=True, background_color="#F1F6FA")
    float_win = webview.create_window(FLOAT_TITLE, url + "/float", width=340, height=470, x=w - 352, y=36, frameless=True,
                                      easy_drag=False, on_top=True, transparent=False, resizable=True, hidden=True,
                                      min_size=(120, 30), shadow=True, background_color="#F8FBFF")
    zoomed(main_win)
    main_win.events.closing += on_closing_main
    float_win.events.closing += on_closing_float
    dock_reopen()
    webview.start(after_start, private_mode=False, storage_path=str(DATA_DIR / "webview"))
    quit_app()


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception:
        traceback.print_exc()
        raise
