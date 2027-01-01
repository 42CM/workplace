"""Gleiche Aufgabe, gleiches Bauteil: Fenster, Meldungen, Einsprechen und Löschen gibt es in der Oberfläche nur einmal (web/shared.js, web/shared.css),
ebenso das Eingabefenster je Person, Aufgabe, Termin, Organisation und Projekt (web/entry-windows.js), die Personenauswahl (web/people-picker.js),
Notizfeld, Dateizeile mit Menü, Hochladen und die Knöpfe an Vorschlägen (web/parts.js) und „Dokument erstellen“ (web/document-order.js).

Aufruf: python werkzeuge/tests/sharedtest.py

Der Test liest nur den Quelltext (unter einer Sekunde). Er schlägt an, sobald eine Seite ein eigenes Fenster, eine eigene Meldung, eine eigene
Aufnahme oder ein Löschen ohne „Rückgängig“ bekommt. Neue Ausnahmen brauchen einen Grund und stehen unten.
"""
import re
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parents[2] / "web"
PAGES = {f.name: f.read_text(encoding="utf-8") for f in sorted(WEB.glob("*")) if f.suffix in (".js", ".html", ".css")}
SHARED = ("shared.js", "shared.css", "glass.js", "glass.css")
SEPARATE = {        # gleiche Funktionen und Worte, bewusst mit eigenem Aufbau
    "float.html": "Spickzettel: eigenes kleines Fenster ohne Platz für Dialoge",
    "zeitreise.js": "Zeitreise: Vollbild mit eigener Anordnung",
    "spiel.js": "Spiel: Vollbild mit eigener Anordnung",
}
PARTS = ("dlg", "dlgEsc", "dlgClose", "dlgCloseNow", "dlgLock", "dlgSave", "toast", "undoToast", "fail", "micBtn", "micUI", "voiceStart", "voiceStop", "voiceCancel", "undoable", "sameNames", "sameAsk")
ENTRY_PARTS = {"entry-windows.js": ("entryWin", "personWin", "entrySave", "personSave"), "people-picker.js": ("pwHTML", "sugLoad", "sugZeige", "klNorm")}
PART_FILES = {"parts.js": ("noteField", "noteWin", "wpPopup", "extB", "fileRow", "fileMore", "uploadFiles", "uploadSaid", "filePick", "suggestBtns"), "document-order.js": ("docOrder", "docMenu", "aufBody")}
ONE_WAY = {         # was nur eine Datei mit dem Server spricht oder zeichnet: Muster, Heimat, Satz
    r"/api/v2/inbox/upload": ("parts.js", "Hochgeladen wird mit uploadFiles()"),
    r"API\(\s*[\"'`]/api/v2/werk/(?:start|prompt|info|vorbilder)": ("document-order.js", "Dokumente bestellt das Fenster „Dokument erstellen“ (docOrder)"),
    r"API\(\s*[\"'`]/api/v2/(?:office/(?:oeffnen|zeigen)|pdf)\b": ("parts.js", "Datei öffnen, zeigen, PDF: fileProgram, fileShow, filePdf"),
    r"class=\"(?:wppm|ext |sgb|notef)": ("parts.js", "Menü, Dateizeichen, Vorschlagsknöpfe und Notizfeld zeichnet parts.js"),
}
QUESTIONS = {       # Löschen mit Rückfrage: nur, wo es kein Zurück gibt oder ein ganzes Projekt betroffen ist
    "wpTrashProj": "ganzes Projekt", "ktForget": "endgültig, Daten einer Person", "bkClean": "endgültig, alte Sicherungen", "calDrop": "der Link steht nirgends sonst",
}

SAVES_ELSEWHERE = {       # ein einzelnes Feld auf der Seite selbst oder eine neue Organisation direkt aus der Auswahl
    "notiz_alt: z.alt": "die Notiz auf der Kontaktkarte, ein Feld der Seite", "{name: q, create: true": "neue Organisation aus der Vorschlagsliste",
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

    def test_one_entry_window(self):
        """Person, Aufgabe, Termin, Organisation und Projekt: Anlegen und Ändern geht überall durch dasselbe Fenster."""
        for home, parts in ENTRY_PARTS.items():
            for part in parts:
                self.assertEqual(len(defined(part, PAGES[home])), 1, part + " fehlt in %s oder steht dort doppelt" % home)
                for name, text in self.pages().items():
                    self.assertFalse(name != home and defined(part, text), "%s hat ein eigenes %s. Es steht in web/%s." % (name, part, home))
        title = r"<h3>(?:\$\{[^}]*\? *[\"`])?(?:Neue[sr]? )?(?:Person|Aufgabe|Termin|Organisation|Kunde|Projekt)(?: (?:anlegen|ändern|hinzufügen|bearbeiten|neu anlegen\?|für [^<]*))?(?:<|[\"`])"
        ways = r"""op: "(?:project_new|kunde_new|person_edit|task_edit)"|/api/v3/(?:person|org)/save|op: "save", typ"""
        for name, text in self.pages().items():
            if name != "entry-windows.js":
                self.assertNotRegex(text, title, name + ": Dieses Fenster gibt es schon in web/entry-windows.js (entryWin, personWin)")
                for m in re.finditer(ways, text):
                    line = text[text.rfind("\n", 0, m.start()) + 1:text.find("\n", m.end())]
                    self.assertTrue(any(w in line for w in SAVES_ELSEWHERE), "%s speichert an web/entry-windows.js vorbei: %s" % (name, line[:120]))

    def test_documents_files_notes_and_suggestions_once(self):
        for home, parts in PART_FILES.items():
            for part in parts:
                self.assertEqual(len(defined(part, PAGES[home])), 1, part + " fehlt in %s oder steht dort doppelt" % home)
                for name, text in self.pages().items():
                    self.assertFalse(name != home and defined(part, text), "%s hat ein eigenes %s. Es steht in web/%s." % (name, part, home))
        for name, text in self.pages().items():
            for way, (home, told) in ONE_WAY.items():
                found = re.search(way, text)
                self.assertFalse(name != home and found, "%s: %s aus web/%s verwenden: %s" % (name, told, home, text[found.start():found.start() + 90] if found else ""))

    def test_suggestions_have_the_same_buttons(self):
        """Annehmen und Ablehnen eines Vorschlags: überall dieselben Knöpfe mit denselben Worten."""
        for name, text in self.pages().items():
            self.assertNotRegex(text, r"<button[^>]*>(?:Annehmen|Alle annehmen|Nicht übernehmen|Vorschlag ablehnen)<", name + ": suggestBtns() aus web/parts.js verwenden")

    def test_every_way_asks_for_similar_names(self):
        """Beide Funktionen, die mit dem Server sprechen, stellen die Frage nach fast gleichen Namen."""
        for name in ("cockpit.html", "project-window.js"):
            self.assertEqual(len(re.findall(r"j\.similar\) return (?:await )?sameNames\(", PAGES[name])), 1, name)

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
