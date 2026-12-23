"""Symbol-Liste: welche Symbole und Knöpfe die Oberfläche benutzt und ob jedes Design-Set sie hat.

Aufruf:
    python werkzeuge/symbol_liste.py            # Liste als Markdown auf die Konsole
    python werkzeuge/symbol_liste.py --pruefen  # nur prüfen, Rückgabe 1, wenn etwas fehlt

Regeln:
- Jedes Symbol, das ic("…") benutzt, braucht eine feine Linie in IC (Set „Klassisch“)
  ein Piktogramm in PK über PKMAP (Set „Siebdruck“) und ein eigenes Motiv in PKS je Set
  „Sanft“, „Nüchtern“, „Natur“, „Weltraum“ und „Pixel-Retro“ (gleicher Name wie in PK, viewBox 48, eigene Bildsprache).
- Neue Knöpfe nutzen die Klassen hbtn, hbtn p, bigbtn, bigbtn sec, act, chip oder pill.
  Diese Klassen haben für jedes Set eine eigene Gestaltung. Eigene Knopf-Klassen ohne Set-Regeln
  erscheinen unten unter „Knopf-Klassen ohne Set-Gestaltung“.
- Jedes Symbol braucht außerdem ein 3D-Bild web/bilder/<name>.png (Design-Set „Bunt 3D“).
  Themen-Bilder: t-* (Termine), a-* (Event-Arten), f-* (Format), n-* (News-Themen).
- Feste Inline-SVGs (<svg class="ic" …>) im HTML umgehen die Sets und gehören ersetzt
  (<span data-ic="name"></span> in festem HTML, sonst ic("name")).
"""
import re
import sys
from pathlib import Path

HTML = Path(__file__).resolve().parent.parent / "web" / "cockpit.html"
SETS = ["klassisch", "siebdruck", "sanft", "nuechtern", "natur", "weltraum", "pixel", "bunt"]
BTN = ["hbtn", "bigbtn", "act", "chip", "pill"]


def block(s, start):
    i = s.index(start)
    return s[i:s.index("};", i)]


def main():
    s = HTML.read_text(encoding="utf-8")
    ic_keys = set(re.findall(r"^ (\w+): '", block(s, "const IC = {"), re.M))
    pkmap = dict(re.findall(r'(\w+): "([\w-]+)"', block(s, "const PKMAP = {")))
    pk_keys = set(re.findall(r'"([\w-]+)":"<defs>', s))
    PKS_SETS = ["sanft", "nuechtern", "natur", "weltraum", "pixel"]
    pks_line = next(l for l in s.splitlines() if l.startswith("const PKS = "))
    pks = {t: set(re.findall(r'"([\w-]+)":"<g ', pks_line.split('"%s":{' % t, 1)[1].split('}', 1)[0])) for t in PKS_SETS}
    used = {}
    for rx, where in [(r'\bic\("(\w+)"', "ic()"), (r'data-ic="(\w+)"', "Kopfleiste"),
                      (r'\["\w+", "[^"]+", "(\w+)"\]', "Einstellungs-Reiter"), (r'\bi: "(\w+)"', "Menü/Handbuch"),
                      (r'\? "(\w+)" :', "Termin-Art"), (r': "(\w+)";$', "Termin-Art")]:
        for m in re.finditer(rx, s, re.M):
            k = m.group(1)
            if k in ic_keys or k in pkmap:
                used.setdefault(k, set()).add(where)
    bilder = {f.stem for f in (HTML.parent / "bilder").glob("*.png")}
    rows, missing = [], []
    for k in sorted(used):
        line_ok = k in ic_keys
        pk = pkmap.get(k, "")
        pk_ok = pk in pk_keys
        img_ok = k in bilder
        own = [pk in pks[t] for t in PKS_SETS]
        if not (line_ok and pk_ok and img_ok and all(own)):
            missing.append(k)
        rows.append("| %s | %s | %s | %s | %s |" % (k, "ja" if line_ok else "**fehlt**", pk if pk_ok else "**fehlt**", " | ".join("ja" if o else "**fehlt**" for o in own) + " | " + ("ja" if img_ok else "**fehlt**"), ", ".join(sorted(used[k]))))
    inline = len(re.findall(r'<svg class="ic" viewBox', s))
    styled = {b for b in BTN if all(re.search(r'data-theme=%s\] \.%s\b' % (t, b), s) for t in SETS[1:])}
    own_btn = sorted(set(re.findall(r'<button class="([a-z][\w-]*)', s)) - set(BTN) - {"x", "ibtn", "op", "kux", "kuup", "gg", "on"})
    if "--pruefen" in sys.argv:
        bad = missing or inline or set(BTN) - styled
        if bad:
            print("Symbol-Liste: fehlt etwas:", ", ".join(missing), "Inline-SVGs: %d" % inline, "ohne Set-Knopf:", ", ".join(sorted(set(BTN) - styled)))
            return 1
        print("Symbol-Liste: vollständig (%d Symbole, %d Knopf-Klassen)." % (len(used), len(styled)))
        return 0
    print("# Symbol-Liste Workplace\n")
    print("Sets: Klassisch (feine Linie, IC), Comic (PK), Sanft, Nüchtern, Natur, Weltraum, Pixel-Retro (je eigene Bildsprache, PKS), Bunt 3D (Bilder). %d Symbole in Gebrauch, %d fehlen.\n" % (len(used), len(missing)))
    print("| Symbol | Klassisch | Comic | Sanft | Nüchtern | Natur | Weltraum | Pixel | Bunt 3D | Wo |\n|---|---|---|---|---|---|---|---|---|---|")
    print("\n".join(rows))
    print("\n## Knöpfe\n")
    for b in BTN:
        print("- `.%s`: %s" % (b, "Gestaltung für alle Sets" if b in styled else "**ohne Set-Gestaltung**"))
    dup = {}
    for k in used:
        dup.setdefault(pkmap.get(k), []).append(k)
    print("\n## Ein Piktogramm für mehrere Bedeutungen (eigenes Motiv prüfen)\n")
    print("\n".join("- %s: %s" % (v, ", ".join(sorted(ks))) for v, ks in sorted(dup.items(), key=lambda x: str(x[0])) if v and len(ks) > 1) or "keine")
    print("\nFeste Inline-SVGs: %d" % inline)
    print("\n## Knopf-Klassen ohne Set-Gestaltung (prüfen)\n")
    print(", ".join(own_btn) or "keine")
    return 0


if __name__ == "__main__":
    sys.exit(main())
