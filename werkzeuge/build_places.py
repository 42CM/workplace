"""Baut web/places.json (Orte und Postleitzahlen mit Lage) aus den freien Daten von GeoNames (CC BY 4.0).

   python werkzeuge/build_places.py

Braucht Internet (download.geonames.org). work/place selbst ruft nichts ab, die Datei liegt im Paket.
"""
import io
import json
import re
import urllib.request
import zipfile
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "web" / "places.json"
STATES = {"01": "Baden-Württemberg", "02": "Bayern", "03": "Bremen", "04": "Hamburg", "05": "Hessen", "06": "Niedersachsen",
          "07": "Nordrhein-Westfalen", "08": "Rheinland-Pfalz", "09": "Saarland", "10": "Schleswig-Holstein", "11": "Brandenburg",
          "12": "Mecklenburg-Vorpommern", "13": "Sachsen", "14": "Sachsen-Anhalt", "15": "Thüringen", "16": "Berlin"}
GERMAN = {"Munich": "München", "Cologne": "Köln", "Nuremberg": "Nürnberg", "Hanover": "Hannover", "Brunswick": "Braunschweig"}


def rows(url, name):
    raw = urllib.request.urlopen(url, timeout=120).read()
    text = zipfile.ZipFile(io.BytesIO(raw)).read(name).decode("utf-8")
    return [line.split("\t") for line in text.splitlines()]


def near(a, b, km):
    return abs(a[0] - b[0]) * 111 < km and abs(a[1] - b[1]) * 70 < km


def main():
    names = sorted(STATES.values())
    towns, other = [], []
    # Alle amtlichen Orts- und Gemeindenamen mit Lage. Im Postleitzahlen-Verzeichnis stehen auch Großkunden (Firmen, Behörden), die hier nichts zu suchen haben.
    known = {}
    for r in rows("https://download.geonames.org/export/dump/DE.zip", "DE.txt"):
        if r[6] == "P" or r[7] in ("ADM3", "ADM4", "ADM5"):
            for n in {r[1], *r[3].split(",")}:
                known.setdefault(n, []).append((float(r[4]), float(r[5])))
    for r in rows("https://download.geonames.org/export/dump/cities500.zip", "cities500.txt"):
        if r[8] != "DE" or r[10] not in STATES or re.match(r"PPL(X|H|Q|W)$", r[7]):
            continue
        towns.append([GERMAN.get(r[1], r[1]), names.index(STATES[r[10]]), round(float(r[4]), 3), round(float(r[5]), 3), int(r[14])])
        other.append((towns[-1], set(r[3].split(","))))
    towns.sort(key=lambda t: (-t[4], t[0]))
    codes = {}
    for r in rows("https://download.geonames.org/export/zip/DE.zip", "DE.txt"):
        z, place, lat, lon = r[1], r[2], float(r[9]), float(r[10])
        short = re.split(r",| \(|/", place)[0].strip()
        if re.fullmatch(r"\d{5}", z) and any(near((lat, lon), x, 15) for n in (place, short) for x in known.get(n, ())):
            place = short
            codes.setdefault(z, []).append((place, lat, lon))
    # „Marburg an der Lahn“ heißt in Meldungen und im Postverzeichnis Marburg: der kurze Name gilt
    have, posts = {t[0] for t in towns}, {}
    for hits in codes.values():
        for h in hits:
            posts.setdefault(h[0], h[1:])
    for t, alt in other:
        if t[0] in posts:
            continue
        for n in sorted(alt & posts.keys() - have, key=len):
            if near(posts[n], (t[2], t[3]), 12):
                t[0] = n
                have.add(n)
                break
    size = {}
    for t in towns:
        size.setdefault(t[0], t[4])
    plz = {}
    for z, hits in codes.items():     # mehrere Orte je Postleitzahl: der größte gibt den Namen, die Mitte die Lage
        name = max(hits, key=lambda h: size.get(h[0], 0))[0]
        lat = round(sum(h[1] for h in hits) / len(hits), 3)
        lon = round(sum(h[2] for h in hits) / len(hits), 3)
        plz[z] = [name, lat, lon]
    lines = lambda items: ",\n".join(json.dumps(x, ensure_ascii=False, separators=(",", ":")) for x in items)
    OUT.write_text('{"states":%s,\n"towns":[\n%s],\n"plz":[\n%s]}\n' % (json.dumps(names, ensure_ascii=False), lines(towns),
                                                                     lines([z] + plz[z] for z in sorted(plz))), encoding="utf-8")
    print(len(towns), "Orte,", len(plz), "Postleitzahlen,", OUT.stat().st_size // 1024, "KB")


if __name__ == "__main__":
    main()
