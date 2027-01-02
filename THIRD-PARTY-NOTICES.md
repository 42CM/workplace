# Bestandteile anderer Urheber / Third-party components

## Im Paket enthalten / Bundled

| Bestandteil | Ort | Lizenz | Lizenztext |
|---|---|---|---|
| Umrisse der Bundesländer (Map of Germany, Victor Cazanave, svg-maps), auf die Flächen gekürzt und gerundet | `web/vendor/deutschland.js` | CC-BY-4.0 | `web/vendor/LIZENZ-Deutschlandkarte.txt` |
| Three.js r160 (three.js authors), unverändert; zeichnet Zeitreise und Projektweg | `web/vendor/three.min.js` | MIT | `web/vendor/LIZENZ-three.txt` |
| Urbanist (The Urbanist Project Authors), unveränderte Schriftdateien mit lateinischen Zeichen | `web/vendor/fonts/`, `unterwegs/` | OFL-1.1 | `web/vendor/LIZENZ-Urbanist.txt` |
| Orte und Postleitzahlen in Deutschland (GeoNames, geonames.org), ausgewählt, gerundet und zusammengefasst mit `werkzeuge/build_places.py` | `web/places.json` | CC-BY-4.0 | https://creativecommons.org/licenses/by/4.0/ |
| Fluent Emoji | `web/bilder/` | MIT | `web/bilder/LIZENZ-Fluent-Emoji.txt` |

## Beim Installieren nachgeladen / Installed during setup

Diese Pakete liegen nicht im Paket. `Installieren.cmd` bzw. `install.sh` lädt sie aus dem Python-Paketverzeichnis (PyPI) in eine eigene Umgebung. Es gelten ihre eigenen Lizenzen; die Texte liegen nach der Installation in der Umgebung bei den jeweiligen Paketen.

These packages are not bundled. The installer downloads them from PyPI into a separate environment. Their own licences apply; the licence texts come with each package.

| Paket | Lizenz (laut PyPI) |
|---|---|
| pywebview | BSD-3-Clause |
| pystray | LGPL-3.0 |
| Pillow | MIT-CMU |
| sounddevice | MIT |
| numpy | BSD-3-Clause and others |
| faster-whisper | MIT |
| Windows-Toasts (nur Windows) | Apache-2.0 |
| pypdfium2 | BSD-3-Clause, Apache-2.0 (PDFium: BSD-3-Clause) |
| cryptography | Apache-2.0 oder BSD-3-Clause |
| segno | BSD-3-Clause |
| truststore | MIT |
| certifi | MPL-2.0 |
| icalendar | BSD-2-Clause |
| recurring-ical-events (lädt x-wr-timezone mit) | LGPL-3.0-or-later |
| olefile | BSD-2-Clause |
| keyring (lädt jaraco.classes, jaraco.context, jaraco.functools, more-itertools und unter Windows pywin32-ctypes mit) | MIT (pywin32-ctypes: BSD-3-Clause) |

## Beim ersten Gebrauch nachgeladen / Downloaded on first use

Erst wenn ein Gespräch aufgenommen wird, lädt work/place diese Teile einmal auf den Rechner. Modelle werden vor dem Gebrauch mit einer festen Prüfsumme verglichen.

These parts are only downloaded when a conversation is recorded for the first time. Models are compared with a fixed checksum before use.

| Bestandteil | Quelle | Lizenz |
|---|---|---|
| sherpa-onnx und sherpa-onnx-core 2.0.4 (k2-fsa), führt die Modelle aus | PyPI | Apache-2.0 |
| pyannote segmentation 3.0 (CNRS), erkennt Sprecherwechsel | GitHub-Releases von sherpa-onnx | MIT |
| WeSpeaker ResNet34-LM (WeSpeaker, trainiert mit VoxCeleb), unterscheidet Stimmen | GitHub-Releases von sherpa-onnx | CC-BY-4.0 |
| Parakeet TDT 0.6b v3 (NVIDIA), in ONNX int8 umgewandelt, nur wenn in den Einstellungen gewählt | GitHub-Releases von sherpa-onnx | CC-BY-4.0 |

Das Sprachmodell für die Spracherkennung wird beim ersten Diktat geladen und steht unter seiner eigenen Lizenz. Programme und Dienste anderer Anbieter, die Workplace aufruft (zum Beispiel für die KI oder den Kalender), sind nicht Teil des Pakets; es gelten deren Bedingungen.

The speech model is downloaded on first dictation under its own licence. Programs and services of other providers that Workplace calls (for example for the AI or the calendar) are not part of the package; their own terms apply.

## Verträglichkeit mit der EUPL-1.2 / Compatibility

Workplace steht unter der EUPL-1.2. Die mitgelieferten Bestandteile (CC-BY-4.0, MIT, OFL-1.1) und die nachgeladenen Pakete (BSD, MIT, MIT-CMU, Apache-2.0, LGPL-3.0) sind damit verträglich: Sie werden unter ihren eigenen Lizenzen genutzt; Änderungen stehen oben in der Tabelle. pystray, recurring-ical-events und x-wr-timezone (LGPL-3.0) werden nicht mitgeliefert, sondern beim Installieren als eigene, unveränderte Pakete geladen.

Workplace is licensed under the EUPL-1.2. The bundled components and the installed packages listed above are used under their own licences (changes are noted in the table) and are compatible with it.
