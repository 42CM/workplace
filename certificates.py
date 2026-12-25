"""Sichere Verbindungen prüft work/place mit den Zertifikaten des Betriebssystems, so wie der Browser (ab 2.1.20).

Python allein liest auf Windows nur die Zertifikate, die schon im Speicher liegen. Windows lädt fehlende Stammzertifikate
aber erst nach, wenn ein Programm sie über Windows prüfen lässt. Auf frisch eingerichteten Rechnern schlugen deshalb
Abrufe fehl, obwohl dieselbe Adresse im Browser aufging. Auf dem Mac bringt Python von python.org gar keine Zertifikate mit.
Geprüft wird immer. Fehlt das Zusatzpaket, bleibt es bei der Prüfung von Python.
"""


def use_system():
    """Gilt danach für alle Abrufe der App. Vor dem ersten Abruf aufrufen."""
    try:
        import truststore
        truststore.inject_into_ssl()
        return True
    except Exception as ex:
        print("Zertifikate des Betriebssystems nicht nutzbar:", repr(ex))
        return False
