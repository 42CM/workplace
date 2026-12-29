"""Logos von Organisationen (org_logos.py): was auf einer Website gefunden wird, was abgelehnt wird und wo die Datei liegt.

Aufruf: python werkzeuge/tests/orglogotest.py      ohne Netz, ohne App, alle Namen erfunden
"""
import base64
import struct
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import cockpit as c  # noqa: E402
import org_logos as L  # noqa: E402

PNG = b"\x89PNG\r\n\x1a\n" + b"\0\0\0\rIHDR" + struct.pack(">II", 300, 100) + b"\x08\x06\0\0\0"
SVG = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 9 9"><path d="M0 0h9v9z"/></svg>'
SITE = "https://www.musterstadt.example.org/"


def web(pages):
    """Ersatz für den Abruf: Adresse -> (Bytes, Art). Alles andere ist nicht erreichbar."""
    def get(url, limit):
        if url not in pages:
            raise OSError("nicht erreichbar")
        return pages[url][0], pages[url][1], url
    return get


def sources(html):
    return [x["src"] for x in L.candidates(html, SITE)]


class Finding(unittest.TestCase):
    def test_header_logo_comes_first(self):
        html = """<link rel="icon" href="/fav.png" sizes="32x32"><header><a class="site-logo" href="/"><img src="/img/kopf.svg" alt="Startseite"></a></header>
          <div class="partner"><img src="/img/logo-partner.png" alt="Logo Partner"></div><footer><img src="/img/logo-klein.png"></footer>"""
        got = sources(html)
        self.assertEqual(got[0], SITE + "img/kopf.svg")
        self.assertNotIn(SITE + "img/logo-partner.png", got)
        self.assertLess(got.index(SITE + "img/logo-klein.png"), got.index(SITE + "favicon.ico"))

    def test_structured_data(self):
        for logo in ('"/l.png"', '{"@type": "ImageObject", "url": "/l.png"}', '["/l.png"]'):
            self.assertEqual(sources('<script type="application/ld+json">{"@graph": [{"@type": "Organization", "logo": %s}]}</script>' % logo)[0], SITE + "l.png")
        self.assertEqual(sources('<script type="application/ld+json">{kaputt</script>'), [SITE + "favicon.ico"])

    def test_inline_svg(self):
        first = sources('<header><a class="logo"><svg viewBox="0 0 9 9"><title>A &amp; B</title><path d="M0 0h9v9z"/></svg></a></header><p>Text</p>')[0]
        self.assertTrue(first.startswith("data:image/svg+xml;base64,"))
        text = base64.b64decode(first.split(",")[1]).decode()
        self.assertEqual(L.kind(text.encode()), "image/svg+xml")
        self.assertIn("A &amp; B", text)
        self.assertEqual(sources('<div class="menu"><svg><path d="M0 0"/></svg></div>'), [SITE + "favicon.ico"])

    def test_lazy_image_and_base(self):
        self.assertEqual(sources('<base href="/cms/"><img class="logo" src="data:image/gif;base64,R0lG" data-src="l.png">')[0], SITE + "cms/l.png")

    def test_find_drops_what_is_no_picture(self):
        html = '<header><img class="logo" src="/a.png"><img class="logo" src="/b.svg"><img class="logo" src="/c.png"><img class="logo" src="/d.png"></header>'
        r = L.find(SITE, web({SITE: (html.encode(), "text/html"), SITE + "a.png": (b"<html>Fehler</html>", "image/png"), SITE + "b.svg": (SVG, "text/plain"),
                              SITE + "c.png": (PNG, ""), SITE + "favicon.ico": (PNG, "")}))
        self.assertEqual([x["data"][:18] for x in r["found"]], ["data:image/svg+xml", "data:image/png;bas"])

    def test_address(self):
        self.assertEqual(L.address("www.musterstadt.example.org"), "https://www.musterstadt.example.org")
        for bad in ("", "file:///etc/passwd", "javascript:alert(1)", "nur Text", "musterstadt", "ftp://example.org"):
            self.assertEqual(L.address(bad), "", bad)
        plain = web({"http://alt.example.org": (b"<img class=logo src=/l.png>", ""), "http://alt.example.org/l.png": (PNG, "")})
        self.assertEqual(len(L.find("alt.example.org", plain)["found"]), 1)
        with self.assertRaises(c.Conflict):
            L.find("https://weg.example.org", web({}))

    def test_own_network_stays_closed(self):
        for u in ("http://127.0.0.1/", "http://192.168.1.1/logo.png", "http://localhost:8765/", "http://[::1]/", "http://169.254.169.254/"):
            with self.assertRaises(ValueError):
                L.get(u, 1000)
            with self.assertRaises(ValueError):
                L._Redirects().redirect_request(None, None, 302, "", {}, u)


class Storing(unittest.TestCase):
    def test_only_png(self):
        self.assertEqual(L.png_bytes("data:image/png;base64," + base64.b64encode(PNG).decode()), PNG)
        for bad in ("", None, "data:image/svg+xml;base64,AAAA", "data:image/png;base64," + base64.b64encode(SVG).decode(), "data:image/png;base64," + "A" * 2_100_000):
            with self.assertRaises(c.Conflict):
                L.png_bytes(bad)

    def test_place_and_stamp(self):
        with tempfile.TemporaryDirectory() as d:
            v = Path(d)
            self.assertEqual(L.stamps(v), {})
            for bad in ("../x", "per-1", "org-1/../../x", ""):
                with self.assertRaises(c.Conflict):
                    L.path(v, bad)
            f = L.path(v, "org-1a2b")
            f.parent.mkdir(parents=True)
            f.write_bytes(PNG)
            f.with_name("org-3c.png").write_bytes(b"kaputt")
            f.with_name("anderes.png").write_bytes(PNG)
            self.assertEqual({k: x[1] for k, x in L.stamps(v).items()}, {"org-1a2b": 3.0})


if __name__ == "__main__":
    unittest.main()
