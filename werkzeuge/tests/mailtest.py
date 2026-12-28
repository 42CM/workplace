"""Mails aus der Inbox lesen (.eml und .msg), ohne laufende App. Alle Mails sind erfunden und entstehen beim Test.

    python werkzeuge/tests/mailtest.py
"""
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("BRIEFING_DATA", tempfile.mkdtemp(prefix="wp-mailtest-"))
os.environ.setdefault("WORKPLACE_DATA", os.environ["BRIEFING_DATA"])
sys.path[:0] = [str(Path(__file__).resolve().parents[2]), str(Path(__file__).resolve().parent)]
import einsortieren  # noqa: E402
import inbox_dateien as make  # noqa: E402

BODY = "Grüße aus Musterstadt. Die Frist für den Förderantrag endet am 31. Januar."


class Mails(unittest.TestCase):
    def setUp(self):
        self.d = Path(self.enterContext(tempfile.TemporaryDirectory())) if hasattr(self, "enterContext") else Path(tempfile.mkdtemp())

    def raw(self, text, name="a.eml"):
        (self.d / name).write_bytes(text if isinstance(text, bytes) else text.replace("\n", "\r\n").encode("utf-8"))
        return einsortieren.lesen(self.d / name)

    def made(self, name, how, *a, **k):
        how(self.d / name, *a, **k)
        return einsortieren.lesen(self.d / name)

    def test_eml_base64(self):
        for charset in ("utf-8", "iso-8859-1", "cp1252"):
            r = self.made("a.eml", make.eml, "Förderantrag: Rückfrage", BODY, charset=charset)
            self.assertIn(BODY, r["text"])
            self.assertIn("Betreff: Förderantrag: Rückfrage\nVon: Erika Musterfrau <erika@example.org>\nAn: Alex Beispiel <alex@example.org>\nDatum: ", r["text"])
            self.assertRegex(r["text"], r"Datum: 0[67]\.12\.2026, \d\d:\d\d Uhr")
            self.assertEqual(r["hinweis"], "Mail")

    def test_eml_quoted_printable(self):
        r = self.raw("Subject: =?iso-8859-1?Q?Gr=FC=DFe?=\nContent-Type: text/plain; charset=iso-8859-1\nContent-Transfer-Encoding: quoted-printable\n\nSch=F6ne Gr=FC=\n=DFe\n")
        self.assertIn("Betreff: Grüße", r["text"])
        self.assertIn("Schöne Grüße", r["text"])

    def test_eml_html_only(self):
        r = self.made("a.eml", make.eml, "T", "<html><head><style>p{color:red}</style><title>weg</title></head><body><p>Erster&nbsp;Absatz</p><p>5 &lt; 6 &amp; Ende</p></body></html>", html=True)
        self.assertIn("Erster Absatz\n", r["text"])
        self.assertIn("5 < 6 & Ende", r["text"])
        self.assertNotRegex(r["text"], "color|weg|<p>")

    def test_eml_attachments(self):
        r = self.made("a.eml", make.eml, "T", BODY, files=("Übersicht.pdf", "Plan.pdf"))
        self.assertIn("Anhänge (nur die Namen, nicht gelesen): Übersicht.pdf; Plan.pdf", r["text"])
        self.assertNotIn("PDF-1.4", r["text"])

    def test_eml_forwarded_mail_stays_attachment(self):
        r = self.raw("Subject: Aussen\nContent-Type: multipart/mixed; boundary=x\n\n--x\nContent-Type: text/plain\n\nText aussen\n--x\nContent-Type: message/rfc822\n\nSubject: Innen\n\nText innen\n--x--\n")
        self.assertIn("Text aussen", r["text"])
        self.assertIn("nicht gelesen): Innen", r["text"])
        self.assertNotIn("Text innen", r["text"])

    def test_eml_damaged(self):
        self.assertIn("Hallo", self.raw("Subject: x\nDate: irgendwann\nContent-Type: text/plain; charset=gibtesnicht\n\nHallo\n")["text"])
        self.assertIn("Hallo", self.raw("Subject: x\nContent-Type: multipart/mixed; boundary=x\n\n--x\nContent-Type: text/plain\n\nHallo\n")["text"])
        self.assertEqual(self.raw(b"")["hinweis"], "Mail ohne lesbaren Text")

    def test_msg(self):
        for codepage in (0, 1252):
            r = self.made("a.msg", make.msg, "Rückfrage", BODY, codepage=codepage, files=("Übersicht.pdf",))
            self.assertIn("Betreff: Rückfrage\nVon: Erika Musterfrau <erika@example.org>\nAn: Beispiel, Alex; Team Beispiel\nDatum: ", r["text"])
            self.assertRegex(r["text"], r"Datum: \d\d\.\d\d\.20\d\d, \d\d:\d\d Uhr")
            self.assertIn("Übersicht.pdf", r["text"])
            self.assertIn(BODY, r["text"])
            self.assertEqual(r["hinweis"], "Mail")

    def test_msg_long_and_html(self):
        long = "\n".join("Zeile %d mit Grüßen" % i for i in range(600))
        self.assertIn("Zeile 599 mit Grüßen", self.made("a.msg", make.msg, "T", long)["text"])
        self.assertIn("Nur in HTML: Grüße", self.made("a.msg", make.msg, "T", html="<p>Nur in HTML: Grüße</p>".encode())["text"])

    def test_msg_without_text(self):
        self.assertEqual(self.made("a.msg", make.msg, "T")["hinweis"], "Mail ohne lesbaren Text")
        self.assertIn("verschlüsselt", self.made("a.msg", make.msg, "T", kind="IPM.Note.SMIME")["hinweis"])

    def test_msg_damaged(self):
        self.assertIn("keine Outlook-Mail", self.raw("kein OLE", "a.msg")["hinweis"])
        make.msg(self.d / "b.msg", "T", BODY)
        whole = (self.d / "b.msg").read_bytes()
        for cut in (100, 600, len(whole) // 2, len(whole) - 700):      # nie ein Absturz, immer ein Hinweis
            self.assertTrue(self.raw(whole[:cut], "c.msg")["hinweis"])

    def test_msg_without_package(self):
        make.msg(self.d / "a.msg", "T", BODY)
        with mock.patch.dict(sys.modules, {"olefile": None}):
            r = einsortieren.lesen(self.d / "a.msg")
        self.assertRegex(r["hinweis"], r"^Inhalt nicht lesbar \(Baustein für Outlook-Mails fehlt, .*installieren\)$")

    def test_assignment_gets_text_not_code(self):
        make.eml(self.d / "Mail.eml", "Rückmeldung", BODY)
        make.msg(self.d / "Mail.msg", "Rückmeldung", BODY)
        t = einsortieren.material(self.d, ["Mail.eml", "Mail.msg"])
        self.assertEqual(t.count(BODY), 2)
        self.assertFalse(re.search(r"[A-Za-z0-9+/]{70,}", t))


if __name__ == "__main__":
    unittest.main()
