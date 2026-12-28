"""A stand-in for a Nextcloud: sign-in with the browser (login flow v2) and one address book over CardDAV. Used by contactssynctest.py and
contactscloudtest.js. It answers like Nextcloud 35, records every request and refuses everything that would change an address book.

    python werkzeuge/tests/cloud_stand_in.py <port>

For the tests: POST /test/confirm confirms the sign-in, POST /test/cards replaces the address book, POST /test/revoke ends the access,
GET /test/log returns the requests.
"""
import base64
import json
import re
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from xml.sax.saxutils import escape

USER, HOME = "alex@example.org", "/remote.php/dav/addressbooks/users/alex/"
HEAD = '<?xml version="1.0"?><d:multistatus xmlns:d="DAV:" xmlns:card="urn:ietf:params:xml:ns:carddav" xmlns:cs="http://calendarserver.org/ns/">%s</d:multistatus>'


def _response(href, prop):
    return "<d:response><d:href>%s</d:href><d:propstat><d:prop>%s</d:prop><d:status>HTTP/1.1 200 OK</d:status></d:propstat></d:response>" % (href, prop)


class Cloud(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, port=0):
        super().__init__(("127.0.0.1", port), Handler)
        self.url = "http://127.0.0.1:%d" % self.server_address[1]
        self.log, self.password, self.confirmed, self.issued = [], "", False, 0
        self.cards, self.tag, self.home, self.redirect, self.broken = {}, 1, HOME, "", 0

    def book(self, cards):
        self.cards, self.tag = dict(enumerate(cards)), self.tag + 1


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def reply(self, status, body="", kind="application/json", **headers):
        data = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        for k, v in headers.items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def handle_any(self):
        s, path = self.server, self.path
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode("utf-8")
        if path.startswith("/test/"):
            return self.control(path[6:], body)
        s.log.append((self.command, path, self.headers.get("Depth", ""), "Authorization" in self.headers, body))
        if s.redirect:
            return self.reply(302, Location=s.redirect)
        if s.broken:
            return self.reply(s.broken)
        if path == "/index.php/login/v2" and self.command == "POST":
            s.confirmed = False
            return self.reply(200, json.dumps({"poll": {"token": "t1", "endpoint": s.url + "/login/v2/poll"}, "login": s.url + "/index.php/login/v2/flow/x"}))
        if path == "/login/v2/poll" and self.command == "POST":
            if not s.confirmed or body != "token=t1":
                return self.reply(404, "[]")
            s.confirmed, s.issued = False, s.issued + 1
            s.password = "app-%d" % s.issued
            return self.reply(200, json.dumps({"server": s.url, "loginName": USER, "appPassword": s.password}))
        want = "Basic " + base64.b64encode(("%s:%s" % (USER, s.password)).encode()).decode()
        if not s.password or self.headers.get("Authorization") != want:
            return self.reply(401)
        if path == "/ocs/v2.php/core/apppassword" and self.command == "DELETE" and self.headers.get("OCS-APIRequest"):
            s.password = ""
            return self.reply(200, "{}")
        xml = lambda t: self.reply(207, HEAD % t, "application/xml; charset=utf-8")
        if self.command == "PROPFIND" and path == "/remote.php/dav/":
            return xml(_response(path, "<d:current-user-principal><d:href>/remote.php/dav/principals/users/alex/</d:href></d:current-user-principal>"))
        if self.command == "PROPFIND" and path == "/remote.php/dav/principals/users/alex/":
            return xml(_response(path, "<card:addressbook-home-set><d:href>%s</d:href></card:addressbook-home-set>" % s.home))
        if self.command == "PROPFIND" and path == HOME:
            book = "<d:resourcetype><d:collection/><card:addressbook/></d:resourcetype><cs:getctag>%s</cs:getctag>"
            return xml(_response(HOME, "<d:resourcetype><d:collection/></d:resourcetype>") + _response(HOME + "contacts/", book % s.tag)
                       + _response(HOME + "z-server-generated--system/", book % 7) + _response(HOME + "z-app-generated--contactsinteraction--recent/", book % 8))
        if self.command == "REPORT" and path == HOME + "contacts/" and self.headers.get("Depth") == "1":
            keep = set(re.findall(r'prop name="([^"]+)"', body)) | {"UID", "VERSION", "FN", "BEGIN", "END"}
            cut = lambda t: "\r\n".join(x for x in t.split("\r\n") if re.split(r"[;:]", x)[0].split(".")[-1].upper() in keep)
            return xml("".join(_response(HOME + "contacts/%s.vcf" % i, "<card:address-data>%s</card:address-data>" % escape(cut(t))) for i, t in s.cards.items()))
        self.reply(405)

    do_GET = do_POST = do_PUT = do_DELETE = do_PROPFIND = do_REPORT = do_PROPPATCH = handle_any

    def control(self, what, body):
        s = self.server
        if what == "confirm":
            s.confirmed = True
        elif what == "revoke":
            s.password = ""
        elif what == "cards":
            s.book(json.loads(body))
        self.reply(200, json.dumps(s.log if what == "log" else {}))


if __name__ == "__main__":
    cloud = Cloud(int(sys.argv[1]))
    print("ready", cloud.url, flush=True)
    cloud.serve_forever()
