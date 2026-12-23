"""Symbol des Workplace: Rahmen mit w (Logo ab 2.0.51, gelber Kopf ab 2.0.77), rechts unten die Ampel."""
from PIL import Image, ImageDraw

COLORS = {"gr": (16, 185, 129), "ge": (245, 158, 11), "ro": (239, 68, 68), "bl": (59, 91, 219)}
_cache = {}
FACE = None   # rundes Gesicht (Avatar oder Foto) statt Logo, gesetzt von app.py


def set_face(path):
    """Gesicht als Symbol verwenden (Pfad zu PNG) oder None für das Logo."""
    global FACE
    FACE = None
    try:
        if path:
            FACE = Image.open(path).convert("RGBA").resize((256, 256), Image.LANCZOS)
    except Exception:
        FACE = None
    _cache.clear()


W_PATH = "M293.2 0 1.2 -1118H358.8L509.6 -401.2H518.4L681.2 -1118H1028.4L1195.2 -406.4H1204L1350 -1118H1707.6L1415.6 0H1034.8L860.8 -651.6H848L674 0Z"


# Kopf (ab 2.0.77): gelbes, umgedrehtes Trapez in der Mittelspitze, darum eine Fuge im Feldton (100er-Raster)
FUGE = [(41.2, 39.14), (58.8, 39.14), (53.1, 59.98), (46.86, 59.98)]
KOPF = [(43.66, 39.14), (56.34, 39.14), (51.58, 56.7), (48.38, 56.7)]


def _w_points(scale, dx, dy):
    """Umriss des w aus dem Logo (nur M, L, H, Z) als Punktliste."""
    import re
    pts, x, y, cmd = [], 0.0, 0.0, "M"
    for tok in re.findall(r"[MLHZ]|-?\d+(?:\.\d+)?", W_PATH):
        if tok in "MLHZ":
            cmd = tok
            continue
        if cmd == "H":
            x = float(tok)
        else:
            if cmd in ("M", "L"):
                x, cmd = float(tok), "Y"
                continue
            y, cmd = float(tok), "L"
        pts.append((dx + x * scale, dy + y * scale))
    return pts


def _base(S=256):
    """Logo: abgerundeter Rahmen in Nachtblau, Innenfeld Himmel, w in App-Blau unten links, Kopf gelb."""
    k = S / 100.0
    big = S * 4                      # glatte Kanten: groß zeichnen, dann verkleinern
    K = big / 100.0
    img = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, big - 1, big - 1], radius=int(22 * K), fill=(15, 27, 51, 255))
    d.rounded_rectangle([10 * K, 10 * K, 90 * K, 90 * K], radius=int(12 * K), fill=(227, 236, 255, 255))
    d.polygon(_w_points(0.04102 * K, 14.95 * K, 85 * K), fill=(59, 91, 219, 255))
    d.polygon([(x * K, y * K) for x, y in FUGE], fill=(227, 236, 255, 255))
    d.polygon([(x * K, y * K) for x, y in KOPF], fill=(255, 212, 59, 255))
    return img.resize((S, S), Image.LANCZOS)


def touch(S=180, breite=74.0):
    """Symbol für den Startbildschirm des Handys (ab 2.0.81): Fläche ganz im Himmelton, w groß und mittig.
    Kein eigener Rahmen, weil iOS und Android die Ecken selbst abrunden; sonst wirkt das Zeichen viel kleiner."""
    big = S * 4
    K = big / 100.0
    img = Image.new("RGB", (big, big), (227, 236, 255))
    d = ImageDraw.Draw(img)
    s0, x0, y0 = 0.04102, 14.95, 85.0            # Lage des w im Logo (100er-Raster)
    s1 = breite / 1707.6                         # Anteil der Breite; Android-Symbole mit Maske brauchen Rand (60)
    x1, y1 = (100 - 1707.6 * s1) / 2, 50 + 1118 * s1 / 2 + 2   # mittig, optisch leicht nach unten

    def um(pts):                                 # Punkte aus der Logo-Lage in die neue Lage umrechnen
        return [((x1 + (x - x0) / s0 * s1) * K, (y1 + (y - y0) / s0 * s1) * K) for x, y in pts]
    d.polygon(_w_points(s1 * K, x1 * K, y1 * K), fill=(59, 91, 219))
    d.polygon(um(FUGE), fill=(227, 236, 255))
    d.polygon(um(KOPF), fill=(255, 212, 59))
    return img.resize((S, S), Image.LANCZOS)


def make(level=None, size=64):
    """Symbol in der gewünschten Größe; level gr/ge/ro/bl setzt den Ampelpunkt."""
    key = (level, size)
    if key in _cache:
        return _cache[key]
    S = 256
    img = FACE.copy() if FACE is not None else _base(S).copy()
    if level in COLORS:
        k = S / 32.0
        d = ImageDraw.Draw(img)
        cx, cy, r = 25.5 * k, 25.5 * k, 6.2 * k
        d.ellipse([cx - r - 1.8 * k, cy - r - 1.8 * k, cx + r + 1.8 * k, cy + r + 1.8 * k], fill=(255, 255, 255, 255))
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=COLORS[level] + (255,))
    out = img.resize((size, size), Image.LANCZOS)
    _cache[key] = out
    return out


def write_ico(path):
    _cache.pop((None, 256), None)
    make(None, 256).save(path, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])


if __name__ == "__main__":
    import sys
    write_ico(sys.argv[1] if len(sys.argv) > 1 else "icon.ico")
