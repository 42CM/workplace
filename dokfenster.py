"""Das Editorfenster der Desktop-Hülle: ein einziges Fenster für alle Dokumente (ab 2.0.87).

app.py (Windows) und app_mac.py (macOS) nutzen dieselbe Klasse. Ein Klick auf ein weiteres Dokument wechselt im offenen
Fenster das Dokument und holt es nach vorn; die Seite speichert vorher (web/cockpit.html, dokWechsel). Schließen heißt
ausblenden: Lage und Größe bleiben, das nächste Dokument ist sofort da, und schlägt das Speichern fehl, ist der Text noch da.
"""
import json
import threading
import traceback
import urllib.parse

TITEL = "Editor · work/place"


class Editorfenster:
    def __init__(self, erzeugen, nach_vorn, port, beendet=lambda: False, bereit=None):
        """erzeugen(url, titel) baut das Fenster, nach_vorn(fenster) holt es nach vorn, port() nennt den Port der App,
        beendet() sagt, ob die App gerade schließt, bereit(fenster) läuft nach jedem Zeigen (z. B. Anzeige-Schutz)."""
        self.erzeugen, self.nach_vorn, self.port, self.beendet, self.bereit = erzeugen, nach_vorn, port, beendet, bereit
        self.fenster = None
        self.sperre = threading.RLock()

    def _js(self, code):
        """Ohne zu warten: evaluate_js wartet sonst, bis die Seite geladen ist."""
        w = self.fenster

        def lauf():
            try:
                w.evaluate_js(code)
            except Exception:
                traceback.print_exc()
        if w is not None:
            threading.Thread(target=lauf, daemon=True).start()

    def oeffnen(self, rel):
        with self.sperre:
            if self.fenster is not None:
                try:
                    self.nach_vorn(self.fenster)
                    self._js("window.dokWechsel && dokWechsel(%s)" % json.dumps(rel))
                    self._zeigen()
                    return True
                except Exception:           # Fenster gibt es nicht mehr: neu anlegen
                    traceback.print_exc()
                    self.fenster = None
            w = self.erzeugen("http://127.0.0.1:%s/?dok=%s" % (self.port(), urllib.parse.quote(rel)), TITEL)
            self.fenster = w
            w.events.closing += self.beim_schliessen
            w.events.closed += self._weg
            w.events.shown += self._zeigen
            return True

    def _zeigen(self, *a):
        if self.bereit and self.fenster is not None:
            try:
                self.bereit(self.fenster)
            except Exception:
                traceback.print_exc()

    def _weg(self, *a):
        self.fenster = None

    def beim_schliessen(self, *a):
        if self.beendet():
            return True
        self.schliessen()
        return False

    def schliessen(self, rel=""):
        """Ausblenden und die Seite speichern lassen. Klappt das Speichern nicht, holt sie das Fenster selbst zurück."""
        w = self.fenster
        if w is None:
            return False
        self._js("window.dokSichern && dokSichern()")
        threading.Thread(target=w.hide, daemon=True).start()
        return True

    def vor_dem_beenden(self, warten=0.7):
        """Beim Beenden der App: der Seite kurz Zeit geben, offenen Text zu speichern."""
        if self.fenster is None:
            return
        fertig = threading.Event()
        w = self.fenster

        def lauf():
            try:
                w.evaluate_js("window.dokSichern && dokSichern(); 1")
            except Exception:
                pass
            fertig.set()
        threading.Thread(target=lauf, daemon=True).start()
        fertig.wait(warten)
        threading.Event().wait(warten)
