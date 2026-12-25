"""Sichere Verbindungen prüft work/place mit den Zertifikaten des Betriebssystems, so wie der Browser (ab 2.1.20).

Python allein kennt auf Windows nur die Stammzertifikate, die schon im Speicher liegen. Auf frisch eingerichteten Rechnern
fehlen dort viele, weil Windows sie erst bei Bedarf nachlädt. Abrufe schlugen deshalb fehl, obwohl dieselbe Adresse im
Browser aufging. Auf dem Mac bringt Python von python.org gar keine Zertifikate mit.
Lädt das Betriebssystem ein Zertifikat nicht nach, gilt zusätzlich die Liste aus certifi. Geprüft wird immer.
"""
import ssl


def _context():
    context = ssl.create_default_context()
    try:
        import certifi
        context.load_verify_locations(cafile=certifi.where())
    except (ImportError, OSError) as ex:
        print("Zertifikatsliste nicht nutzbar:", repr(ex))
    return context


def use_system():
    """Gilt danach für alle Abrufe der App mit urllib. Vor dem ersten Abruf aufrufen. False: Die Prüfung über das System fehlt."""
    ssl._create_default_https_context = _context
    try:
        import truststore
        truststore.inject_into_ssl()
        return True
    except Exception as ex:
        print("Zertifikate des Betriebssystems nicht nutzbar:", repr(ex))
        return False
