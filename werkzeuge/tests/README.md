# Testroutinen

Alle Tests laufen auf einer Wegwerf-Kopie, nie auf einem echten Vault. Der Teststand hat kein Netz, kein Mikrofon und keine echte KI. Die Klicktests brauchen Node.js mit Playwright.

## Alles auf einmal: der Volltest

```
python werkzeuge/tests/watch.py <ergebnisordner>              alle Tests, vier gleichzeitig
python werkzeuge/tests/watch.py <ergebnisordner> fields -j 2  nur diese, der Anfang des Namens genügt
python werkzeuge/tests/watch.py <ergebnisordner> --check      Stand ansehen, von außen und jederzeit
```

`watch.py` gibt jedem Test einen eigenen Teststand. Bleibt ein Test zehn Minuten ohne Fortschritt oder antwortet sein Teststand zwei Minuten nicht, startet es nur diesen Test neu. Steht er danach am selben Prüfpunkt wieder, ist das ein Fund. Derselbe Aufruf mit demselben Ordner setzt einen abgebrochenen Lauf fort. Das Ergebnis steht in `report.md`. Ändert sich der Code während des Laufs, gilt das Ergebnis nicht.

Der Volltest läuft zu festen Zeitpunkten, etwa vor einer größeren Version, nicht bei jeder Änderung. Vor einem Volltest zeigt die Prüfliste, was seit der letzten Version dazugekommen ist:

```
node werkzeuge/tests/coverage.js --compare v2.4.1
```

## Einzelne Tests

```
python werkzeuge/tests/regeltest.py
python werkzeuge/tests/modeltest.py
python werkzeuge/tests/billingtest.py
python werkzeuge/tests/flowtest.py
python werkzeuge/tests/storagetest.py
python werkzeuge/tests/sharedtest.py
python werkzeuge/tests/upgradetest.py
python werkzeuge/tests/importtest.py
python werkzeuge/tests/orglogotest.py
python werkzeuge/tests/calendartest.py
python werkzeuge/tests/mailtest.py
python werkzeuge/tests/contactstest.py
python werkzeuge/tests/contactssynctest.py
python werkzeuge/catalog_check.py
python werkzeuge/tests/catalogtest.py
python werkzeuge/tests/teststand.py <arbeitsordner> --port 8801
node werkzeuge/tests/rueckfalltest.js http://127.0.0.1:8801 <arbeitsordner> <ergebnisordner>
node werkzeuge/tests/klicktest.js http://127.0.0.1:8801 <ergebnisordner>      # --limit 0 klickt jeden Knopf ohne Obergrenze
node werkzeuge/tests/displaytest.js http://127.0.0.1:8801 <ergebnisordner>
python werkzeuge/tests/updatetest.py <ergebnisordner> --from v2.4.1
python werkzeuge/tests/watchtest.py
node werkzeuge/tests/aufgabentest.js http://127.0.0.1:8801 <arbeitsordner> <ergebnisordner>
python werkzeuge/tests/kreislauf.py http://127.0.0.1:8801 <arbeitsordner>
node werkzeuge/tests/seitentest.js http://127.0.0.1:8801 <arbeitsordner> <ergebnisordner>
node werkzeuge/tests/completetest.js http://127.0.0.1:8801 http://127.0.0.1:8802 <ergebnisordner> --width 1500
node werkzeuge/tests/zahlentest.js http://127.0.0.1:8801 <arbeitsordner> <ergebnisordner>
node werkzeuge/tests/quellentest.js http://127.0.0.1:8801 <arbeitsordner> <ergebnisordner>
node werkzeuge/tests/zeitreisetest.js http://127.0.0.1:8801 <arbeitsordner> <ergebnisordner>
node werkzeuge/tests/praesentationstest.js http://127.0.0.1:8801 <arbeitsordner> <ergebnisordner>
node werkzeuge/tests/checkbatchtest.js http://127.0.0.1:8801 <arbeitsordner> <ergebnisordner>
node werkzeuge/tests/projecttest.js http://127.0.0.1:8801 <arbeitsordner> <ergebnisordner>
node werkzeuge/tests/projectfilltest.js http://127.0.0.1:8801 <arbeitsordner> <ergebnisordner>
node werkzeuge/tests/projectdesktest.js http://127.0.0.1:8801 <arbeitsordner> <ergebnisordner>
node werkzeuge/tests/projectboardtest.js http://127.0.0.1:8801 <arbeitsordner> <ergebnisordner>
node werkzeuge/tests/projectlinktest.js http://127.0.0.1:8801 <arbeitsordner> <ergebnisordner>
node werkzeuge/tests/projectoffertest.js http://127.0.0.1:8801 <arbeitsordner> <ergebnisordner>
node werkzeuge/tests/projectbillingtest.js http://127.0.0.1:8801 <arbeitsordner> <ergebnisordner>
node werkzeuge/tests/controllingtest.js http://127.0.0.1:8801 <arbeitsordner> <ergebnisordner>
node werkzeuge/tests/projectpicturetest.js http://127.0.0.1:8801 <arbeitsordner> <ergebnisordner>
node werkzeuge/tests/todaytest.js http://127.0.0.1:8801 <arbeitsordner> <ergebnisordner>
node werkzeuge/tests/zoomtest.js http://127.0.0.1:8801 <arbeitsordner> <ergebnisordner>
node werkzeuge/tests/releasetest.js http://127.0.0.1:8803 <arbeitsordner-update> <ergebnisordner>      # Teststand mit --seen 2.2.0
node werkzeuge/tests/ersterstart.js http://127.0.0.1:8802 <arbeitsordner-neu> <ergebnisordner>      # Teststand mit --neu
python werkzeuge/tests/inboxlauf.py http://127.0.0.1:8801 <arbeitsordner>
node werkzeuge/tests/inboxtest.js http://127.0.0.1:8801 <arbeitsordner> <ergebnisordner>
```

| Datei | Prüft |
|---|---|
| `regeltest.py` | Regeln ohne Oberfläche: doppelte Aufgaben, Zurücknehmen, Sicherungen löschen, Verweise (unter einer Sekunde) |
| `rueckfalltest.js` | Fehler, die schon einmal aufgetreten sind, mit verzögerten Antworten nachgestellt |
| `klicktest.js` | Wege zwischen allen Seiten, Knöpfe, Dialoge und Zufallsklicks (`--teil`, `--schritte`, `--start`). Ohne Angabe höchstens 30 Knöpfe je Dialog, mit `--limit 0` alle. `--ohne` lässt Seiten weg |
| `displaytest.js` | Darstellung: jede Seite und jedes Fenster in allen Design-Sets, auf Englisch und in mehreren Breiten und Schriftgrößen. Meldet zu schwachen Kontrast (auch unter der Maus), Schrift unter 12 px, abgeschnittene oder überstehende Texte, seitliches Verschieben, deutsche Reste und Auswahlfelder, deren Wert sich mit der Sprache ändert. Prüft vorher an absichtlich kaputten Elementen, ob er sie findet. Teile mit `--part design`, `size` oder `english` (je rund drei Minuten). Ausnahmen stehen mit Grund in `display-exempt.json` |
| `updatetest.py` | Update: füllt einen Teststand mit der alten Version, startet darauf die neue und vergleicht jeden Eintrag, jede Datei und jede Einstellung. Dazu hartes Beenden mitten im Update, ein zweiter Start und das Zurückspielen einer neuen und einer alten Sicherung. Ohne `--from` die letzten beiden Versionen (rund drei Minuten). Braucht die Versions-Tags aus Git |
| `linktest.py` | Bezüge zwischen Notizen, Kunden, Projekten und Personen: erfundener Vault mit nummerierten Ordnern und 38 Schreibweisen, in denen eine Notiz ein Projekt, einen Kunden oder eine Person nennt (`link_world.py`). Ein zweiter, einfacher Leser ohne Code der App (`link_reader.py`) zählt nach und vergleicht mit Kundenseite, Projektseite, Kontaktkarte, Kontaktliste, Board und Handy (`link_pages.py`). Danach baut der Test zu jeder Regel selbst einen Fehler ein und erwartet, dass er gemeldet wird. `link_doubts.py` sucht widersprüchliche Datensätze und macht nur Vorschläge (wenige Sekunden) |
| `linktest.js` | Browser-Teil davon, startet von selbst mit: klickt Kunden und Kontakte durch und vergleicht, was am Bildschirm steht. Jede Abweichung mit Bild |
| `linktest.py --real` | dasselbe mit einer Kopie des eigenen Ordners: liest Notizen und Datenbank, lässt private Ordner aus, schreibt nur in den Arbeitsordner und zeigt am Bildschirm nur Zahlen. `--old` vergleicht mit einer älteren Version, `--control` mit einer bestätigten Kontrollliste, `--browser` klickt sich zusätzlich durch die Kopie |
| `watch.py`, `status.js` | Volltest unter Aufsicht, siehe oben. Über `status.js` melden die Tests ihren Fortschritt |
| `watchtest.py` | Prüft die Aufsicht selbst: hängende Tests, stumme Teststände, Abbruch der Aufsicht und Fortsetzen (unter einer Minute) |
| `aufgabentest.js` | Abhaken, Verschieben, Sammelaktionen und Zurücknehmen, verglichen mit den Notizen auf der Platte |
| `kreislauf.py` | Hinein: Jeder Weg, etwas zu ändern (Seiten, Sprache, Notiz in einem anderen Programm, KI, CSV), danach Vergleich von Datenbank, Notiz und allen Ansichten. Am Ende prüft er sich selbst: Jeder Aufruf der Oberfläche muss geprüft oder mit Grund ausgenommen sein |
| `seitentest.js` | Zurück: Alle Einträge der Datenbank bekommen neue Namen, danach muss jede Seite und Unterseite den neuen Namen zeigen, nach „Rückgängig“ wieder den alten (rund fünf Minuten) |
| `completetest.js` | Vollständigkeit nach einem Umbau der Oberfläche: Vergleicht zwei laufende Stände auf jeder Seite, in jedem Reiter, nach dem Klick auf jeden Knopf und in den Menüs der rechten Maustaste. Knöpfe, Felder, Auswahl, Texte, Hinweise und Bilder des alten Standes müssen im neuen da und erreichbar sein. Gewollte Änderungen stehen mit Grund in `complete-exempt.json` (rund drei Minuten je Fensterbreite) |
| `zahlentest.js` | Jede Zahl in Hinweisen, Menüpunkten und Überschriften gegen die Seite, zu der sie führt. Füllt vorher die Inbox und legt viele Aufgaben ohne Datum an, damit alle Hinweise erscheinen (unter einer Minute) |
| `quellentest.js` | „Quellen und KI“: Wunsch einsprechen, Suche, Prüfung der Adressen, Auswahl per Sprache, Eintrag in die Datenbank, die fünf Symbole, eigene Quelle, Löschen und Zurücknehmen, nichts doppelt (unter einer Minute). KI und Netz sind durch feste Antworten ersetzt |
| `zeitreisetest.js` | Verlaufsleiste auf Heute, Zeitreise (Wochen, Meilensteine mit Sternkarte und Flug, Aufstieg), Projektweg und das Spiel „Dienst nach Vorsprung“: blättern, umschalten, filtern, sprechen, schließen, auch auf Rechnern ohne 3D. Dazu alle Arten von Momenten in jeder Ansicht und jedem Design-Set, Gedanke, Drei Dinge, Kundenansicht, Fernrohr und das Tempo des Flugs (unter zwei Minuten) |
| `journeytest.js` | Der Projektplan in den interaktiven Ansichten: Meilensteine, Arbeitspakete und Ziele am Projektweg, im Fernrohr, in den Wochen und im Meilensteine-Flug |
| `praesentationstest.js` | Editor: Vollbild und Präsentation mit Klick, Tasten und automatischem Lauf, zwei Seiten nebeneinander, ausgeblendete Folien, Rückkehr in den Editor (unter einer Minute) |
| `night.py` | Nachtlauf auf einer Kopie des eigenen Ordners: `linktest.py --real`, Klicktest, vier KI-Agenten in Rollen (Morgenroutine, Kundenarbeit, Projektarbeit, Querdenker), ein Datenprüfer ohne Schreibrecht und Gegenprüfer, die jeden Fund zu widerlegen versuchen. Die Aufsicht ist ein festes Programm mit Zeitgrenzen, Lebenszeichen und einem Neustart je Schritt. Ergebnis ist `report.html`, nur mit Neuem. Agenten haben nur die Werkzeuge aus `night_tools.js`, die Test-App läuft hinter `teststand.py --fence`. Inhalte der Kopie gehen dabei an Claude |
| `nighttest.py` | prüft Ablauf und Aufsicht des Nachtlaufs mit einem Platzhalter statt KI: Abbruch, Stillstand, Obergrenze, Widerlegung, Sperre (rund fünf Minuten) |
| `todaylinktest.js` | „Heute“ im Zusammenspiel: jeden Knopf und jedes Feld auf Heute anklicken und in Datenbank, Board, Projekt, Kalender und Kontakten nachsehen, dann umgekehrt (unter einer Minute) |
| `crosstest.js` | Kontakte, Projekte, Board, Heute, Kunden und Controlling gegen die Datenbank: 60 zufällige Änderungen, danach nennt jede Ansicht dieselben Namen, Kunden, Beteiligten, Stände und Zahlen (unter einer Minute, der Startwert macht den Lauf wiederholbar) |
| `taskordertest.js` | Board › „Zu ordnen“ (Projekt zuordnen, ablehnen, löschen, mehrere auf einmal, einsprechen, zusammenlegen, verschiedene merken, Rückgängig), eigene Veranstaltungen, Knöpfe der Prüfung für fehlende Zeilen (unter einer Minute) |
| `checkbatchtest.js` | Prüfung der Datenbank und Board › „Zu ordnen“ in einem Zug abarbeiten, während die Prüfung absichtlich langsam ist. Die Ansicht ist nie leer, erledigte Funde kommen nicht zurück, gescheiterte schon (rund eine Minute) |
| `projecttest.js` | Fenster „Projektmanagement“: Vorschläge der KI, Pakete, Aufgaben, Personen, Ziele, Zeitplan, Haken aus Obsidian, Unterlage über die Inbox, Löschen und Rückgängig, verglichen mit Notiz und Projektplan auf der Platte (unter einer Minute) |
| `modeltest.py` | Datenmodell der Projekte: Zufallsfolgen aus Anlegen, Ändern, Löschen, Zusammenlegen und Zurücknehmen, nach jedem Schritt die Prüfung der Verweise (unter einer Minute) |
| `billingtest.py` | Buchen und Abrechnen ohne Oberfläche: Rundung, Sätze, Rahmenvertrag mit Abruf, Änderungsantrag, Rechnung, Storno, Zahlung, Nachweise, dazu zufällige Folgen mit Nachrechnen (unter einer Minute) |
| `flowtest.py` | Ablauf eines Projekts: ein Status, der nie von selbst zurückgeht, vereinbarter Umfang und vereinbarte Sätze (unter einer Minute) |
| `upgradetest.py` | Umzug älterer Datenbanken auf 2.7.0: steht jede Angabe danach am richtigen Ort, ist der Aufbau derselbe wie bei einer neuen Datenbank, ändert ein abgebrochener Umzug nichts (unter einer Sekunde). Datenbanken veröffentlichter Versionen prüft `updatetest.py` |
| `trialrun.py` | Probe einer neuen Version mit einer Kopie echter Daten, vor der Auslieferung auf dem eigenen Rechner: liest nur, stellt die Kopie um und vergleicht jede Tabelle. Der Bericht enthält nur Zahlen |
| `catalogtest.py` | baut 16 Fehler ein, etwa ein Feld ohne Eintrag oder eine zweite Datenbank, und erwartet, dass `werkzeuge/catalog_check.py` jeden bemerkt |
| `storagetest.py` | Speicherregel für Projekte, Kontakte, Termine, Aufgaben, Veranstaltungen und Beiträge: ändert jede Quelle einmal und vergleicht alle Ausgaben, ändert die geschriebenen Notizen und Dateien von Hand und erwartet, dass die Datenbank gleich bleibt, sucht doppelte Angaben in der ganzen Datenbank, prüft festgehaltene Stände und Spalten älterer Versionen, vergleicht mit `docs/storage.md` (unter einer Minute) |
| `zoomtest.js` | Größe der Oberfläche: Strg + und Strg −, Strg+0, Mausrad, Regler, auch im Reiter eines Projekts und im Projektfenster. Im Browser ohne Hülle bleibt der Zoom des Browsers (unter einer Minute) |
| `sharedtest.py` | Gleiche Aufgabe, gleiches Bauteil: Fenster, Meldungen, Einsprechen und Löschen mit „Rückgängig“ (`web/shared.js`, `web/shared.css`), die Fenster für Person, Aufgabe, Termin, Organisation und Projekt (`web/entry-windows.js`), „Dokument erstellen“ (`web/document-order.js`) sowie Dateizeile, Hochladen, Notizfeld und Vorschlagsknöpfe (`web/parts.js`) gibt es in der Oberfläche nur einmal. Liest nur den Quelltext (unter einer Sekunde) |
| `sourcetest.py` | Die Quellen in der Datenbank ohne Oberfläche: einmaliger Umzug aus den Notizen, Wirkung der fünf Schalter, Listen zum Nachlesen (wenige Sekunden) |
| `foresightpagetest.js` | Seite „Foresight“: Vorschläge, Themen, Unterthemen, Studien und Aussagen anlegen, ändern, löschen und zurückholen, alle Linien, Gewichte, Vorhersagen festhalten, schmale Fenster. Braucht einen Teststand ohne Themen (wenige Sekunden) |
| `foresighttest.py` | Die Rechnung hinter Foresight ohne Oberfläche und Netz: eigener Stand aus erfundenen Projekten, Einstufung, Forschungsanteil, Spanne (wenige Sekunden) |
| `filestest.py` | Seite „Dateien“ ohne Oberfläche: was als neu zählt, was mit einer Datei geschah, viele Dateien auf einmal, Fragen in eigenen Worten, 13.250 Dateien auf 17 Ebenen, Umbenennen mit Verweisen, Favoriten und Farben, Ansehen ändert nichts (unter einer Minute). Die Bedienung prüft `fields/files.js` |
| `controllingtest.js` | Der ganze Weg über die Oberfläche: Einstellungen, Angebot, Zusage, drei Zwischenrechnungen, Schlussrechnung, Controlling mit Dokumenten und Ordnern, Zwischenbericht, internes Projekt. Dazu die Suche nach doppelten Dateien (unter zwei Minuten) |
| `projectbillingtest.js` | Dasselbe über die Oberfläche: Angaben für Rechnungen, Stunden einsprechen und buchen, Änderung mit Zustimmung, Rechnung mit Dateien, Zahlung, Storno, Nachweis, verglichen mit Datenbank und Dateien (unter zwei Minuten) |
| `projectboardtest.js` | Board mit Maus und Tastatur, Karte mit Kriterien, Stränge, Team mit Nachfrage bei ähnlichen Namen, Auftrag mit Ordner, Dateien und Fristen (unter einer Minute) |
| `projectlinktest.js` | Projekt und Board unter „Tag“ in beide Richtungen: anlegen, umbenennen, Stand, Frist, erledigen, löschen, zurücknehmen, pausieren, bei Aufgaben und Arbeitspaketen. Dazu Löschen unter „Ausgewählt“, Eintippen auf jeder Seite des Projekts und Vorschläge für Messwerte (rund zwei Minuten) |
| `orglogotest.py`, `orglogotest.js` | Logos von Kunden und Organisationen. Ohne Oberfläche: welches Bild einer Website als Logo gilt, Weiterleitungen, zu große und fremde Dateien. Mit Oberfläche: Fenster für eine und für alle, Auswahl, eigene Datei, Entfernen mit „Rückgängig“. Die Suche auf der Website ist eine Attrappe (unter einer Minute) |
| `importtest.py` | Vorhandene Notizen übernehmen, ohne Oberfläche: fremder Notizordner, Quellen, Rückfragen, zweiter Lauf ohne Doppelte, Abgelehntes, gelöschte Einträge, abgebrochene Übernahme (wenige Sekunden) |
| `calendartest.py` | Kalender lesen, ohne Oberfläche: Serientermine, verlegte und abgesagte Einzeltermine, Zeitzonen, beschädigte Dateien, Veranstaltungs-Feeds, fehlender Baustein (unter einer Sekunde) |
| `mailtest.py` | Mails aus der Inbox lesen, ohne Oberfläche: Kodierungen, HTML, Anhänge, Outlook-Dateien, Beschädigtes, fehlender Baustein (unter einer Sekunde) |
| `conversationtest.py`, `conversationtest.js` | Gespräche aufnehmen und auswerten. Ohne Oberfläche: Zustimmung, Abbruch mitten in der Aufnahme, Fristen, Beiträge, Vorschläge, Gespräche ohne KI in jedem Ordner, Verschieben mit Verweisen, dazu der ganze Weg durch die laufende App. Mit Oberfläche: Startfenster, Editor, Namen, Vorschläge per Klick und Sprache, „Dokument erstellen“ mit Speicherort, alle Ordner, Einstellungen. Stimmen, Spracherkennung und KI sind Attrappen (je unter einer Minute) |
| `dictationtest.js` | „Einsprechen“ oben rechts: Vorschläge aus einem Diktat ändern, übernehmen, ablehnen, Art wechseln, Dokument beauftragen, reine Notiz, Fehler der KI, Tippen, offene Vorschläge nach dem Neuladen, Titel im Kanban. Ohne Klick wird nichts gespeichert (unter einer Minute) |
| `meetingpreptest.js` | Termin vorbereiten und Vorlagen der Organisationen: hochladen an vier Stellen mit einem Speicherort, Ordner mit Zweitnamen, Einsprechen, erkannte Angaben, was die KI wirklich bekommt, Termin in fünf Wochen (unter einer Minute) |
| `speakertest.py` | Sprechertrennung mit den echten Modellen: lädt den Baustein und die Modelle wie beim ersten Gespräch und zählt die Stimmen in einem öffentlichen Beispiel. Braucht Internet, läuft auf GitHub unter Windows und macOS (rund eine Minute) |
| `vaultimporttest.js` | Dasselbe über die Oberfläche: neuer Rechner mit fremdem Notizordner, Schritt im Einrichtungsassistenten, Sicherung, Bericht und Wiederholung unter Einstellungen › Datenbank. Der Teststand startet mit `--neu` (unter einer Minute) |
| `contactstest.py` | Kontakte aus dem Adressbuch, ohne Oberfläche: vCard 2.1 bis 4.0, CSV aus Outlook und Google, Doppelte, ähnliche und gleiche Namen, Arbeitgeberwechsel, Abgelehntes, Zurücknehmen, 3.000 Kontakte (unter 20 Sekunden) |
| `contactsimporttest.js` | Dasselbe über die Oberfläche: Datei auswählen und hineinziehen, Gruppen, Suche, Auswahl, zweiter Import, Zurücknehmen, Englisch (unter einer Minute) |
| `gapnotestest.js` | „Zu ergänzen“: Vorschläge der KI aus Notizen holen, Tags ändern, übernehmen, verwerfen, Englisch (unter einer Minute) |
| `tagtest.js` | Tags bei Kunden und Organisationen: Vorschläge annehmen und ablehnen, eigene eintragen und entfernen, Rückgängig, Bearbeiten-Fenster, Englisch (unter einer Minute) |
| `contactssynctest.py` | Adressbuch einer Nextcloud gegen einen Stellvertreter (`cloud_stand_in.py`): Anmeldung, nur lesende Anfragen, Fehler, Nein bleibt Nein, Passwort in keiner Datei. Unter Windows und macOS mit dem echten Schlüsselspeicher (unter 20 Sekunden) |
| `contactscloudtest.js` | Dasselbe über die Oberfläche: verbinden, Vorschläge, „Braucht dich“, neu verbinden, trennen, Englisch (unter einer Minute) |
| `projectfilltest.js` | Bestand aus dem Vault: Projekt aus Notizen und Dokumenten füllen, Vorschläge nach Art mit Quelle, keine doppelten Aufgaben, alle laufenden Projekte auf einmal, zwei Ebenen im Kopf (unter einer Minute) |
| `projectdesktest.js` | Projektseite: Lage, Stränge und offene Punkte, Auftrag, Ordneransicht, Reiter mit dem Projektmanagement, Projektwahl, Menüpunkt mit allen Aufträgen, Prüfseite mit gestörten Verweisen (unter zwei Minuten) |
| `selecttest.js` | Auswahlfelder der ganzen App: wählt in jedem Feld jede Möglichkeit, zeichnet die Seite neu und prüft, ob die Wahl stehen bleibt. Einstellungen und Status werden zusätzlich nach dem Neuladen geprüft (unter acht Minuten) |
| `coverage.js` | Prüfliste aller Knöpfe und Felder: hält fest, was ein Lauf mit Maus oder Tastatur bedient hat, und nennt alles, was noch fehlt. `--compare <version>` zeigt neue und entfallene Bedienelemente gegenüber einer früheren Version. Aufruf und Einbau stehen am Anfang der Datei |
| `projectoffertest.js` | Angebot und Kosten, Versionen als Word, Aufwand, Logbuch, Änderungsantrag, Messwerte, Auswertung, Erfahrungen, Abschlussbericht: bedienen und mit Datenbank und Dateien vergleichen (unter zwei Minuten) |
| `projectpicturetest.js` | Ansichten: Linienplan, Matrix, Netzwerk, Relief, Verlauf, Strang ändern, Ebenen, und dass die Präsentation weder Namen noch Vertrauliches noch Beträge zeigt (unter zwei Minuten) |
| `todaytest.js` | „Heute“ und „Board“: jede Aufgabe einmal, Kanban, Datum, Kunden und Projekte zeigen genau denselben Bestand, abhaken wirkt überall und lässt sich zurücknehmen, „Ausgewählt“ für jeden Eintrag mit allen Aktionen, Nachtrag in einen vergangenen Tag, zusammengepackte Aufgaben aufteilen, Zusagen, auf Deutsch und Englisch |
| `releasetest.js` | Fenster mit den Neuerungen nach einem Update: erscheint beim ersten Öffnen, bleibt bis zum Schließen, kommt danach nicht wieder, auch auf Englisch und über die Einstellungen. Braucht einen Teststand mit `--seen 2.2.0` (unter einer Minute) |
| `fields/` | Feldtests: jedes Feld und jeder Knopf der App mit Maus und Tastatur, danach Vergleich mit Datei, Datenbank und den anderen Seiten. Start mit `python werkzeuge/tests/fields/run.py <ergebnisordner>`, am Ende nennt die Prüfliste, was nicht bedient wurde. Ausnahmen stehen mit Grund in `fields/exempt.json` |
| `ersterstart.js` | Erster Start ohne Notizordner: Assistent, Beispiel anlegen, Rundgang mit allen Stationen, eigener Ordner, zurück ins Beispiel. Braucht einen Teststand mit `--neu` (unter einer Minute) |
| `inboxlauf.py` | Inbox mit echten Dateien (Word, Excel, PowerPoint, PDF, eingescannte PDF, Ordner): Aufräumen, danach Vergleich mit dem Ordner auf der Platte, Notizen, Vorschläge, Rückgängig, Abbruch der KI. Läuft auch auf Windows und macOS bei GitHub |
| `inboxtest.js` | Dasselbe über die Oberfläche: Zahl im Menü, Überschrift und Liste gegen den Ordner, Vorschlag ändern und übernehmen, Sprachbefehle |

Für jeden Lauf einen frischen Arbeitsordner nehmen. Manche Funde sind erwartet, zum Beispiel abgelehnte Aufrufe, weil im Teststand eine Datei fehlt oder eine Notiz inzwischen geändert wurde.
