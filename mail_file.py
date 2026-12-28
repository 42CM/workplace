"""Gespeicherte Mails als Text lesen (ab 2.14.0): .eml mit Python selbst, .msg aus Outlook über olefile.

Gelesen werden Betreff, Absender, Empfänger, Datum, Text und die Namen der Anhänge. Anhänge werden nicht geöffnet.
"""
import datetime as dt
import email
import email.policy
import email.utils
import html
import re
import struct
from email.header import decode_header, make_header
from pathlib import Path

ENDINGS = (".eml", ".msg")
MAX_NAMES = 30      # Empfänger und Anhänge je Zeile


class Unreadable(RuntimeError):
    """Die Mail lässt sich nicht lesen; der Text sagt, warum."""


def plain(t):
    """HTML ohne Auszeichnung, mit Absätzen."""
    t = re.sub(r"(?is)<!--.*?-->|<(script|style|head|title)\b.*?</\1\s*>", " ", t)
    t = re.sub(r"(?i)<br\s*/?>|</(?:p|div|tr|li|h[1-6]|table)\s*>", "\n", re.sub(r"[ \t\r\n]+", " ", t))
    return html.unescape(re.sub(r"<[^>]+>", " ", t)).replace("\xa0", " ").replace("\u200b", "")


def _decode(raw, charset):
    for enc in (charset, "utf-8", "cp1252"):
        try:
            return raw.decode(enc)
        except (LookupError, TypeError, UnicodeDecodeError):
            continue
    return raw.decode("utf-8", "replace")


def _date(d):
    return d.astimezone().strftime("%d.%m.%Y, %H:%M Uhr") if d else ""


def _short(names, sep=", "):
    names = [re.sub(r"\s+", " ", n).strip() for n in names if n and n.strip()]
    return sep.join(names[:MAX_NAMES]) + (" und %d weitere" % (len(names) - MAX_NAMES) if len(names) > MAX_NAMES else "")


def _put(head, body, files, hint=""):
    lines = ["%s: %s" % (k, v) for k, v in head if v]
    if files:
        lines.append("Anhänge (nur die Namen, nicht gelesen): " + _short(files, "; "))
    return {"text": "\n".join(lines) + ("\n\n" + body.strip() if body.strip() else ""), "hint": hint or ("Mail" if body.strip() else "Mail ohne lesbaren Text")}


# ------------------------------------------------------------------ .eml
def _header(msg, name):
    out = []
    for v in msg.get_all(name) or []:
        try:
            out.append(str(make_header(decode_header(str(v)))))
        except Exception:
            out.append(str(v))
    return re.sub(r"\s+", " ", ", ".join(out)).strip()


def _eml_parts(msg, plain_parts, html_parts, files):
    """Textteile und Anhänge sammeln. Eine angehängte Mail zählt als Anhang, ihr Text gehört nicht zu dieser Mail."""
    if msg.get_content_type() == "message/rfc822" or msg.get_content_disposition() == "attachment" or (msg.get_filename() and msg.get_content_maintype() != "multipart"):
        name = msg.get_filename() or ""
        if not name and msg.is_multipart():
            name = _header(msg.get_payload(0), "Subject") or "Angehängte Mail"
        files.append(str(make_header(decode_header(name))) if "=?" in name else name or "ohne Namen")
    elif msg.is_multipart():
        for part in msg.get_payload():
            _eml_parts(part, plain_parts, html_parts, files)
    elif msg.get_content_type() in ("text/plain", "text/html"):
        t = _decode(msg.get_payload(decode=True) or b"", msg.get_content_charset())
        (plain_parts if msg.get_content_type() == "text/plain" else html_parts).append(t)


def _eml(raw):
    msg = email.message_from_bytes(raw, policy=email.policy.compat32)
    plain_parts, html_parts, files = [], [], []
    _eml_parts(msg, plain_parts, html_parts, files)
    body = "\n\n".join(t for t in plain_parts if t.strip()) or "\n\n".join(plain(t) for t in html_parts)
    try:
        date = _date(email.utils.parsedate_to_datetime(msg["Date"]))
    except (TypeError, ValueError):
        date = _header(msg, "Date")
    locked = msg.get_content_type() in ("multipart/encrypted", "application/pkcs7-mime", "application/x-pkcs7-mime")
    head = [("Betreff", _header(msg, "Subject")), ("Von", _header(msg, "From")), ("An", _short(_header(msg, "To").split(","))),
            ("Kopie", _short(_header(msg, "Cc").split(","))), ("Datum", date)]
    return _put(head, body, files, "Mail, verschlüsselt, Text nicht lesbar" if locked and not body.strip() else "")


# ------------------------------------------------------------------ .msg (Outlook, Aufbau nach MS-OXMSG)
# Jede Eigenschaft liegt als eigener Strom „__substg1.0_<Nummer><Art>“; Datum und Zeichensatz stehen fest im Strom der Eigenschaften.
SUBJECT, SENDER, SENDER_MAIL, SENDER_SMTP, TO, CC, BODY, HTML = 0x0037, 0x0C1A, 0x0C1F, 0x5D01, 0x0E04, 0x0E03, 0x1000, 0x1013
HEADERS, SENT, RECEIVED, CLASS, CODEPAGE, HTML_CODEPAGE = 0x007D, 0x0039, 0x0E06, 0x001A, 0x3FFD, 0x3FDE
FILE_LONG, FILE_SHORT, FILE_TITLE = 0x3707, 0x3704, 0x3001
CODEPAGES = {65001: "utf-8", 20127: "ascii", 28591: "latin-1", 28605: "iso-8859-15", 1200: "utf-16-le"}


class _Msg:
    def __init__(self, ole):
        self.ole = ole
        self.fixed = {}
        raw = self._raw(["__properties_version1.0"]) or b""
        for i in range(32, len(raw) - 15, 16):          # 32 Byte Kopf, danach je Eigenschaft 16 Byte
            kind, number = struct.unpack("<HH", raw[i:i + 4])
            self.fixed[number] = (kind, raw[i + 8:i + 16])

    def _raw(self, path):
        if not self.ole.exists(path):
            return None
        with self.ole.openstream(path) as f:
            return f.read()

    def codepage(self, number):
        kind, raw = self.fixed.get(number, (0, b""))
        n = struct.unpack("<I", raw[:4])[0] if kind == 3 else 0
        return CODEPAGES.get(n) or ("cp%d" % n if n else None)

    def text(self, number, folder=()):
        raw = self._raw([*folder, "__substg1.0_%04X001F" % number])
        if raw is not None:
            return raw.decode("utf-16-le", "replace").rstrip("\0")
        raw = self._raw([*folder, "__substg1.0_%04X001E" % number])
        return _decode(raw, self.codepage(CODEPAGE)).rstrip("\0") if raw is not None else ""

    def html(self):
        raw = self._raw(["__substg1.0_%04X0102" % HTML])
        return _decode(raw, self.codepage(HTML_CODEPAGE)) if raw is not None else self.text(HTML)

    def date(self, number):
        kind, raw = self.fixed.get(number, (0, b""))
        n = struct.unpack("<Q", raw)[0] if kind == 0x40 else 0
        try:
            return _date(dt.datetime(1601, 1, 1, tzinfo=dt.timezone.utc) + dt.timedelta(microseconds=n // 10)) if n else ""
        except (OverflowError, OSError, ValueError):
            return ""

    def files(self):
        out = []
        for folder in sorted({p[0] for p in self.ole.listdir(streams=True, storages=True) if p[0].lower().startswith("__attach_version1.0_#")}):
            out.append(self.text(FILE_LONG, [folder]) or self.text(FILE_SHORT, [folder]) or self.text(FILE_TITLE, [folder]) or "ohne Namen")
        return out


def _msg(path):
    try:
        import olefile
    except ImportError as ex:
        raise Unreadable("Baustein für Outlook-Mails fehlt, work/place bitte noch einmal installieren") from ex
    if not olefile.isOleFile(str(path)):
        raise Unreadable("keine Outlook-Mail")
    with olefile.OleFileIO(str(path)) as ole:
        m = _Msg(ole)
        header = email.message_from_string(m.text(HEADERS))
        name, mail = m.text(SENDER), m.text(SENDER_SMTP) or m.text(SENDER_MAIL)
        sender = _header(header, "From") or (name + (" <%s>" % mail if "@" in mail and mail != name else "")).strip()
        body = m.text(BODY)
        if not body.strip():
            body = plain(m.html())
        head = [("Betreff", m.text(SUBJECT)), ("Von", sender), ("An", _short(m.text(TO).split(";"), "; ")), ("Kopie", _short(m.text(CC).split(";"), "; ")),
                ("Datum", m.date(SENT) or m.date(RECEIVED))]
        locked = "smime" in m.text(CLASS).lower() and "multipartsigned" not in m.text(CLASS).lower()
        return _put(head, body, m.files(), "Mail, verschlüsselt, Text nicht lesbar" if locked and not body.strip() else "")


def read(path: Path):
    """Mail als {text, hint}. Wirft Unreadable, wenn die Datei keine lesbare Mail ist."""
    return _msg(path) if path.suffix.lower() == ".msg" else _eml(path.read_bytes())
