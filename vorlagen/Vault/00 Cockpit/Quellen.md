---
tags: [dashboard, quelle]
typ: quellen
---

# Quellen für News und Lage-Briefing

Diese Notiz steuert, welche Nachrichten work/place liest und wie es sie einordnet. Am einfachsten pflegst du sie in work/place unter Einstellungen › Quellen: News & Events. Du kannst sie auch direkt hier ändern.

- **Art:** `rss` (Feed, wird automatisch gelesen) · `web` (Webseite: work/place sucht dort selbst nach einem Feed; findet es keinen, prüft die KI die Seite im Lage-Briefing per Websuche) · `podcast` (Feed mit Folgen) · `paywall` (nur Überschriften)
- **Status:** pflegst du selbst, z. B. `geprüft` oder `zu prüfen`
- **Bezug:** Thema oder Kürzel aus [[Institutionen]]

## Deine Medien

| Quelle | Art | Adresse | Bezug | Rhythmus | Status |
|---|---|---|---|---|---|
| Beispiel-Fachportal | rss | https://www.example.org/feed/ | Dein Thema | täglich | zu prüfen |

## Kunden

Google News liefert je Suchbegriff einen Feed mit Meldungen aus Lokal- und Fachpresse. Bezug ist das Kürzel aus den Institutionen.

| Quelle | Art | Adresse | Bezug | Rhythmus | Status |
|---|---|---|---|---|---|
| Google News: Beispielkunde | rss | https://news.google.com/rss/search?q=%22Beispielkunde%22&hl=de&gl=DE&ceid=DE:de | BSP | täglich | zu prüfen |

## Suchbegriffe

Danach entscheidet work/place, welche Meldung du siehst:
- **Kunde + Thema oder Politik:** erscheint. Kunde allein reicht nicht, sonst kommen Wochenmärkte und Polizeiberichte durch.
- **Person** aus [[Institutionen]]: erscheint immer.
- **Thema** allein: erscheint.
- **Region** zählt nur zusammen mit einem Thema oder mit Politik.
- **Ausblenden:** Steht einer dieser Begriffe in der Überschrift, fliegt die Meldung raus.

Format: `- **Kürzel** Name: Begriff, Begriff` bei Kunden, `- **Name:** Begriff, Begriff` in den anderen Abschnitten. Kurze Begriffe in Großbuchstaben zählen nur in genau dieser Schreibweise.

### Kunden
- **BSP** Beispielkunde: Beispielkunde, Beispiel GmbH

### Themen
- **Dein erstes Thema:** Begriff, Begriff, Begriff
- **Dein zweites Thema:** Begriff, Begriff

### Region
- **Deine Region:** Bundesland, größere Städte

### Politik
- **Politik:** Landtag, Landesregierung, Haushalt, Koalition, Kommunalwahl, Oberbürgermeister, Oberbürgermeisterin, Landrat, Landrätin, Stadtrat, Kreistag, Ministerin, Minister

### Ausblenden
- **Ausblenden:** Wochenmarkt, Kreisliga, Polizei, Unfall, Blitzer, Konzert, Weihnachtsmarkt
