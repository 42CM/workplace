"""Bausteine für Handbuch und Funktionen-Seite: Schaubild, Markdown-Beispiel, Update-Menü, Tagesablauf und Gruppen.

Die Texte stehen in der App (HB in web/cockpit.html), hier entsteht nur das HTML für die Website.
"""
import html
import re

E = html.escape
# Piktogramm der App → Piktogramm der Website
IK = {"note": "notizen", "db": "haken", "mic": "diktat", "gear": "einstellungen", "info": "claude", "sun": "heute", "bulb": "idee",
      "radar": "radar", "pen": "stift", "shield": "schloss", "check": "haken", "lock": "schloss", "spark": "claude"}


def zeile(s, st=False):
    """„Name: Erklärung“ mit fettem Namen, wie in der App."""
    i = s.find(": ")
    if i < 1 or i > (80 if st else 36) or (not st and re.search("[.„“”]", s[:i])):
        return E(s)
    return "<b>%s%s</b> %s" % (E(s[:i]), "" if st else ":", E(s[i + 2:]))


def schaubild(g, pk):
    """Links der eigene Rechner, rechts die KI, dazwischen, was hin und zurück geht."""
    ik = lambda i: pk(IK.get(i, "info"))
    teile = "".join("<div>%s<b>%s</b><span>%s</span></div>" % (ik(i), E(t), E(w)) for i, t, w in g["teile"])
    return ('<div class="hbs"><div class="hbsr"><h3>%s%s</h3><p>%s</p><div class="hbst">%s</div></div>'
            '<div class="hbsp"><div><span>%s</span><i class="hin"></i></div><div><i class="her"></i><span>%s</span></div></div>'
            '<div class="hbsk"><h3>%s%s</h3><p>%s</p></div><div class="hbsd">%s<b>%s</b><span>%s</span></div></div>') % (
        ik("lock"), E(g["titel"]), E(g["sub"]), teile, E(g["hin"]), E(g["her"]), ik("spark"), E(g["ki"]), E(g["kis"]), ik("check"), E(g["du"]), E(g["dus"]))


def markdown(m):
    """Dieselbe Notiz als Textdatei und in der Anzeige."""
    return ('<div class="hbmd"><div><small>%s</small><pre># %s\n\n- **%s** %s\n- [[%s]] %s</pre></div>'
            '<div><small>%s</small><div class="hbmr"><b>%s</b><ul><li><strong>%s</strong> %s</li><li><u>%s</u> %s</li></ul></div></div></div>') % tuple(
        E(m[k]) for k in ("l", "h", "b", "x", "p", "y", "r", "h", "b", "x", "p", "y"))


def menue(m, zeichen):
    """Das Menü beim rechten Mausklick auf das Symbol, „Nach Update suchen“ hervorgehoben (Zeile m["an"])."""
    z = "".join("<hr>" if not t else '<div%s>%s</div>' % (' class="on"' if n == m["an"] else "", E(t)) for n, t in enumerate(m["z"]))
    return '<div class="hbmn"><p>%s</p><div class="hbmm">%s</div><div class="hbml"><span class="hbmi">%s</span>12:30</div></div>' % (E(m["t"]), z, zeichen)


def tag(L, titel):
    return '<h3 class="hbth">%s</h3><ol class="hbtag">%s</ol>' % (E(titel), "".join("<li><em>%s</em><b>%s</b><span>%s</span></li>" % tuple(E(x) for x in z) for z in L))


def einzeln(L):
    """Jede Zeile zum Aufklappen: Name und Kurzfassung sichtbar, der volle Text darunter."""
    return '<div class="hbd">%s</div>' % "".join("<details><summary><b>%s</b> <span>%s</span></summary><p>%s</p></details>" % tuple(E(x) for x in z) for z in L)
