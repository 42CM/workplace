"""Das Editorfenster der Desktop-Hülle: ein einziges Fenster für alle Dokumente (ab 2.0.87).

app.py (Windows) und app_mac.py (macOS) nutzen dieselbe Klasse. Ein Klick auf ein weiteres Dokument wechselt im offenen
Fenster das Dokument und holt es nach vorn; die Seite speichert vorher (web/cockpit.html, dokWechsel). Schließen heißt
ausblenden: Lage und Größe bleiben, das nächste Dokument ist sofort da, und schlägt das Speichern fehl, ist der Text noch da.

Vollbild (ab 2.1.4): Die Seite ruft vollbild("voll") bzw. vollbild("praes") für die Präsentation, "" beendet beides. Nur während
der Präsentation ist das Fenster beim Bildschirmteilen sichtbar, sonst sähen die Zuschauer einer Videokonferenz nichts.
"""
import json
import threading
import traceback
import urllib.parse

TITEL = "Editor · work/place"
PROJECT_TITLE = "Projektmanagement · work/place"


class Editorfenster:
    titel = TITEL

    def adresse(self, rel):
        return "/?dok=" + urllib.parse.quote(rel)

    def wechsel(self, rel):
        return "window.dokWechsel && dokWechsel(%s)" % json.dumps(rel)

    def __init__(self, erzeugen, nach_vorn, port, beendet=lambda: False, bereit=None, ausblende_pause=0.0, verlassen=None):
        """erzeugen(url, titel) baut das Fenster, nach_vorn(fenster) holt es nach vorn, port() nennt den Port der App,
        beendet() sagt, ob die App gerade schließt, bereit(fenster, zeigen) läuft nach jedem Zeigen (Anzeige-Schutz;
        zeigen = Präsentation läuft, also sichtbar), ausblende_pause = Sekunden zwischen Vollbild-Ende und Ausblenden,
        verlassen(fenster) läuft, wenn das Vollbild am System vorbei endet (grüner Knopf auf dem Mac)."""
        self.erzeugen, self.nach_vorn, self.port, self.beendet, self.bereit = erzeugen, nach_vorn, port, beendet, bereit
        self.ausblende_pause, self.verlassen, self.wechselt = ausblende_pause, verlassen, False
        self.fenster = None
        self.art = ""               # "" = Fenster, "voll" = Vollbild, "praes" = Präsentation
        self.gross = self.war_gross = False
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
                    self._js(self.wechsel(rel))
                    self._zeigen()
                    return True
                except Exception:           # Fenster gibt es nicht mehr: neu anlegen
                    traceback.print_exc()
                    self.fenster = None
            w = self.erzeugen("http://127.0.0.1:%s%s" % (self.port(), self.adresse(rel)), self.titel)
            self.fenster, self.art, self.gross = w, "", False
            w.events.maximized += lambda *a: self._groesse(True)
            w.events.restored += lambda *a: self._groesse(False)
            w.events.closing += self.beim_schliessen
            w.events.closed += self._weg
            w.events.shown += self._zeigen
            return True

    def _zeigen(self, *a):
        if self.bereit and self.fenster is not None:
            try:
                self.bereit(self.fenster, self.art == "praes")
            except Exception:
                traceback.print_exc()

    def _groesse(self, gross):
        if not self.art:            # im Vollbild meldet das Fenster ebenfalls „maximiert“
            self.gross = gross
        elif not gross and not self.wechselt:       # Vollbild wurde außerhalb der Seite beendet
            self.art = ""
            self._zeigen()
            if self.verlassen:
                self.verlassen(self.fenster)
            self._js("window.dwVollWeg && dwVollWeg()")

    def vollbild(self, art=""):
        """Vollbild an oder aus. False, wenn es kein eigenes Fenster gibt (dann nimmt die Seite das Vollbild des Browsers)."""
        art = art if art in ("voll", "praes") else ""
        with self.sperre:
            w = self.fenster
            if w is None:
                return False
            war, self.wechselt = self.art, True
            try:
                if art and not war:
                    self.war_gross, self.art = self.gross, "voll"
                    w.toggle_fullscreen()
                elif war and not art:
                    self.art = "voll"           # erst wieder schützen, dann umbauen
                    self._zeigen()
                    w.toggle_fullscreen()
                    if self.war_gross:          # pywebview stellt nur Lage und Größe her, nicht „maximiert“
                        w.maximize()
                    self.gross = self.war_gross
                self.art = art
            except Exception:
                self.art = war
                raise
            finally:
                self.wechselt = False
                self._zeigen()
            return True

    def _weg(self, *a):
        self.fenster, self.art = None, ""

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
        self._js("window.dwPrZu && dwPrZu(); window.dokSichern && dokSichern()")

        def weg():
            if self.art:
                try:
                    self.vollbild("")
                    threading.Event().wait(self.ausblende_pause)
                except Exception:
                    traceback.print_exc()
            w.hide()
        threading.Thread(target=weg, daemon=True).start()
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


class ProjectWindow(Editorfenster):
    """Fenster „Projektmanagement“ (ab 2.1.16): ein Fenster für alle Projekte, gleiches Verhalten wie der Editor.
    Geöffnet wird mit open(Projektname, Stelle); Stelle ist leer, eine Seite (z. B. „packages“) oder die ID eines Pakets."""
    titel = PROJECT_TITLE

    def adresse(self, target):
        return ("/picture" if target[1] == "picture" else "/project") + "?name=%s&at=%s" % tuple(urllib.parse.quote(x, safe="") for x in target)

    def wechsel(self, target):
        return "window.projectOpen && projectOpen(%s, %s)" % tuple(json.dumps(x) for x in target)

    def open(self, name, place=""):
        return self.oeffnen((name, place))
