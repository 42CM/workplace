"""Gleiche Aufgabe, gleiches Bauteil: Fenster, Meldungen, Einsprechen und Löschen gibt es in der Oberfläche nur einmal (web/shared.js, web/shared.css).

Aufruf: python werkzeuge/tests/sharedtest.py

Der Test liest nur den Quelltext (unter einer Sekunde). Er schlägt an, sobald eine Seite ein eigenes Fenster, eine eigene Meldung, eine eigene
Aufnahme oder ein Löschen ohne „Rückgängig“ bekommt. Neue Ausnahmen brauchen einen Grund und stehen unten.
"""
import re
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parents[2] / "web"
PAGES = {f.name: f.read_text(encoding="utf-8") for f in sorted(WEB.glob("*")) if f.suffix in (".js", ".html", ".css")}
SHARED = ("shared.js", "shared.css")
SEPARATE = {        # gleiche Funktionen und Worte, bewusst mit eigenem Aufbau
    "float.html": "Spickzettel: eigenes kleines Fenster ohne Platz für Dialoge",
    "zeitreise.js": "Zeitreise: Vollbild mit eigener Anordnung",
    "spiel.js": "Spiel: Vollbild mit eigener Anordnung",
}
PARTS = ("dlg", "dlgEsc", "dlgClose", "dlgCloseNow", "dlgLock", "dlgSave", "toast", "undoToast", "fail", "micBtn", "micUI", "voiceStart", "voiceStop", "voiceCancel")
QUESTIONS = {       # Löschen mit Rückfrage: nur, wo es kein Zurück gibt oder ein ganzes Projekt betroffen ist
    "wpTrashProj": "ganzes Projekt", "ktForget": "endgültig, Daten einer Person", "bkClean": "endgültig, alte Sicherungen", "calDrop": "der Link steht nirgends sonst",
}


def defined(name, text):
    return re.findall(r"(?:^|[;{}\s])(?:async\s+)?function\s+%s\s*\(|(?:const|let|var|,)\s*%s\s*=\s*(?:async\s*)?(?:\(|\w+\s*=>)" % (name, name), text)


class Shared(unittest.TestCase):
    def pages(self):
        return {n: t for n, t in PAGES.items() if n not in SHARED and n not in SEPARATE}

    def test_parts_exist_once(self):
        for part in PARTS:
            self.assertEqual(len(defined(part, PAGES["shared.js"])), 1, part + " fehlt in shared.js oder steht dort doppelt")
            for name, text in self.pages().items():
                self.assertFalse(defined(part, text), "%s hat ein eigenes %s. Es steht in web/shared.js." % (name, part))

    def test_every_page_uses_the_frame(self):
        for page in ("cockpit.html", "project-window.html", "project-picture.html"):
            for need in ('src="/shared.js"', 'href="/shared.css"', 'id="ovl"', 'id="dlg"', 'id="toast"'):
                self.assertIn(need, PAGES[page], page)

    def test_no_second_window(self):
        for name, text in self.pages().items():
            self.assertNotRegex(text, r"<dialog\b|\.showModal\(", name + ": Fenster öffnet dlg() aus web/shared.js")

    def test_one_recording(self):
        allowed = {"conversation.js", *SEPARATE}      # Gespräche sind lange Aufnahmen mit Zustimmung und eigenem Ablauf
        for name, text in PAGES.items():
            if name not in SHARED and name not in allowed:
                self.assertNotRegex(text, r"(?:API|post|fetch)\(\s*[\"'`]/api/rec/start", name + ": Aufnahmen beginnt voiceStart() aus web/shared.js")

    def test_one_word(self):
        for name, text in PAGES.items():
            self.assertNotRegex(text, r">\s*Stopp?\s*<|\"Stopp\"", name + ": Eine Aufnahme endet überall mit „Fertig“")

    def test_no_native_question(self):
        for name, text in self.pages().items():
            self.assertNotRegex(text, r"(?<![\w.])(?:alert|confirm|prompt)\(['\"`]", name)

    def test_shared_look_once(self):
        for name, text in self.pages().items():
            self.assertNotRegex(text, r"(?m)^\s*(?:#toast|#dlg|\.ovl|\.hbtn|\.bigbtn)\s*\{(?!(?:bottom|top):[^;}]*\})", name + ": Das Aussehen steht in web/shared.css, eine Seite ändert höchstens den Ort der Meldungen")

    def test_old_button_names_are_gone(self):
        """Auch zusammengesetzt nicht: ${x ? "pri" : "bt"} ergäbe einen Knopf ohne Aussehen."""
        for name, text in self.pages().items():
            self.assertNotRegex(text, r"""<button[^>]*class=\"(?:\$\{[^}"]*)?(?:[\w-]+ )*(?:pri|bt)[ \"]|\? \"(?:pri|bt)\"|: \"(?:pri|bt)\"\}""", name + ": Knöpfe heißen .bigbtn und .hbtn (web/shared.css)")

    def test_delete_offers_undo(self):
        """Was in den Papierkorb geht oder gelöscht wird, meldet sich mit „Rückgängig“."""
        for name, text in self.pages().items():
            for m in re.finditer(r"toast\((?:[^()\"`]*\+\s*)?[\"`]([^\"`]*)", text):
                said = m.group(1)
                if text[max(0, m.start() - 4):m.start()] == "undo" or not re.search(r"^(?:Gelöscht|.* gelöscht\.?$|.*(?:liegt|liegen) im Papierkorb\.$|Entfernt)", said):
                    continue
                if name == "conversation.js" or re.search(r"Kopie|[Vv]ersion|Gesprochen", said):      # Aufnahmen gehen endgültig, Änderungen behalten ihre Kopie
                    continue
                if text[m.start() - 5:m.start()] == "back)":      # undoable(): der Server nennt keinen Weg zurück
                    continue
                self.fail("%s: „%s“ ohne „Rückgängig“. undoable(), trashIt() oder saved() verwenden." % (name, said))

    def test_questions_are_listed(self):
        """Eine Rückfrage vor dem Löschen braucht einen Grund in QUESTIONS."""
        for m in re.finditer(r"\n\s(\w+): (?:async )?(?:\([^)]*\)|\w+) => [^\n]*dlg\(`<h3>[^<]*(?:löschen\?|entfernen\?|Papierkorb\?|legen\?)", PAGES["cockpit.html"]):
            self.assertIn(m.group(1), QUESTIONS, "Rückfrage vor dem Löschen: " + m.group(1))


if __name__ == "__main__":
    unittest.main()
