"""Neue Fassungen von GitHub holen (ab 2.1.18). Das ist die Update-Quelle ab Werk.

Abgefragt wird im eingestellten Abstand (Einstellung update_every) und wenn jemand „Nach Update suchen“ wählt.
Geladen und eingespielt wird nur auf Klick. An GitHub geht dabei nur die Anfrage selbst (und wie bei jedem Abruf die IP-Adresse).
Geladen wird ausschließlich das Paket der neuesten veröffentlichten Fassung aus dem Repository von work/place, über https.
Vor dem Einspielen prüft work/place Größe, Prüfsumme und Nummer der Fassung.
"""
import hashlib
import json
import re
import shutil
import ssl
import threading
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

REPO = "42CM/workplace"
API_URL = "https://api.github.com/repos/%s/releases/latest" % REPO
DOWNLOAD_PREFIX = "https://github.com/%s/releases/download/" % REPO
PACKAGE = "workplace-main.zip"
LABEL = "GitHub"
MAX_BYTES = 500 * 1024 * 1024
OFFLINE = ("GitHub ist gerade nicht erreichbar. Bitte die Internetverbindung prüfen und später noch einmal versuchen. "
           "Öffnet sich github.com im Browser, blockiert vermutlich ein Virenschutz oder eine Firewall work/place.")
CERTIFICATE = ("work/place konnte das Sicherheitszertifikat von GitHub nicht prüfen und hat die Verbindung deshalb abgebrochen. "
               "Bitte Datum und Uhrzeit des Rechners prüfen, ausstehende Systemupdates einspielen und noch einmal versuchen.")
UNEXPECTED = "GitHub hat unerwartet geantwortet. Bitte später noch einmal versuchen."
BUSY = "GitHub nimmt gerade keine weiteren Anfragen an. Bitte in einer Stunde noch einmal versuchen."
BROKEN = "Das Paket von GitHub ist unvollständig oder beschädigt. Es wurde nichts verändert. Bitte noch einmal versuchen."
RUNNING = "Das Update wird gerade schon geladen."
_lock = threading.Lock()


class UpdateError(Exception):
    """Meldung, die so in der Oberfläche stehen darf."""


def _open(url, timeout):
    rq = urllib.request.Request(url, headers={"User-Agent": "workplace-app", "Accept": "application/vnd.github+json, */*"})
    try:
        return urllib.request.urlopen(rq, timeout=timeout)
    except urllib.error.HTTPError as ex:
        print("Antwort von GitHub:", ex.code)
        raise UpdateError(BUSY if ex.code in (403, 429) else UNEXPECTED) from ex
    except urllib.error.URLError as ex:
        if not isinstance(ex.reason, ssl.SSLCertVerificationError):
            raise
        print("Zertifikat von GitHub:", ex.reason)
    # Üblich sind die Zertifikate des Betriebssystems (certificates.py). Reichen sie nicht, prüft work/place mit der Liste aus certifi.
    try:
        import certifi
        return urllib.request.urlopen(rq, timeout=timeout, context=ssl.create_default_context(cafile=certifi.where()))
    except ImportError as ex:
        raise UpdateError(CERTIFICATE) from ex
    except urllib.error.URLError as ex:
        if isinstance(ex.reason, ssl.SSLCertVerificationError):
            raise UpdateError(CERTIFICATE) from ex
        raise


def latest():
    """Neueste veröffentlichte Fassung: {"version", "url", "size", "sha256"}."""
    try:
        with _open(API_URL, 15) as r:
            rel = json.loads(r.read(5_000_000).decode("utf-8"))
        version = str(rel["tag_name"]).lstrip("vV")
        asset = next(a for a in rel["assets"] if a["name"] == PACKAGE)
        out = {"version": version, "url": str(asset["browser_download_url"]), "size": int(asset["size"]),
               "sha256": str(asset.get("digest") or "").partition("sha256:")[2].lower()}
    except UpdateError:
        raise
    except Exception as ex:
        print("Update-Abfrage bei GitHub:", repr(ex))
        raise UpdateError(OFFLINE if isinstance(ex, OSError) else UNEXPECTED) from ex
    if not re.fullmatch(r"\d+(\.\d+){1,3}", version) or not out["url"].lower().startswith(DOWNLOAD_PREFIX.lower()) \
            or not 0 < out["size"] <= MAX_BYTES:
        raise UpdateError(BROKEN)
    return out


def cleanup(data_dir):
    shutil.rmtree(Path(data_dir) / "update", ignore_errors=True)


def download(release, data_dir):
    """Lädt und prüft das Paket. Gibt den entpackten Ordner zurück, aus dem die App das Update einspielt."""
    if not _lock.acquire(blocking=False):
        raise UpdateError(RUNNING)
    folder = Path(data_dir) / "update"
    try:
        cleanup(data_dir)
        folder.mkdir(parents=True, exist_ok=True)
        target, digest, size = folder / PACKAGE, hashlib.sha256(), 0
        with _open(release["url"], 60) as r, open(target, "wb") as f:
            while chunk := r.read(1 << 20):
                size += len(chunk)
                if size > release["size"]:
                    raise UpdateError(BROKEN)
                digest.update(chunk)
                f.write(chunk)
        if size != release["size"] or (release["sha256"] and digest.hexdigest() != release["sha256"]):
            raise UpdateError(BROKEN)
        with zipfile.ZipFile(target) as z:
            z.extractall(folder / "neu")
        target.unlink()
        src = folder / "neu" / "workplace-main"
        if not (src / "server.py").is_file() or (src / "version.txt").read_text(encoding="utf-8-sig").strip() != release["version"]:
            raise UpdateError(BROKEN)
        return src
    except Exception as ex:
        cleanup(data_dir)
        if isinstance(ex, UpdateError):
            raise
        print("Update-Paket von GitHub:", repr(ex))
        if isinstance(ex, (zipfile.BadZipFile, UnicodeDecodeError)):
            raise UpdateError(BROKEN) from ex
        if isinstance(ex, (urllib.error.URLError, TimeoutError, ConnectionError)):
            raise UpdateError(OFFLINE) from ex
        raise UpdateError("Das Update ließ sich nicht laden: %s" % ex) from ex
    finally:
        _lock.release()
