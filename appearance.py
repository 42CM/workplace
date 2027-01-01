"""Aussehen der App (Einstellungen › Darstellung): Hintergrundbild, Glas, Helligkeit und Symbole.

Die Wahl steht in config.json, ein eigenes Bild liegt als background.jpg im Datenordner. Der Server schreibt die Wahl in jede Seite,
damit alle Fenster ab dem ersten Bild gleich aussehen; web/glass.js wendet sie an.
"""
import base64
import binascii
import html
import json

BACKGROUNDS = ("morning", "side", "gold", "clear", "milk", "mountains", "forest", "dusk", "night", "own")
MODES = ("auto", "light", "dark")
ICON_SETS = ("fine", "siebdruck", "sanft", "nuechtern", "natur", "weltraum", "pixel", "bunt")
KEYS = ("glass_background", "glass_strength", "glass_mode", "icon_set")
REPLACED = ("theme", "theme_dark", "theme_farben")      # Design-Sets bis 2.37.0
CHOICES = {"glass_background": (BACKGROUNDS, "Unbekanntes Hintergrundbild"), "glass_mode": (MODES, "Unbekannte Helligkeit"), "icon_set": (ICON_SETS, "Unbekannte Symbole")}
PICTURE_MAX = 12 * 1024 * 1024


def picture_state(f):
    """Änderungszeit des eigenen Bildes als Kennung für die Bildadresse, 0 ohne Bild."""
    return f.stat().st_mtime_ns // 1_000_000 if f.exists() else 0


def picture_bytes(data):
    """Die Oberfläche verkleinert das Bild und schickt immer ein JPEG."""
    try:
        raw = base64.b64decode(str(data).split(",", 1)[-1], validate=True)
    except (binascii.Error, ValueError):
        raise ValueError("Das Bild lässt sich nicht lesen")
    if not raw.startswith(b"\xff\xd8\xff") or len(raw) > PICTURE_MAX:
        raise ValueError("Bitte ein Bild als PNG, JPG oder WebP wählen")
    return raw


def look(app, picture):
    return dict({k: app[k] for k in KEYS}, picture=picture)


def page(text, app, picture):
    """Trägt die Wahl in das html-Element einer Seite ein."""
    return text.replace("<html ", "<html data-look='%s' " % html.escape(json.dumps(look(app, picture)), quote=True), 1)

