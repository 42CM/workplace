# work/place: Installationspaket

Dieser Ordner ist die Quelle der Desktop-App work/place. Hier liegen neue Versionen; die App holt sie sich über „Nach Update suchen“. Die Anleitung für neue Nutzer steht in `README.de.md` (englisch: `README.md`).

## Installieren

1. `Installieren.cmd` doppelklicken.
2. Das Installationsfenster sucht Python (3.10 bis 3.13), richtet die Umgebung ein, legt Verknüpfungen an (Startmenü, Desktop, Autostart) und startet die App.
3. Beim ersten Mal dauert das einige Minuten, weil die Spracherkennung mitinstalliert wird.

Danach liegt das Programm in `%LOCALAPPDATA%\Programs\Workplace`, deine Daten (Einstellungen, Kalender-Link, News, Sicherungen, Protokolle) in `%LOCALAPPDATA%\Workplace`.

## Bedienen

- **Symbol unten rechts:** Klick zeigt das Schwebefenster über der Taskleiste, Rechtsklick öffnet das Menü. Die Ampel am Symbol: grün alles gut, gelb etwas braucht dich heute, rot etwas läuft nicht, blau Aufnahme läuft.
- **Tastenkürzel** in jedem Programm: `Strg+Alt+Leertaste` Aufnahme, `Strg+Alt+N` Gedanke festhalten, `Strg+Alt+C` Cockpit öffnen, `Strg+Alt+H` Schwebefenster ein und aus.
- **Größe der Oberfläche:** `Strg` und `+` oder `−`, `Strg+0` stellt zurück (Mac: `Cmd`). Regler unter Einstellungen › Darstellung.
- **Hauptfenster schließen** blendet es nur aus. Beenden über das Menü am Symbol.
- **Einstellungen** im Hauptfenster über das Zahnrad: Vorbereitung, Routinen und Uhrzeiten, Erinnerungen, Schwebefenster, Sprachmodell, Update.

## Einmal nötig

- **KI einrichten**, sonst laufen keine Vorbereitungen: Einstellungen › KI & Aufnahme (oder Schritt „KI verbinden“ im Assistenten). Nötig ist ein bezahltes Claude-Abo. Fehlt Claude Code, installiert „Claude Code installieren“ es; „Jetzt anmelden“ öffnet den Browser. work/place prüft danach selbst und zeigt „Die KI ist bereit“.
- **Sprachmodell:** Beim ersten Diktat lädt die App das Modell einmal herunter (Standard rund 500 MB).

## Was die App in den Vault schreibt

Eng begrenzt und mit Sicherungskopie: Aufgaben abhaken, verschieben oder ins Archiv legen (Tag `#archiv`, die Zeile bleibt stehen), Brain Dump, neue Gesprächsnotizen, Diktate in die Daily Note des Tages. Aus der Datenbank geschrieben: Zusagen, Veranstaltungen und Beiträge zum Nachlesen. Automatisch erzeugt: `00 Cockpit/Kalender.md`, `00 Cockpit/Nachrichten.md`, `00 Cockpit/Hinweise für Vorbereitungen.md`. Claude schreibt über die Routinen wie bisher nach `00 Cockpit/Briefings/`.

## Rechtliche Hinweise

work/place ist kostenlos und wird ohne Gewähr bereitgestellt. Es gibt keinen Support. Die Nutzung geschieht auf eigene Verantwortung. Soweit gesetzlich zulässig, haftet der Herausgeber nicht für Schäden oder Datenverluste. Bitte sichere deine Daten selbst. Mehr unter „Rechtliche Hinweise“. Lizenz: EUPL-1.2 (Datei LICENSE). Die ausführliche Version steht in der README und im Handbuch.

## Neu in 2.42.0

Unter „Zu ergänzen“ schlägt die KI jetzt auch aus deinen Notizen vor, was fehlt, allen voran die Tags.

- **Tags zum Durcharbeiten:** Jede Organisation hat unter Kontakte › Zu ergänzen ein Feld für Tags. Die KI schlägt sie aus deinen Notizen und Projekten vor. Mit ✕ nimmst du einzelne heraus, „Übernehmen“ speichert den Rest.
- **Auch die anderen Felder:** Beziehung, Kürzel und Ort bei Organisationen, Organisation, Funktion und E-Mail bei Personen, Beteiligte bei Projekten. Darunter steht, wenn möglich, die Stelle aus deinen Notizen.
- **Ein Knopf für beides:** „KI schlägt vor …“ liest deine Notizen oder prüft im Internet. Jeden Tag kommen von selbst einige Einträge an die Reihe. Gespeichert wird erst, was du übernimmst.
- **Nichts kommt doppelt:** Was du verwirfst, schlägt die KI nicht wieder vor. Gespräche „ohne KI“ bleiben außen vor.

## Neu in 2.41.0

work/place zeigt dir mit Insight, was aus deiner Arbeit geworden ist, und Foresight legt Themen schneller und mit Hilfe der KI an. Dazu ist der alte Code aufgeräumt.

- **Insight statt Arbeitsbilanz:** Der neue Reiter „Einsatz und Ergebnis“ zeigt jedes Projekt als Punkt: nach rechts deine Einträge, nach oben die Ergebnisse. Ergebnisse sind Entscheidungen, erreichte Meilensteine und eigene Dokumente. Aus einem Hinweis machst du mit einem Klick eine Aufgabe.
- **Themen in Insight:** „Themen“ ist jetzt der letzte Reiter von Insight und kein eigener Menüpunkt mehr. Der Verlauf zeigt die Anteile je Monat, darunter steht die Wärmekarte.
- **Nur eigene Dokumente zählen:** Gezählt werden Word-, Excel-, PowerPoint- und LibreOffice-Dateien, die du zuletzt gespeichert hast, und was du mit work/place erstellt oder geändert hast. PDFs und Dateien anderer zählen nicht mehr. Steht in deinen Dokumenten ein anderer Name, fragt Insight nach.
- **Foresight, Themen in Ruhe anlegen:** Du legst mehrere Themen nacheinander an, ohne zu warten und ohne dass die Seite wechselt. „Fertig“ bringt dich zu „Blick nach vorn“.
- **Bessere Vorschläge aus deinem Vault:** Foresight erkennt jetzt auch Fachbegriffe, die nur im Text stehen. Alltagswörter, Orte und Firmen bleiben draußen.
- **Die KI ergänzt deine Themen:** Synonyme, englische Fachbegriffe und Unterthemen erscheinen als Vorschlag am Thema. Ein Klick übernimmt sie.
- **Studien suchen lassen:** Nach dem Anlegen bietet Foresight an, passende Studien zu deinen Themen zu suchen. Eine Aussage zählt erst, wenn du sie übernimmst.
- **Board ohne falsche Kunden:** „Daily Notes“ und „Sonstige“ stehen nicht mehr als Kunden im Board. Solche Aufgaben stehen unter „ohne Kunde“.
- **Gleiche Zahlen überall:** Kundenseite, „Heute“ und Board zählen offene Aufgaben jetzt gleich. Die Projektseite nennt bei einer Zusage alle beteiligten Personen.
- **Zusage über der Frist:** Der Hinweis auf „Heute“ führt mit „Durchgehen“ direkt zu deinen Zusagen und legt keine zweite Aufgabe mehr an.
- **Ruhigere Oberfläche:** Das Glas ist überall gleich stark, das Radar kommt ohne Zoomknöpfe aus, und auf „Heute“ stört keine Bildlaufleiste mehr.
- **Vorlagen:** Bei den Projektvorlagen stehen die Knöpfe zum Öffnen und Hinzufügen wieder rechts neben dem Namen.
- **Papierkorb:** „Protokoll ansehen“ öffnet jetzt auch dann, wenn der Name der gelöschten Aufgabe ein # enthält.
- **Aufgeräumt:** Reste früherer Ansichten, der alten Design-Sets und einer wirkungslosen Einstellung sind weg. Deine Daten ändern sich dadurch nicht.

## Neu in 2.40.0

Die Tags bei Kunden und Organisationen gehören jetzt dir: Du vergibst und entfernst sie selbst, work/place schlägt nur noch vor. Die Handy-App sieht aus wie am PC.

- **Tags bearbeiten:** Auf der Kundenseite und auf der Karte einer Organisation fügst du mit „+ Tag“ Tags hinzu, getippt oder eingesprochen. ✕ entfernt einen Tag, „Rückgängig“ holt ihn zurück.
- **Vorschläge aus Notizen:** Tags aus deinen Projekten und Notizen stehen umrandet daneben. Ein Klick übernimmt sie, ✕ lehnt sie ab. Was du ablehnst oder entfernst, kommt nicht wieder.
- **Nach Tags suchen:** Die Suche unter „Kontakte“ findet Kunden und Organisationen auch über ihre Tags.
- **Handy-App im neuen Aussehen:** Glas, Schrift und Hintergrund sind wie am PC, hell oder dunkel nach der Einstellung deines Handys. Alle Knöpfe und Inhalte sind geblieben.
- **Verlauf je Kunde am Handy:** Die Kundenseite zeigt die Erwähnungen in deinen Notizen über 12 Monate.
- **Handy-App erneuern:** Erstelle unter Einstellungen › Handy das Webspace-Paket neu und lade es hoch, dann gelten beide Neuerungen am Handy.
- **Stunden einsprechen ohne Arbeitspakete:** In einem Projekt ohne Arbeitspakete und Kategorien ging der gesprochene Satz verloren. Er bleibt jetzt stehen, bis du eine Kategorie angelegt hast.
- **Einmalig:** Beim ersten Start bekommt die Datenbank für die Tags eine neue Tabelle, vorher entsteht eine Sicherungskopie. Bisher angezeigte Tags erscheinen danach als Vorschläge.

## Neu in 2.39.0

work/place hat ein neues Aussehen, fasst dir die News zusammen und zeigt mit Foresight, wo du, deine Kunden und die Forschung bei einem Thema stehen.

- **Hintergrund und Glas:** Unter Einstellungen › Darstellung wählst du ein Bild oder lädst ein eigenes hoch. Ein Regler stellt das Glas von klar bis milchig, dazu hell, dunkel oder automatisch.
- **Symbole:** Die acht Design-Sets entfallen. Ihre Symbole kannst du weiter wählen, neu ist „Fein“.
- **Radar:** Beziehungen stehen in einem Kreis mit vier Ringen, je nachdem, wie lange der letzte Kontakt her ist. Kunden stehen in vier Feldern, daneben die Kunden-Wärme.
- **Avatare:** Menschen, Roboter, Fuchs und Eule sind neu gezeichnet, wahlweise als Porzellan oder Aquarell. Den Stil wählst du unter „Profilbild und Name“.
- **Foresight:** Die neue Seite unter „Analyse“ vergleicht deinen Stand zu einem Thema mit Studien über deine Kunden, den Markt und die Forschung. Du legst Themen aus Vorschlägen an, und jede Aussage zählt erst, wenn du sie übernimmst.
- **Quellen und KI:** Alle Quellen stehen jetzt in einer Liste. Fünf Symbole zeigen, wofür du jede nutzt: News, Events, Foresight, Kunden und Überblick. Deine bisherigen Quellen ziehen beim ersten Start einmal um, vorher entstehen Sicherungskopien. Danach änderst du sie nur noch hier und nicht mehr in der Notiz „Quellen“.
- **News zusammengefasst:** Auf „Heute“ fasst die KI einmal am Morgen die wichtigsten Themen der letzten fünf Tage zusammen, jedes mit seinen Quellen. Den Auftrag „News zusammenfassen“ schaltest du unter Einstellungen › Vorbereitung & Routinen ein und aus.
- **Kundennews:** Der neue Reiter auf „Heute“ zeigt die Meldungen der letzten 14 Tage über deine Kunden. Die Daily Notes stehen jetzt rechts unter den Aufgaben.
- **Kundenseite und Projektüberblick aufgeräumt:** Zwei gleich breite Spalten mit festen Plätzen. Lange Listen zeigen zuerst zwei Einträge, „5 mehr“ klappt sie auf. Was leer ist, steht gesammelt in einer Zeile.
- **News zum Projekt:** Der Überblick zeigt passende Meldungen, jede mit dem Grund, warum sie dort steht.
- **Behoben:** Meldungen erschienen teils beim falschen Kunden, wenn dessen Kürzel in einem anderen Wort steckte.
- **Aus den letzten Notizen:** Der Projekt-Überblick zeigt, was in deinen letzten Notizen zum Projekt steht. Termine, die nicht dazugehören, blendest du mit „Ignorieren“ aus und holst sie bei Bedarf zurück.
- **Letzter Kontakt stimmt:** Kundenkarte, Tageshinweis und Handy-App zeigen denselben Wert. Abgesagte Termine und Personen anderer Organisationen zählen nicht mehr.
- **Nur eigene Schlagwörter:** Bei einem Kunden stehen nur noch seine eigenen Schlagwörter.
- **Tippen in der Handy-App:** Neben jedem Mikrofon steht ein Stift. Angefangenes bleibt beim Projekt oder Kunden stehen, bis du die App schließt. Erstelle dafür unter Einstellungen › Handy das Webspace-Paket neu und lade es hoch.

## Neu in 2.38.0

Website und Handbuch zeigen jetzt, wie aus deinen Notizen ein Second Brain wird, das mitdenkt.

- **Neue Seite „Second Brain“:** Die Website erklärt in drei Ebenen, was work/place, die KI und deine Notizen jeweils für dich tun und wo deine Daten liegen.
- **Im Handbuch:** Unter „So arbeitet work/place“ steht an erster Stelle, was dir ein Second Brain abnimmt.

## Neu in 2.37.0

In der Zeitreise verstehst du jetzt jedes Schild, und bei den Meilensteinen kannst du jeden Titel in Ruhe lesen.

- **Verständliche Dokumente:** Statt Nummern und Kürzeln steht am Weg der Titel aus dem Dokument. Daneben siehst du die ersten Sätze, bei PDF die erste Seite, und warum das Dokument ausgewählt wurde. Die Datei behält ihren Namen.
- **Kunde und Projekt:** Beides steht jetzt bei jedem Moment, im Flug, am Weg und in der Liste.
- **Ruhige Meilensteine:** Der Flug hält an jedem Moment an, bis du den Titel gelesen hast. Nichts blitzt mehr auf oder verschwindet und kommt wieder.
- **Neue Rakete:** Durch die Meilensteine fliegst du jetzt mit einer kleinen rot-weißen Rakete. Der Bug zeigt immer in Flugrichtung, auch wenn du zurückfliegst.
- **Schneller am Fernrohr:** Auf dem Gipfel öffnet sich das Fernrohr nach gut zwei Sekunden.
- **Titel mit Qualitätsprüfung:** Die KI schreibt zu jedem Moment einen ganzen Satz und prüft, ob ihn auch jemand versteht, der die Notiz nicht kennt. Ältere Titel sieht sie sich nach und nach noch einmal an.

## Neu in 2.36.0

Auf der Seite „Dateien“ bestimmst du mit einem Stern selbst, welche Ordner und Dateien vorn stehen.

- **Favoriten-Ordner:** Aus „Wichtige Ordner“ wird „Favoriten-Ordner“. Rechte Maustaste auf einen beliebigen Ordner im ganzen Vault, dann „Zu Favoriten“. Inbox, Projekte, Ressourcen und Controlling tragen am Anfang schon einen Stern, du kannst ihn wegnehmen.
- **Favoriten-Dateien:** Oben in der Mitte stehen deine Dateien mit Stern. Sind es viele, scrollst du in der Liste.
- **Stern am Namen:** Ordner und Dateien mit Stern erkennst du auch im ganzen Vault und im Projekt unter „Dokumente“.
- **Behoben:** Beim Kunden stehen jetzt auch Termine am Wochenende und in den nächsten drei Monaten. Ein Kunde ohne Gespräch zeigt „noch kein Gespräch erfasst“.

## Neu in 2.35.0

Die Seite „Dateien“ zeigt zuerst deine wichtigen Ordner und ist schneller bereit, und Regeldateien wie CLAUDE.md sind vor versehentlichen Änderungen geschützt.

- **Wichtige Ordner:** Links stehen zuerst nur Inbox, Projekte, Ressourcen und Controlling, die Projekte sind aufgeklappt. „Ganzer Vault“ darüber zeigt alles.
- **Schneller bereit:** work/place liest die Liste der Dateien schon beim Start im Hintergrund, nicht erst, wenn du die Seite öffnest.
- **Geschützte Dateien:** Regeln für die KI und Dateien, mit denen work/place selbst arbeitet, öffnen nur zum Lesen. Ändern geht erst nach einer Warnung und deiner Zustimmung.
- **Vom Hinweis zur Aufgabe:** Machst du auf „Heute“ aus dem Hinweis des Tages eine Aufgabe, führt „Aufgabe öffnen“ direkt dorthin.
- **Handy, ein Knopf für alles:** Unter „Einsprechen“ sprichst du Notizen, Aufgaben, Zusagen, Termine und Aufträge für Dokumente in einem Zug. Termine schlägt die KI am PC vor. Für die neue Beschriftung lädst du das Webspace-Paket einmal neu hoch (Einstellungen › Handy).
- **Handy, richtiger Tag:** Kommt ein Diktat erst am nächsten Tag am PC an, rechnet die KI „morgen“ vom Tag der Aufnahme aus.

## Neu in 2.34.0

Bei den „Meilensteinen“ in der Zeitreise ist weniger los, damit du das Wichtige schneller siehst.

- **Weniger Himmelskörper:** Nur die wichtigsten Momente erscheinen als Sonne, Planet, Komet, Schwarzes Loch, Mond oder Erde, höchstens acht im Jahr und mit Abstand über die Sternkarte verteilt. Alle anderen leuchten als kleine Sterne.
- **Titel zur rechten Zeit:** Im Flug blendet sich immer nur ein Titel ein. Auf der Sternkarte zeigt die Maus den Titel eines kleinen Sterns, ein Klick fliegt hin, und der Stern wird zum Himmelskörper.
- **Nichts geht verloren:** Liste, Gruppen, Auswahl je Woche, Monat oder Jahr und dein eigenes Urteil bleiben, wie sie waren.

## Neu in 2.33.2

Im Aufstieg und im Projektweg läufst du jetzt mit der Pfeiltaste nach oben vorwärts, und auf dem Gipfel öffnet sich immer das Fernrohr.

- **Pfeiltasten in Laufrichtung:** Nach oben und nach rechts geht es vorwärts, nach unten und nach links zurück. Bisher waren oben und unten vertauscht.
- **Fernrohr auch im Aufstieg:** Auf dem Gipfel siehst du die Ziele der fünf Projekte, an denen du zuletzt gearbeitet hast, jedes als eigene Insel, dazu die nächsten Meilensteine und Arbeitspakete.
- **Fernrohr ohne Ziel:** Im Projektweg öffnet es sich auch dann von selbst, wenn noch kein Ziel notiert ist, und sagt dir, wo du es einträgst.

## Neu in 2.33.1

Die Handy-App wählt zum Vorlesen von selbst die beste Stimme, die auf deinem Handy verfügbar ist.

- **Vorlesen in der Handy-App:** Bisher nahm die App die erste deutsche Stimme, auch wenn das eine einfache war. Jetzt nimmt sie die beste, auf dem iPhone überlässt sie die Wahl dem System. Gesprochen wird weiterhin nur auf dem Handy.
- **Bessere Stimme laden:** Unter Einstellungen › Handy und im Handbuch steht, wie du auf iPhone und Android eine natürlichere Stimme lädst.
- **Webspace neu hochladen:** Die neue Stimmenwahl wirkt erst, wenn du unter Einstellungen › Handy das Webspace-Paket neu erstellst und hochlädst. Die Kopplung bleibt.

## Neu in 2.33.0

Die Zeitreise zeigt jetzt den ganzen Weg, und nichts stockt mehr, wenn ein Schild erscheint.

- **Aufstieg mit ganzem Weg:** Die Zeitreise auf Heute führt wie der Projektweg erst durch die Landschaft und dann auf den Gipfel, über alle Projekte.
- **Ohne Stocken:** Zeitreise und Projektweg laufen gleichmäßig weiter, auch an den Schildern. Alle Bilder werden vor dem Start vorbereitet, und ein Schild hält den Lauf nur noch an, wenn du die Maus darauf bewegst.
- **Start am Anfang:** Jede Ansicht beginnt am Anfang des Zeitraums, nicht bei heute.
- **Tempo im Projektweg:** Auch dort stellst du jetzt ein, wie schnell der Weg läuft.

## Neu in 2.32.1

Der Kalender zeigt, in welchem Monat du bist, und das Board hat besser lesbare Spaltenköpfe.

- **Monat im Kalender:** Neben den Pfeilen stehen Monat und Jahr, dahinter die Kalenderwoche. Reicht die Ansicht über einen Monatswechsel, stehen beide Monate da.
- **Größere Pfeile:** Die Pfeile zum Blättern im Kalender sind größer und leichter zu treffen.
- **Spaltenköpfe im Board:** Aufgabe, Projekt, Kunde, Frist und Geplant für stehen in den Listen fett. Die Spalte, nach der sortiert ist, ist farbig.

## Neu in 2.32.0

Vorschläge zu Aufgaben und Projekten stehen jetzt auf einer eigenen Seite unter Board. Das kleine Fenster dafür entfällt.

- **Neuer Reiter „Zu ordnen“:** Aufgaben ohne Projekt, mögliche Doppelte und Hinweise aus Notizen in einer Liste, nach Projekten geordnet. Der Hinweis oben rechts führt direkt dorthin.
- **Sehen, worum es geht:** Ein Klick auf eine Zeile zeigt rechts Projekt, Kunde, Frist, den Grund und die Zeilen aus der Notiz.
- **In einem Zug bearbeiten:** Projekt wählen, übernehmen, ablehnen, abhaken oder löschen, einzeln, je Projekt oder für alle angekreuzten Zeilen. „Rückgängig“ nimmt jeden Schritt zurück.
- **Neues Projekt und Kunde:** Beides legst du von der Seite aus an. Der Kunde gehört zum Projekt und gilt dann für alle seine Aufgaben.
- **Einsprechen:** Sag zur ausgewählten Zeile „übernehmen“, „ablehnen“, „weiter“ oder den Namen des Projekts.

## Neu in 2.31.0

KI-Ausfüllen liest jetzt alles, was es zu einem Projekt gibt, und die Seite „Notizen“ zeigt den Verlauf nach Datum.

- **Aus Notizen füllen:** Die KI liest Präsentationen mit jeder Folie und Sprechernotiz, dazu Terminvorbereitungen, verlinkte Notizen, ältere Fassungen und Tagesnotizen, die das Projekt nur erwähnen.
- **Ziele, Zeitplan, Aufgaben:** Sie sucht gezielt nach Zielen mit Messgrößen, Meilensteinen, Zeiträumen und einzelnen Leistungen und ergänzt, was im Plan noch fehlt. Den Knopf gibt es jetzt auch auf der Seite „Zeitplan“.
- **Gelesen:** Nach dem Füllen steht da, welche Quellen die KI bekommen hat und was nicht oder nur teilweise gelesen wurde.
- **Notizen nach Datum:** Gespräche, Daily Notes, Projektnotizen und Vorbereitungen stehen nach Monaten geordnet, jede mit Datum. Dazu gehören auch Gespräche bei anderen Projekten, auf die die Projektnotiz verweist.
- **Projektnotiz:** Sie steht oben mit dem Tag der letzten Änderung. „Frühere Stände“ zeigt ältere Fassungen.

## Neu in 2.30.0

Am Handy sind Projekte und Kunden neu gebaut. Du siehst alle laufenden Projekte, den Grund, warum eins dich braucht, und den zeitlichen Verlauf.

- **Projekte:** Ein Kurzbericht zum Lesen oder Vorlesen, „Was kommt“ für die nächsten 14 Tage, deine Favoriten vom PC und alle weiteren Projekte. Ein Mikrofon je Zeile startet die Notiz.
- **Ein Projekt:** Aufgaben abhaken, Vorbereitung bauen, Personen, Stern setzen. Darunter klappt der zeitliche Verlauf auf: Geplantes oben, die Linie „Heute“, Bisheriges darunter.
- **Kunden:** Projekte, Ansprechpersonen, offene Zusagen und der Verlauf über alle Projekte eines Kunden auf einer Seite.
- **Suche:** Projekte, Kunden und Personen in einem Feld, getippt oder gesprochen.
- **Rückfrage nach dem Termin:** Auf „Heute“ fragt das Handy, was besprochen wurde. Die Notiz verweist auf Termin und Projekt.
- **Private Projekte:** Sie bleiben am PC. Unter Einstellungen › Handy schaltest du sie für das Handy frei.
- **Einmal hochladen:** Damit die neuen Seiten erscheinen, erstelle unter Einstellungen › Handy das Webspace-Paket neu und lade es hoch. Die Kopplung bleibt.

## Neu in 2.29.0

Verschobene Aufgaben stehen im Board jetzt dort, wo du sie hingelegt hast, und du siehst Frist und geplanten Tag nebeneinander.

- **Spalte „Geplant für“:** Nach Datum, Nach Kunden und Nach Projekten zeigen neben der Frist den Tag, für den eine Aufgabe geplant ist. Liegt er nach der Frist, steht das dabei.
- **Zeiträume in „Nach Datum“:** Heute, Diese Woche, Nächste Woche, der Rest des Monats und des Jahres stehen immer da, mit den Tagen am Abschnitt.
- **Kanban-Spalte „Nächste Woche“:** Sie füllt sich von selbst. Wer sie nicht braucht, entfernt sie unter „Spalten einstellen“.
- **Überfällig heißt überall dasselbe:** Eine Aufgabe mit verstrichener Frist, die du auf einen späteren Tag gelegt hast, zählt nicht mehr als überfällig. Das gilt auch für Zusagen, Erinnerungen, die Kundenampel und das Handy. Die Frist selbst bleibt stehen und ist rot.
- **Aufgabe ändern:** Frist und „Geplant für“ stehen nebeneinander, mit einer kurzen Erklärung.

## Neu in 2.28.1

Unter Einstellungen › Datenbank arbeitest du die Funde der Prüfung jetzt in einem Zug ab.

- **Kein Warten nach jedem Klick:** Ein erledigter Fund verschwindet sofort, die Liste bleibt stehen, der nächste Klick ist gleich möglich. Bisher war die Ansicht nach jedem Schritt mehrere Sekunden leer.
- **Nachgeprüft wird im Hintergrund:** work/place prüft einmal nach, sobald du kurz pausierst. Klappt ein Schritt nicht, steht der Fund wieder in der Liste.
- **Auch in „Aufgaben ordnen“:** Zusammenlegen, zuordnen und ablehnen wirken sofort, ohne Warten auf das Fenster.
- **Kunde vor dem Projekt:** In „Aufgaben ordnen“ steht im Auswahlmenü vor jedem Projekt der Kunde. Hat er ein Kürzel, steht dort das Kürzel.
- **Auch unter „Einträge“:** Nach dem Löschen, Ändern oder Zurückholen bleibt die Tabelle an derselben Stelle stehen.
- **Verschieben ohne falsche Meldung:** Liest work/place eine Datei gerade selbst, wartet das Verschieben kurz. Bisher konnte die Meldung erscheinen, die Datei sei in einem anderen Programm geöffnet.

## Neu in 2.28.0

Neu auf der Seite „Dateien“: Favoriten, Ordnerfarben, ein Menü mit der rechten Maustaste und ein Verlauf, der immer alle Ordner zeigt.

- **Aufbau wie auf „Heute“:** Links die Ordner, in der Mitte die Favoriten und darunter die ausgewählte Datei mit Vorschau, rechts der Verlauf.
- **Verlauf über alle Ordner:** Ein Klick auf einen Ordner klappt ihn nur auf, der Verlauf bleibt stehen. Einen einzelnen Ordner zeigst du über sein Menü, „Wieder alle zeigen“ führt zurück.
- **Rechte Maustaste:** Dateien und Ordner haben ein Menü, auch über ⋯. Neu darin sind Pfad kopieren und Umbenennen, bei Dateien auch Favorit, bei Ordnern auch Farbe, Unterordner anlegen, Dokument erstellen und Dateien ablegen.
- **Umbenennen mit Verweisen:** Verweise in Daily Notes, Projektnotiz und Datenbank ziehen mit, „Rückgängig“ steht in der Meldung. Ordner, die work/place selbst benutzt, behalten ihren Namen.
- **Auch im Projekt:** „Dokumente“ zeigt dieselbe Ansicht mit denselben Favoriten und Farben.
- **Datenbank:** Beim ersten Start kommen zwei Felder für Favoriten und Farben hinzu. Vorher legt work/place eine Kopie an, „kern vor 2.28.0.db“. Nutzt du mehrere Rechner mit demselben Arbeitsordner, aktualisiere sie alle, ältere Versionen öffnen die Datenbank danach nicht mehr.

## Neu in 2.27.0

work/place erkennt, wenn dieselbe Organisation zweimal unter Kunden steht, und führt beide Einträge zusammen.

- **Vielleicht dieselbe Organisation:** Unter Kontakte › Zu ergänzen stehen Paare mit sehr ähnlichem Namen oder gleichem Kürzel. „Zusammenführen …“ holt Projekte, Personen, Aufträge, Logo und Notiz in einen Eintrag.
- **Du wählst den gültigen Namen:** Das hilft auch, wenn sich eine Organisation umbenannt hat. Der andere Name bleibt unter „Auch bekannt als“ stehen.
- **Löschen auf der Kundenseite:** Neben „Dokument erstellen“ steht jetzt das Papierkorb-Symbol. Hängen noch Projekte oder Personen am Kunden, bietet work/place das Zusammenführen an.
- **Nachfrage vor dem Anlegen:** Gibt es eine Organisation schon unter ähnlichem Namen, fragt work/place vorher nach. Auch Vorschläge der KI legen keinen zweiten Eintrag mehr an.
- **Nichts geht verloren:** Zusammenführen und Löschen nimmst du mit „Rückgängig“ zurück.

## Neu in 2.26.0

Logos von Kunden und Organisationen holt work/place jetzt auf Wunsch von deren Website.

- **Logo aus dem Internet:** Klick beim Kunden oder bei der Organisation auf das Zeichen vor dem Namen. work/place öffnet die Website, zeigt die gefundenen Logos und speichert das, was du übernimmst. Danach steht das Logo überall, wo bisher der Anfangsbuchstabe stand.
- **Alle auf einmal:** „Logos holen“ über der Liste sucht für alle Organisationen ohne Logo, bei denen eine Website eingetragen ist. Du siehst die Funde untereinander und übernimmst sie mit einem Klick.
- **Website fehlt:** Trag die Adresse ein oder lass die KI danach suchen. Übernimmst du ein Logo, steht die Adresse danach als Website in den Kontakten. Eine eigene Bilddatei geht auch.

## Neu in 2.25.1

Der Kopf der Kundenseite ist neu geordnet und braucht weniger Platz.

- **Kunde links, Überblick rechts:** Links stehen Name, Status und Kontaktdaten. Rechts stehen Projekte, Aufgaben, Termine und Personen in einer Reihe, darunter die Schlagwörter und die Knöpfe.
- **Kontaktdaten ohne Wiederholung:** Der Ort steht nur noch einmal da, wenn er schon zur Adresse gehört.
- **Schmale Fenster:** Reicht die Breite nicht, rückt der rechte Teil geschlossen unter den Namen.

## Neu in 2.25.0

Unter Kontakte › Zu ergänzen lässt sich jetzt jeder Eintrag abschließen, auch wenn Angaben fehlen.

- **Speichern geht immer:** Am Ende jeder Zeile steht ein Speichern-Symbol. Ein Klick genügt, auch wenn du nichts geändert hast. Bisher war der Knopf dann gesperrt.
- **Speichern schließt ab:** Der Eintrag verschwindet aus der Liste, auch wenn zum Beispiel die E-Mail fehlt. Leere Felder bleiben leer.
- **Auch bei Projekten:** Ein Projekt ohne Beteiligte bestätigst du genauso. Weitere Personen ordnest du jederzeit unter „Beteiligte je Projekt“ zu.
- **Nichts geht verloren:** Der neue Filter „Bestätigt“ zeigt alle bestätigten Einträge. Findet die KI später etwas Neues, erscheint der Eintrag wieder mit dem Vorschlag.
- **Per Sprache:** „Alex Beispiel speichern“ schließt den Eintrag ab.

## Neu in 2.24.1

Auf der Seite „Dateien“ siehst du jetzt in jedem Ordner, was darin liegt.

- **Dateien im Ordnerbaum:** Unter einem aufgeklappten Ordner stehen auch seine Dateien. Der Hinweis „Leer“ entfällt, er stand auch dort, wo Dateien lagen. Das gilt auch im Projekt unter „Dokumente“.
- **Ein Ordner zeigt alles:** Wählst du einen Ordner, stehen in der Mitte alle Dateien darin, auch ältere. Den Zeitraum grenzt du bei Bedarf darüber ein.
- **„neu“ an der Datei:** Zählt ein Ordner „1 neu“, erkennst du die Datei jetzt an derselben Marke.

## Neu in 2.24.0

Gleiche Aufgabe, gleiches Fenster: Personen, Aufgaben, Termine, Organisationen, Projekte und Dokumente bearbeitest du jetzt überall auf dieselbe Weise.

- **Ein Fenster je Eintrag:** Eine Person, eine Aufgabe, ein Termin, eine Organisation und ein Projekt öffnen sich überall im selben Fenster, im Projekt, beim Kunden, auf Heute und in der Datenbank. Selten gebrauchte Felder stehen unter „Weitere Angaben“.
- **Weniger doppelte Personen:** Heißt jemand fast genauso, fragt work/place auf jedem Weg nach, bevor ein neuer Kontakt entsteht. Bisher geschah das nur im Projektteam.
- **„Dokument erstellen“ ist ein Fenster:** Es ersetzt die eigene Seite und die kleinen Fenster für Protokoll, Frage und Zusammenfassung. Du sagst, was du brauchst, work/place erkennt Kunde, Projekt, Format, Umfang und Vorlage. Der Reiter bleibt und öffnet das Fenster.
- **Vorbilder wählst du selbst:** Frühere Dokumente werden vorgeschlagen, aber nicht mehr von selbst verwendet. Du findest sie unter „Weitere Angaben“.
- **Jede Datei mit demselben Menü:** ⋯ bietet überall dieselben Schritte, vom Öffnen bis zum Papierkorb. Gestellte Rechnungen und verschickte Angebote sind davor geschützt.
- **Person von einem Kunden lösen:** Das geht ohne Rückfrage, „Rückgängig“ steht in der Meldung. Der Kontakt bleibt erhalten.
- **Behoben:** Ein Dokument ohne Projekt wurde mit dem vorgeschlagenen Ordner abgelehnt. Jetzt entsteht es dort.

## Neu in 2.23.1

Aufgaben mit anderen Personen stehen jetzt auf Heute, im Board und in der Datenbank immer gleich da.

- **Andere Person, richtige Spalte:** Trägst du unter Einstellungen › Datenbank bei einer Aufgabe jemand anderen unter „Macht“ ein, steht sie sofort unter „Wartet auf“. Nimmst du den Namen heraus, ist sie wieder deine.
- **Du wartest nicht mehr auf dich selbst:** Mit deinem eigenen Namen unter „Macht“ bleibt die Aufgabe auf Heute. Bisher verschwand sie dort.
- **Gleiche Zahlen:** „Von anderen erwartet“ nennt auf Heute und im Board genau so viele Aufgaben, wie in der Liste „Wartet“ stehen, auch wenn keine Person eingetragen ist.
- **Neue Person direkt in der Aufgabe:** Ein Name, den es noch nicht gibt, wird beim Speichern der Aufgabe als Kontakt angelegt. Bisher kam eine Fehlermeldung.
- **Alle Seiten sofort auf dem neuen Stand:** Nach dem Importieren oder Zurücknehmen von Kontakten zeigen alle Seiten den neuen Stand, auch wenn work/place gerade im Hintergrund gearbeitet hat.

## Neu in 2.23.0

Die ganze Oberfläche lässt sich jetzt größer und kleiner stellen, mit der Tastatur, dem Mausrad oder einem Regler.

- **Mit den Tasten:** Strg und + vergrößert, Strg und − verkleinert, Strg+0 stellt 100 % ein. Auf dem Mac nimmst du Cmd statt Strg.
- **Mit der Maus:** Strg und das Mausrad, oder der Regler unter Einstellungen › Darstellung. Möglich sind 80 bis 150 %.
- **Bleibt gespeichert:** Die Größe gilt in allen Fenstern und auch nach dem Neustart. Der Spickzettel behält seine eigene Größe.

## Neu in 2.22.0

Fenster, Knöpfe und Meldungen sehen jetzt in der ganzen App gleich aus und verhalten sich gleich, auch in den Reitern eines Projekts.

- **Ein Einsprechen:** Wo du sprechen kannst, steht ein roter Knopf mit Mikrofon. Während der Aufnahme heißt er „Fertig“ und zeigt die Zeit.
- **Nichts geht mit Esc verloren:** In den Reitern eines Projekts verwarf Esc bisher getippten Text und laufende Aufnahmen. Jetzt fragt work/place überall nach.
- **Löschen mit einem Klick:** „In den Papierkorb“ fragt nicht mehr nach. Dafür steht in der Meldung danach immer „Rückgängig“, jetzt auch bei Aufgaben im Projekt, Dokumenten, Personen, Organisationen, Nachweisen und Quellen.
- **Rückfragen nur, wo es zählt:** Beim ganzen Projekt, bei Rechnungen und beim endgültigen Löschen fragt work/place weiterhin.
- **Daten einer Person endgültig löschen:** Der Weg steht jetzt unter „Bearbeiten“ beim Kontakt.

## Neu in 2.21.0

Der Knopf „Einsprechen“ oben rechts nimmt jetzt alles auf, was ansteht. Die KI sortiert, du bestätigst.

- **Ein Knopf für alles:** Notiz, Aufgabe, Termin, Auftrag für ein Dokument oder Hinweis zu einem Projekt, auch alles in einem Zug. Der Text steht sofort wörtlich in der Daily Note.
- **Du entscheidest:** Jeder Vorschlag ist eine Karte mit Art und Projekt, beides kannst du ändern. Gespeichert wird nur, was du übernimmst. Offene Vorschläge stehen unter „Braucht dich“.
- **Dokumente:** Ein gesprochener Auftrag öffnet das Fenster „Dokument erstellen“, Text und Projekt sind schon eingetragen.
- **Lieber tippen:** Dasselbe geht ohne Mikrofon. Im Spickzettel heißt der Weg „Von der KI sortieren lassen“.
- **Nur eine Notiz:** Gibt es nichts zu entscheiden, bleibt alles in der Daily Note wie bisher. „Heute einsprechen“ schreibt weiter direkt dorthin.
- **Kanban auf dem Board:** Die Titel der Karten sind so groß wie die Überschriften der Spalten und bleiben fett.

## Neu in 2.20.0

Eine Seite für alle Dateien: Du siehst, was sich zuletzt geändert hat, wo es liegt und wie es aussieht.

- **Dateien:** Der neue Menüpunkt unter „Nachschlagen“ zeigt links die Ordner, in der Mitte den Verlauf und rechts die gewählte Datei mit Vorschau. An jedem Ordner steht, wie viel darin neu ist.
- **Finden per Sprache:** „die Präsentation von gestern zur Datenplattform“ genügt. work/place zeigt, was es verstanden hat.
- **Direkt ändern:** „Mit KI ändern“ öffnet das bekannte Fenster. Du änderst die Datei oder machst eine neue daraus. Die Meldung am Ende nennt den Ordner und führt mit einem Klick dorthin.
- **Verschieben mit Rückweg:** „An anderen Ort legen“ oder ziehen. Verweise in Notizen und Datenbank ziehen mit, „Rückgängig“ legt die Datei zurück. Gestellte Rechnungen und verschickte Angebote bleiben, wo sie sind.
- **Projekte › Dokumente:** Dort steht jetzt dieselbe Ansicht, sie beginnt beim Ordner des Projekts. Der Umschalter „Übersicht“ und „Ordner“ entfällt. Ein Klick zeigt die Vorschau, ein Doppelklick öffnet den Editor.
- **Inbox:** „Sprachnotizen und Transkripte“ zeigt die letzten Transkripte als Verweis auf ihren Ort.
- **Behoben:** Projektplan und Kontaktnotizen, die work/place aus der Datenbank schreibt, lassen sich nicht mehr verschieben oder durch die KI ändern. Vorher konnte so eine zweite Fassung entstehen.

## Neu in 2.19.0

Die Handy-App sagt bei jedem Vorschlag, worum es geht, und zeigt News und Events aus dem Horizont.

- **Vorschläge am Handy:** Statt „Ja“ und „Nein“ steht dort die Art des Vorschlags und was ein Tipp auslöst, zum Beispiel „Als Quelle aufnehmen“. Ein Tipp auf die Karte öffnet die Einzelheiten.
- **Kleines Menü:** Hinter den drei Punkten speicherst du einen Vorschlag als Aufgabe oder verwirfst ihn.
- **Horizont am Handy:** Der neue Bereich zeigt die News der letzten 14 Tage und die Events der nächsten zwei Monate. Jede Meldung lässt sich lesen, als Aufgabe speichern oder in der Inbox merken.
- **Einmal nötig:** Erstelle nach dem Update unter Einstellungen › Handy das Webspace-Paket neu und lade es hoch. Dein Handy bleibt gekoppelt.
- **Kein Code mehr nach kurzer Pause:** Konnte das iPhone seinen Speicher beim Öffnen kurz nicht lesen, verlangte die Handy-App einen neuen Code vom PC, obwohl die Kopplung noch da war. Jetzt sieht sie beim Entsperren noch einmal nach.
- **Ältere Kopplungen sichern sich selbst:** Kopplungen ohne Tresor bekommen ihn beim Entsperren, ohne neu zu koppeln. Einstellungen › Handy zeigt, ob das noch aussteht.
- **QR-Code bei gekoppeltem Handy:** Die Handy-App bietet jetzt an, die Kopplung zu erneuern. Vorher überging sie den Code.

## Neu in 2.18.0

Erklär der KI mit ein paar Sätzen, worum es in einem Termin geht. Danach entstehen Briefing, Präsentation oder Textdokument in der passenden Vorlage.

- **Termin vorbereiten:** „Vorbereitung erstellen“ öffnet das Fenster „Dokument erstellen“, ergänzt um Termin, Projekt und Briefing. Du sprichst ein, worum es geht. work/place erkennt Format, Projekt, Vorlage, Umfang und Speicherort, du kannst alles ändern.
- **Dein Text bleibt am Termin:** Er steht dort als Hinweis und fließt auch in spätere Fassungen ein.
- **Vorlagen hochladen:** Den Knopf „+ Vorlage“ gibt es jetzt beim Kunden, bei der Organisation, im Projekt unter Dokumente und beim Erstellen eines Dokuments. Alle Knöpfe legen in denselben Ordner der Organisation.
- **Ordner „Vorlagen“ im Projekt:** Unter Dokumente siehst du die Vorlagen des Kunden. Es sind dieselben Dateien wie beim Kunden, keine Kopien.
- **Dokument erstellen:** Wählst du einen Kunden, zeigt die Seite seine Vorlagen und den Ordner dazu. Fehlt eine, lädst du sie dort hoch. Jeder Kundenordner bekommt dafür einen festen Ordner „Vorlagen“.
- **Behoben:** Vorlagen eines Kunden wurden nicht gefunden, wenn sein Ordner anders hieß als die Organisation. „Vorbereitung erstellen“ tat bei Terminen, die mehr als zwei Wochen entfernt sind, nichts.

## Neu in 2.17.0

work/place gleicht dein Adressbuch in der Nextcloud ab und schlägt neue und geänderte Kontakte vor.

- **Einmal verbinden:** Unter Kontakte › Importieren trägst du die Adresse deiner Nextcloud ein und bestätigst den Zugriff im Browser. Danach liest work/place stündlich nach.
- **Du entscheidest:** Neues und Geändertes erscheint als Vorschlag, auch oben rechts unter „Braucht dich“. Gespeichert wird nur, was du auswählst.
- **Nur lesen:** In deinem Adressbuch ändert work/place nichts. Privatanschrift, Geburtstag, Notizen und Fotos übernimmt es nicht.
- **Sicher abgelegt:** Das App-Passwort liegt im Schlüsselspeicher von Windows oder macOS. „Trennen“ löscht es dort und in der Nextcloud.
- **iPhone:** Trägst du die Nextcloud auf dem iPhone als Account für Kontakte ein, kommen neue Kontakte von dort dazu. Die Schritte stehen auf der Seite.

## Neu in 2.16.3

Eine Korrektur für Gespräche ohne KI.

- **Gespräche ohne KI:** Hält ein anderes Programm eine Notiz gerade fest, bekommt die KI sie nicht. Vorher konnte die Sperre in diesem Moment ausfallen.

## Neu in 2.16.2

Ein Fenster für jedes Dokument, ein klarer Speicherort und alle Ordner im Editor.

- **Dokument erstellen, überall gleich:** Aus Projekt, Aufgabe, Editor und Gespräch öffnet sich dasselbe Fenster, mit Einsprechen, Format, Umfang, Vorlage und Wissen.
- **Speichern in:** work/place schlägt den Ordner vor und sagt, warum. Mit „Anderer Ort …“ wählst du jeden anderen Ordner im Vault.
- **Alle Ordner im Editor:** Links wechselst du zwischen dem Projekt und dem ganzen Vault. Dateien verschiebst du mit „Verschieben …“ oder durch Ziehen.
- **Ort für Gespräche:** Gehört ein Gespräch noch zu keinem Projekt, schlägt die KI nach dem Inhalt einen Ort vor. Verschoben wird erst, wenn du zustimmst.
- **Eine Datei, ein Ort:** Jede Datei liegt genau einmal. Die Daily Note bekommt einen Verweis auf jedes Gespräch, jede Übersetzung und jedes erstellte Dokument, und der Verweis zieht beim Verschieben mit.
- **Schutz für Gespräche ohne KI:** Die Sperre gilt jetzt in jedem Ordner, auch nach dem Verschieben.
- **Papierkorb:** Dateien mit sehr langem Pfad kommen jetzt zuverlässig in den Papierkorb. Vorher konnten dort leere Einträge entstehen.

## Neu in 2.16.1

Gespräche aufnehmen nach der ersten Probe überarbeitet: Die App bleibt bedienbar, Stimmen lassen sich anhören, und du siehst, wo das Gespräch liegt.

- **Kein Stillstand mehr:** Die Sprechertrennung rechnet jetzt neben der App. Vorher ließ sich work/place währenddessen nicht bedienen, bei langen Gesprächen eine Minute oder länger.
- **Stimmen anhören:** Der Knopf am Sprecher spielt einen Beitrag dieser Stimme und hört danach auf. Für bis zu zwölf Stimmen gibt es eigene Farben.
- **Gespeichert, und wo:** Oben im Gespräch stehen Ordner und Projekt. Wählst du ein anderes Projekt, zieht die Notiz mit den offenen Vorschlägen dorthin um.
- **Vorschläge erklärt:** Rechts steht, woher sie kommen und was beim Übernehmen daraus wird. Bekommt ein Sprecher seinen Namen, steht er auch in Zusammenfassung und Vorschlägen.
- **Oben rechts:** „Einsprechen“ und „Gespräch aufnehmen“ stehen immer dort, auch auf „Heute“. Ein Gespräch mit mehreren zeigt überall dasselbe Zeichen mit mindestens zwei Personen.
- **Zurück, auch mehrere Schritte:** Im Editor zeigt „Zurück“ alle früheren Stände einer Datei, ob du sie geändert hast oder die KI. Du liest einen Stand und stellst ihn wieder her, der jetzige bleibt erhalten.
- **Übersetzung daneben:** „Übersetze ins Englische“ legt eine eigene Datei an. Der deutsche Text bleibt, wie er ist.
- **Ort im Editor:** Links steht, in welchem Ordner die Datei liegt, und darunter alles, was dazugehört, auch ohne Projekt. „Alle Gespräche“ unter „Daily Notes“ listet jedes Gespräch.
- **Präsentation mit Vorlage:** Vor dem Erstellen wählst du die Vorlage. Solange die Datei entsteht, steht das links im Editor, danach der richtige Ort.
- **Lücken finden:** Die KI prüft bei Notizen nur noch den Inhalt, keine Eigenschaften, Tags oder Ordner.

## Neu in 2.16.0

Besprechungen aufnehmen, mitschreiben lassen und gemeinsam mit der KI auswerten, in der Daily Note, am Termin und im Projekt.

- **Gespräch aufnehmen:** Der Knopf steht bei den Daily Notes, am Termin auf „Heute“, im Projekt und im Editor. Vor jeder Aufnahme bestätigst du, dass alle Beteiligten einverstanden sind.
- **Wer hat was gesagt:** Das Transkript entsteht auf deinem Rechner und trennt die Stimmen, auch bei mehr als zwei Personen. Namen trägst du ein oder sprichst sie ein.
- **Zusammenfassung:** kurz, mittel oder ausführlich, bei jedem Gespräch umschaltbar.
- **Vorschläge:** Die KI schlägt Aufgaben, Termine und Notizen vor. Du änderst, übernimmst oder lehnst ab, vorher wird nichts davon gespeichert.
- **Ton und Datenschutz:** Der Ton bleibt auf deinem Rechner und wird nach einer Woche gelöscht. Die Frist stellst du unter Einstellungen › KI & Aufnahme ein. Auf Wunsch bleibt ein Gespräch ganz ohne KI.
- **Einmal mit Internet:** Beim ersten Gespräch lädt work/place rund 60 MB für die Trennung der Stimmen.

## Neu in 2.15.0

Kontakte aus dem Adressbuch von iPhone oder Outlook kommen jetzt über eine Datei in work/place.

- **Importieren:** Der neue Knopf steht unter Kontakte bei „Personen“ und „Organisationen“. Er liest vCard-Dateien (.vcf) vom iPhone und CSV-Dateien aus Outlook. Wie du die Datei bekommst, steht auf der Seite.
- **Keine Doppelten:** work/place erkennt vorhandene Kontakte und zeigt nur, was neu ist oder abweicht. Bei ähnlichen Namen fragt es nach.
- **Du entscheidest:** Gespeichert wird nur, was ausgewählt ist. Personen ohne Organisation sind nie vorausgewählt, weil dort oft private Kontakte stehen.
- **Mit einem Klick zurück:** „Import zurücknehmen“ macht die ganze Übernahme rückgängig.
- **Behoben:** „Rückgängig“ konnte in seltenen Fällen Aufwand doppelt zählen, wenn ein Arbeitspaket danach Unterpakete bekommen hatte.

## Neu in 2.14.0

Kalender rechnen Serientermine und fremde Zeitzonen jetzt richtig, und die Inbox liest gespeicherte Mails.

- **Serientermine:** „Letzter Werktag im Monat“, „letzter Tag im Monat“ und „jeden Werktag“ stehen jetzt an den richtigen Tagen. Bisher fehlten solche Termine oder erschienen mehrfach.
- **Abgesagte Einzeltermine:** Ist nur ein einzelner Termin einer Serie abgesagt, verschwindet er auch in work/place.
- **Zeitzonen:** Einladungen aus anderen Ländern stehen zur richtigen deutschen Uhrzeit im Kalender. Das gilt für Kalender-Abos und exportierte Kalenderdateien.
- **Veranstaltungen:** Wiederkehrende Veranstaltungen aus Event-Kalendern stehen mit ihrem nächsten Termin in der Liste.
- **Mails in der Inbox:** work/place liest gespeicherte Mails mit den Endungen .eml und .msg: Betreff, Absender, Empfänger, Datum und Text. Von Anhängen kennt die KI nur die Namen.
- **Einmal mit Internet aktualisieren:** Diese Version lädt drei kleine Bausteine nach. Fehlt danach einer, sagt work/place es im Kalender oder an der Datei.

## Neu in 2.13.0

Projekte und Board zeigen jetzt immer denselben Bestand, und alles, was du einsprechen kannst, lässt sich auch eintippen.

- **Arbeitspakete im Board:** Ein Arbeitspaket ohne offene Aufgabe steht jetzt auch im Board unter „Tag“ und bei Fälligkeit auf „Heute“. Änderungen im Projekt sind dort sofort zu sehen und umgekehrt.
- **Aufgabe oder Arbeitspaket:** In der Spalte „Offen“ wählst du beim Anlegen, was es werden soll.
- **Eintippen:** Neben „Einsprechen“ steht im Projekt jetzt „Eintippen“, mit passenden Feldern für jede Seite.
- **Löschen:** Unter „Ausgewählt“ löscht der Papierkorb eine Aufgabe, eine Zusage oder ein Arbeitspaket. „Rückgängig“ holt sie zurück.
- **Messwerte vorschlagen:** In der Evaluation leitet die KI aus Auftrag, Zielsetzung und Arbeitspaketen Ziele, Messgrößen und genannte Werte ab. Du übernimmst, änderst oder verwirfst jeden Vorschlag.
- **Logbuch:** Der Reiter steht jetzt ganz rechts, hinter „Dokumente“.
- **Fokus auf „Heute“:** Unter dem Datum steht in einer Zeile, worauf es heute ankommt.
- **Weiterarbeiten:** Die Einträge im Fenster über der Verlaufsleiste lassen sich jetzt direkt anklicken und öffnen.
- **Aufstieg:** In der Zeitreise läuft der Aufstieg gleichmäßig, und das Tempo lässt sich einstellen.

## Neu in 2.12.0

Notizen ändern keine Daten mehr. Was in work/place steht, änderst nur du in work/place.

- **Feste Daten:** Änderst du außerhalb von work/place einen Namen, ein Datum, einen Kunden oder eine Aufgabe, bleibt in work/place alles gleich. Auch ein umbenannter oder gelöschter Ordner ändert kein Projekt mehr.
- **Vorschläge aus Notizen:** Steht in einer Notiz eine neue Aufgabe oder bemerkt die KI dort einen neuen Stand, siehst du das unter „Braucht dich“. Du übernimmst es oder lehnst es ab.
- **Eingaben gelten direkt:** Was du einsprichst, in work/place schreibst oder als Datei in die Inbox legst, wird weiter ohne Nachfrage übernommen.

## Neu in 2.11.0

Die KI hält beim Füllen aus Notizen jetzt auseinander, was fertig ist und was noch offen ist.

- **Fertige Pakete:** Was laut deinen Notizen schon fertig ist, schlägt die KI als erledigtes Paket vor. Beendete Stränge legt sie nicht mehr neu an.
- **Offene Fragen nur einmal:** Steht etwas schon als Aufgabe im Projekt, kommt es nicht zusätzlich als offene Frage ins Logbuch.
- **Ehrenamt:** Auch ohne Auftrag schlägt die KI Pakete vor, wenn deine Rolle in den Notizen beschrieben ist.
- **Textdateien:** Dateien mit der Endung .txt zeigt work/place an, bietet aber kein Bearbeiten mehr an. Bisher ließ sich der geänderte Text nicht speichern.

## Neu in 2.10.0

Vorhandene Notizen kommen jetzt über einen Assistenten in die Datenbank, mit Quelle, Rückfragen und deiner Zustimmung.

- **Vorhandene Notizen übernehmen:** Der Assistent liest einen bestehenden Notizordner einmal und schlägt Organisationen, Projekte und Personen vor. Zu jedem Vorschlag steht die Notiz, aus der er stammt.
- **Unklares wird gefragt:** Fehlt ein Kunde oder ein Status oder klingen zwei Namen gleich, fragt work/place nach. Den Namen kannst du einsprechen. Übernommen wird nur, was du bestätigst.
- **Sicherung zuerst:** Vor jeder Übernahme entsteht eine Sicherung aller Notizen und der Datenbank. Ein Bericht im Ordner „System“ nennt danach jeden Eintrag mit Quelle.
- **Beliebig oft wiederholbar:** Vorhandene Einträge werden erkannt und entstehen kein zweites Mal. Leere Felder werden als Ergänzung vorgeschlagen, Abgelehntes bleibt abgelehnt.
- **Zu finden** im Einrichtungsassistenten unter „Vorhandene Notizen“ und unter Einstellungen › Datenbank › Übernahme.

## Neu in 2.9.1

Auf „Heute“ ist der Knopf zum Einsprechen jetzt immer zu sehen.

- **Einsprechen auf „Heute“:** Passt „Heute einsprechen“ nicht ins Fenster, steht der Knopf „Einsprechen“ auch dort oben. In hohen Fenstern bleibt die Seite wie bisher.
- **Daran hast du noch nicht gedacht:** Der Hinweis des Tages steht auf „Heute“ wieder rechts oben über den Aufgaben. Unter den Aufgaben war er meist nicht zu sehen.
- **Rechnungsentwürfe:** Ein Entwurf lässt sich auch dann öffnen, wenn der Preis eines Pakets danach so klein wird, dass für den Anteil kein Betrag bleibt.

## Neu in 2.9.0

„Heute“ zeigt jetzt Ausschnitte aus allen Seiten und erledigt Kleines sofort. Alle Aufgaben haben mit „Board“ eine eigene Seite.

- **Heute neu aufgeteilt:** Links der Kalender mit der Uhrzeit, in der Mitte „Ausgewählt“, rechts die Aufgaben für heute. Darunter stehen die letzten Daily Notes sowie die neuesten News und nächsten Events.
- **Ausgewählt für alles:** Ein Klick auf einen Termin, eine Aufgabe, eine Daily Note, eine Meldung, eine Veranstaltung oder den Hinweis zeigt Einzelheiten und passende Knöpfe. Einsprechen steht immer vorn.
- **Nachtrag einsprechen:** Wähle einen vergangenen Tag und sprich nach, was gefehlt hat. Der Text kommt in die Daily Note dieses Tages.
- **Board als eigene Seite:** „Board“ steht im Menü unter „Kalender“, mit den Ansichten Kanban, Nach Datum, Nach Kunden und Nach Projekten. Rechts steht die ausgewählte Aufgabe mit allen Schritten.
- **Listen zum Aufklappen:** Die Ansichten nach Datum, Kunden und Projekten sind Listen mit Abschnitten. Du sortierst über die Spaltenköpfe, filterst mit einem Klick und siehst je Abschnitt, was überfällig ist.
- **Menü:** „Kalender“ steht jetzt unter „Tag“. Dadurch verschieben sich die Kürzel: Alt+2 öffnet den Kalender, Alt+3 das Board, Alt+4 die Inbox.

## Neu in 2.8.0

Die KI überträgt, was schon in deinen Notizen und Dokumenten steht, in die Felder der Projekte.

- **Aus Notizen und Dokumenten füllen:** Die KI liest Projektnotiz, Gespräche, Tagesnotizen und Unterlagen eines Projekts und schlägt Vertragsdaten, Stränge, Pakete, Aufgaben, Meilensteine, Beteiligte, Entscheidungen und den Stand vor. Übernommen wird nur, was du bestätigst.
- **Alle laufenden Projekte auf einmal:** „Alle Projekte“ nennt, welche laufenden Projekte noch keinen Plan haben. Ein Klick bereitet sie nacheinander vor, danach stehen dort die Projekte mit wartenden Vorschlägen.
- **Vorschläge nach Art:** Viele Vorschläge stehen gruppiert und lassen sich je Art übernehmen, jeder mit seiner Quelle. Was du einmal verworfen hast, schlägt die KI beim nächsten Füllen nicht noch einmal vor.
- **Aufgaben bleiben einmalig:** Eine Aufgabe, die es schon gibt, kommt mit ihrer Nummer in das passende Paket und wird nicht noch einmal angelegt. Macht sie jemand anderes, steht die Person gleich dabei.
- **Aufgaben ohne Paket:** „Aufgaben aus Notizen holen“ geht jetzt auch, bevor es Arbeitspakete gibt. Das Board zeigt dann gleich die Aufgaben.

## Neu in 2.7.0

Aufgaben, Zusagen, Termine, Veranstaltungen und Beiträge stehen jetzt in der Datenbank, jede Angabe an einem Ort. Beim ersten Start stellt work/place deine Daten einmal um und legt vorher eine vollständige Kopie ab.

- **Umstellung beim ersten Start:** Die Datenbank von vorher bleibt als „kern vor 2.7.0.db“ im Ordner System. Stimmen die Zahlen nach der Umstellung nicht mit denen davor überein, bleibt alles, wie es war, und work/place sagt es dir.
- **Alle Geräte aktualisieren:** Eine ältere Version kann die neue Datenbank nicht öffnen. Aktualisiere work/place auf jedem Rechner, der denselben Notizordner nutzt.
- **Zusagen sind Aufgaben:** Eine Zusage ist eine Aufgabe mit Personen. „Macht“ nennt, wer sie erledigt, „Bekommt“, wem sie zugesagt ist. Damit steht sie nur noch einmal in deinen Listen. „Zusagen.md“ bleibt zum Nachlesen und wird aus der Datenbank geschrieben.
- **Abhaken in work/place:** Es gilt der Stand in work/place, der Haken in der Notiz wird mitgeschrieben. Hakst du eine Aufgabe in der Notiz selbst ab, steht das als Hinweis unter „Braucht dich“ und du übernimmst es mit einem Klick.
- **Aufgaben ordnen:** Ein neues Fenster schlägt für Aufgaben ohne Projekt das passende Projekt vor und zeigt Aufgaben, die vielleicht doppelt sind. Du bestätigst, änderst oder lehnst ab.
- **Veranstaltungen und Beiträge:** Eigene Veranstaltungen trägst du unter Horizont › Events ein und änderst sie dort. Beiträge und Ideen für Social Media stehen ebenfalls in der Datenbank.
- **Logbuch und Verträge:** Maßnahmen aus dem Logbuch und Pflichten aus Verträgen sind jetzt Aufgaben und erscheinen in allen Aufgabenlisten.

## Neu in 2.6.0

Projekte und Kontakte sind in der Datenbank neu geordnet: Jede Angabe steht nur noch an einem Ort. Beim ersten Start stellt work/place deine Daten einmal um und legt vorher eine vollständige Kopie ab.

- **Umstellung beim ersten Start:** Die Datenbank von vorher bleibt als „kern vor 2.6.0.db“ im Ordner System. Stimmen die Zahlen nach der Umstellung nicht mit denen davor überein, bleibt alles, wie es war, und work/place sagt es dir. Doppelte Angaben werden zusammengeführt, unklare Werte stehen unter Einstellungen › Datenbank.
- **Alle Geräte aktualisieren:** Eine ältere Version öffnet die neue Datenbank nicht. Nutzt du denselben Notizordner auf mehreren Rechnern, aktualisiere work/place auf allen.
- **Was jetzt gilt:** Entscheidungen, Rahmen und offene Fragen stehen im Logbuch und erscheinen von dort im Überblick. Im Logbuch gibt es dafür die Art „Rahmen“ und das Feld „Gilt bis“.
- **Frühere Arbeitgeber:** Wechselt eine Person die Organisation, bleibt die alte auf der Karte unter „Früher“ mit dem Zeitraum stehen.
- **Daten einer Person löschen:** „Daten endgültig löschen …“ entfernt Name und Kontaktdaten aus der Datenbank und nennt die Notizen, in denen der Name noch steht.
- **Projekte mit Stunden oder Rechnungen bleiben erhalten:** Sie lassen sich nicht löschen. Mit dem Status „Abgeschlossen“ verschwinden sie aus den laufenden Projekten.
- **Ziel, Stand und Projektkopf nur in work/place ändern:** Die Notiz zeigt sie weiter an. Änderst du sie dort von Hand, gilt der Wert aus work/place, deine Version liegt im Papierkorb. Institutionen.md wird mit Datenbank nicht mehr gelesen.
- **Neuer Status aus Diktat und Sprachnotiz:** Nennst du beim Einsprechen einen neuen Status, Stand oder Beteiligte, steht das in der Daily Note unter „Unklar (bitte prüfen)“, damit du es in work/place einträgst. Das gilt auch für eigene Aufträge im Datenordner.
- **Entfallen:** Die Kurzfassung einer Änderung als Word und die Felder für zusätzliche Tage und Preis im Logbuch. Dafür gibt es den Änderungsantrag.
- **Besser lesbar:** Schwache Kontraste in mehreren Design-Sets und im Spickzettel sind behoben, dazu fehlende englische Texte.

## Neu in 2.5.2

„Heute“ zeigt deine Aufgaben nur noch einmal, und das kleine Menü zeigt denselben Bestand als Board, nach Datum, nach Kunden und nach Projekten.

- **Eine Aufgabenliste:** Der Fokus-Satz oben und die Liste „Zu tun heute“ sind zu einer Liste zusammengefasst: Heute, Diese Woche und „Du wartest auf“. Ein Klick auf eine Aufgabe zeigt sie unter „Ausgewählt“ mit allen Aktionen. Ein eigener Fokus-Satz und die Filter „Mit Frist“ und „Kurz“ entfallen.
- **Ansichten im kleinen Menü:** Heute, Board, Nach Datum, Nach Kunden, Nach Projekten. Alle Ansichten lesen dieselben Aufgaben. Was du in einer abhakst, ist in allen erledigt.
- **Pipeline bei den Projekten:** Ideen, Gespräche und Angebote stehen jetzt unter Projekte › Pipeline. „Beauftragt“ fragt dort vor dem Umwandeln nach.
- **Zusammengepackte Aufgaben aufteilen:** Stehen mehrere Aufgaben in einer Zeile, erscheint „Aufteilen“. work/place schlägt die Teile vor, du änderst sie bei Bedarf, auch per Sprache. Person, Frist und Quelle bleiben bei jeder Aufgabe. „Rückgängig“ stellt die Zeile wieder her.
- **Eine Aufgabe je Zeile:** Die KI schreibt aus Diktaten, Sprachnotizen, dem Brain Dump und für die Liste der Zusagen nur noch eine Aufgabe je Zeile. Vorhandene Einträge bleiben, wie sie sind, bis du sie selbst aufteilst. Das gilt auch für eigene Aufträge im Datenordner.
- **Zusage ändern:** Wer den Text einer Zusage ändert, behält Person, „seit“ und Quelle in der Zeile. Vorher gingen sie dabei verloren.

## Neu in 2.5.1

Zwei kleine Verbesserungen an der Projektseite.

- **Favoriten und Projekt getrennt:** Die Projektwahl mit den Favoriten steht in einer eigenen Leiste, darunter folgt das geöffnete Projekt.
- **Hinweistexte in einer Zeile:** Kurze Erklärungen über den Seiten, zum Beispiel bei „Stränge“, nutzen die ganze Breite und brechen seltener um.

## Neu in 2.5.0

Die Projektseite ist neu geordnet: Alle Projekte sind sichtbar, jede Seite hat ihre Knöpfe zum Einsprechen und für die KI, und das Logbuch schreibt mit.

- **Favoritenreihe und „Alle Projekte“:** Oben auf jeder Projektseite stehen deine Favoriten mit Namen, ein Klick wechselt das Projekt. „Alle Projekte“ öffnet eine Übersicht mit Status, offenen Aufgaben und nächstem Termin, geordnet nach Kunde, Status, Favoriten oder zuletzt geöffnet.
- **Neun Seiten im Projekt:** Überblick, Auftrag, Board, Zeitplan, Notizen, Logbuch, Abrechnung, Evaluation und Dokumente. Konzept, Angebot, Vertrag und Team stehen zusammen unter „Auftrag“, die Ansichten Linienplan, Matrix, Netzwerk und Relief unter „Zeitplan“.
- **Status als Auswahlfeld:** Er steht neben den „Eckdaten“. Die Statusleiste und ihre Einstellung entfallen.
- **Überblick mit Stand:** „Wo stehen wir?“, „Braucht dich“, „Zuletzt geschehen“ und „Menschen“ auf einer Seite. Die eigene Seite „Stand“ entfällt.
- **Notizen:** Gespräche, Daily Notes und Projektnotizen zu einem Projekt an einem Ort, mit Filter und Suche. Die Dateien bleiben, wo sie sind.
- **Logbuch als Verlauf:** Änderungen am Projekt stehen mit altem und neuem Wert dabei, gekennzeichnet mit „automatisch“. Ab dieser Version gehören auch angelegte, geänderte und erledigte Aufgaben dazu.
- **Einsprechen überall gleich:** Links steht immer der rote Knopf mit Mikrofon, die zweite Zeile nennt das Ziel.
- **KI auf jeder Seite:** Zum Beispiel „Pakete vorschlagen“, „Lücken suchen“, „Engpässe suchen“, „Aufgaben herausziehen“, „Zeitraum zusammenfassen“ und „Stunden aus dem Kalender vorschlagen“. Übernommen wird nur, was du bestätigst.
- **Auswahlfelder behalten deine Wahl:** Im Team blieb „Vorschlag“ stehen, auch wenn du ihn gewählt hattest. Das ist behoben, auch halb ausgefüllte Zeilen bleiben beim Aktualisieren stehen.
- **Kopfzeile:** „Projekte“ steht wieder groß mit Symbol oben, das Fragezeichen auf allen Seiten ganz rechts.
- **Rechnungen und Festpreis:** Eine Leistung lässt sich nicht mehr zweimal abrechnen, auch wenn du zwischen Teilzahlungen und Arbeitspaketen wechselst. „PDF“, „E-Rechnung (XML)“ und Dateien unter Controlling › Dokumente öffnen sich wieder.
- **Rückgängig nimmt nur deine letzte Änderung zurück:** Vorher konnte der Knopf eine ältere, fremde Änderung treffen.
- **Präsentation der Ansichten:** Namen von Personen außerhalb des Projektteams und nicht freigegebene Entscheidungen erscheinen dort nicht mehr.
- **Notizen gehen nicht verloren:** Eingesprochenes landet immer beim gewählten Termin, auch bei zwei Terminen im selben Projekt. „Verweis“ im Editor behält deinen Text, und Dialoge behalten ihre Eingaben, wenn das Speichern scheitert.
- **Löschen mit Rücksicht:** Personen und Organisationen mit gebuchten Stunden, Aufträgen oder Rechnungen lassen sich nicht mehr löschen. work/place nennt den Grund.
- **Viele Kontakte:** Auch mit 1.500 Kontakten bleiben die Seiten nach einer Änderung schnell.
- **Handy-App:** Nachrichten ohne Netz kommen vollständig und nur einmal an, angefangener Text bleibt nach dem Sperren stehen. Dafür das Webspace-Paket unter Einstellungen einmal neu erstellen und hochladen. Die Kopplung bleibt bestehen.
- **Englische Oberfläche:** Rund 300 fehlende Übersetzungen sind ergänzt.

## Neu in 2.4.1

Nach einem Update siehst du beim nächsten Start auf einen Blick, was sich geändert hat.

- **Fenster mit den Neuerungen:** Es öffnet sich einmal, wenn eine neue Version zum ersten Mal startet, auch beim Start mit Windows oder macOS. Bis du es schließt, erscheint es bei jedem Start.
- **Übersprungene Versionen:** Hast du mehrere Versionen auf einmal eingespielt, stehen die früheren darunter zum Aufklappen.
- **Später nachlesen:** Einstellungen › Über & Update › „Neuerungen ansehen“ zeigt die letzten zehn Versionen.

## Neu in 2.4.0

Ein Projekt läuft jetzt in einer Reihenfolge von der ersten Idee bis zum Abschluss. Angebote, Umsatz und Rechnungen aller Projekte stehen an einem Ort, dem Controlling.

- **Neue Reiter im Projekt:** Überblick, Konzept, Angebot, Auftrag, Management, Abrechnung, Evaluation und Dokumente. Umfang, Ziele und Team stehen unter „Konzept“, Arbeitspakete und Kalkulation unter „Angebot“, Stunden und Rechnungen unter „Abrechnung“. Interne Projekte zeigen „Angebot“ und „Auftrag“ nicht.
- **Ein Status:** Idee, Gespräch, Angebot, Beauftragt, In Arbeit, Abgenommen, Abgeschlossen. Er rückt von selbst vor, wenn du ein Angebot verschickst, eine Zusage einträgst oder die erste Stunde buchst. „Pausiert“ ist ein Schalter daneben. Die Statusleiste lässt sich unter Einstellungen › Darstellung ausschalten.
- **Zwischenrechnung und Schlussrechnung:** Zwischenrechnungen entstehen aus Arbeitspaketen, auch anteilig, oder aus gebuchten Stunden. Die Schlussrechnung führt die ganze Leistung auf und zieht jede erhaltene Zahlung einzeln ab. Was aus einer Zwischenrechnung noch offen ist, geht in die Schlussrechnung ein.
- **Vereinbart bleibt vereinbart:** Nach der Zusage ändern sich Umfang, Preis und Sätze nur noch über „Änderungen“. Das gilt auch für bestehende Projekte mit angenommenem Angebot.
- **Controlling statt „Aufträge“:** Offene Angebote, Auftragsbestand, noch nicht abgerechnete Leistung, Umsatz, offene Rechnungen, erwartete Zahlungen und Auslastung. Ein Klick auf eine Zahl zeigt, woraus sie besteht.
- **Dokumente nach Jahr und Kunde:** Alle Angebote und Rechnungen unter Controlling › Dokumente, ohne Kopien. Nachweise, AGB, Angebotsvorlagen und Rechnungsvorlagen bekommen auf deinen Klick einen eigenen Ordner „Controlling“ mit Unterordnern.
- **Einstellungen › Controlling:** Sätze und Rollen, Rundung, Gültigkeit von Angeboten, Vertragsart, Zahlungsziel, Textbausteine, Berichte und Dashboard. Sie sind Startwerte für neue Projekte, laufende Verträge ändern sich nicht. Deine Angaben für Rechnungen stehen jetzt hier.
- **Zwischenbericht und Abschlussbericht** stehen unter „Evaluation“.
- **Jede Angabe nur einmal:** work/place speichert jede Angabe an genau einer Stelle, alle Seiten und Dokumente lesen von dort. Doppelte Felder aus früheren Versionen sind zusammengeführt. Passten zwei Angaben nicht zusammen, fragt Einstellungen › Datenbank › Prüfung, welche gilt.
- **„Version“ statt „Fassung“** heißt es jetzt überall.
- **Sicherung vor der Umstellung:** Beim ersten Start legt work/place eine Kopie der Datenbank ab (`System/kern vor 2.4.0.db`).
- **Zurück auf 2.3.0:** work/place beenden und `Installieren.cmd` (macOS: `Installieren (Mac).command`) aus dem Paket von 2.3.0 starten, Deinstallieren ist nicht nötig. Deine Daten bleiben. 2.3.0 kennt keine Schlussrechnung: Sie erscheint dort mit der vollen Summe, und die Prüfung kann eine Abweichung melden. Soll alles auf den Stand davor, zusätzlich im Ordner `System` die Dateien `kern.db`, `kern.db-wal` und `kern.db-shm` beiseitelegen und `kern vor 2.4.0.db` in `kern.db` umbenennen.
- **Noch nicht enthalten:** Gantt und Netzplan folgen in der nächsten größeren Version.

## Neu in 2.3.0

Stunden buchen, Änderungen vereinbaren und Rechnungen stellen: Alles geht von denselben Arbeitspaketen aus wie Planung, Angebot und Board.

- **Reporting:** Stunden auf Arbeitspakete, Unterpakete und eigene Kategorien buchen, eingesprochen oder von Hand, je Auftrag gerundet auf genaue Minuten, Viertelstunden, halbe oder ganze Stunden. Dazu Wochen- und Monatsübersicht und Vorschläge aus dem Kalender. Die Seite hieß bisher „Aufwand“ und steht unter „Management“.
- **Sätze und Abrechnung:** Stunden- und Tagessätze je Auftrag, auf Wunsch je Person oder Kategorie und mit Gültigkeit. Rahmenverträge geben ihre Sätze an die Abrufe weiter.
- **Plan und Ist:** Was vereinbart, geleistet und abgerechnet ist und womit am Ende zu rechnen ist.
- **Änderungsantrag:** Alter und neuer Stand nebeneinander. Erst die eingetragene Zustimmung des Kunden ändert Umfang, Preis, Zeitplan und Team in einem Schritt. Sie lässt sich zurücknehmen, solange nichts darauf abgerechnet ist.
- **Rechnungen:** Aus offenen Stunden, fertigen Paketen oder dem Zahlungsplan, mit fortlaufender Nummer, E-Rechnung (XRechnung), Leistungsnachweis, Zahlungseingang und Storno. Die laufende Nummer beginnt dort, wo deine bisherigen Rechnungen aufhören.
- **Nachweise:** Bescheinigungen, Erklärungen, Bürgschaften und Versicherungen mit Gültigkeit, für mehrere Aufträge verwendbar.
- **Vor der ersten Rechnung:** Einstellungen › Rechnungen ausfüllen. Die Angaben bleiben in der `config.json` auf deinem Rechner. Eine gestellte Rechnung enthält eine Kopie davon, in der Datenbank und in ihren Dateien.
- **Sicherung vor der Umstellung:** Beim ersten Start legt work/place eine Kopie der Datenbank ab (`System/kern vor 2.3.0.db`).
- **Zurück auf 2.2.0:** work/place beenden und `Installieren.cmd` (macOS: `Installieren (Mac).command`) aus dem Paket von 2.2.0 starten, Deinstallieren ist nicht nötig. Deine Daten bleiben, auch Buchungen und Rechnungen aus 2.3.0. 2.2.0 zeigt Rechnungen und Änderungsanträge nicht an, sie sind nach dem nächsten Update wieder da. Soll alles auf den Stand davor, zusätzlich im Ordner `System` die Dateien `kern.db`, `kern.db-wal` und `kern.db-shm` beiseitelegen und `kern vor 2.3.0.db` in `kern.db` umbenennen. Gestellte Rechnungen stehen dann nur noch in den beiseitegelegten Dateien und im Ordner des Auftrags.
- **Noch nicht enthalten:** Gantt und Netzplan folgen in der nächsten größeren Version. Rechnungen im Format ZUGFeRD und Rechnungen mit Steuerschuld des Empfängers im Ausland gibt es nicht.

## Neu in 2.2.0

Die Projektseite ist neu aufgebaut. Alles zu einem Projekt steht auf einer Seite mit sechs Reitern: Überblick, Dokumente, Planung, Management, Evaluation und Auftrag.

- **Überblick:** Oben die Lage mit Ziel, Stand und den Entscheidungen, die gerade gelten. Darunter alle offenen Punkte, auf Wunsch nach Strängen geordnet. Ein Strang ist ein eigener Faden im Projekt mit deiner Rolle und seinem Fortschritt.
- **Aufträge:** Ein neuer Menüpunkt zeigt alle Aufträge und Angebote mit Schritt, Summe und Fristen. Im Projekt zeigt der Reiter „Auftrag“ die Dateien aus dem Ordner mit den Unterlagen.
- **Board je Projekt:** Arbeitspakete und Aufgaben als Karten in Spalten von „Offen“ bis „Fertig“, mit Kriterien, Zuständigen, Datum und Priorität. Derselbe Stand steht im Plan und als Haken in der Notiz.
- **Team:** Frei zusammenstellbar aus den Kontakten: eigene Leute, Partner und Personen beim Kunden. Bei sehr ähnlichen Namen fragt work/place nach.
- **Offene Punkte:** Die Aufgaben aller Projekte und die Pipeline stehen jetzt auf „Heute“ in eigenen Reitern. Der Menüpunkt „Aufgaben“ entfällt.
- **Prüfung:** Einstellungen › Datenbank › Prüfung findet Verknüpfungen auf Gelöschtes, doppelte Stränge, unpassende Buchungen und Widersprüche im Stand. Die meisten Funde behebt ein Klick.
- **Sicherung vor der Umstellung:** Beim ersten Start legt work/place eine Kopie der Datenbank ab (`System/kern vor 2.2.0.db`). Vorhandene Pläne, Angebote, Buchungen und Dateien bleiben erhalten. Version 2.1.20 kann die umgestellte Datenbank weiter lesen.
- **Zurück auf 2.1.20:** work/place beenden und `Installieren.cmd` (macOS: `Installieren (Mac).command`) aus dem Paket von 2.1.20 starten, Deinstallieren ist nicht nötig. Deine Daten bleiben, auch was seit der Umstellung dazugekommen ist. Soll alles auf den Stand davor, zusätzlich im Ordner `System` die Dateien `kern.db`, `kern.db-wal` und `kern.db-shm` beiseitelegen und `kern vor 2.2.0.db` in `kern.db` umbenennen.
- **Umbenannt:** Die vier Bilder aus „Projektbild“ stehen jetzt unter „Evaluation“ › „Ansichten“.
- **Noch nicht enthalten:** Buchen in Stunden, Rechnungen, Nachweise, Gantt und Netzplan folgen in späteren Versionen.

## Neu in 2.1.20

„Nach Update suchen“ meldete auf manchen Rechnern „GitHub ist gerade nicht erreichbar“, obwohl das Internet ging. Das ist behoben.

- **Ursache:** Auf frisch eingerichteten Windows-Rechnern fehlt anfangs oft das Zertifikat, mit dem sich GitHub ausweist. Der Browser lässt es von Windows nachladen, work/place konnte das nicht.
- **Jetzt wie im Browser:** work/place prüft sichere Verbindungen mit den Zertifikaten von Windows oder macOS und bringt für den Notfall eine eigene Liste mit. Das gilt für alle Abrufe, also auch für Kalender, News und Events.
- **Genauere Meldungen:** work/place unterscheidet, ob keine Verbindung besteht, das Zertifikat nicht stimmt oder GitHub unerwartet antwortet.
- **Einmal von Hand:** Wo die Suche in 2.1.18 oder 2.1.19 so scheitert, das neue Paket einmal von workplace-app.de laden und `Installieren.cmd` starten. Deinstallieren ist nicht nötig.

## Neu in 2.1.19

In der Zeitreise stellst du bei „Wochen“ und „Meilensteine“ ein, wie schnell der Flug läuft.

- **Tempo:** Der Regler steht neben „Flug abspielen“ und wirkt auch während des Flugs. Die Spanne reicht von 4 Sekunden je Woche zum Mitlesen bis 12 Wochen je Sekunde für den Überblick. Wochen und Meilensteine merken sich je ein eigenes Tempo.
- **Per Sprache:** „langsamer“, „schneller“ oder „normales Tempo“.
- **Weiterfliegen:** Ein angehaltener Flug geht an derselben Stelle weiter. Bisher begann er wieder von vorn.

## Neu in 2.1.18

Updates kommen jetzt ohne Einstellung von GitHub, und work/place sieht selbst nach, ob es eine neue Version gibt.

- **Nach Update suchen:** work/place fragt GitHub nach der neuesten Version, lädt sie, prüft sie auf Vollständigkeit und spielt sie ein. Bisher musste zuerst ein Ordner als Update-Quelle eingetragen sein.
- **Eigener Ordner bleibt möglich:** Er hat Vorrang, wenn dort eine neuere Version liegt. Sonst fragt work/place GitHub, auch wenn es den Ordner nicht mehr gibt.
- **Automatisch nachsehen:** täglich, wöchentlich oder monatlich, einstellbar unter Einstellungen › Über & Update, auch ganz abschaltbar. Ab Werk täglich.
- **Hinweis statt Überraschung:** Eine neue Version steht oben rechts unter „Braucht dich“ und kommt einmal als Mitteilung, nicht während einer Besprechung. Installiert wird erst nach deinem Klick.
- **Datenschutz:** Angaben über dich oder deine Notizen gehen nicht an GitHub, nur die IP-Adresse ist wie bei jedem Abruf sichtbar.
- **Klare Meldung:** Ist GitHub nicht erreichbar oder das Paket beschädigt, sagt work/place das und ändert nichts.
- **Einmal von Hand:** Versionen vor 2.1.18 ohne Update-Quelle kennen den neuen Weg noch nicht. Dort das neue Paket einmal herunterladen, entpacken und „Installieren.cmd“ starten (Mac: „Installieren (Mac).command“). Einstellungen und Daten bleiben.

## Neu in 2.1.17

Das Projektmanagement begleitet ein Projekt jetzt vom Angebot bis zum Abschlussbericht. Gepflegt wird weiter nur eine Liste, die Arbeitspakete.

- **Angebot und Kosten:** Aus Paketen, Tagen, Tagessatz und Sachkosten entsteht das Angebot. work/place nennt vor dem Versand fehlende Angaben und speichert jede Version als Word-Datei, auf Wunsch in deiner Vorlage. Weicht der Plan später vom angenommenen Angebot ab, steht das im Fenster. Das Budget des Kunden ist vom eigenen Honorar getrennt.
- **Aufwand:** Ein gesprochener Satz genügt, um geleistete Tage festzuhalten. Du siehst, was noch nötig ist und ob das Vereinbarte reicht. Der Leistungsnachweis entsteht als Word-Datei.
- **Logbuch:** Risiken, Entscheidungen, Änderungen und offene Fragen stehen an einem Ort. Aus einer Änderung wird ein Änderungsantrag und nach der Bestätigung ein Arbeitspaket. Die KI sucht auf Wunsch nach Lücken im Plan.
- **Evaluation:** Messwerte im Verlauf, eine Auswertung mit vier Fragen, Erfahrungen für das nächste Projekt und ein Abschlussbericht als Word-Datei. Die KI bereitet auf Wunsch einen Entwurf vor.
- **Projektbild:** Ein eigenes Fenster zeigt das Projekt als Linienplan, Matrix, Netzwerk und Relief. In der Präsentation für Kunden und Gremien stehen Rollen statt Namen, Vertrauliches und offene Punkte bleiben draußen, solange du sie nicht freigibst.
- **Schreibtisch:** Die Kachel „Stand“ nennt auch das Angebot und die nächste Entscheidung und öffnet das Projektbild.
- **Honorar bleibt intern:** Tagessatz, Preis und Aufwand stehen nicht im Statusbericht, im Abschlussbericht oder im Projektbild.
- **Behoben:** Personen aus Gesprächsnotizen mit dem Feld „personen“ zählen jetzt in Arbeitsbilanz, Wissensnetz und Radar mit.

Vor der Umstellung legt work/place eine Kopie der Datenbank an.

## Neu in 2.1.16

Jedes Projekt bekommt ein Projektmanagement in einem eigenen Fenster.

- **Ein Plan, drei Wege hinein:** das Projekt einsprechen, eine Unterlage über die Inbox auswerten lassen oder Pakete selbst anlegen. Die KI schlägt Arbeitspakete, Meilensteine und Ziele vor, übernommen wird nach deinem Klick. Eingesprochene Änderungen zeigen den bisherigen Wert daneben.
- **Planung und Stand:** Auftrag, Ziele mit Messwerten, Arbeitspakete, Zeitplan und Team auf der einen Seite, Fortschritt und Abhaken auf der anderen. work/place weist auf Termine hin, die nicht zusammenpassen.
- **Aufgaben mit Unteraufgaben:** Aus Beschreibung und Angebot schlägt die KI auch Aufgaben samt Unteraufgaben vor. Jede Aufgabe steht weiter genau einmal in der Projektnotiz.
- **Mit dem Schreibtisch verbunden:** Die Kachel „Stand“ zeigt Ziel, Kernbotschaft, Fortschritt und nächsten Meilenstein zusammen. Aufgaben, Personen, Termine und das Ziel des Projekts sind an beiden Stellen dieselben. Meilensteine stehen im Verlauf, im Kalender und mit den Paketfristen unter „Als Nächstes“, der Projektstatus zeigt den Fortschritt aller Projekte.
- **Statusbericht mit Kennzahlen:** Statusbericht, andere Dokumente und die Terminvorbereitung lesen Fortschritt, Meilensteine und Messwerte aus dem Plan. Personentage und verfügbare Tage gehen dabei nicht mit.
- **In der Datenbank und als Datei:** Alle Angaben stehen in der Datenbank. Nach jeder Änderung schreibt work/place sie als „Projektplan <Projekt>.md“ in den Projektordner, damit die KI sie lesen kann.
- **Rückgängig:** Jeder Schritt lässt sich zurücknehmen. Vor der Umstellung legt work/place eine Kopie der Datenbank an.
- **Projektweg:** Regenwolken bleiben auf halber Höhe des Berges. Auf dem Gipfel ist die Aussicht einige Sekunden frei, danach öffnet sich das Fernrohr.
- **Projektplan in allen Ansichten:** Meilensteine, Arbeitspakete und erreichte Ziele stehen am Projektweg. Im Fernrohr sind Ziele Inseln, die nächsten Meilensteine Bojen und Arbeitspakete Boote. Zeitreise und Spiel zeigen, was davon geschafft ist.

## Neu in 2.1.15

Zeitreise, Projektweg und Spiel zeigen nur noch Momente, die du auch verstehst.

- **Bessere Auswahl:** Reine Dateinamen, Bruchstücke und Verweise fehlen. Von einem Dokument mit mehreren Versionen steht nur die jüngste da, die Kapitel eines Buches zählen als ein Moment.
- **Warum dieser Moment?** Jeder Moment sagt, warum er ausgewählt ist, und zeigt den Satz aus deiner Notiz. Die KI gibt unklaren Zeilen einen verständlichen Titel. Sie beginnt damit jetzt auch, wenn du die Zeitreise öffnest, höchstens 25 Läufe am Tag.
- **Projektweg in einem Stück:** erst durch die Landschaft, dann auf den Berg. Der Gipfel ist heute, bei kurzen wie bei langen Projekten. Oben zeigt das Fernrohr die Ziele des Projekts als Inseln. Sie kommen aus dem Feld „Ziel“ der Pinnwand oder dem Abschnitt „Ziel“ der Projektnotiz.
- **Meilensteine:** keine Linien mehr unter den Himmelskörpern, die Schrift bleibt bis zum Ende des Flugs lesbar, lange Titel stehen zweizeilig.
- **Immer von vorn:** Beim Wechsel zwischen Wochen, Meilensteinen und Aufstieg beginnt jede Ansicht am Anfang.
- **Spiel:** Momente erscheinen als ganzer Satz mit längerer Lesezeit. Das Fundstück nennt Projekt und Grund der Auswahl.

## Neu in 2.1.13

Die Zeitreise zeigt jetzt, was du geschafft hast.

- **Zwei Ansichten, zwei Zwecke:** „Wochen“ (bisher „Karten“) zeigt, wie jede Woche gelaufen ist. „Meilensteine“ (bisher „Galaxie“) zeigt Erfolge, Gestaltetes, was dich geprägt hat, Tiefpunkte und Besonderes, über alle Projekte. Der Fokus steht links am Rand.
- **Sternkarte als Start:** Dein Jahr liegt als Spirale vor dir, daneben steht die Liste „Das hast du geschafft“. Ein Klick auf einen Meilenstein fliegt hin, „Sternkarte“ führt zurück.
- **Nur, was es im Weltall gibt:** Sonnen für Erfolge, Planeten für Gestaltetes, Kometen für Prägendes, Schwarze Löcher für Tiefpunkte, Mond und Erde für besondere Tage und Urlaub. Jedes Projekt ist ein Sternbild. Die einzige Ausnahme ist die fliegende Untertasse, in der du sitzt.
- **Je Woche, Monat oder Jahr:** Du wählst, wie viel zu sehen ist, und blendest Gruppen aus. „Alle Jahre“ geht über das letzte Jahr hinaus, sobald ältere Notizen da sind.
- **Dein Wort zählt:** An jedem Moment legst du fest, ob er ein Erfolg war, ob du etwas gestaltet hast, ob er dich geprägt hat oder ein Tiefpunkt war.
- **Das Spiel** heißt in der Zeitreise jetzt „Dein Jahr als Spiel“.

## Neu in 2.1.12

News, Veranstaltungen und Region passen jetzt zu jedem Beruf.

- **Ein Satz genügt:** „Ich leite eine Kita in Hannover“ einsprechen oder tippen, und work/place schlägt Arbeitsfelder, Region und Fachquellen vor. Das geschieht auf deinem Rechner, ohne KI.
- **42 Arbeitsfelder** von Kita, Pflege und Werkstatt über Büro und Steuern bis Verwaltung, mehrere sind möglich. Jedes bringt drei oder vier Themen mit Suchbegriffen mit, dazu passende Fachmedien und Verbände.
- **Region per Postleitzahl:** Umkreis von 10 bis 500 Kilometern, mehrere Orte, ganze Bundesländer oder deutschlandweit. Eine Karte zeigt, was dazugehört. Meldungen aus Fachmedien siehst du immer aus ganz Deutschland.
- **Suche in Google News** auf Wunsch: je Arbeitsfeld in deiner Region oder überall, ab Werk aus. Eingeschaltet gehen Suchbegriffe und die größten Orte deiner Region an Google, aber nichts aus deinen Notizen.
- **Ausblenden:** fünf fertige Gruppen, etwa Blaulicht oder Prominente. Gehört eine Gruppe zu deinem Arbeitsfeld, bleiben ihre Meldungen sichtbar.
- **Einstellungen › Quellen: News & Events** hat fünf Reiter: Themen, Region, Quellen und Events, Eigene Suchbegriffe, Ausblenden. Der Einrichtungsassistent zeigt davon eine erste, grobe Auswahl.
- **Neutrale Vorgaben:** Beispiele und Leserrollen sind nicht mehr auf Verwaltung zugeschnitten. Was du schon eingetragen hast, bleibt: Quellen, Suchbegriffe, Regionen und Leserrollen ändert das Update nicht.

## Neu in 2.1.10

Zeitreise, Projektweg und Spiel zeigen jetzt, was dich in deiner Arbeit bewegt hat.

- **24 Bilder für wichtige Momente:** work/place erkennt in deinen Notizen Entscheidungen, Aufträge, Kurswechsel, Workshops, Abschlüsse und mehr. Auf dem Projektweg stehen dafür Dinge am Wanderweg, in der Galaxie Dinge aus der Raumfahrt, auf den Karten schlichte Zeichen. Gezeigt wird nur, was in deinen Notizen vorkommt.
- **Urlaub:** Freie Zeit ab drei Tagen steht als Strand, Skihütte oder Ferienplanet da.
- **Denkanstöße:** Jedes Bild stellt eine Frage. Du hältst Gedanken fest, überträgst eine Lösung in ein anderes Projekt, weckst Zurückgestelltes wieder auf oder siehst dein Projekt durch das „Fernrohr“ mit fremden Augen. „Der andere Weg“ ist ein kurzes Gedankenspiel der KI zu einer Entscheidung.
- **Kundenansicht:** Die Karten zeigen auf Wunsch nur ein Projekt, ohne andere Kunden und ohne heikle Themen.
- **Drei Dinge:** Auf Wunsch siehst du nur die drei wichtigsten Momente.
- **Spiel:** Die Momente stehen am Wegrand, in jedem der neun Design-Sets mit eigenen Bildern. Am Ende jeder Etappe liegt ein Fundstück mit einer Frage.
- **Repariert:** Entscheidungen, die bisher fehlten, erscheinen jetzt. Einträge der Daily Notes finden ihr Projekt auch über Verweise im Text. Bücher zählen als eigene Projekte.
- **KI im Hintergrund:** Unklare Zeilen ordnet die KI ein, jede nur einmal. Bei vielen alten Notizen sind das beim ersten Mal mehrere Läufe. Abschalten kannst du es in der Zeitreise unter „Zeichen erklärt“.

## Neu in 2.1.9

Einrichtung ausgebaut: alle wichtigen Schritte im Assistenten, Hilfe beim Kalender-Link, Installationsfenster für Windows.

- **Assistent:** Er führt jetzt durch Notizordner, Profil mit Bild, KI, Darstellung, Energie & Rhythmus, Kalender, News & Events und Sicherung. Nur der Notizordner ist nötig, alles andere lässt sich überspringen und über die Liste links wieder aufrufen. Schließt du work/place zwischendurch, geht es am selben Schritt weiter.
- **Überblick:** „Was noch geht“ zeigt Vorbereitung, Routinen, Erinnerungen und Spickzettel mit Schaltern. Am Ende steht eine Liste, was eingerichtet ist und was noch offen ist.
- **Kalender-Link finden:** Eine Anleitung mit Schritten für Outlook, Google, Apple und Nextcloud, im Assistenten und unter Einstellungen › Kalender. Wer in Outlook den HTML-Link statt des ICS-Links kopiert oder in Nextcloud den Link zur Ansicht, bekommt ihn im Assistenten von selbst umgewandelt.
- **Neutrales Aussehen:** Neue Installationen beginnen mit dem Design-Set „Klassisch“ statt „Comic“. Wer work/place schon nutzt, behält sein Aussehen.
- **Installationsfenster (Windows):** `Installieren.cmd` öffnet ein Fenster mit Fortschritt statt des schwarzen Textfensters. Fehlt Python, fragt es dort nach. Lässt sich das Fenster nicht öffnen, läuft die Installation wie bisher im Textfenster. Wird die Datei direkt aus der ZIP-Datei gestartet, erklärt ein Hinweis das Entpacken.

## Neu in 2.1.8

Der Fokus oben auf „Heute“ lässt sich direkt bearbeiten.

- **Kleines Menü:** Ein Klick auf einen Eintrag im Fokus öffnet ein Menü. Darin hakst du ab, sprichst eine Notiz ein, änderst die Aufgabe, ordnest den Termin anders zu, erstellst ein Dokument oder springst ins Projekt. Die Seite selbst bleibt so ruhig wie bisher.
- **Falscher Fokus:** „Passt heute nicht“ zeigt den nächsten Vorschlag. „Anderen Fokus wählen“ öffnet ein Fenster, in dem du einen eigenen Fokus einsprichst oder etwas von heute auswählst. „Automatisch wählen“ überlässt es wieder work/place.
- **Abgehakte Vorbereitung:** Sie gilt auch unter „Zu tun heute“ und im Kalender als fertig. „Rückgängig“ holt sie zurück.
- **Fällige Aufgaben:** Stehen weder Termine noch Vorbereitungen oder Zusagen an, schlägt der Fokus jetzt fällige Aufgaben vor.

## Neu in 2.1.7

Vorwarnung für den dauerhaften KI-Schlüssel.

- **Schlüssel läuft ab:** Ein dauerhafter Zugangsschlüssel gilt ein Jahr. work/place erinnert dich 14 Tage vorher unter „Braucht dich“. Bisher kam die Meldung erst, wenn der Schlüssel nicht mehr galt.
- **Schlüssel erneuern:** Einstellungen › KI & Aufnahme zeigt, bis wann der Schlüssel voraussichtlich gilt, und hat dafür einen eigenen Knopf. Das Datum rechnet work/place ab dem Tag, an dem du den Schlüssel gespeichert hast.

## Neu in 2.1.6

Gründliche Durchsicht: Fehler behoben, Englisch vollständiger, schneller auf großen Beständen.

- **Aufnahme:** Wechselst du die Seite, während eine Aufnahme aus einem Feld läuft, erscheint unten eine Leiste mit „Fertig“ und „Verwerfen“. Ist das Feld nicht mehr offen, landet der Text in der Inbox. Der rote Stopp-Knopf bleibt in allen Designs lesbar.
- **Vorschau von Dokumenten:** Mehrere Dokumente gleichzeitig zu öffnen führt nicht mehr dazu, dass eine Vorschau fehlt.
- **Kalender:** Auch weiter entfernte Termine zeigen Hinweise und Vorbereitung. Ohne Kalender steht oben „Kalender einrichten“ und führt direkt dorthin.
- **Englisch:** Meldungen, Rückfragen und Datumsangaben sind übersetzt, Ordnernamen bleiben unverändert. Sprachbefehle versteht work/place bisher nur auf Deutsch.
- **Radar:** Ohne Notizen erklärt die Ansicht Beziehungen, wie sie sich füllt. Der Abgleich mit dem LinkedIn-Export beschreibt jetzt jeden Schritt.
- **Schneller:** Wissensnetz und Verlaufsleiste öffnen bei vielen Notizen flüssiger.
- **Anzeige:** Bei einer Störung zeigt die Statusanzeige zusätzlich, wie viele Sachen auf dich warten. Kleine Schriften sind jetzt mindestens 12 Pixel groß, „1 Projekt“ und „1 Person“ stehen in der Einzahl.
- **Herunterladen:** Der Download auf der Website ist jetzt immer die letzte fertige Version.

## Neu in 2.1.5

Erster Start: Beispiel und Rundgang.

- **Erst ansehen, dann einrichten:** Der Assistent bietet beim ersten Start ein Beispiel an. Es ist ein erfundenes Beratungshaus mit Kunden, Terminen, Aufgaben und einer fertigen Terminvorbereitung, in einem eigenen Ordner. KI, Kalender und eigene Notizen sind dafür nicht nötig.
- **Rundgang:** Acht kurze Stationen führen durch Heute, Terminvorbereitung, Einsprechen, Inbox, Projekte, Aufgaben und Radar. Er lässt sich jederzeit beenden und unter Einstellungen › Über & Update erneut starten.
- **Eigene Notizen bleiben unberührt:** Eine gelbe Leiste zeigt, dass die Daten erfunden sind, und führt mit einem Klick zu den eigenen Notizen. Erinnerungen, Sicherung und Handy-Abgleich ruhen im Beispiel.
- **Behoben:** Ohne eingerichteten Notizordner blieb der Assistent beim ersten Start leer. Nach der Wahl der Sprache wartete die App bis zu 20 Sekunden. Auf Englisch speicherten Auswahllisten übersetzte Werte, dadurch fehlten der Region die Suchbegriffe und das Speichern der Einstellungen konnte scheitern. Projektstatus und Kunden führen ohne Einträge jetzt zum ersten Projekt und zum ersten Kunden.
- **Hinweis zu LinkedIn:** Die Verbindung geht nicht direkt mit dem privaten LinkedIn-Konto, sondern nur über eine selbst angelegte App bei LinkedIn Developers. Das steht jetzt an der Stelle, an der du sie einrichtest.

## Neu in 2.1.4

Editor: Vollbild und Präsentation.

- **Vollbild:** ein Knopf oben im Editor (oder F11) legt ihn auf den ganzen Bildschirm, Escape führt zurück.
- **Präsentation:** führt Folien, PDF und Textdokumente ohne Menüs vor (F5, ab der offenen Seite mit Umschalt+F5). Weiter mit Klick, Tasten, Mausrad oder Presenter, auf Wunsch selbst durchlaufend mit einstellbarer Zeit und endlos.
- **Zu zweit:** Hochformatige Seiten stehen nebeneinander, einzeln geht auch.
- **Bildschirmteilen:** Während der Präsentation ist der Editor für andere sichtbar, sonst bleibt er unsichtbar wie eingestellt.

## Neu in 2.1.3

Das Handbuch ist vollständig: jede Einstellung einzeln erklärt, dazu Arbeitsweise und Updates.

- **Einstellungen:** für jeden Bereich ein eigenes Kapitel mit Bild. Jede Zeile der Einstellungen ist dort erklärt. „Einstellung öffnen“ führt direkt hin, das Fragezeichen in den Einstellungen führt zum passenden Kapitel.
- **So arbeitet work/place:** eine Grafik zeigt, was auf deinem Rechner bleibt, was die KI bekommt und wer entscheidet. Dazu ein Beispiel, wie eine Markdown-Datei aussieht.
- **Updates:** mit rechtem Mausklick auf das Symbol neben der Uhr und „Nach Update suchen“, Schritt für Schritt.
- **Was im Hintergrund läuft:** neu geordnet in einen Tagesablauf und sieben Schritte mit Bildern. Die Einzelheiten klappst du auf.
- **Weitere neue Kapitel:** Die ersten Schritte, Termine vor- und nachbereiten, Einsprechen und Festhalten, Suche und Wissensnetz.
- **Menü im Handbuch:** nach Gruppen sortiert. Die Suche findet auch jede einzelne Einstellung.

## Neu in 2.1.2

„Dienst nach Vorsprung“ ist gewachsen: neue Welten, eigene Gegenstände je Design-Set, neue Geräusche und ein Tarn-Dokument.

- **Andere Welten:** je Etappe zwei Türen. Neu sind das Büro im Jahr 3085 mit Flug durchs All, die Höhle unter dem Büro, die Rohrpost, die Abteilung Kopfstand, der Schreibtisch der Riesen und die Betriebsfeier 1999. Besuchte Welten startest du danach direkt aus der Vitrine.
- **Neun Design-Sets:** neu sind „Höhle“ und „Büro 3085“. Jedes Set hat jetzt eigene Gegenstände, Gegner, Hindernisse, Rastplätze und Urlaubsplätze, die zur Szene passen.
- **Dokument statt Spiel:** Der Knopf neben der Pause oder die Taste T zeigt sofort ein Textdokument, auf Deutsch oder Englisch, und stoppt jeden Ton. „Weiterarbeiten“ im Menüband oder Esc führt zurück.
- **Geräusche:** eigene Klanglandschaft je Set und Welt, eigene Töne je Figur, Schritte je nach Boden.
- **Pixelwelt:** Figuren flimmern beim Laufen nicht mehr. Sie sitzen auf dem Bildpunkt-Raster und bewegen sich in festen Schritten.
- **Menü:** alle Knöpfe auf einer Höhe, der Text darüber hat einen hellen Hintergrund.
- **Entfallen:** „Einsprechen“ im Spielmenü. In der Zeitreise startet „Spiel starten, schwer, Nachtlicht“ das Spiel weiterhin per Sprache.

## Neu in 2.1.1

Zeitreise: ein Spiel aus dem eigenen Jahr, feinere Karten und eine reichere Landschaft auf Wanderweg und Aufstieg.

- **Dienst nach Vorsprung:** ein Jump-and-Run über alle Projekte, bis zu sechs Etappen vom 1. Januar bis heute. Funken, Seiten und Schlüssel entstehen aus Einträgen, Dokumenten und Entscheidungen. Vier Figuren, drei Schwierigkeitsgrade, sieben Design-Sets. Spielbar mit Tastatur, Gamepad, Berührung oder nur einer Taste.
- **Ebenen und Orte im Spiel:** Archiv unter dem Weg und Wolken darüber mit zwölf Artefakten für die Vitrine, dazu ein Amt von 1985, ein Rechnerraum von 1995 und weitere Orte, jeder mit eigener Musik und eigenen Geräuschen.
- **Karten:** jede Woche zeigt ihren Rhythmus, die Projekte, die Menschen der Woche, Dokumente und Entscheidungen, einen Vergleich mit den Wochen davor und kurze Auswertungen. „Alles Weitere“ entfällt, kleine Projekte stehen mit Namen da.
- **Wanderweg und Aufstieg:** neue Figuren, Jahreszeiten, Gebäude je Dokumentart, Regen in den vollsten Wochen, Zelt, Höhle oder Strand in Pausen. „Zeichen erklärt“ sagt, was jedes Zeichen bedeutet, und blendet Arten ein oder aus.
- **Auswahl der Zeichen:** Schilder bekommen reihum die wichtigsten Einträge jeder Art. Alle anderen stehen als kleine Zeichen am Weg.
- **Ruhigere Maus:** Mausrad und Ziehen bewegen den Weg langsamer und ohne Sprünge.
- **Entfallen:** die Ansicht „Stadt“.

## Neu in 2.1.0

- **Über-Seite:** Unter Einstellungen › Über & Update steht beim Programmnamen nur noch „work/place“, ohne den früheren Namen.

## Neu in 2.0.99

Beliebig viele Beteiligte je Projekt.

- **Beteiligte je Projekt:** Unter Kontakte › Zu ergänzen stehen die Beteiligten jetzt als Namensfelder untereinander, auch bei 20 und mehr Personen. Die Vorschlagsliste ist größer und bleibt offen. Bisher ging sie bei jedem Buchstaben auf und wieder zu, sobald die Namen länger waren als das Feld.
- **Alle laufenden Projekte:** Der Filter „Beteiligte je Projekt“ zeigt auch Projekte, die schon Beteiligte haben. Nach dem Speichern bleibt das Projekt stehen, damit du weitere Personen nachtragen kannst.
- **Vorschläge mit Grund:** work/place schlägt Personen vor, die in Terminen oder Notizen des Projekts vorkommen oder zum Kunden gehören, einzeln oder alle auf einmal.
- **Einsprechen:** „Füge Alex Beispiel und Kim Muster zur Datenplattform hinzu“. Kleine Hörfehler gleicht work/place mit deinen Kontakten ab und nennt, was es gehört hat. Unbekannte Namen sind als „neu“ markiert und werden erst beim Speichern angelegt.
- **Namensliste einfügen:** zum Beispiel der Verteiler einer E-Mail, auch in der Form „Nachname, Vorname“.
- **Auf der Projektseite:** „Mehrere zuordnen“ unter „Menschen“ öffnet dieselbe Auswahl. Auch die Masken für Projekte und Termine in der Datenbank nutzen sie.
- **Rollen bleiben:** Wer im Projekt eine eigene Rolle hatte, behält sie, wenn die Liste der Beteiligten neu gespeichert wird.

## Neu in 2.0.98

Inbox: Dateien bleiben nach dem Aufräumen nicht mehr ohne Rückfrage liegen.

- **Jede Datei wird gelesen:** work/place liest Word, Excel, PowerPoint, PDF, Markdown und Text selbst aus und gibt der KI den Inhalt. Eingescannte PDF und Bilder sieht sich die KI als Bild an. Bisher musste die KI die Dateien selbst öffnen, bei PDF und großen Dateien gelang das oft nicht.
- **Ablage im Projekt:** Die KI nennt das Projekt, work/place verschiebt die Datei dort nach „Dokumente“ und prüft im Ordner nach. Nur beim Kunden landet nichts mehr. Überschrieben wird nie.
- **Notizen:** Die wichtigsten Punkte jeder Datei stehen in der Projektnotiz unter „Aus der Inbox“ und kurz in der Daily Note.
- **Braucht deine Entscheidung:** Ist die KI nicht sicher, steht oben auf der Seite je Datei ein Vorschlag mit Begründung. Ziel und Notizen lassen sich ändern, dazu ein Feld, was noch damit geschehen soll. „Übernehmen“ je Datei oder „Alle Vorschläge übernehmen“, auch per Sprache.
- **Ehrliche Anzeige:** Überschrift, Menüzahl und Liste kommen bei jedem Abruf direkt aus dem Ordner. Steht dort eine Datei, sagt die Seite auch, warum.
- **Rückgängig** je Datei: zurück in die Inbox, Einträge in den Notizen wieder heraus.

## Neu in 2.0.97

Rückblick auf die eigene Arbeit: eine Verlaufsleiste auf Heute, eine Zeitreise durch alle Projekte, ein Weg je Projekt und die Arbeitsbilanz.

- **Heute:** „Weiterarbeiten“ steht jetzt unten, daneben eine Verlaufsleiste von 2 Wochen bis 1 Jahr. Beim Überfahren wird der Tag groß und zeigt, was war. „Anpassen“ legt fest, was die Leiste zeigt.
- **Zeitreise:** ein Flug durch deine Arbeit mit vier Ansichten: Karten, Stadt, Galaxie und Aufstieg. Bedienbar per Mausrad, Tastatur und Sprache.
- **Projektweg:** Jedes Projekt lässt sich als Weg durch eine Landschaft ansehen, als Wanderweg oder Aufstieg, mit Menschen, Dokumenten und Entscheidungen. Der Knopf steht auf der Projektseite und im Menü ⋯.
- **Arbeitsbilanz (unter Analyse):** Kernaussagen, Zeitbild und Bilanz für Monat, Quartal oder Jahr. Gezählt werden Einträge in deinen Notizen, keine Arbeitszeit.
- **Grenzen:** Termine reichen 21 Tage zurück. Dokumente stehen am Tag ihrer letzten Änderung. Ohne 3D-Grafik zeigt die Zeitreise nur die Karten.

## Neu in 2.0.96

Kontakte: bearbeiten von überall, Lücken mit Hilfe der KI schließen, doppelte Personen zusammenführen. Projekte: gleicher Aufbau wie alle Seiten, dazu ein Firmenlogo.

- **Person bearbeiten:** Ein Klick auf eine Person im Projekt, beim Kunden oder in einem Verweis öffnet den Kontakt mit allen Feldern, nicht mehr die Notizdatei oder den Editor. Nach dem Speichern bleibst du auf der Seite.
- **Zu ergänzen:** Jede Person zeigt dieselben drei Felder (Organisation, Funktion, E-Mail), jede Organisation Beziehung, Kürzel und Ort. Vorschläge stehen schon im Feld und lassen sich ändern, übernehmen oder verwerfen, auch per Sprache.
- **KI prüft Kontakte:** Sie sucht fehlende Angaben und prüft vorhandene auf Änderungen und Fehler, für Personen und Organisationen. Gelesen werden nur öffentlich zugängliche Internetseiten, keine anderen Datenbanken und keine Netzwerke mit Anmeldung. Zu manchen Personen ist nichts zu finden. Jeder Fund ist ein Vorschlag mit Quelle. Die KI trägt nichts mehr von selbst ein.
- **Doppelte Personen:** Sehr ähnliche Namen (oft Hörfehler beim Diktat) führst du mit einem Klick zusammen, mit Rückgängig. Die falsche Schreibweise führt danach zur richtigen Person. Aufträge an die KI legen gelöschte oder fast gleich geschriebene Personen nicht mehr von selbst an.
- **Kürzel:** Die Seite erklärt, wozu es dient, und schlägt eines vor. Es bleibt freiwillig.
- **Ruhige Seiten:** „Zu ergänzen“ springt nach dem Speichern und Auffrischen nicht mehr. Die Leiste über Kunden, Personen und Organisationen behält beim Wechsel ihre Größe und Lage.
- **Projekte wie jede andere Seite:** Oben steht jetzt auch bei den Projekten die Überschrift, darunter die Reiter Schreibtisch, Projektstatus, Aufmerksamkeit und Dokument erstellen. Die Projektliste beginnt darunter. Dokument erstellen heißt oben „Projekte“, Events und News heißen „Horizont“, passend zum Menü.
- **Projektkopf in einer Zeile:** Name, Kunde und Phase stehen nebeneinander. Projektnummer, deine Rolle, Kennzeichen und Laufzeit öffnen sich über „Eckdaten“. Die einzelne Person im Kopf ist weg, alle Beteiligten stehen rechts unter „Menschen“.
- **Projektliste bleibt ruhig:** Ein Klick wählt ein Projekt aus und verschiebt nichts mehr. Die Liste hat die Reiter Favoriten, Kunde und Zuletzt, ein Stern neben dem Projekt macht es zum Favoriten.
- **Aufgaben nach Datum springen nicht:** Ist die letzte Aufgabe einer Spalte abgehakt, bleibt die Spalte stehen. Vorher rückten alle anderen Spalten sofort nach, und ein schneller nächster Klick ging daneben.
- **Firmenlogo:** Unter Einstellungen › Profil & Avatar lädst du ein Logo hoch, quadratisch oder rechteckig, als PNG, JPG oder SVG. Es steht klein oben rechts auf jeder Seite. Ohne Logo bleibt dort nichts frei. Das Feld „Firma“ ist aus „Vorlagen“ dorthin umgezogen.
- **Vorlagenordner öffnen:** Unter Einstellungen › Vorlagen öffnet „Ordner öffnen“ den Ordner mit deinen Vorlagen im Explorer oder Finder.

## Neu in 2.0.94

- **Quellen vorschlagen lassen:** Unter Einstellungen › Quellen: News & Events sucht die KI News-Quellen und Event-Kalender, die zu deinen Kunden, Projekten und Themen passen. Einen Wunsch kannst du vorher einsprechen.
- **Geprüft, bevor du sie siehst:** work/place ruft jede vorgeschlagene Adresse ab, findet Feeds und Kalender-Links auf Webseiten selbst und lässt weg, was nicht antwortet oder veraltet ist.
- **Du entscheidest:** Eingetragen wird erst nach deinem Ja, per Knopf oder Sprache („Alles übernehmen außer Podcasts“). Fehlt ein Thema in deinen Suchbegriffen, schlägt die KI es mit vor, sonst blieben Meldungen dazu ausgeblendet.
- **Auf Wunsch von allein:** „Einmal im Monat selbst nachsehen“ wiederholt die Suche. Ab Werk ist das aus.
- **Datenschutz:** Die KI bekommt für die Suche eine Zusammenfassung und nur die Websuche, keinen Zugriff auf Dateien.

## Neu in 2.0.93

- **Link zur Website:** Unter Einstellungen › Über & Update steht jetzt der Link zu www.workplace-app.de. Ein Klick öffnet die Website im Browser. Auch das Handbuch nennt den Link.

## Neu in 2.0.92

Prüfung der ganzen App an allen Seiten, Menüs und Dialogen. Schwerpunkt: Datenbank und Notizdateien stimmen überein, und die Bedienung ist an vielen Stellen klarer.

- **Änderungen in Obsidian bleiben erhalten:** Text, den du in Obsidian in eine Personen- oder Organisationsdatei schreibst, kommt vor jedem Speichern zuerst in die Datenbank. Bisher konnte er im Papierkorb landen, wenn work/place die Datei neu schrieb.
- **Kein Überschreiben aus einem älteren Fenster:** Ist ein Eintrag in zwei Fenstern offen, speichert work/place nur, was du geändert hast. Hat sich dasselbe Feld inzwischen anderswo geändert, kommt eine Meldung.
- **Umlaute, Umbenennungen und Verschiebungen:** Dateinamen mit unterschiedlich gespeicherten Umlauten gelten als dieselbe Person. Nach dem Umbenennen eines Projektordners stimmt der Name auch in der Datenbank.
- **Aufgaben ohne fremde Nummer:** Eine aus einer Notiz kopierte Aufgabenzeile bekommt eine eigene Nummer.
- **Ältere Aufgaben sichtbar gemacht:** Das Board nennt die Zahl der offenen Aufgaben ohne Datum aus älteren Daily Notes und führt zur vollständigen Liste in der Datenbank.
- **Suche nach Nummern:** A-12, P-3, K-7, T-20 oder O-2 im Suchfeld öffnet den Eintrag.
- **Person bearbeiten:** Alle Felder sind gleich breit. „Hauptorganisation“ erscheint erst ab zwei Organisationen, mit einer Erklärung.
- **Aufgaben und Kalender:** Alle Spalten des Boards passen auf einen Laptop. „Abhaken“ und „Notiz öffnen“ stehen an der Karte. „Nach Datum“ zeigt gefüllte Spalten zuerst. Gleichzeitige Termine stehen nebeneinander.
- **Einstellungen:** Beim Wechsel des Reiters bleiben Eingaben stehen. Eine ungültige Eingabe öffnet den Reiter mit dem Feld. Wer die Seite mit offenen Änderungen verlässt, bekommt einen Hinweis.
- **Projekte:** „Übersicht und Status“ heißt „Projektstatus“, das Werkzeug „Daily Note“ heißt „Notiz“. Der Filter wirkt auch in der Ordneransicht. Menüs sind einheitlich geordnet: Ändern zuerst, Papierkorb zuletzt.
- **News und Events ohne Quellen** erklären den nächsten Schritt und führen zu den Einstellungen.
- **Tastatur:** Dialoge und ⋯-Menüs lassen sich vollständig mit der Tastatur bedienen. Der Fokus ist sichtbar. In Rückfragen vor dem Entfernen ist „Abbrechen“ vorgewählt.
- **Einrichtung:** Ein neuer oder leerer Ordner bekommt den heutigen Aufbau. Der Ordner lässt sich im Assistenten auswählen.
- **Meldungen führen zum Dokument:** „Öffnen“ in der Statuskarte zeigt die fertige Datei. Bisher führte es zu „Dokument erstellen“.
- **Handbuch mit Suche:** Ein Suchfeld im Handbuch findet Kapitel und Sätze. Texte und Bilder zeigen die aktuelle Oberfläche.
- **Besser lesbar:** Graue Hinweistexte haben auf allen Seiten mehr Kontrast. „Speichern“ bleibt in den Einstellungen immer sichtbar.
- **Große und kleine Fenster:** Auf breiten Bildschirmen nutzen die Seiten den Platz, auf schmalen bleiben alle Knöpfe erreichbar. Kontraste in dunkler Darstellung sind verbessert.
- **Zahlen in Hinweisen stimmen mit der Seite überein:** „In der Inbox liegen …“ zählt nur noch, was die Inbox zeigt. Aufgaben ohne Datum haben einen eigenen Hinweis, der zu „Nach Datum“ führt. Die Zahl folgt dem aktuellen Stand, und ist der Anlass erledigt, kommt der nächste Hinweis. Auch die Zahl oben rechts und die Zahl bei „Inbox Upload“ zählen jetzt gleich. Meldungen auf dem Spickzettel zeigen Zahlen und Namen von jetzt.
- **Gesperrte Statusdatei:** Ist die Datei mit dem Arbeitsstand kurz durch ein anderes Programm gesperrt, wartet work/place und überschreibt sie nicht.
- **Editor:** Ein in der Notizansicht gelöstes Kästchen verliert auch sein Erledigt-Datum. Lange Hinweislisten verdecken das Eingabefeld für Änderungen nicht mehr.
- **Suche im Projekt:** Strg+F öffnet auf der Projektseite die Projektsuche.
- **Dienst nicht erreichbar:** Die App meldet das in einem verständlichen Satz und bietet auf der Projektseite „Erneut laden“ an.
- **Englisch:** Über 500 Texte, die bisher deutsch blieben, sind übersetzt.

## Neu in 2.0.91

Die Datenbank ist jetzt die eine Quelle für alle Einträge: Aufgaben, Termine, Projekte, Personen und Organisationen, jeweils mit fester Nummer.

- **Eine Seite statt zwei:** Einstellungen › Datenbank hat die Reiter Einträge, Prüfung und Protokoll. Die eigene Seite „Datenprüfung“ entfällt, ihre Prüfungen stehen unter „Prüfung“.
- **Aufgaben in der Datenbank:** Alle Aufgaben mit Nummer, Projekt, Person, Frist und Spalte, dort änderbar. Jede Änderung steht sofort in der Notizzeile, ein Haken in der Notiz kommt von selbst zurück. Beim Wechsel des Projekts zieht die Zeile mit ihren Unterpunkten um, die Nummer bleibt.
- **Termine mit fester Nummer:** Jeder Kalendertermin bekommt eine Nummer (T-12). Projekt, Teilnehmende und Notiz legst du fest („Zuordnen“ am Termin oder in der Datenbank). Sie bleiben am Termin, auch wenn er verschoben oder umbenannt wird, ebenso Hinweise und Vorbereitung. Zeit, Titel und Ort kommen weiter aus dem Kalender. Private Termine bleiben draußen.
- **Alle Seiten, beide Richtungen:** Kundenstatus, Wiedervorlage, „Ich bringe ein“, „Ich erwarte“, Hinweise zu Terminen und eingeplante Zeiten stehen jetzt auch in der Datenbank. Nach einer Umbenennung zeigen alle Seiten sofort den neuen Namen, auch Radar, Landkarte, Wissensnetz und Projektstatus (bisher bis zu zehn Minuten später). Der Wortlaut deiner Notizen bleibt.
- **Aufgaben in Daily Notes** gehören zum Projekt ihres Abschnitts. Leere Kästchen aus Vorlagen zählen nicht als Aufgabe.
- **Projekt löschen** lässt sich direkt zurücknehmen, die Aufgaben kommen mit zurück.
- **Prüfung jeden Tag** vor der Sicherung und per Knopf: Datenbankdatei, Nummern, verschwundene Aufgaben, entfallene Termine, Verweise ins Leere. Zu vielen Funden gibt es einen Knopf zum Beheben, geändert wird erst nach dem Klick.
- **Beschädigte Datenbank:** work/place meldet sie und löscht dann keine älteren Sicherungen.
- **Vollständige Sicherung:** Board-Spalten, Wiedervorlagen, Hinweise zu Terminen, Einstellungen und eigene KI-Aufträge liegen als Kopie in der Sicherung (Ordner `_work-place-Einstellungen`), ohne Kalender-Links und Zugangsdaten.
- **Zahl der offenen Aufgaben** in der Prüfung stimmt jetzt mit dem Board überein. Checklisten in Dokumenten zählen nicht mehr mit.
- **Ordner im Editor:** Die Dokumentliste links zeigt die Ordner des Projekts. Das Ordnersymbol mit Pfeil öffnet das Verzeichnis im Explorer bzw. Finder.
- **Seitensymbole:** Jedes Design-Set zeigt im Seitenkopf seine eigenen Piktogramme in seinen Farben, die 3D-Bilder gibt es nur bei Bunt 3D.
- **Projektseite:** Der Knopf „Termin vorbereiten“ läuft nicht mehr über.
- **Klicks gehen nicht mehr verloren,** wenn sich die Seite genau in diesem Moment neu aufbaut.
- Vor der Umstellung legt work/place eine Kopie der Datenbank ab: „kern vor 2.0.91.db“ im Ordner System.

## Neu in 2.0.90

- **Inbox: Ergebnis direkt auf der Seite.** Nach dem Aufräumen steht dort, was wohin ging (mit Link zum Ziel) und was mit welchem Grund liegen blieb. work/place vergleicht die Meldung der KI mit dem Ordner und nennt Unstimmigkeiten. Frühere Läufe lassen sich aufklappen, „Ganzes Protokoll öffnen“ führt zur Protokolldatei.
- **Handy-App, Projekte:** Jedes Projekt hat einen Knopf „Notiz einsprechen“. Die Notiz landet in der Daily Note mit Verweis auf das Projekt, die KI überträgt Aufgaben, Zusagen und Entscheidungen in die Projektnotiz. Notizen zu Personen und Kunden verweisen auf die Kontaktkarte und erscheinen dort.
- **Handy-App, Personen:** Im Reiter Kunden gibt es jetzt auch deine Personen von A bis Z mit Suche. Ein Tipp zeigt Funktion, Organisationen, Telefon und E-Mail (anrufen und schreiben), letzten Kontakt, Projekte und offene Zusagen. Abschalten unter Einstellungen › Handy.
- **Handy-App:** Getippter Text geht beim Abgleich nicht mehr verloren. Nach einer Notiz kehrt die App zu der Stelle zurück, an der du sie gestartet hast.
- **Einmal nötig:** Das Webspace-Paket neu erstellen und hochladen (Einstellungen › Handy), sonst zeigt das Handy die alte Version. Die Kopplung bleibt.

## Neu in 2.0.89

Kontakte sind neu gebaut: Die einzelne Person ist der Bezugspunkt, alles steht in der Datenbank und lässt sich in work/place ändern.

- **Eine Person, mehrere Organisationen:** Jede Person gibt es einmal. Sie kann zu mehreren Kunden und Organisationen gehören, mit eigener Funktion je Organisation.
- **Alles änderbar:** Name, Organisationen, Funktion, E-Mail, Telefon und Notiz. Ein früherer Name bleibt unter „Auch bekannt als“ stehen, damit alte Verweise weiter stimmen.
- **Datenbank zuerst:** Die Markdown-Dateien unter Personen und Organisationen sind der Export. Text, der dort unter dem Hinweis steht, kommt in die Notiz. Vor der Umstellung legt work/place eine Kopie der Datenbank im Ordner System ab.
- **Listen von A bis Z** für Personen, Organisationen und Kunden, mit Suche, Filtern, Sortierung und Gruppen zum Auf- und Zuklappen.
- **Vorschläge ab dem ersten Buchstaben**, überall wo du Personen oder Organisationen einträgst.
- **Einsprechen auf der Karte:** Eine gesprochene Notiz zu einer Person oder Organisation steht danach auf der Karte und in der Daily Note.
- **Landkarte:** Bundesländer als Flächen, gefärbt nach Zahl der Organisationen. Das gewählte Land hebt sich deutlich ab, rechts stehen seine Organisationen. Die Karte braucht kein Internet mehr.
- **Farben je Design-Set:** Unter Einstellungen › Darstellung wählst du fertige Farbvorschläge oder Hintergrund und Hauptfarbe einzeln. Jedes Set merkt sich seine Wahl.
- **Seitenköpfe:** größere, farbige Symbole und weniger Abstand.
- **Projektseite:** Der Verlauf unten ist niedriger, Einträge überlappen den Nachbartag nicht mehr. Die Ecke oben links ist rund wie auf den anderen Seiten.
- **Kontaktkarte:** Lange Namen laufen nicht mehr in die Spalte „Termine“.
- **Einstellungen:** Beim Wechsel zurück zum Reiter „Vorbereitung & Routinen“ blieb die Seite leer, wenn noch nicht gespeichert war. Das ist behoben.

## Neu in 2.0.88

Der Editor ist neu gestaltet, für Präsentationen, Textdokumente, PDF und Notizen.

- **Eine Leiste mit sechs Menüs:** Grundlage, Prüfen, Überarbeiten, Folien, Umwandeln und Vorbereiten klappen als Karte auf. Jedes Werkzeug hat ein Zeichen und einen kurzen Satz dazu. Die zuletzt genutzten Werkzeuge liegen rechts in der Leiste.
- **Ansichten für Folien und Seiten:** Einzeln, Zu zweit, Fortlaufend, Übersicht, Roter Faden (nur die Überschriften) und Vergleich mit einer früheren Version. Die Größe lässt sich ändern, work/place merkt sich die Ansicht je Dokumentart.
- **Folien ziehen:** In der Übersicht ordnest du Folien mit der Maus neu. Vorher legt work/place eine Kopie in den Papierkorb, Merkzettel ziehen mit.
- **Stelle zeigen:** Auf eine Stelle im Dokument klicken und sagen, was dort anders sein soll.
- **Fällt auf:** Der Editor nennt Folien mit viel Text, fehlende oder doppelte Überschriften, lange Sätze, fehlende Sprechernotizen und offene Kommentare, jeweils mit einem Knopf. Dafür braucht er keine KI.
- **KI-Bereich rechts:** Der Auftrag gilt sichtbar für die gezeigte Folie, die Auswahl oder die ganze Datei. Jeder Auftrag steht als Karte im Verlauf, mit „Vorher und nachher“ und „Zurücknehmen“.
- **Links Folien oder Dokumente** in einer Spalte, dadurch bleibt mehr Platz für das Dokument.
- **Papierkorb:** Die Seite holt beim Öffnen immer den neuesten Stand. Vorher konnte ein schneller Klick auf „Zurücknehmen“ einen älteren Eintrag treffen.
- **Heute:** Die Angabe „in 4 Min“ in der Terminkarte wird bei langen Titeln nicht mehr abgeschnitten.

## Neu in 2.0.87

- **Projektseite aufgeräumt:** Jede Information steht an genau einem Ort. Links liegen Dateien und Notizen in einer Liste, das Neueste oben, mit Suche und Filter. In der Mitte stehen Stand, „Als Nächstes“ (Termine, Aufgaben und Zusagen in einer Liste nach Datum, umschaltbar auf Alles, Ich, Andere) und „Zuletzt notiert“. Rechts stehen die Menschen und die blinden Flecken. Hinweise und Neues aus dem Umfeld liegen hinter dem Knopf „Hinweise“.
- **Ein Klick auf ein Dokument öffnet immer den Editor** in einem eigenen Fenster, für Notizen, Textdokumente, Präsentationen, PDF und Bilder. Es gibt nur ein Editorfenster: Der nächste Klick wechselt darin das Dokument, vorher wird gespeichert. Der Editor hat ein helles Aussehen, die Dokumente des Projekts links und die KI rechts. Der frühere Fokusbereich ist darin aufgegangen (Strg+.).
- **Meine Rolle je Projekt:** Projektleitung, Mitarbeit oder Expertise auf Abruf. Bei Mitarbeit und Expertise auf Abruf meldet sich work/place seltener. Die Projektliste lässt sich nach Zuletzt, Kunde und Rolle ordnen.
- **Daily Note direkt aus dem Projekt:** Der Text landet in der Daily Note von heute im Abschnitt des Projekts. Gibt es den Abschnitt schon, kommt er dort dazu.
- **Zeitblock einplanen** mit Monatskalender und den freien Zeiten des Tages.
- **Verlauf:** Je dunkler ein Tag, desto mehr ist passiert. Alle neueren Dateien erscheinen, auch Notizen im Ordner Dokumente (vorher nur die acht jüngsten Dateien, ein Statusbericht konnte deshalb fehlen).
- **Fertige KI-Dokumente** erscheinen von selbst oben in der Liste, gelöschte Dateien verschwinden sofort.
- **Zusagen abhaken geht wieder:** Zusagen, die als Aufgabe mit #zusage in einer Notiz stehen, ließen sich nicht abhaken oder verschieben. Das ist behoben.

## Neu in 2.0.86

Diese Version behebt Fehler aus einer ausführlichen Testreihe mit echter Mausbedienung.

- **Obergrenze für Sicherungen:** Unter Einstellungen › Sicherung › Höchstens belegen gibst du Gigabyte vor. work/place rechnet aus, wie viele Sicherungen hineinpassen, und löscht die ältesten zuerst, volle vor Notiz-Sicherungen. „Mindestens behalten“ geht vor.
- **Klicks treffen immer das Richtige:** Wechselst du zügig zwischen Projekten und Seiten, zeigt work/place das zuletzt gewählte Ziel. Ein Doppelklick auf „Erledigt“ hakt nur eine Aufgabe ab. Bei Filtern wirken Sammelknöpfe nur auf die sichtbaren Aufgaben. „Zurück“ führt zur vorigen Karte.
- **Text und Aufnahmen gehen nicht verloren:** Eingaben bleiben stehen, wenn die Seite im Hintergrund neu lädt oder das Speichern scheitert. Bei laufender Aufnahme oder ungespeichertem Text fragt work/place vor dem Schließen nach.
- **Aufgaben genauer unterschieden:** Gleich lautende Aufgaben unter verschiedenen Überschriften, Oberpunkten oder Terminen gelten als verschieden, ebenso geparkte und offene. Beim Aufräumen behält die verbleibende Aufgabe Datum und Schlagwörter.
- **Zurücknehmen genauer:** Eine Änderung lässt sich auch dann zurücknehmen, wenn die Notiz danach an anderer Stelle geändert wurde. Neue Einträge bleiben erhalten. Ist die Stelle selbst inzwischen verändert, sagt work/place das und lässt die Notiz unberührt.
- **Kleinere Bildschirme:** Werkzeugleiste, Notizansicht und die Zeile für KI-Aufträge passen im Projekt auch auf Laptops ab 1280 Pixeln Breite.
- **Testroutinen für Entwickler:** `werkzeuge/tests/` prüft Klickwege, Aufgaben und das Zurücknehmen auf einer Wegwerf-Kopie.

## Neu in 2.0.85

- **Alte Sicherungen löschen lassen:** Unter Einstellungen › Sicherung legst du fest, wie lange Sicherungen bleiben, von einer Woche bis zu einem Jahr, getrennt für volle Sicherungen und reine Notiz-Sicherungen. Die jüngsten bleiben immer. Eine Vorschau zeigt, was wegfiele und wie viel Platz frei wird. Gelöscht wird erst nach einer gelungenen neuen Sicherung oder mit „Jetzt aufräumen“, endgültig und nur Dateien, die work/place selbst als Sicherung dieses Vaults angelegt hat. Ab Werk ist das Löschen ausgeschaltet.
- **Verlauf im Projekt mit Piktogrammen:** Die Leiste unten zeigt je Tag, was passiert ist: Dokumente als Blatt mit Dateityp, Daily Notes, Gespräche, Notizen, Termine, neu auch erledigte Aufgaben und Fristen (rot, wenn überschritten). Ein gelber Punkt markiert Neues seit dem letzten Besuch, „Heute“ ist hervorgehoben. Mausrad blättert, ein Klick öffnet.
- **Knopf „Kontakt“ im Projekt öffnet wieder die Karte:** Hatte work/place Angaben einer Organisation oder Person aus dem Internet ergänzt, brach die Karte beim Öffnen ab und blieb bei „Lade …“ stehen. Das ist behoben. Außerdem wartet die Karte nicht mehr auf den Neuaufbau der ganzen Oberfläche, frühere Namen und Kürzel führen zur richtigen Organisation, und wenn etwas nicht gefunden wird, steht das da, mit Knöpfen zum erneuten Laden oder Anlegen.
- **Sicherung robuster:** Eine Datei mit einem Datum vor 1980 verhindert die Sicherung nicht mehr. Liegen Sicherungen mehrerer Vaults in einem Ordner, zählt work/place jeden für sich.

## Neu in 2.0.84

- **Leere Ordner im Inbox Upload verschwinden:** Die KI sortiert Dateien aus Ordnern im Inbox Upload ein, löscht aber nie etwas. Deshalb blieben leere Ordner zurück. Jetzt legt work/place solche Ordner nach „Eingang sortieren“ selbst in den Papierkorb-Ordner. Beim Start gilt das für Ordner, die seit mindestens 10 Minuten unverändert sind. Leer heißt: keine Dateien außer Systemdateien wie desktop.ini. Zurücknehmen geht im Papierkorb.
- **Inbox-Zähler stimmt:** Leere Ordner im Inbox Upload zählten bisher als offene Einträge, deshalb wirkte die Inbox nie leer. Sie zählen jetzt nicht mehr mit.

## Neu in 2.0.83

- **Jede Aufgabe gibt es nur einmal:** Steht dieselbe offene Aufgabe in der Daily Note und im Projekt, in zwei Gesprächsnotizen oder in mehreren Daily Notes, meldet das „Braucht dich“ oben rechts. Die Vorschau zeigt jeden Fall. Nach „Jetzt aufräumen“ bleibt die Aufgabe nur an ihrer Heimat (Projekt vor Gespräch vor Daily Note), die anderen Zeilen werden Verweise ohne Kästchen, etwa `- ↪ Angebot schicken → [[! Projekt]] 🆔 A-12`. Hat nur eine Kopie ein Datum, wandert es zur Heimat. Ist die Aufgabe im Projekt schon erledigt, wird die offene Zeile in der Daily Note zum Verweis „erledigt“.
- **Feste IDs:** Jede offene Aufgabe in Projekten, Gesprächsnotizen und Daily Notes bekommt eine ID aus der Datenbank (`🆔 A-123`, nie doppelt). Doppelt vergebene IDs werden neu vergeben. Die Datenbank führt das Verzeichnis: wo jede Aufgabe zu Hause ist und ob sie erledigt ist. Die Inhalte bleiben Markdown. Board-Spalten wandern mit.
- **Sicher:** Vor dem Aufräumen liegt eine Kopie jeder betroffenen Notiz im Papierkorb, „Zurücknehmen“ dort stellt alle wieder her. Checklisten in Vorlagen und anderen Projektnotizen bleiben unberührt.
- **Keine neuen Doppelungen:** Die KI-Aufträge (Sprachnotizen, Diktat, Eingang) schreiben eine Projekt-Aufgabe nur noch an eine Stelle und in der Daily Note nur einen Verweis. Wer eigene Versionen dieser Aufträge im Datenordner hat, übernimmt die neue Regel von Hand.

## Neu in 2.0.82

- **Abgehakt ist sofort überall abgehakt:** Eine erledigte Aufgabe verschwindet direkt auf allen Seiten, auch auf denen, die du gerade nicht offen hast (Heute, Aufgaben, Projekte, Schreibtisch). Bisher tauchte sie auf einer anderen Seite noch einige Sekunden als offen auf.
- **Gleiche Aufgabe an zwei Orten:** Steht dieselbe Aufgabe wörtlich in der Daily Note und im Projekt (oder in einer Gesprächsnotiz desselben Projekts), hakt work/place beide ab und sagt, wo. „Rückgängig“ nimmt beide zurück. Vorher legt work/place wie immer eine Sicherung an.
- **Haken von außen:** Ein Datei-Wächter bemerkt nach wenigen Sekunden, wenn du eine Aufgabe in Obsidian, auf dem Handy oder per KI abhakst. Die Oberfläche lädt den neuen Stand selbst, nur nicht, während du tippst oder ein Fenster offen ist. Bisher blieb so eine Aufgabe offen, bis du selbst etwas geklickt hast.
- **Weniger KI-Läufe ohne Arbeit:** „Sprachnotizen einordnen“ und „Eingang sortieren“ starten die KI nur noch, wenn wirklich etwas Neues da ist. Bisher lief die KI auch bei leerem Eingang an, las ihre Anweisungen und deine Regeln und antwortete dann nur „Keine neuen Sprachnotizen“. Das kostete jedes Mal Nutzung.

## Neu in 2.0.81

- **Größeres Symbol der Handy-App:** Auf dem Startbildschirm füllt das Symbol jetzt die ganze Fläche im hellen Himmelton, das w steht groß in der Mitte. Bisher lag das Logo mit dunklem Rahmen auf weißem Grund und wirkte deutlich kleiner als andere Apps. Das Handy rundet die Ecken selbst ab.
- **Entsperren nach neuer Verknüpfung:** Wer die Verknüpfung auf dem iPhone neu anlegt, bekommt einen leeren Speicher. Die Handy-App zeigt dann „Mit Gesichtserkennung entsperren“ groß zuerst und holt den Schlüssel per Passkey aus dem Tresor zurück, ohne Code vom PC. Der Code ist nur noch für ein neues Handy nötig, oder wenn die Kopplung älter als 2.0.78 ist.
- **Tresor sichtbar:** Einstellungen › Handy zeigt bei jedem gekoppelten Handy, wenn ihm der Tresor fehlt. Die Handy-App meldet direkt beim Koppeln, ob der Tresor angelegt wurde, statt still weiterzumachen.
- **Einmal nötig:** Webspace-Paket neu erstellen und hochladen, dann die Verknüpfung auf dem Handy entfernen und über „Zum Home-Bildschirm“ neu anlegen. Das Handy übernimmt das neue Symbol nur beim Anlegen. Danach „Mit Gesichtserkennung entsperren“ tippen.

## Neu in 2.0.80

- **„work/place“ auch im Text:** Handbuch, Hinweise und Meldungen der App, die Handy-App und die Website schreiben den Namen jetzt durchgehend klein und mit Schrägstrich. Ordner- und Dateinamen wie `%LOCALAPPDATA%\Workplace` bleiben unverändert, damit bestehende Installationen und Daten weiter gefunden werden.

## Neu in 2.0.79

- **Name einheitlich „work/place“:** Fenstertitel, Taskleiste, Infobereich, Benachrichtigungen, Dokumentfenster und die Seite Einstellungen › Über schreiben den Namen jetzt klein und mit Schrägstrich, so wie unter dem Avatar. Die Verknüpfungen im Startmenü und auf dem Desktop heißen weiter „Workplace“, weil Dateinamen unter Windows keinen Schrägstrich enthalten dürfen.

## Neu in 2.0.78

- **Handy-App bleibt gekoppelt:** Das iPhone verliert nach längerer Zeit im Hintergrund manchmal kurz den Zugriff auf den Speicher der App. Die App hielt das bisher für „nicht gekoppelt“ und verlangte Code und Kopplung neu. Jetzt lädt sie in diesem Fall einmal neu und zeigt sonst nur „Entsperren“ mit Gesichtserkennung.
- **Schlüssel per Gesichtserkennung zurückholen:** Beim Koppeln legt die App den Handy-Schlüssel verschlüsselt auf deinem Webspace ab. Entschlüsseln kann ihn nur der Passkey deines Handys. Leert das Handy seinen Speicher ganz, holt „Entsperren“ den Schlüssel zurück, ohne neu zu koppeln. Das klappt auf Handys, deren Passkeys das unterstützen, zum Beispiel iPhone ab iOS 18.
- **Einmal nötig:** Nach dem Update das Webspace-Paket neu erstellen und hochladen und das Handy ein letztes Mal neu koppeln. Ältere Kopplungen haben noch keine verschlüsselte Kopie des Schlüssels.

## Neu in 2.0.77

- **Logo mit Kopf:** Die Mittelspitze des w ist jetzt ein gelbes, umgedrehtes Trapez mit schmaler Fuge. Von oben gesehen sitzt dort der Mensch am Tisch: die Arme links und rechts, der Rahmen ist der Arbeitsplatz. Neu sind auch das App-Symbol (Taskleiste, Startmenü, Mac), die Symbole der Handy-App und die Logos der Website.
- **Der Kopf zeigt, was läuft:** rot beim Zuhören, Türkis und Violett im Wechsel, wenn die KI arbeitet, orange blinkend beim Vorbereiten, grün nach dem Speichern, kräftiges Gelb bei einem neuen Hinweis, weiß aufstrahlend beim Aha-Moment, blau-gelb beim Laden, blau bei einem Diktat vom Handy, blass in der Pause, grau ohne Verbindung. Die Farbe bleibt auch sichtbar, wenn „Bewegtes Logo“ aus ist.
- **Deutlichere Bewegungen:** Speichern ist jetzt ein einziger klarer Ablauf: Das Zeichen dreht sich einmal um, zeigt auf grünem Feld einen großen Haken und dreht zurück (vorher liefen ein Haken und ein Ausblenden gleichzeitig). Hinweis wackelt kräftiger, Laden hat eine dickere Linie, Zuhören größere Ausschläge mit roten Balken in der Mitte, beim Start fällt der Kopf zuletzt an seinen Platz.

## Neu in 2.0.76

- **Vorschläge aufgeräumt:** Der Dialog „Wartet auf dein Ja“ zeigt jedes Feld mit Beschriftung (Ort, Adresse, Telefon …) in zwei ordentlichen Spalten. Das Einsprech-Feld ist eine schlichte Zeile, nichts überlagert sich mehr.
- **„Öffnen“ bei „Zuletzt erledigt“:** Bei einem übernommenen Handy-Diktat öffnet der Knopf jetzt die Daily Note, in der das Diktat steht.
- **Heute:** „Daran hast du noch nicht gedacht“ steht in der rechten Spalte über „Zu tun heute“. Die Mitte bleibt für den ausgewählten Termin frei.
- **Radar › Umfeld mit vollen Namen:** Statt Kürzeln wie „MI“ steht der Name der Organisation aus deinen Kontakten da. work/place findet ihn über das Feld „Kürzel“, den Namen oder einen eindeutigen Namensteil. Ein Klick öffnet genau diese Organisation. Fehlt sie noch, sagt work/place, wo du das Kürzel einträgst.

## Neu in 2.0.75

- **Handy-App ausgebaut:** Unten wechselst du zwischen Heute, Woche, Projekte und Kunden. Heute zeigt deinen Tag als Zeitleiste. Ein Tipp auf einen Termin öffnet Kunde, Projekt, Teilnehmende mit offenen Zusagen, offene Punkte, das letzte Gespräch und die Vorbereitung. Woche zeigt acht Tage mit Terminen und Fristen, Projekte Phase, Ampel und nächste Schritte, Kunden den letzten Kontakt und offene Zusagen.
- **Einsprechen mit Zweck:** Abkürzungen unter dem großen Knopf starten die Aufnahme als Notiz zum letzten Termin, Dokument-Auftrag, „Merk dir“ oder Tagesabschluss. work/place ordnet die Notiz zum Termin dem Gespräch und Projekt zu. Zu jedem Kunden gibt es „Notiz einsprechen“.
- **Mehr mit einem Tipp:** Aufgaben auf morgen oder nächste Woche schieben, den Tageshinweis annehmen oder vertagen, sehen, was am PC läuft und was fertig ist.
- **Sperre:** Nach fünf Minuten im Hintergrund sperrt sich die Handy-App und fragt wieder nach Gesichtserkennung oder Fingerabdruck. Unter Einstellungen › Handy legst du fest, ob Vorbereitungen mit aufs Handy gehen.
- **Einmal neu hochladen:** Nach dem Update unter Einstellungen › Handy das Webspace-Paket neu erstellen und seinen Inhalt hochladen. Die Kopplung bleibt bestehen.

## Neu in 2.0.74

- **Einsprechen auf dem Handy:** Aufnahmen vom großen Knopf kamen auf dem PC an, wurden aber nicht verschriftet. Die eingebaute Spracherkennung übergab beim Öffnen der Tondatei einen Schalter, den die installierte Ton-Bibliothek nicht mehr kennt. work/place liest die Aufnahme jetzt selbst ein. Aufnahmen, die liegen geblieben sind, verschriftet work/place beim nächsten Start nachträglich. Klappt es auch dann nicht, legt es sie unter unterwegs/ton/beiseite ab.
- **Daily Notes:** Die Kachel eines Tages zeigt jetzt die neuesten Abschnitte. Ein Diktat, das später am Tag dazukommt, erscheint dort sofort. Bisher standen nur die ersten vier Überschriften auf der Kachel. Bei mehr Abschnitten steht vorn die Zahl der übrigen; alle zeigt der Hinweis beim Darüberfahren.
- **Handy-App:** Unter dem Knopf Einsprechen steht, wo das Diktat landet (Daily Note von heute). Die Meldung nach dem Senden und das Protokoll „Vom PC“ nennen die Daily Note. Damit die Handy-App den Hinweis zeigt, das Webspace-Paket neu erstellen und hochladen.

## Neu in 2.0.73

- **KI einrichten in zwei Schritten:** Einstellungen › KI & Aufnahme zeigt oben eine Karte mit dem Stand und genau einem nächsten Schritt: „Claude Code installieren“ (startet das offizielle Installationsprogramm, ohne Administratorrechte, Windows und macOS), dann „Jetzt anmelden“ (öffnet direkt den Browser, kein Eintippen von `/login` mehr). work/place erkennt Installation und Anmeldung von selbst. Derselbe Baustein steht im Einrichtungsassistenten.
- **Ehrliche Prüfung:** work/place sucht Claude Code, liest den Anmeldestand in Sekunden (`claude auth status`) und stellt der KI eine Testfrage. Erst wenn sie antwortet, steht „Die KI ist bereit“. Die Karte zeigt live, welcher Schritt läuft, und aktualisiert sich selbst. Vorher blieb „noch nicht geprüft“ stehen, weil die Einstellungen den Stand vom ersten Öffnen zeigten und „prüfen“ keine Rückmeldung gab.
- **Verständliche Fehler:** Nutzungslimit erreicht, Konto ohne Claude Code (kostenloses Abo), keine Verbindung (Proxy, Firewall), abgemeldet, ungültiger dauerhafter Schlüssel (mit Knopf „Alten Schlüssel entfernen“, der ihn beiseitelegt). Die Testfrage läuft im Datenordner statt im Vault und ist dadurch schneller.
- **Klar gesagt: nur mit Claude.** Einstellungen, Handbuch (neues Kapitel „KI einrichten“), README und Installationsfenster nennen die Voraussetzung: bezahltes Claude-Abo (Pro oder höher) oder Console-Konto. Andere Anbieter sind nicht eingebaut, Beiträge über GitHub sind willkommen.
- Die Ablaufzeit der Anmeldung kommt jetzt direkt aus dem KI-Programm; die Warnung 14 Tage vorher unter „Braucht dich“ greift damit früher und verlässlicher.

## Neu in 2.0.72

- **Handy koppeln:** Der QR-Code im Kopplungsfenster war abgeschnitten und deshalb für die Handy-Kamera nicht lesbar. Er wird jetzt vollständig und mit breiterem weißem Rand gezeigt.
- **Einstellungen › Handy:** Die Knöpfe „Verbindung prüfen“, „Jetzt abgleichen“ und „Abmelden“ haben ein Symbol und stehen auf gleicher Höhe wie ihre Nachbarn.

## Neu in 2.0.70

- **Handy-App über die eigene Webadresse:** Einsprechen, der nächste Termin mit Vorbereitung, Aufgaben und Zusagen zum Abhaken, Vorschläge mit Ja und Nein. Der große Knopf „Einsprechen“ steht ganz oben; die Aufnahme verschriftet work/place am PC mit der eingebauten Spracherkennung. Ein Textfeld bleibt für Situationen ohne Sprache.
- **Ende-zu-Ende verschlüsselt:** work/place verschlüsselt die Tagesansicht je Handy, bevor sie den PC verlässt. Auf dem Webspace liegen nur die App, ein kleines PHP-Skript und unlesbare Pakete. Den Schlüssel haben nur der PC und das gekoppelte Handy.
- **Zugriff nur für gekoppelte Handys:** Kopplung per QR-Code und Einmal-Code am PC (15 Minuten gültig), Anmeldung am Handy mit Passkey (Gesichtserkennung, Fingerabdruck oder Gerätecode), Sitzung 12 Stunden, Geräte am PC einzeln abmelden. Die App antwortet nur über die eigene Subdomain und begrenzt Fehlversuche.
- **Einrichten:** Einstellungen › Handy › „Webspace-Paket erstellen“ legt alle Dateien für den Webspace an; hochladen machst du selbst. Neue Pakete `cryptography` und `segno` (QR-Code) kommen mit der Installation. Der bisherige Weg über einen Cloud-Ordner bleibt.

## Neu in 2.0.69

- **Urheberzeile und Zitierangaben:** neue Datei NOTICE mit Urheberzeile und Lizenzhinweis, Urheberzeile im Abschnitt „Lizenz“ der README, Zitierangaben in CITATION.cff und .zenodo.json (Lizenz EUPL-1.2). Der Text in LICENSE bleibt unverändert. An der App selbst ändert sich nichts.

## Neu in 2.0.68

- **Bilder bei Social Media:** Bis zu vier Bilder je Beitrag, per „Bild hinzufügen“, Hineinziehen oder „Aus dem Projekt“. Zu jedem Bild gehört eine Bildbeschreibung (einsprechen, tippen oder von der KI vorschlagen lassen). Die Bilder gehen beim Posten mit zu LinkedIn, Mastodon und Bluesky. Die montäglichen Beitrags-Ideen schlagen passende vorhandene Bilder aus dem Projektordner vor.
- **Neue Ablage:** Texte und Bilder liegen jetzt in `00 Cockpit/Social Media/Texte` und `…/Bilder`. Die bisherige „Workplace Beiträge.md“ zieht einmal dorthin um, vorher kommt eine Kopie in den Papierkorb. „Abhängen“ löst ein Bild nur vom Beitrag, die Datei bleibt liegen.

## Neu in 2.0.67

- **Dokument-Fenster zeigt das Layout wieder zuverlässig:** Wurden mehrere Seiten- oder Folienbilder gleichzeitig erzeugt, konnten Seiten aus verschiedenen Dokumenten vertauscht werden. Dann kamen Fehlermeldungen, leere Folien oder nur der Text. Die Bilder entstehen jetzt nacheinander; ältere, möglicherweise falsche Bilder im Zwischenspeicher werden nicht mehr verwendet.

## Neu in 2.0.66

- **Lizenz EUPL-1.2:** Der Quellcode steht jetzt unter der European Union Public Licence 1.2 (Datei LICENSE). Hinweis in README, Handbuch-Kapitel „Rechtliche Hinweise“ und unter Einstellungen › Über & Update. Name und Logo sind nicht Teil der Lizenz.

## Neu in 2.0.65

- **Rechtliche Hinweise:** Neues Handbuch-Kapitel „Rechtliche Hinweise“ (kostenlos und ohne Gewähr, kein Support, Haftung, eigene Datensicherung, Inhalte der KI, Dienste Dritter, Name und Logo), Hinweis unter Einstellungen › Über & Update, Abschnitt in README und LIESMICH, neue Dateien TRADEMARKS.md und THIRD-PARTY-NOTICES.md.

## Neu in 2.0.64

- **Werkzeugleiste im Dokument-Fenster** mit sechs Reitern statt der Schnellaufträge. Grundlage: Quellen für die KI wählen, Merkzettel an Seiten bzw. Folien, Kommentare der Datei einzeln oder alle einarbeiten, Sprechernotizen zeigen. Prüfen (nur Antwort, keine Änderung): Zahlen gegen Quellen, Sprache nach den Schreibregeln, Wie Zielgruppe lesen, Gegen Vorlage, Barrierefreiheit, Lücken. Ändern: Kürzen, Rechtschreibung, Sachlicher, Einheitlich, Aus letztem Gespräch, Kommentare und Merkzettel einarbeiten. Folien: verschieben, aus- und einblenden, doppeln, Sprechernotizen schreiben. Umwandeln: Übersetzen als Kopie, als Präsentation bzw. Textdokument neu anlegen, Versionen vergleichen. Vorbereiten: Probevortrag mit Zeitmessung und Rückmeldung, erwartete Fragen, Begleit-E-Mail zum Kopieren.
- **Leserrollen (Kaltleser):** Unter Einstellungen › Leserrollen legst du Rollen mit Name und Blickwinkel selbst an (sieben Voreinstellungen). Im Dokument-Fenster wählst du eine oder mehrere; der Bericht erscheint mit einem Reiter je Rolle, die Funde hängen an ihrer Seite bzw. Folie, „Übernehmen“ macht daraus einen Änderungsauftrag. Der Bericht liegt zusätzlich als Notiz neben der Datei.
- **Ausgeblendete Folien** zeigt die Vorschau als gestreiftes Feld; die übrigen Folien behalten ihre richtige Nummer.

## Neu in 2.0.63

- **Chat mit der KI im Dokument-Fenster:** Verlauf je Datei mit allen Aufträgen und Antworten (bleibt nach einem Neustart), Umschalter „Ändern“ oder „Nur fragen“ (die KI antwortet, ohne die Datei anzufassen), Schnellaufträge (Kürzen, Rechtschreibung, Sachlicher, Einheitlich, Zusammenfassen, Prüfen), Einsprechen zuerst, Tippen mit Strg+Enter.
- **Vorher und nachher:** Nach einer Änderung zeigt „Vorher ansehen“ die alte und die neue Version nebeneinander. Zurücknehmen geht für jede Änderung, von der neuesten an.
- **Werkzeuge im Fenster:** im Programm öffnen, im Ordner zeigen, als PDF ablegen, blättern mit den Pfeiltasten.
- **Dokument in eigenem Fenster:** Neben „Mit KI ändern“ öffnet „Eigenes Fenster“ das Dokument-Fenster zusätzlich als eigenes Programmfenster (Windows und Mac), zum Beispiel für einen zweiten Bildschirm. Die Ansicht im Projekt bleibt, wie sie ist.

## Neu in 2.0.62

- **Vorschau für Textdokumente und Präsentationen:** Im Projekt zeigt work/place .docx, .pptx (auch .doc, .ppt, .odt, .odp, .rtf) Seite für Seite bzw. Folie für Folie. Die Vorschau entsteht als PDF im Datenordner (`vorschau/`), nie im Vault: unter Windows mit dem installierten Office-Programm, sonst per Befehl `soffice`. Ohne beides zeigt work/place den Text je Seite bzw. Folie.
- **Dokument-Fenster mit „Mit KI ändern“:** Der Knopf in der Leiste des offenen Dokuments öffnet ein großes Fenster mit allen Seiten bzw. Folien. Einzelne oder mehrere anhaken, Änderung einsprechen (oder tippen), „Ändern lassen“. Die KI bearbeitet die Datei an ihrem Platz und behält Design und Layout. Vorher liegt eine Kopie im Papierkorb, „Vorige Version wiederherstellen“ holt sie zurück. Geht für .docx, .pptx und Notizen.
- **Neues Paket:** `pypdfium2` für die Seitenbilder. „Nach Update suchen“ installiert es automatisch nach.
- **work/place für den Mac (Vorschau):** `install.sh` (oder Doppelklick auf „Installieren (Mac).command“) baut Workplace.app im Programme-Ordner des Benutzers, mit Hauptfenster, Spickzettel immer oben, Symbol in der Menüleiste, Tastenkürzeln ⌃⌥ Leertaste/N/C/H, Mitteilungen und Autostart. Daten liegen in `~/Library/Application Support/Workplace`. Kalender über ICS-Link.
- **Plattformneutraler Kern:** Dateien und Ordner öffnen sich im Finder, Zwischenablage, Anmeldung der KI im Terminal, Sprache „automatisch“ folgt macOS, Tastenkürzel in der Oberfläche als ⌃⌥ und ⌘.
- **Automatische Mac-Prüfung:** Jede Änderung wird auf einem Mac von GitHub installiert und gestartet.

## Neu in 2.0.61

- **Handbuch „Mit der Zeit klüger“:** Ein neues Kapitel direkt nach „Was im Hintergrund läuft“ erklärt, dass work/place mit jedem Tag nützlicher wird, an dem du es fütterst: was ab dem ersten Tag geht, was nach einigen Wochen und nach einigen Monaten dazukommt, was dabei hilft und wie du vorhandene Notizen übernimmst.
- **LinkedIn verbinden:** Der Hinweis nennt jetzt, dass LinkedIn für die Entwickler-App eine Unternehmensseite verlangt, die du verwaltest. Eine einfache Seite nur für diesen Zweck genügt.

## Neu in 2.0.60

- **Social Media unter Arbeit:** Der Menüpunkt „Beiträge“ heißt jetzt Social Media und steht unter Arbeit. Reiter Beiträge: Ideen der KI oder ein eigener Beitrag, auch eingesprochen, und „Posten …“ mit Zeichenzähler je Kanal. Veröffentlicht wird nur nach deinem Klick.
- **Kanäle:** LinkedIn, Mastodon und Bluesky lassen sich unter Einstellungen › Social Media: Kanäle verbinden, mit Schritt-für-Schritt-Hinweisen. Zugangsdaten bleiben im Datenordner. X wird nicht unterstützt.
- **Netzwerk:** Follower je Kanal, welche Beiträge gut ankamen und wer reagiert, hervorgehoben, wer schon in deinen Kontakten steht. LinkedIn-Impressionen je Woche aus der Excel-Statistik, die du in die Inbox legst.
- **Radar › Social Media:** zeigt jetzt die Reaktionen auf deine letzten Beiträge und neue Hinweise (kam gut an, lange nichts gepostet, Statistik veraltet). Endet die LinkedIn-Anmeldung bald, steht das unter „Braucht dich“.

## Neu in 2.0.59

- **Projektstatus unter Projekte:** Der frühere Radar-Reiter „Projekte quer“ heißt jetzt Projektstatus und ist der vierte Reiter unter Projekte. Statt großer Kreise eine kompakte Liste je Phase: Ampelpunkt, Name, Kunde, letzte Notiz, Erwähnungen, Dokumente. Was am längsten ruht, steht oben.
- **Landkarte unter Kontakte:** Die Karte der Organisationen ist ein eigener Reiter neben Kunden, Personen und Organisationen.
- **Radar › Kunden neu:** Eine Matrix aus Gewicht (Projekte, Erwähnungen, Ansprechpersonen) und Wärme (letzter Kontakt). Neue Hinweise: wichtige Kunden, bei denen es still ist, laufende Projekte ohne bekannte Entscheidungsperson, Kunden, die an einer einzigen Person hängen, und Meldungen als Anlass, sich zu melden.
- **Klarere Matrizen:** Markt und Themen sowie Kunden haben kräftige Achsen mit Richtung, Feldnamen in allen vier Ecken und Beschriftungen, die einander nicht mehr verdecken.
- **Filter im Radar:** Zeitraum bei Markt und Umfeld, Rolle bei Beziehungen, „nur mit laufendem Projekt“ bei Kunden, „nur Themen ohne Idee“ bei Social Media und weitere. Die Auswahl bleibt gespeichert.
- **Rote Kunden durchgehen:** Unter „Der Faden“ stehen jetzt Knöpfe im Stil der App: kurz einsprechen, Wiedervorlage (morgen, in einer Woche, in einem Monat), Kundenstatus (Aktiv, Nebenprojekt, Ruht, Ehemalig) und die Phase der laufenden Projekte. Jede Wahl wirkt sofort auf die Ampel und die Statusanzeige. „Fertig“ nimmt den Hinweis für heute heraus.

## Neu in 2.0.58

- **Analyse auf Zuruf:** „Frag das Radar“ nimmt jetzt jede Frage an, gesprochen oder getippt. work/place zählt die passenden Zahlen (Kunden, Projekte, Menschen, Themen, News, Events), die KI wählt daraus das Bild, das die Frage am klarsten beantwortet: Radar mit Merkmalen passend zur Frage, Matrix, Balken, Karte, Zeitlinie, Netz, Raster oder Tabelle. Dazu kommen eine kurze Antwort, Hinweise in Ampelfarben und drei Anschlussfragen als Knöpfe. Die KI darf Notizen lesen, aber nichts ändern.
- **Merken als Übersicht:** Eine Auswertung lässt sich merken. Sie steht dann im Radar unter dem Reiter „Gemerkt“ und kann mit heutigen Zahlen neu ausgewertet werden.
- **Behoben:** Themen › Auf und ab lud seit 2.0.57 nicht mehr.

## Neu in 2.0.57

- **Radar neu gebaut:** Sechs feste Übersichten statt fünf Rubriken: Beziehungen, Kunden, Markt und Themen, Projekte quer, Umfeld, Social Media. Jede zeigt ein Bild und darunter Hinweise in Ampelfarben (Rot handeln, Gelb im Blick behalten, Grün läuft gut), Rot zuerst.
- **Markt und Themen:** Eine Matrix stellt die Bewegung im Markt (News der letzten 90 Tage, Events) deiner Präsenz gegenüber (Notizen, Projekte). Themen, bei denen sich der Markt bewegt und du kaum vorkommst, stehen unten rechts und als roter Hinweis.
- **Umfeld:** Meldungen zu deinen Kunden mit dem letzten Kontakt daneben, dazu die Events der nächsten neun Wochen. Wer in den News steht, aber lange nichts von dir gehört hat, wird rot.
- **Social Media:** Deine Themen der letzten 30 Tage neben den Beitrags-Ideen dazu. work/place erinnert nach 30 Tagen an einen neuen LinkedIn-Export, weil LinkedIn keine Schnittstelle anbietet.
- **Projekte › Aufmerksamkeit:** Neuer dritter Reiter unter Projekte. Je Projekt eine Zeile mit den Signalen Termin ohne Vorbereitung, Aufgaben über der Frist, Angebot ohne Antwort, lange Funkstille und kein nächster Schritt, mit dem passenden Knopf. Ruhige Projekte stehen eingeklappt darunter.
- Die Blinde-Flecken-Ansicht je Projekt liegt jetzt unter Radar › Projekte quer › Mehr Auswertungen. Der Knopf auf dem Schreibtisch führt direkt dorthin.

## Neu in 2.0.56

- **Aufträge im Diktat werden ausgeführt:** Diktierst du oben rechts einen Auftrag, zum Beispiel „Mach aus dem Transkript ein Protokoll als Textdokument und PDF“, startet work/place das Dokument selbst, wie bisher nur beim Handy. Es liegt danach im Projektordner unter „Dokumente“, die Statusanzeige meldet es. Genannte Notizen gibt work/place der KI als Quelle mit, aber nur, wenn es sie im Vault gibt.
- **KI dauerhaft anmelden:** Die normale Anmeldung des KI-Programms läuft nach einigen Wochen ab. work/place erkennt das Ablaufdatum und warnt 14 Tage vorher unter „Braucht dich“. „Dauerhaft anmelden“ (auch in Einstellungen › KI) erzeugt einen Zugangsschlüssel, der deutlich länger hält. Er bleibt nur auf diesem PC im Datenordner (`ki-zugang.txt`).

## Neu in 2.0.55

- **Inbox als Übersicht:** Inbox Upload zeigt alle Dateien, auch die in Unterordnern, Ordner mit ihrem Inhalt. Einsortiert wird mit einem Knopf, „Aufräumen“, auch der Inhalt von Ordnern. Nur was die KI nicht sicher zuordnen kann, bleibt mit Grund und Vorschlag stehen. „Anderen Ordner“ beginnt die Auswahl im Vault.
- **Reiter überall gleich:** Die Reiter einer Seite stehen als zweite Zeile unter der Überschrift, darunter Filter und Werkzeuge. Das gilt für Kontakte, Horizont (Events, News), Themen (Wärmekarte, Auf und ab), Radar und Aufgaben (Board, Nach Datum).
- **Radar-Karte passt sich an:** Die Karte der Kunden steht hochkant wie Deutschland und wird so hoch, wie das Fenster es erlaubt.
- **Sicherung „werktags Notizen, sonntags alles“:** Neue Wahl unter Einstellungen › Sicherung › Umfang. Werktags kommen nur Notizen und Datenbank in die Zip (klein, schnell), sonntags der ganze Vault. Fiel der Sonntag aus, holt der nächste Lauf die volle Sicherung nach. Beim Aufbewahren zählen für Wochen und Monate zuerst die vollen Sicherungen.
- **Neutral benannt:** Der Reiter heißt nur noch „Handy“. Oberfläche, Handbuch und README nennen keine fremden Produkte mehr (Textdokument und Präsentation statt Produktnamen, Cloud-Dienst statt Anbieter). Wo work/place ein Programm direkt öffnet, das auf dem Rechner eingerichtet ist, steht dessen Name weiter dabei.

## Neu in 2.0.54

- **Sicherung ohne Reste:** Die halbfertige ZIP entsteht jetzt im Temp-Ordner von Windows und kommt erst fertig in den Sicherungsordner. Bisher lag sie als „….zip.teil“ direkt dort. Brach die Sicherung ab (App beendet, Update, Rechner aus), blieb sie liegen, und der Cloud-Dienst lud halbe Dateien hoch. Schlägt eine Sicherung fehl, räumt sie ihre Zwischendatei weg und versucht es erst eine Stunde später wieder. Bisher war das alle 30 Sekunden.
- **Alte Reste aussortieren:** Liegen noch „.teil“-Dateien aus älteren Versionen im Sicherungsordner, schlägt work/place vor, sie zusammen mit alten Sicherungen nach „Aussortiert“ zu verschieben. Gelöscht wird nichts.
- **Spickzettel zuckt nicht mehr:** Die Größe richtete sich nach einer Momentaufnahme mitten in einer Größenänderung. Dabei kamen Faktoren wie 24 oder 0,2 heraus, und das Fenster sprang hin und her. Jetzt gilt in solchen Fällen die Bildschirm-Skalierung. Ohne eingerichteten Vault zeigt der Spickzettel einen ruhigen Hinweis, statt ständig zwischen „Lese Kalender“ und leerem Inhalt zu wechseln.

## Neu in 2.0.53

- **KI-Stern im Logo:** Der Funkelstern im KI-Verlauf, den work/place überall für KI-Funktionen zeigt, steht jetzt auch am Logo: Er funkelt, solange die KI arbeitet (mitdenken, Termin vorbereiten), und bleibt nach einem besonders wertvollen Vorschlag stehen, bis du ihn erledigt hast.
- **Hört zu:** In der Kopfzeile und im Spickzettel 7 kräftige Balken statt 13 (die waren klein nur noch eine graue Fläche), dazu ein pulsierender roter Aufnahme-Punkt. Groß bleiben es 13 Balken.
- **Denkt mit:** Das w atmet zusätzlich hell und dunkel, damit man auch aus dem Augenwinkel sieht, dass etwas läuft.
- **Gespeichert:** Statt der Drehung zeichnet sich ein grüner Haken in einem Zug ins Feld.
- **Diktat vom Handy übernommen:** Statt des Karussells fällt eine Sprechblase ins w.
- **Pause:** Das Logo atmet nur noch dreimal, dann bleibt es mit einem ruhenden „z“ stehen. Keine Dauerbewegung mehr am Bildschirmrand.
- **Vorrang:** Diktierst du, während die KI nicht erreichbar ist, zeigt das Logo das Frequenzbild statt des grauen w. Diktieren geht auch ohne KI.

## Neu in 2.0.52

- **Neutral: „KI“ statt Produktname.** Die Oberfläche nennt keinen Anbieter mehr: Statusanzeige („KI: bereit“), „Vorbereitet von der KI“, „Mit KI erstellen“, Einstellungen (Reiter „Aufnahme & KI“, „KI-Programm“, „KI-Modell“), Einrichtungsassistent („KI verbinden“), Handbuch, Spickzettel und Windows-Meldungen. Englisch heißt es „AI“.
- **Zuhören als Frequenzbild:** Beim Aufnehmen zeigt das Logo 13 schmale Balken wie eine Sprachkurve, in der Mitte höher. Sie folgen deiner Lautstärke, im Spickzettel ebenso.
- Technisch ändert sich nichts: work/place ruft weiter dasselbe KI-Programm auf der Kommandozeile auf. Ein wählbares KI-Programm wäre ein eigener Schritt.
- Aufgaben mit dem alten Hinweis „(im Workplace mit Auftrag an Claude starten)“ werden weiter erkannt.

## Neu in 2.0.51

- **Neues Logo:** Rahmen mit w in Nachtblau, Himmelblau und App-Blau, Schriftzug „work/place“. Es steht im Fenster- und Taskleisten-Symbol, im Infobereich, auf dem Startbildschirm, in der Seitenleiste, im Handbuch und auf der Über-Seite. Falls die Taskleiste noch das alte Symbol zeigt: work/place einmal lösen und neu anheften (Windows merkt sich Symbole).
- **Das Logo zeigt, was work/place tut:** Das Zeichen oben rechts ersetzt die bunten Punkte der Statusanzeige. Pegel beim Zuhören (folgt deiner Lautstärke, auch im Spickzettel), Schimmer, wenn Claude arbeitet, Füllen beim Vorbereiten und beim Update, Haken nach dem Speichern, gelber Punkt bei einem neuen Hinweis, Strahlen bei einem besonders wertvollen Vorschlag (höchstens einmal am Tag), Linie um den Rahmen beim Laden, Karussell beim Abgleich mit dem Handy, Atmen in der Mittagspause und nach Feierabend, graues w ohne Verbindung. Es gilt immer nur ein Zustand, mit der Maus darauf steht er in Worten.
- **Morgens und abends:** Beim ersten Start des Tages tippt sich „work/“ in der Seitenleiste ein, nach Feierabend bleibt nur „place“.
- **work/place statt Python:** Die Installation baut einen kleinen Starter `Workplace.exe` mit Logo (aus `starter/Workplace.cs`, übersetzt mit dem .NET Framework, das Windows mitbringt). Im Task-Manager steht dann „Workplace“, die Python-Prozesse hängen darunter. Die Verknüpfungen zeigen auf den Starter und tragen dieselbe App-Kennung wie das Programm. Die Taskleiste zeigt deshalb Symbol und Namen von work/place, und Anheften heftet work/place an statt „pythonw“. Damit das wirkt, `Installieren.cmd` einmal neu ausführen (ein Update über den Knopf legt keine Verknüpfungen an) und work/place in der Taskleiste einmal lösen und neu anheften.
- **Sprache zuerst:** Der Einrichtungsassistent beginnt mit der Wahl der Sprache, dieser Schritt steht auf Deutsch und Englisch da. Nach der Wahl geht es in der gewählten Sprache weiter. Auch das Installationsfenster zeigt jeden Schritt zweisprachig, die Python-Frage nimmt J und Y an.
- **Abschaltbar:** Einstellungen › Darstellung › „Bewegtes Logo“. Ist in Windows „Animationen anzeigen“ aus, bleibt das Logo ohnehin ruhig.

## Neu in 2.0.50

- **Der Name bleibt work/place.** Die Umbenennung aus 2.0.46 ist vollständig zurückgenommen: Name, Symbol, Farben (App-Blau), Texte, Handbuch. Programm und Daten bleiben in `%LOCALAPPDATA%\Programs\Workplace` und `%LOCALAPPDATA%\Workplace`, es wird nichts umgezogen.
- Alles Neue aus 2.0.47 bis 2.0.49 bleibt: Englisch, Kalender, sofortige Klicks, Kunden-Nebenprojekt, Radar mit Karte, Beiträge, Kontaktdaten aus dem Internet.

## Neu in 2.0.49

- **Kontaktdaten füllen sich selbst:** Legst du eine Organisation oder Person an, schlägt work/place nach einer halben Minute im Internet nach, was fehlt: Ort, Adresse, Website, Telefon, zentrale E-Mail und Bundesland, bei Personen nur die Funktion. Danach einmal täglich für alle Einträge mit Lücken.
- **Sicher direkt, unsicher als Vorschlag:** Steht die Angabe auf der eigenen Website der Organisation und passt die Adresse zum Namen, wird sie gleich eingetragen. Die Karte zeigt dann „Aus dem Internet ergänzt“ mit Quelle, und im Datenbank-Protokoll lässt sich jede Ergänzung zurücknehmen. Alles andere erscheint in der Statusanzeige als Vorschlag zum Prüfen. Auch das Bundesland wird direkt eingetragen, wenn es eindeutig ist.
- **Deine Angaben gehen vor:** Gefüllt werden nur leere Felder, Geändertes bleibt. Private Telefonnummern oder E-Mail-Adressen von Personen sucht work/place nicht. Ausschalten unter Einstellungen › Datenbank.

## Neu in 2.0.48

- **Kalender statt Woche:** eine oder vier Wochen, vor und zurück blättern. Kurze Termine klappen beim Überfahren auf.
- **Klicks wirken sofort:** Person aus Projekt entfernen, Aufgaben abhaken, Status, Kunden-Rollen, Termine verschieben und vieles mehr erscheinen sofort; klappt das Speichern nicht, springt die Anzeige zurück und sagt es.
- **Zurück-Taste der Maus** und Alt+Links führen zur vorigen Seite.
- **Kunden-Ampel klarer:** Sie zählt Gespräche, nicht gespeicherte Ansprechpartner, und sagt das auch. Neu: „als Nebenprojekt markieren“ (kein Rot mehr) und „Nächster Kunde ›“, um alle roten Kunden durchzugehen, auch aus der Statusanzeige.
- **Der Faden** auf Kunden- und Projektseiten: letztes Gespräch, was du schuldest, was du erwartest, nächster Termin.
- **Inbox:** Inbox Upload zeigt Ordner als Ganzes, lange Namen werden gekürzt, daneben steht, warum Claude etwas nicht abgelegt hat, und ein Klick legt es ab (nie überschreiben, steht im Protokoll).
- **Radar neu gezeichnet:** feiner Überblick mit vier Seitenfeldern, Kundenkarte mit OpenStreetMap (ohne Internet einfache Karte), Menschen größer mit Legende darunter, „Was leicht übersehen wird“ als Karten unten.
- **Neuer Menüpunkt „Beiträge“:** wöchentlich bis zu drei Ideen für LinkedIn-Beiträge aus deiner Arbeit, mit Entwurf und Prüfhinweis. Merken, als gepostet markieren oder verwerfen; gepostet wird nie automatisch.
- **Themen:** Radar-Themen als Umschalter „Karte / Verlauf“, Überfahren zeigt die Notizen. **News:** volle Namen im Filter, Abrufzeit bei News und Veranstaltungen. **Daily Notes:** Tageszahlen in der Jahresansicht. **Wissensnetz:** Personen als Figur, Projekte als Sechseck, Linien als feine Bögen.

## Neu in 2.0.47

- **Englisch:** work/place lässt sich auf Englisch umstellen, im Einrichtungsassistenten gleich auf der ersten Seite oder unter Einstellungen › Darstellung › Sprache. „Automatisch“ folgt der Sprache von Windows. Übersetzt werden Oberfläche, Hinweise, Statusanzeige, Taskleisten-Menü und Windows-Meldungen. Notizen, Ordnernamen und Vorlagen im Vault bleiben deutsch bzw. so, wie du sie angelegt hast.
- **Claude und Diktat folgen der Sprache:** Bei Englisch schreibt Claude Briefings und Dokumente auf Englisch, und die Spracherkennung erwartet Englisch.
- **Wer kennt wen:** Chancen aus dem Radar nennen, wer aus deinen Kontakten bei der Organisation arbeitet oder sie über ein gemeinsames Projekt kennt. Ein Klick öffnet die Person, die Aufgabe sagt, wen du fragen kannst.
- **Themen im Vorlauf:** Wird ein Thema in deinen News deutlich wärmer, kommt in deinen Notizen aber kaum vor, schlägt work/place vor, früh einzusteigen (höchstens einmal pro Woche).

## Neu in 2.0.46

- Umbenennung, in 2.0.50 vollständig zurückgenommen (die App heißt weiter work/place).

## Neu in 2.0.45

- **Kunden-Frühwarnung:** Jeder Kunde mit laufendem Projekt bekommt einen grünen, gelben oder roten Punkt, berechnet aus dem letzten Kontakt (Gespräche, Daily Notes), offenen Zusagen und dem nächsten Termin. Der Grund steht im Klartext daneben. Kunden auf Rot meldet „Braucht dich“.
- **Der Faden auf Personenseiten:** letzter Kontakt, was du schuldest und was du erwartest, nächster Termin, in einer Zeile.
- **Kapazitätswarnung:** Wird die Woche bis zu fälligen Zusagen eng, schlägt work/place zwei Stunden Schreibzeit in der größten Lücke vor. Erst mit deinem Ja steht der Block als Termin in work/place (nicht in Outlook). Höchstens ein Vorschlag pro Woche.
- **Baukasten:** Beim Erstellen eines Dokuments schlägt work/place die besten früheren Dokumente gleicher Art als Vorbild vor (die zwei besten sind vorausgewählt). Claude übernimmt Aufbau und Argumentationslinie, keine Inhalte oder Namen anderer Kunden. Auch Aufträge vom Handy nutzen das.
- **Brain Dump per Sprache durchgehen:** Eintrag für Eintrag „Aufgabe für Projekt …“, „Daily“, „weg“, „weiter“ oder „Schluss“ sagen oder klicken. Nichts wird gelöscht, die Zeile wandert in den Abschnitt „Erledigt“, eine Kopie liegt im Papierkorb.
- **Woche entzerrt:** Überlappende Termine liegen versetzt übereinander statt in schmalen Streifen, der Titel bleibt lesbar.
- **Schneller:** Der Neuaufbau nach Änderungen braucht etwa ein Drittel weniger Zeit (Verweise im Vault und Kundenansicht).

## Neu in 2.0.44

- **„Braucht dich“ in der Statusanzeige:** Ist ein Termin vorbei und noch ohne Notiz, fragt work/place „Kurz einsprechen, was rauskam?“. Zusagen über der Frist gehst du nacheinander durch, per Knopf oder Sprache („erledigt“, „Woche später“, „weiter“, „Schluss“). Bei voller Inbox lässt ein Klick Claude einsortieren. Jeder Eintrag lässt sich für heute wegklicken.
- **Der Faden:** Beim ausgewählten Termin auf Heute steht, was zuletzt war und welche Zusagen zwischen dir und den Beteiligten offen sind, in beide Richtungen.
- **Akquise-Radar:** Meldungen mit Signalwörtern (Ausschreibung, Förderaufruf, neue Leitung) werden täglich zu Vorschlägen „Prüfen“, auf Wunsch eine Aufgabe.
- **Wochenabschluss** enthält jetzt „Kapazität“ (wie voll die nächste Woche ist, mit Blockvorschlägen) und „Stoff für Buch und Außenauftritt“ (drei Erkenntnisse ohne Kundennamen).
- **Radar feiner:** leichtere Hinweiskarten mit schmaler Farbkante, ruhigere Überschriften, kleinere Kreise mit Kürzel daneben auf der Deutschlandkarte.

## Neu in 2.0.43

- **Statusanzeige oben rechts:** Ein Klick zeigt, was gerade im Hintergrund arbeitet, was auf dein Ja wartet, was als Nächstes geplant ist und was zuletzt erledigt wurde. „Was läuft hier?“ führt zur neuen Handbuchseite.
- **Vorschläge statt Handarbeit:** work/place sucht die Bundesländer deiner Organisationen selbst heraus (aus dem Namen, über OpenStreetMap oder per Websuche mit Claude), ergänzt Funktionen aus dem LinkedIn-Export und schlägt vor, alte Sicherungen auszusortieren (behalten: 7 Tage, 4 Wochen, 6 Monate; der Rest kommt in den Ordner „Aussortiert“, gelöscht wird nichts). Du stimmst per Knopf oder per Sprache zu, z. B. „Alles übernehmen außer Musterstadt“. Läuft täglich ab 7 Uhr.
- **Projektseite „Im Umfeld“:** Eine schmale Zeile zeigt passende News und Veranstaltungen, nur wenn es Treffer gibt. Klick zeigt alle, mit „Aufgabe“ und „Merken“.
- **work/place lernt:** „Merk dir: …“ beim Diktieren oder Festhalten speichert eine Regel in „work/place lernt.md“ im Cockpit-Ordner. Claude liest sie bei jedem Auftrag mit. Legst du einen Tageshinweis zweimal auf später, fragt work/place, ob es sich das merken soll.
- Sicherungen: Der Hinweis auf einen Cloud-Ordner prüft jetzt den Sicherungsordner statt den Vault.
- Behoben: Die Felder „Ich bringe ein“ und „Ich erwarte“ bei Terminen ließen sich seit 2.0.40 nicht speichern.

## Neu in 2.0.42

- „Still geworden“ zählt jetzt auch Daily Notes, in denen Personen der Organisation vorkommen. Gesprächsnotizen, die bei einem anderen Projekt liegen, lösten sonst einen falschen Hinweis aus.

## Neu in 2.0.41

- Tageshinweis erscheint wieder: Eine Regel brach ab, sobald es eine überfällige Zusage gab. Jede Regel läuft jetzt für sich; bricht eine ab, kommen die anderen trotzdem.
- Kann der Hinweis nicht berechnet werden, sagt die Karte das, statt leer zu bleiben.

## Neu in 2.0.40

- Neu auf Heute: „Daran hast du noch nicht gedacht“. Einmal am Tag ein Hinweis aus deinen eigenen Daten, mit Beleg: eine Zusage lange über der Frist, ein Kunde, der still geworden ist, ein Angebot ohne Bewegung, ein Wiedersehen nach langer Zeit, eine volle Inbox, eine Lücke in den Daily Notes oder Sicherungen, die den Cloud-Ordner füllen. Knöpfe: „Aufgabe daraus“, „Später“ (sieben Tage), „Passt so“ (kommt nicht wieder). Nicht zwei Tage hintereinander dieselbe Art.
- Termine wurden mehrfach angezeigt (Woche, Kundenseite, Kalender.md), wenn sie eine Termin-Notiz hatten. Behoben.
- Horizont: Der zweite Klick auf einen Event-Status scheiterte mit „Zeile wurde inzwischen geändert“. Behoben, auch für Nachrichten merken, Festhalten und Aufgaben.
- Wissensnetz: Projekte, Gesprächsnotizen und Termine aus work/place hängen jetzt richtig zusammen. work/place schreibt Projektverweise als `[[! Name|Name]]`, so findet auch Obsidian die Projektnotiz.
- Schneller: Anheften, Auf morgen legen, Webadresse, Termin, Person und Kennzeichen erscheinen sofort. Langsame Antworten direkt nach einem Klick zeigen „Aktualisiere …“. Einstellungen › Entwickler zeigt die Zeit für den Neuaufbau.
- Einsprechen jetzt auch bei Festhalten, Notiz anlegen und Frage zum Projekt.
- „Zu tun heute“ ist breiter, die Knöpfe stehen unter dem Text.
- Termin anlegen: Ende steht auf Beginn plus eine Stunde.
- Daily Notes: Die Suche geht über alle Notizen, nicht nur den gewählten Monat.
- Dokument erstellen: Hat der Kunde nur ein laufendes Projekt, ist es gleich ausgewählt.
- Neues Projekt mit „+ Neuer Kunde“ legt zuerst die Organisation an (vorher Fehler). Neue Kunden bekommen keine fremden Schlagworte mehr. Projektsuche im Projekt funktioniert wieder. Das Menü „Mehr“ schließt sich, wenn ein Dialog aufgeht.

## Neu in 2.0.39

- Projekte reagieren sofort: Archivieren, Phase ändern, In den Papierkorb, Aufgaben und Personen am Projekt zeigt die Oberfläche gleich an. Der vollständige Abgleich mit dem Vault läuft danach still im Hintergrund. Vorher wartete jeder Klick, bis alle Daten neu aufgebaut waren (mehrere Sekunden).

## Neu in 2.0.38

- Radar neu gebaut: je Rubrik (Überblick, Kunden, Projekte, Menschen, Themen, Blinde Flecken) ein Bild und höchstens drei Hinweise „Was leicht übersehen wird“, jeweils mit Beleg und den Knöpfen „Aufgabe daraus“, „Später“ (zwei Wochen weg) und „Passt so“. Alles Weitere liegt hinter „Mehr Auswertungen“.
- „Frag das Radar“: oben einsprechen oder tippen, z. B. „Wer fehlt bei <Projekt>?“, „Was ist mit <Person>?“ oder „Thema <Schlagwort>“. Das Radar springt in die passende Ansicht.
- Kunden auf der Deutschlandkarte, mit Balken je Land und „Ohne Region“. Fehlende Regionen ergänzt ein Dialog mit Vorschlägen; geratene Vorschläge sind nicht vorausgewählt, gespeichert wird erst mit „Übernehmen“.
- Menschen als Umlaufbahnen nach letzter Erwähnung, Farbe = Rolle, Brückenpersonen mit ihren Kunden. Optional eine Ebene aus dem LinkedIn-Datenexport (Ordner mit Connections.csv wählen; die Datei wird nur gelesen, nichts davon landet im Vault).
- Blinde Flecken: je Projekt ein Kreis aus sieben Rollen. Die Rolle wird aus der Funktion gelesen; ein Klick auf eine Person korrigiert sie nur für dieses Projekt.
- Projekt-Übersichtsnotizen zählen nicht mehr als Aktivität, weil die App sie selbst neu schreibt.

## Neu in 2.0.37

- Das Programm heißt überall „work/place“: Programmordner `%LOCALAPPDATA%\Programs\Workplace`, Datenordner `%LOCALAPPDATA%\Workplace`, Verknüpfungen „Workplace“ in Startmenü, Desktop und Autostart.
- Umzug ohne Datenverlust: `Installieren.cmd` benennt den alten Datenordner um, installiert neu und hebt den alten Programmordner mit dem Zusatz „(alt)“ auf. Gelöscht wird nichts. Kommt das Update über den Update-Knopf, zieht die App den Datenordner beim nächsten Start selbst um.
- Windows kennt die App unter neuem Namen. Einstellungen für Benachrichtigungen und eine Anheftung an die Taskleiste einmal neu setzen.

## Neu in 2.0.36

- work/place unterwegs über Nextcloud (oder einen anderen Cloud-Ordner): Einstellungen › Handy & Nextcloud. work/place schreibt alle paar Minuten „Workplace Status.md“ mit nächstem Termin, Terminen von heute und morgen, Fristen, Aufgaben und Projekten im Fokus. Auf dem Handy liest du sie in der Nextcloud-App.
- Eingang vom Handy: Textdateien im Unterordner „Eingang“ (z. B. per iPhone-Kurzbefehl „Text diktieren“ und „Datei sichern“) holt work/place ab, schreibt sie ins Daily und lässt Claude sie einordnen. Anweisungen gehen auch: Aufgaben landen im Projekt, „Erstelle eine Präsentation …“ startet „Dokument erstellen“ mit Vorlage. Abgeholte Dateien liegen danach in „Eingang/Übernommen“, gelöscht wird nichts.
- Der Ordner darf nicht im Vault liegen. Ohne Einstellung bleibt alles aus.

## Neu in 2.0.35

- Dokument erstellen: „Feinheiten“ sind standardmäßig aufgeklappt. Ein kleiner Pfeil zeigt, ob der Bereich offen oder zu ist; work/place merkt sich die Wahl.

## Neu in 2.0.34

- Dokument erstellen, Sprache zuerst: Oben steht ein großer Einsprech-Knopf neben dem Auftragsfeld. Aus dem Gesagten erkennt work/place Art, Kunde, Projekt, Umfang und Vorlage und stellt die Schritte darunter selbst ein. Tippen und alle Auswahlfelder bleiben. Titel, Zielgruppe, Umfang und Ton liegen unter „Feinheiten“.
- Ein Knopf „Erstellen“ oben (im Hintergrund, wenn Claude Code da ist), daneben „In Claude ansehen“.
- Kunde mit einem Klick aus den zuletzt genutzten wählen; beim Wechsel bleibt die Seite stehen statt leer zu werden.
- „Zuletzt für <Kunde>“: alle Dokumente aus dem Kunden- und den Projektordnern, egal wie alt. Mit „Darauf aufbauen“ bekommt Claude die Datei als Grundlage und arbeitet auf einer Kopie. Darunter „Zuletzt im ganzen Vault“.
- Radar: Die Linse heißt jetzt „Blinde Flecken“.

## Neu in 2.0.33

- Radar: Zoom in allen Diagrammen (Überblick, Kunden, Projekte, Menschen, Themen, Linse). Mausrad zoomt um den Zeiger, Ziehen verschiebt, Doppelklick oder ⟲ zeigt wieder alles. Der Ausschnitt bleibt je Ansicht erhalten, Klicks auf Punkte funktionieren weiter.

## Neu in 2.0.32

- Heute: In „Zu tun heute“ und in „Ausgewählt“ stehen Institution, Projekt und die wichtigsten Personen als farbige Marken über dem Text. Zusagen erhalten Projekt und Institution aus ihrer Quelle oder über die Person; Termine ohne Projekt über die Institution der Teilnehmenden.
- Runde Ecken überall: schlanke, runde Scrollbalken mit Abstand zu den Ecken, Projektkopf mit Werkzeugleiste als gerahmtes Feld, Wochenkalender ohne Versatz an den Ecken.
- Profilbild bleibt in allen Design-Sets rund (kein schwarzer Kasten mehr in Pixel-Retro).
- Hell/Dunkel: Der Schalter merkt sich deine Wahl je Wechsel richtig. Weltraum ist immer dunkel und sagt das in den Einstellungen; zurück in einem anderen Set gilt wieder deine Wahl.

## Neu in 2.0.31

- Zwei neue Design-Sets: **Weltraum** (dunkler Sternenhimmel, Leuchtlinien, Raketen und Planeten) und **Pixel-Retro** (eckig, harte Schatten, Piktogramme aus Pixeln). Beide mit eigenen 54 Piktogrammen.
- Avatare nach Rubriken: Jedes Design-Set hat eigene Avatare (Weltraum, Pixel, Natur, Sanft, Nüchtern, Bunt 3D, dazu die bisherigen Klassisch und Comic). Die Auswahl zeigt die Rubrik des aktiven Designs zuerst. Beim ersten Wechsel in ein Set fragt work/place einmal, ob du einen passenden Avatar übernehmen willst.
- Listen einheitlich: Die Projektleiste und die Kundenliste sind gerahmte Felder mit Suchfeld oben, wie Personen und Organisationen. Die Projekte-Seite hat den getönten Hintergrund wie Aufgaben und Woche, in allen Design-Sets.
- Dunkelmodus: Avatare in der Auswahl, Piktogramm-Vorschauen und die Natur-/Sanft-Piktogramme zeigen keine hellen Kacheln mehr; Comic-Menüpunkt ohne weiße Fläche.

## Neu in 2.0.30

- **Sicherung repariert:** Der Ordner aus „Auswählen …“ wird sofort gespeichert. „Jetzt sichern“ speichert einen geänderten Ordner vorher selbst. Ursache war, dass die Seite alle drei Minuten neu geladen wurde und ungespeicherte Eingaben in den Einstellungen dabei verloren gingen. Das passiert auf der Einstellungsseite jetzt nicht mehr.
- „Wie oft“ zeigt nur, was passt: stündlich „jede volle Stunde“, täglich die Uhrzeit, wöchentlich Wochentag und Uhrzeit.
- Klarere Meldung, wenn kein Ordner gespeichert ist oder das Laufwerk fehlt.

## Neu in 2.0.29

- **Eigene Bildsprache je Design-Set:** Sanft, Nüchtern und Natur haben jetzt eigene Piktogramme statt eingefärbter Comic-Zeichen, je 54 Motive. Natur: Pflanzen, Holz, Häuschen und Gärtner. Sanft: Blüten, Herzen, Schleifen und Glitzer in Pastell. Nüchtern: nur Gerade, Kreis und Quadrat mit einer Akzentstelle. Im Dunkelmodus werden die nüchternen Linien hell.
- Das Design-Set „Siebdruck“ heißt jetzt „Comic“ (gespeicherte Auswahl bleibt erhalten). Die Beschreibungen der Sets in Einstellungen › Darstellung sind neu formuliert.
- Kein Absatz mehr zwischen linker Spalte und Kopfzeile: Kopf und Inhalt haben in den Design-Sets dieselbe Fläche, die runde Ecke oben links entfällt.
- `werkzeuge/symbol_liste.py` prüft jetzt alle sechs Sets einzeln.

## Neu in 2.0.28

- **Sechstes Design-Set „Bunt 3D“:** warme, fröhliche Farben (Koralle, Violett, Creme) und farbige 3D-Bilder statt gezeichneter Piktogramme. Termine bekommen ein Bild passend zum Titel (Mittagspause = Burger, Zug, Flug, Arzt, Förderantrag = Geldsack …), Events eines je Art (Konferenz, Messe, Workshop, Vortrag …) und Format (vor Ort, online), News und Themen eines je Thema (Cybersicherheit, Daten, KI, Verwaltung …). Bilder: Fluent Emoji von Microsoft, MIT-Lizenz (`web/bilder/LIZENZ-Fluent-Emoji.txt`).
- Symbol-Liste prüft jetzt auch, ob jedes Symbol ein 3D-Bild hat.

## Neu in 2.0.27

- **20 neue Piktogramme** für alle Sets: Stift, Haken, Archiv, Öffnen, Pfeil, Zurück, Stecknadel, Etikett, Kamera, Hochladen, Info, Schloss, Auto, Mond, Hoch, Mehr, Tresor (Vault & Ordner), Datenbank, Update (Über & Update), Plus (Festhalten). Damit hat jedes Symbol der Oberfläche eine feine Linie (Klassisch) und ein Piktogramm (die vier anderen Sets).
- **Knöpfe je Design-Set:** Diktat, Festhalten, Spickzettel, Speichern, Ändern, Filter-Chips und die Kalender-Anzeige sehen in jedem Set anders aus (Siebdruck mit Kante und Schatten, Sanft rund in Rosé, Nüchtern flach, Natur in Moos).
- **Symbol-Liste:** `python werkzeuge/symbol_liste.py` listet alle Symbole und Knöpfe mit ihrem Stand je Set; `--pruefen` meldet fehlende Piktogramme, Knöpfe ohne Set-Gestaltung und feste Inline-Symbole.

## Neu in 2.0.26

- **Neues Projekt:** Der Kunde wird jetzt aus einer Liste gewählt, die alle Organisationen der Datenbank zeigt, auch solche ohne Projekt. Bisher filterte das Eingabefeld die Vorschläge nach dem schon eingetragenen Kunden und zeigte deshalb nur einen. „+ Neuer Kunde …“ öffnet ein Feld für einen neuen Namen.
- **Heute › Ausgewählt:** „Einsprechen“ steht jetzt bei jedem Termin vorn, auch vor dem Termin (nicht bei Mittagspause). Der Text kommt in die Notiz zum Termin.

## Neu in 2.0.25

- **Einstellungen › Darstellung:** fünf Design-Sets mit eigenem Piktogramm-Set. Klassisch (das bisherige Blau mit feinen Linien-Symbolen), Siebdruck (Papier, schwarze Kante, gelbe Flächen mit Hand-Linie), Sanft (Rosé und Flieder, zarte Linie auf weichem Punkt), Nüchtern (Grau, schmale Umrisse ohne Fläche, ein Akzent) und Natur (Sand und Moos, kräftige Linie auf einem Blatt). Wirkt sofort und wird gespeichert (`theme` in config.json).
- **Dunkel:** eigener Schalter für jedes Set (`theme_dark`). Erste Version: Flächen und Schrift werden umgekehrt, Fotos, Avatare und Piktogramme bleiben, wie sie sind.
- **Kontakte:** Im neuen Stil gibt es keine bunten Kanten mehr. Buchstaben-Kacheln und Personen-Kreise nehmen die Farben des Sets an.
- Farben im ganzen Programm hängen an den Set-Variablen statt an festen Blautönen.

## Neu in 2.0.24

- **Horizont** (früher „Umfeld“) mit Events und News.
- **Events:** Jede Veranstaltung zeigt ihre Art als farbiges Etikett: Konferenz (auch „Aktionstag“, Kongress, Fachtag), Messe, Workshop, Vortrag (auch Webinar, Livestream), Infoveranstaltung, Netzwerk, Wahlen. Die Art kommt aus den Kategorien des Feeds, sonst aus dem Titel; eine Spalte „Art“ in Veranstaltungen.md hat Vorrang. Neu: Filter nach Art (mit Anzahl) und nach Format (Vor Ort, Online), Etikett Vor Ort/Online/Hybrid, Themen als Etiketten rechts.
- **News:** Themen als farbige Etiketten rechts, ein Klick filtert auf das Thema.
- **Daily Notes:** Knopf „Diktieren“ (Text landet in der heutigen Daily Note, Claude ordnet danach ein), „Tippen“ daneben.
- **Projekte:** Kennzeichen „intern“ oder „privat“ neben der Phase (Schreibtisch-Kopf, Projektleiste). Steht als `kennzeichen:` im Projektkopf, mit Papierkorb-Kopie.
- **Schreibtisch:** Die Kachelreihe oben (Termin, Frist, Zusagen, Kontakt) ist weg. Nächster Termin und nächste Frist stehen klein in der Statuszeile, die Frist mit Ampel (rot unter 3 Tagen, gelb bis eine Woche, grün später). Rechts eine neue Karte „Nächster Termin“ mit Briefing-Links. Alle Karten rechts lassen sich einklappen, der Zustand bleibt gemerkt. Die Linse zeigt beim Überfahren sofort, wer welche Rolle trägt.
- **Einstellungen › Vault und Ordner:** Knopf „Im Explorer öffnen“.
- **Piktogramme:** neu „Handbuch“ und „Gruppe“ (Termine mit mehreren Menschen); die Einzelperson bleibt für Kontakte.

## Neu in 2.0.23

Ergebnis einer vollständigen Prüfung (Backend, Oberfläche, Arbeitsabläufe):
- Projektphase lässt sich wieder ändern (Schreibtisch, Projektmenü, Board, Datenbank). Der Abgleich hielt die eigene Änderung der App für eine Handänderung und setzte die alte Phase zurück. Jetzt merkt sich die App, was sie zuletzt in den Projektkopf geschrieben hat; nur echte Änderungen in Obsidian gelten als Handänderung. Auch die falschen Hinweise „von Hand geändert“ bei Beteiligten entfallen.
- Die bunten Avatare s1–s12 lassen sich speichern.
- Notiz-Editor: Esc, Klick neben den Dialog oder „Abbrechen“ fragen nach, bevor ungespeicherter Text verworfen wird.
- Gleichzeitiges Speichern derselben Notiz überschreibt nichts mehr still (Prüfung unter der Schreibsperre).
- „Ordnerstruktur ergänzen“ legt im bisherigen Vault keine Ordner Projekte/Tage/Inbox mehr an; ein leerer Ordner „Projekte“ schaltet den Vault nicht mehr um.
- Daily Notes im bisherigen Vault folgen der Einstellung „Unterordner“.
- Sicherheit: Vorlagenordner nur innerhalb des Vaults, Upload nur in den Vault, App-Symbol nur als echtes PNG, Sicherungen von Profilbild/Symbol überschreiben sich nicht.
- Aufgabe löschen nur bei Aufgabenzeilen, Datum beim Bearbeiten geprüft, leeres Diktat abgelehnt, Zusage nicht doppelt erledigt, leerer Verweis abgelehnt.
- Aufgaben-IDs: Zusagen und Briefings bleiben ohne ID, das Verzeichnis speichert den Aufgabentext.
- Board-Vorschläge behalten den Projektnamen im Satz.
- Auftrag im Diktat wird auch mit Verb am Satzende erkannt („… eine Präsentation erstellen“), „Briefing“ ist kein Brief.
- Suche findet auch Projekte interner Organisationen. Organisation löschen erklärt vorher, was noch dranhängt. Die Hauptnotiz eines Projekts führt beim Löschen zu „Ganzes Projekt in den Papierkorb“.
- Einleitungssatz im Brain Dump zählt nicht mehr als Eintrag. Falsche Eingaben ergeben verständliche Meldungen statt Serverfehler; Dateien, die nicht UTF-8 sind, bekommen einen Hinweis.
- Datenprüfung: Organisationen mit Punkt am Ende („e.V.“) ohne falschen Ortshinweis; neue Organisation meldet den gespeicherten Namen.

## Neu in 2.0.22

- Zwölf bunte Avatare im Stil „Siebdruck“ (Raumfahrt, Fuchs, Eule, Axolotl, Kaktus, Kaffeetasse, Klebezettel, Wolke, Glühbirne, Planet, Monster, Bildschirm). Sie stehen in Einstellungen › Profil & Avatar ganz vorn, die bisherigen bleiben wählbar.

## Neu in 2.0.21

- Neue Piktogramme im Stil „Siebdruck“ (schwarze Kontur, versetzte gelbe Fläche, leichter Hand-Schwung) im Menü, in den Seitenköpfen, auf Karten, Knöpfen und in der Werkzeugleiste. Claude hat ein eigenes Zeichen. In sehr kleinen Größen ohne Hand-Schwung.

## Neu in 2.0.20

- Erledigte Aufgaben in Notizen und im Editor erscheinen wieder als durchgestrichene Zeile statt als Kasten.
- Wissensnetz: Die Suche zählt die Treffer, findet auch Kunden, Personen und Tags, und Enter zoomt auf die Treffer.
- Daily Notes: Ein Klick auf den Titel einer Karte öffnet die Notiz.

## Neu in 2.0.19

- „Fragen“ und andere Claude-Aufträge im Schreibtisch lesen jetzt auch die Daily-Note-Abschnitte zum Projekt mit.
- Kontakte › Kunden im work/place zeigt nur Organisationen aus der Datenbank. Übrig gebliebene Ordner unter Projekte erscheinen nicht mehr als Kunden.

## Neu in 2.0.18

- „Auftrag starten“ an einer Aufgabe übernimmt jetzt immer deren Text (vorher blieb der Text des letzten Auftrags stehen).
- Auftrag an Claude erkennt Word richtig, auch wenn der Projektname „Präsentation“ enthält. „Seiten“ heißt Word, „Folien“ heißt PowerPoint. Die Art (Angebot, Protokoll, Brief) wird unabhängig vom Format erkannt.
- „Statusbericht schreiben lassen“ öffnet denselben Auftrag-Dialog mit Vorlage, Wissen und Sprache.
- Diktat zum Projekt: Aufgaben stehen nur noch in der Projektnotiz, die Daily Note bekommt einen Verweis statt einer Kopie.
- Notizen, die mit einem unsichtbaren BOM-Zeichen beginnen (manche Windows-Editoren), werden wieder als Projekt, Person oder Organisation erkannt.

## Neu in 2.0.17

- Auftrag an Claude wählt die passende Vorlage vor: Master- und Vorlagen-Dateien vor Abschlussfolien, Bibliotheken und Beispielen; bei Word die Vorlage zur Art (Konzept, Brief, Protokoll).
- „im Vault“ im Auftragstext schaltet „Ganzer Vault“ ein.
- Aufgaben wie „PowerPoint erstellen“ haben im Schreibtisch den Knopf „Auftrag starten“.
- Daily-Abschnitte zählen fürs Projekt, wenn die Überschrift genau der Projektname ist oder darunter „Projekt: [[…]]“ steht (so schreibt es das Diktat). Verweise auf „! Projektname“ werden erkannt.

## Neu in 2.0.16

- „Auftrag an Claude“ je Projekt: ein Fenster für alles, was Claude erstellen soll, getippt oder gesprochen (Knopf „Sprechen“). work/place liest Format (PowerPoint/Word), Art, Umfang („höchstens 10 Folien“) und Vorlage aus dem Text, alles bleibt korrigierbar. Wissen: immer der Projektordner, dazu das letzte Gespräch und auf Wunsch der ganze Vault.
- Knöpfe entwirrt: „Notiz sprechen“ (was passiert ist → Aufgaben, Zusagen, Notiz), „Auftrag“ (etwas erstellen lassen), oben „Diktat“ für die Daily Note. Die Leiste unten heißt „Auftrag an Claude“ und hat ein eigenes Mikrofon.
- Steckt in „Notiz sprechen“ ein Erstellungs-Auftrag, bietet work/place an, ihn direkt als Auftrag zu starten.
- Projektwechsel bleibt flüssig, während Claude im Hintergrund arbeitet.

## Neu in 2.0.15

- Schreibtisch: unten rechts die Linse je Projekt (welche Rolle fehlt, wo ruht der Kontakt), mit Sprung ins Radar.
- Projektleiste: Menü ⋯ (auch Rechtsklick) mit Öffnen, Anheften, Phase, Archivieren und Papierkorb. Abgeschlossene Projekte stehen in einer eigenen Gruppe „Archiv“. Darstellungsfehler bei abgeschlossenen Projekten behoben.
- Projektkopf: größerer Titel, Kunde nur einmal und klickbar, Reiter als Umschalter.
- Datenprüfung liegt jetzt unter Einstellungen › Datenprüfung. Datenbank-Tabelle nutzt die volle Breite, die Typen sind deutliche Knöpfe.
- Themen: eigene Farbe je Thema, Rückblick (Daily Notes) und Ausblick (Termine, gestreift) klar getrennt, Klick auf ein Feld zeigt die Notizen oder Termine.
- Energie-Farben in Woche und Einstellungen wieder da.
- Heute: Notizen zu Terminen öffnen sich mit der eingestellten Ansicht; neuer Knopf „Einsprechen“ schreibt das Diktat direkt in die Terminnotiz.
- Papierkorb: automatische Aufräum-Einträge sind beschriftet, Einträge älter als 90 Tage lassen sich ins „Papierkorb-Archiv“ verschieben (nichts wird gelöscht).

## Neu in 2.0.14

- Bisheriger Vault mit Datenbank: „00 Cockpit“ bleibt der Cockpit-Ordner. Bisher hat die App auf „System/“ umgeschaltet, nur weil dort die Datenbank liegt, und hat dann Kalender, Briefings und Zusagen nicht gefunden.
- Kein Absturz mehr, wenn ein Termin eine Person aus der Datenbank nennt, die noch kein Kontakt ist. Vorher blieben Projekte, Personen und Organisationen leer und die App lud endlos.
- Schneller: Im bisherigen Vault liest die App für work/place nur noch Organisationen, Personen, Termine, Projekte und Daily Notes und merkt sich unveränderte Dateien.
- Sonnenbrille sitzt bei Monster und Bildschirm richtig.

## Neu in 2.0.13

- Zwölf neue Avatare ohne Geschlecht: Raumfahrt, Fuchs, Eule, Axolotl, Kaktus, Kaffeetasse, Klebezettel, Wolke, Glühbirne, Planet, Monster, Bildschirm. Alle Tricks laufen auch hier.
- Das eigene Foto bewegt sich jetzt auch (neigen, nicken, springen, drehen, winken, Party …), aber nur ohne Gesichts-Extras. Beim Speichern legt work/place ein zweites Bild mit 30 % Reserve am Rand an, damit beim Drehen oder Springen keine Kanten sichtbar werden. Ältere Fotos werden dafür leicht vergrößert. Einstellung „Foto bewegen“.
- Lebendiger Ring ums Foto: atmet ruhig, pulsiert blau, solange Claude arbeitet, und zeigt Grün oder Rot wie die Statusanzeige. Einstellung „Lebendiger Ring“.
- Avatar aus dem Foto: Hautton und Haarfarbe werden aus dem Foto gelesen, Frisur, Bart und Brille wählst du selbst.
- Übernahme: Kundenordner gilt auch bei entschiedener Zuordnung als weiterer Name; Namen mit „/“ werden vorher gemeldet.

## Neu in 2.0.12

- work/place läuft auch direkt in einem bisherigen Vault mit nummerierten Ordnern (00 Cockpit, 01 Daily Notes, 02 Inbox, 03 Projekte). Die Datenbank liegt dann in `System/`, Organisationen und Personen bekommen eigene Ordner, Projektnotizen heißen weiter „! Projekt.md“, Kundenordner wie „Musterstadt (Stadt)“ bleiben und gelten als weiterer Name der Organisation. Der gewohnte Papierkorb bleibt.
- Übernahme: liest Institutionen.md und die Projektordner, Probelauf als Bericht, danach Aufbau der Datenbank mit Papierkorb-Kopie jeder Projektnotiz. Kontakte aus Projektköpfen werden Personen.
- Kontakte › Zu ergänzen: fehlende Organisation, Funktion, E-Mail, Beziehung, Kürzel, Ort und Beteiligte auf einer Seite nachtragen (Enter speichert).
- Im bisherigen Vault zählen Daily Notes, Gespräche und Artefakte ohne `typ` trotzdem richtig; die Datenprüfung meldet dort keine Dateien ohne `typ`.

## Neu in 2.0.11

- Fokus-Modus im Schreibtisch zeigt wieder den Inhalt (vorher dunkle, leere Fläche).
- „Daily Note öffnen“ und andere Öffnen-Knöpfe nutzen die eingebaute Ansicht, wenn der Arbeitsordner kein Obsidian-Tresor ist (vorher Fehlermeldung „Vault not found“).
- Papierkorb: Zahl im Menü zählt alle Einträge; die Seite zeigt die vollständige Liste, neueste zuerst, mit „Datei“ statt „Zeile“ bei Dateien.
- Schreibtisch: Spalten links und rechts per Griff verbreitern (Doppelklick setzt zurück, die Mitte bleibt immer sichtbar); Papierkorb-Symbol in der Dateiliste nicht mehr abgeschnitten.
- Gespräche und Notizen stehen nur noch im Reiter „Notizen“ (gruppiert), im Dateibaum als ein Verweis.
- „Dokument“ und „Statusbericht“ öffnen einen Dialog im Schreibtisch und fragen nach Word oder PowerPoint.
- Abhaken und „Auf morgen“ zeigen „Rückgängig“; die Aufgaben-ID bleibt am Zeilenende.
- Aufgabe ändern: wer nur die Frist ändert, behält Verweise und Formatierung im Text.
- Bearbeiteter Text im Schreibtisch wird beim Wechsel von Reiter, Projekt oder Seite gespeichert statt verworfen.
- Projekttermine bis 90 Tage voraus erscheinen im Schreibtisch (vorher nur 4 Tage).
- Neues Projekt: gleichzeitige Anfragen legen keinen doppelten Ordner mehr an; lehnt die Datenbank ab, bleibt kein verwaister Ordner.
- Phase im Kopf einer Projektnotiz von Hand geändert: wird übernommen. Andere von Hand geänderte Kopf-Felder werden mit Kopie im Papierkorb und Hinweis in der Datenprüfung zurückgesetzt.
- Board: pausierte Projekte nicht mehr unter „Ideen“, Zusagen nicht mehr als Karten, Karten behalten ihre Spalte über die Aufgaben-ID.
- „Dokument fertig“ nur, wenn die Datei wirklich entstanden ist.

## Neu in 2.0.10

- Feste Aufgaben-IDs: Jede Aufgabe trägt am Zeilenende eine Kennung wie „🆔 A-123“ (Format des Obsidian-Tasks-Plugins). Text und ID stehen in der Notiz, die Datenbank vergibt die Nummern (nie doppelt) und führt ein Verzeichnis, wo jede ID steht.
- Neue Aufgaben bekommen ihre ID sofort. Einstellungen › Datenbank › Aufgaben-IDs: Probelauf zählt Aufgaben ohne ID, der Sammellauf vergibt sie, vorher kommt jede Datei in den Papierkorb (Rückgängig dort). Vorlagen, Papierkorb, Sicherungen und Code-Blöcke bleiben unberührt.
- Die Datenprüfung meldet doppelte IDs (etwa nach Kopieren einer Zeile) und verschwundene Aufgaben.
- Das Board merkt sich Spalten über die ID. Eine Karte bleibt in ihrer Spalte, auch wenn sich der Text ändert.
- Ohne Datenbank (alter Vault-Modus) bekommen neue Aufgaben eine zufällige ID.

## Neu in 2.0.9

- Notizen bearbeiten ohne Markdown-Zeichen: Überschriften, Listen, Aufgaben mit Haken, Fett, Kursiv und Verweise sieht man so, wie sie gemeint sind. Leiste mit Absatz, Titel, Abschnitt, Liste, Aufgabe, Zitat, F, K und Verweis.
- Verlustfrei: Jede Zeile ist ein eigener Block. Zeilen, die du nicht anfasst, bleiben Zeichen für Zeichen gleich. Code, Tabellen und Eigenschaften bleiben Text.
- „Markdown anzeigen“ schaltet jederzeit auf den reinen Text um. Gilt im Schreibtisch und im Notizfenster.

## Neu in 2.0.8

- Aufgaben ist jetzt ein Board für alles: links Ideen und Anfragen/Angebote (farbige Karten), rechts deine Aufgaben in eigenen Spalten, ganz rechts immer „Erledigt“.
- Zahlenleiste oben: offen (davon in Arbeit), erledigt diese Woche, überfällig, Durchlaufzeit, Verteilung je Kunde. Die Zeiten zählen ab dieser Version mit.
- Spalten bekommen eine feste Rolle („in Arbeit“, „wartet“) und auf Wunsch eine Grenze, die nur warnt.
- Gruppieren nach Kunde oder Projekt, Filter „nur mit Frist“. „Beauftragt“ macht aus einer Anfrage ein Projekt mit Schreibtisch.
- Claude schlägt Aufgaben vor (Datei `System/Board-Vorschläge.md`, beschrieben in `System/Claude-Zugang.md`). Sie erscheinen gestrichelt und werden erst mit „Annehmen“ zur Aufgabe.
- Der Reiter „Pipeline“ entfällt, sein Inhalt steht im Board.

## Neu in 2.0.7

- Schreibtisch neu aufgebaut: links eine Projektleiste (Angeheftet, Gerade offen, Alle nach Kunde, einklappbar), oben Projektnummer, Phase als Auswahl, Ansprechperson und „läuft seit“.
- Eckdaten-Zeile: nächster Termin mit Briefing und Termin-Notiz, nächste Frist, offene Zusagen in beide Richtungen, letzter Kontakt. Leise Signale als schmale Leiste, die man ausblenden kann.
- Kompakte Werkzeugleiste in Gruppen: Erfassen (Aufnehmen, Notiz, Protokoll), Dateien (Ordner im Explorer, Hinzufügen, Suchen), Planen (Aufgabe, Termin, Vorbereiten), KI mit Claude (Dokument, Statusbericht, Fragen), Teilen (E-Mail-Entwurf), Mehr.
- Neu: Volltextsuche im Projekt, Webadressen im Projekt speichern (Abschnitt „Links“ der Projektnotiz), E-Mail-Entwurf an Projektbeteiligte (sendet nichts selbst).
- Linke Spalte mit Reitern Dateien (Filter, neue Dateien markiert, Webadressen), Notizen, Verlauf. Rechts Aufgaben, Zusagen, Menschen.
- Eigenschaften einer Notiz sind standardmäßig eingeklappt.

## Neu in 2.0.6

- Radar mit Ansichten: Überblick, Kunden, Projekte, Menschen, Themen. Jede Ansicht zeigt alle Einträge ihrer Art mit Trend-Pfeilen, Beschriftungen weichen einander aus, daneben „wärmer/kühler“ bzw. „mehr Bewegung/aus dem Blick“.
- Erste Linse „Projekt“: Für ein Projekt zeigt das Feld sechs Rollen (Entscheidung, Finanzen, IT, Politik, Fachseite, Umsetzung) mit den Personen des Kunden und des Teams. Rot = niemand bekannt (Feld-Lücke), orange = Kontakt ruht (Fluss-Lücke), daneben Karten mit dem nächsten Schritt. Die Rolle liest work/place aus der Funktion der Person.
- Im work/place-Ordner zählt das Radar jetzt Projekte und Personen aus der Datenbank. Spiegel-Dateien zählen nicht mit.

## Neu in 2.0.5

- Feste Nummern: Jedes Projekt, jede Organisation, Person und jeder Termin bekommt eine kurze laufende Nummer (P-12, O-3, K-27, T-5). Sie steht im Projektkopf, in der Datenbank-Ansicht und im Kopf der Dateien. Eine Nummer wird nie neu vergeben. Claude kann statt eines Namens auch die Nummer nennen.
- Themen steht jetzt unter Analyse.
- Checkboxen in Notizen lassen sich in der Ansicht direkt abhaken (vorher liegt eine Kopie im Papierkorb).
- Der Knopf zum Hinzufügen von Dateien zeigt einen Pfeil nach unten (Import).

## Neu in 2.0.4

- Neues Menü: Unter „Arbeit“ stehen Projekte, Aufgaben und Woche. „Projekte“ öffnet immer den Schreibtisch eines Projekts (Reiter Schreibtisch und Dokument erstellen).
- „Aufgaben“ hat zwei Reiter. Pipeline: Ideen, Anfragen und Angebote, die noch kein laufendes Projekt sind, dazu lose Aufgaben aus den Daily Notes. „Beauftragt“ macht daraus ein Projekt. Board: Kanban mit Backlog und eigenen Spalten (Namen, Reihenfolge, neue Spalten), Karten ziehen, auf „Erledigt“ ziehen hakt ab, Filter nach Kunde. Die bisherige Ansicht nach Datum bleibt als Umschalter. Die Spalte einer Karte steht nur im Datenordner, der Vault bleibt unverändert.
- Im work/place-Ordner ersetzt „Kontakte“ den Menüpunkt Kunden, mit den Reitern Kunden, Personen und Organisationen.

## Neu in 2.0.3

- Zugang für Claude: Im work/place-Ordner schreibt die App `System/Claude-Zugang.md` mit den genauen Befehlen (mit den Pfaden dieses Rechners), mit denen Claude Organisationen, Personen, Projekte und Termine anlegt und ändert. Jede Änderung läuft durch dieselbe Prüfung wie in der App und steht im Protokoll. JSON geht auch als Datei (`@datei.json`).

## Neu in 2.0.2

- work/place ohne dunkle Leiste links. Der Knopf „Projekte“ oben öffnet die Projektauswahl mit Suche und „Zuletzt geöffnet“ (Klicks darin gingen vorher nicht).
- Zurück und Vor wie im Browser: Maustasten 4/5 oder Alt+Pfeil links/rechts.
- Die Datenbank baut sich beim Öffnen eines work/place-Ordners selbst auf. Nur wenn die Prüfung etwas findet, zeigt Einstellungen › Datenbank die Funde und den Knopf „Trotzdem aufbauen“.
- Datenbank bearbeiten: Kunde, Organisation, Projekt und Personen werden beim Tippen vorgeschlagen.
- Wissensnetz: gleichmäßiger Zoom (auch mit Touchpad), passt sich der Fenstergröße an statt zu strecken.
- Einstellungen öffnen schneller (die Spracherkennung wird nur noch gesucht, nicht geladen).

## Neu in 2.0.1

- Behoben: Eine automatische Terminvorbereitung, die ohne Ergebnis endete (z. B. ohne Zugriff), wurde bei jedem Takt neu gestartet. Jetzt höchstens zwei Versuche je Termin.
- Automatische Claude-Läufe (Routinen und Vorbereitungen) laufen nur noch im eigenen Arbeitsbereich, nicht im Beispiel- oder Testordner (dort von Hand weiter möglich).

## Neu in 2.0.0 „work/place“

Die App heißt jetzt work/place. Programmordner, Datenordner und Verknüpfungen behalten den alten Namen, damit Updates und Einstellungen weiter funktionieren.

- Kern-Datenbank im work/place-Ordner (`System/kern.db`, SQLite): Organisationen, Personen, Projekte und Termine mit festen IDs und Regeln (Namen eindeutig, auch bei Groß/Klein und Umlauten; Ende nicht vor Beginn; eine Organisation mit Projekten oder Personen lässt sich nicht löschen). Notizen, Tage und Dokumente bleiben Markdown.
- Die App schreibt zu jedem Datensatz eine Markdown-Datei zum Lesen (`quelle: datenbank`). Text unter dem Kopf darf man dort ändern, er wird übernommen; ein Umbenennen der Datei in Obsidian auch. Alles andere ändert man im work/place oder unter Einstellungen › Datenbank.
- Einstellungen › Datenbank: Tabellen ansehen und korrigieren, Protokoll mit Rückgängig, Prüfung, CSV-Export und -Import mit festen Spalten (Probelauf zeigt vorher, was sich ändert; Semikolon oder Komma; Excel-sicher). Die Sicherung nimmt die Datenbank mit.
- „Neuer Kunde“ legt nur die Organisation an (Stammdaten), Ansprechpartner danach optional, kein Projekt automatisch. Organisationen haben eine Art (Kunde, Partner, Netzwerk, intern …); nur Kunden stehen in der Kundenliste. Seite Kontakte mit Organisationskarten.
- Projektseite: Personen getrennt nach „Im Projekt beteiligt“ und „Weitere bei <Kunde>“, Phase über das Menü, „+ Termin“. Termine kommen aus `Termine/`.
- Pipeline mit Phasenfiltern, Suche findet auch Personen und Organisationen, „Heute schreiben“ öffnet die Tagesnotiz, „Weiterarbeiten“ zeigt nur Projekte des aktiven Arbeitsbereichs.
- Projektordner und Datenbank bleiben im Abgleich: Löschen legt den Ordner in den Papierkorb, Wiederherstellen holt ihn samt Inhalt zurück. Fehlt der Projekte-Ordner oder ein großer Teil der Notizen (z. B. Sync läuft noch), ändert die App nichts und meldet es nur.
- Probelauf Übertragung: `python werkzeuge/uebertragung.py <Vault>` liest einen alten Vault und schreibt nur einen Bericht, was übernommen würde.
- Behoben: zahlreiche Funde aus zwei Prüfrunden (Namen mit Punkt am Ende wie „e.V.“, Windows-reservierte Namen, Dateien in Windows-1252, Kalender ohne Quelle ist gelb statt rot, Pfade beim Wechsel des Arbeitsbereichs, Schrift unter 12 px).

## Neu in 1.10.1

- Einstellungen › Entwickler: „work/place-Ordner (neue Datenstruktur)“ fügt einen vorhandenen work/place-Ordner als Arbeitsbereich hinzu oder legt in einem leeren Ordner den Beispieldatensatz an. Danach „Wechseln“.

## Neu in 1.10.0

Erster Baustein der neuen Datenbasis (work/place-Ordner) und das Menü wie vorher:

- Menü: „Themen“ heißt wieder Themen, Radar und Wissensnetz stehen wieder als eigene Gruppe „Analyse“ im Menü.
- work/place-Ordner (neue Datenstruktur): ein Ordner mit `Organisationen/`, `Personen/`, `Projekte/<Organisation>/<Projekt>/`, `Termine/`, `Tage/`, `Inbox/`, `System/`. Eine Datei je Ding, `typ:` im Frontmatter, Beziehungen nur als Verweis `[[Name]]` in eine Richtung. Erkennt das Cockpit so einen Ordner, liest es Personen, Projekte und Daily-Abschnitte nur noch aus Verweisen (`daten.py`), nichts mehr aus Fließtext.
- In einem work/place-Ordner schreibt „+ Person“ eine Personendatei, „Entfernen“ nimmt die Zuordnung zur Organisation oder zum Projekt heraus (die Datei bleibt), Projekte bekommen `phase:` und `beteiligte:`, der Papierkorb liegt unter `System/Papierkorb`.
- Neue Seite „Datenprüfung“ (nur im work/place-Ordner): doppelte oder ähnliche Personen, Personen ohne Organisation, Projekte ohne Kunde, Verweise ins Leere, Abschnitte ohne Verweis, bekannte Namen ohne Verweis (per Klick als Verweis setzen).
- Beispieldatensatz: `python werkzeuge/workplace_demo.py <Ordner>` legt einen work/place-Ordner mit erfundenen Namen an, zum Ausprobieren über Einstellungen › Entwickleransicht › Arbeitsbereich.
- Nach einer Änderung lädt das Cockpit zuverlässig den neuen Stand (auch wenn gerade schon neu gerechnet wurde).

## Neu in 1.9.0

work/place: ein Arbeitsplatz je Projekt, alles im Cockpit bearbeitbar, ohne Obsidian.

- Neue Seite „work/place“ (Menü Arbeit). Links die Projektleiste mit zuletzt geöffneten und angehefteten Projekten, das Raster zeigt alle Projekte nach Kunde (Strg+P). Oben die Werkzeuge: Aufnehmen, Dokument erstellen, Notiz, Aufgabe, Datei. Links Dateien, Notizen und Verlauf des Projekts, in der Mitte Lagebild oder das geöffnete Dokument als Reiter, rechts nächster Termin, Aufgaben, Zusagen, zuletzt Abgestimmtes und Ansprechpartner. Unten die KI-Leiste und der Zeitstrahl.
- Lagebild: Pinnwand mit Ziel und Kernbotschaft, „seit deinem letzten Besuch“, zuletzt bearbeitete Datei mit „Weitermachen“, Projekt-Puls der letzten Wochen, Abschnitte aus den Daily Notes und ein leises Signal (fehlende Vorbereitung, überfällige Aufgaben, alte Zusagen, lange Stille).
- Dokumente: Notizen direkt lesen und bearbeiten, PDF und Bilder sofort ansehen, Word und PowerPoint im Programm öffnen oder ein PDF daneben erzeugen. Dateien auf die Seite ziehen legt sie im Projekt unter Dokumente ab.
- Hinzufügen, ändern, löschen im Cockpit: Aufgaben (mit Frist, auf morgen, löschen), Gesprächsnotizen und Notizen, Pinnwand, Projektphase, neues Projekt mit allen Unterordnern, neuer Kunde. Löschen heißt Papierkorb: Dateien und ganze Projekte wandern dorthin und lassen sich mit „Zurücknehmen“ wiederherstellen.
- Diktat zum Projekt: Der Rohtext landet in der Daily Note, Claude legt daraus Aufgaben, Zusagen und eine Notiz im Projekt an. „Statusbericht schreiben lassen“ und die KI-Leiste erstellen Dokumente im Hintergrund, mit Frage nach der Vorlage, wenn Kunde und eigene Firma Vorlagen haben.
- Personen je Kunde richtig zugeordnet: Bisher bekam jeder Kunde eines Tages alle Kontakte aus dem Kopf der Daily Note. Jetzt zählen nur Personen aus der Tabelle Personen (Institutionen), die Kontakte der Projekte und Namen, die voll im Abschnitt zu diesem Kunden stehen (als Vorschlag). „+ Person“, „+ zuordnen“ und ✕ auf der Kunden-Seite und im work/place. Entfernte Personen stehen in der Tabelle „Nicht zuordnen“.
- Menü neu geordnet (9 statt 13 Einträge): Tag (Heute, Inbox), Arbeit (work/place, Woche, Aufgaben), Nachschlagen (Kunden, Daily Notes, Umfeld, Muster). Pipeline heißt „Nach Phase“ und die Werkstatt „Dokument erstellen“, beide als Reiter im work/place. News ist ein Reiter von Umfeld, Radar und Wissensnetz sind Reiter von Muster.
- Heute zeigt oben „Weiterarbeiten“ mit den letzten Projekten. Kunden-Seite: „+ Neuer Kunde“, „+ Projekt“, Projektname öffnet den work/place.
- Nach einer Änderung zeigt das Cockpit sofort den neuen Stand (die Daten werden neu gebaut, bevor die Ansicht lädt).

## Neu in 1.8.2

Klarere Bedienung (kleine Schritte aus der Prüfung der Nutzerführung):

- Spickzettel: Der farbige Fristen-Kasten unten ist weg. Zusagen und Fristen stehen auf „Heute“. Die Statuszeile unten erscheint nur noch bei einer echten Störung und sagt, was los ist („Claude: abgemeldet“, „Kalender nicht aktuell“).
- Farben: Rot heißt überall echte Störung, Grün heißt alles läuft. Orange und Gelb sind aus Status, Spickzettel, Energie-Legende und Radar verschwunden. Der Kalenderpunkt im Hauptfenster folgt derselben Regel wie die Ampel.
- Statt „Etwas läuft nicht“ steht oben der konkrete Grund. Die Einzelheiten zeigt der Tooltip.
- Begriffe: „Notiz“ heißt jetzt „Festhalten“, „Morgen“ heißt „Auf morgen“, „Anlegen“ heißt „Gesprächsnotiz anlegen“, „Zeit finden“ heißt „Einplanen“.
- Board: Die doppelte Kachelreihe oben ist weg. Sammelaktionen stehen in der jeweiligen Spalte und nur dann, wenn es dort etwas gibt. „geplant“ und „Frist“ als Text statt ⏳ und 📅.
- Inbox: Einsprechen steht bei den Sprachnotizen, der zweite Diktat-Block und der Knopf „Sortieren“ sind weg („Aufräumen“ oben erledigt alles).
- Leere Seiten bei Events, News und Kunden sagen, was zu tun ist, mit einem Knopf dorthin.
- Handbuch: Spickzettel-Seite erklärt die Farben.

## Neu in 1.8.1

Fehlerbehebung nach einem Gesamttest aller Funktionen. Keine neuen Funktionen.

- **Sicherungen:** Das Aufräumen alter Einzelkopien im Ordner `backup` stolperte über die Programmsicherungen der Updates. Etwa 30 Tage nach einem Update wären Erfassen, Abhaken und Diktat ausgefallen. Aufgeräumt werden jetzt nur noch eigene Einzelkopien, nach dem Datum im Namen. Frische Kopien älterer Notizen bleiben erhalten, Profilbilder werden nie gelöscht. Lange Notizpfade führen nicht mehr zu WinError 3.
- **Nur im Vault:** Die Pfadprüfung vergleicht jetzt Ordner statt Textanfänge. Ein Nachbarordner wie „Vault2“ ist nicht mehr erreichbar, Folgenotizen und Werkstatt-Ablagen bleiben im Vault.
- **Updates:** Versionsnummern werden als Zahlen verglichen (1.10.0 ist neuer als 1.9.0). Eingespielt wird nur eine neuere Version. Ohne Update-Quelle gibt es eine klare Meldung. Bricht ein Update ab, wird die Sicherung zurückgespielt. `.git` und Daten werden nicht mitkopiert.
- **Robuster beim Lesen:** Ein Tippfehler im Datum (z. B. `📅 2026-12-32` oder eine Daily Note `2026-02-30.md`) legt das Cockpit nicht mehr lahm. Kann der Vault nicht gelesen werden, zeigt die Ampel das. Frontmatter-Listen ohne Einrückung, Dateien in Windows-Kodierung, `~~~`-Codeblöcke und gleich benannte Projekte bei verschiedenen Kunden werden richtig gelesen. Im Dezember landen „bis 15.01.“, „KW 2“ und „Ende Januar“ im richtigen Jahr. Die Pipeline zeigt „Beauftragt“. Der Themenradar zählt die laufende Woche mit.
- **Kalender:** Andere Zeitzonen, `DURATION` und lange Ganztagstermine (z. B. Urlaub seit Wochen) stimmen. Eine frische calendar.ics ohne Online-Kalender färbt die Ampel nicht mehr rot.
- **Einstellungen:** Uhrzeiten, Arbeitszeit, Zahlen und Ordner werden geprüft, bevor sie gespeichert werden. Ein falscher Wert hält den Zeitplaner nicht mehr an. Ordnerangaben bleiben beim Teil-Speichern erhalten. Der Assistent übernimmt die eigene Arbeitszeit und zeigt seine Fehlermeldungen sichtbar.
- **Rückgängig und Papierkorb:** Rückgängig überschreibt keine Datei mehr, die seitdem geändert wurde. Gleiche Aufgabenzeilen haben eigene Kennungen. Ein Doppelklick speichert nichts doppelt. Das Protokoll einer Sammelaktion wird schon während der Aktion geschrieben. Beschädigte `state.json` oder `hints.json` werden vorher gesichert.
- **Diktat:** Während der Verschriftung startet keine zweite Aufnahme, das Mikrofon lässt sich immer stoppen. Scheitert die Spracherkennung, bleibt die Aufnahme in `aufnahmen/` im Datenordner erhalten.
- **Claude-Aufträge:** Nach 30 Minuten ohne Ende wird der Auftrag samt Unterprozessen beendet. Gescheiterte Routinen erscheinen in der Ampel. Der Wochentag im Auftrag steht auf Deutsch.
- **Werkstatt:** Gibt es den Dateinamen schon, wählt die App selbst „(2)“, und das PDF entsteht aus der richtigen Datei. Der PDF-Export schließt eine offene PowerPoint-Sitzung nicht mehr.
- **Installation und Export:** Ein abgeschalteter Autostart bleibt beim Update aus. Die Installation beendet keine fremden Programme mehr. Das Export-Paket enthält nur Programmdateien. Der lokale Server nimmt nur noch Anfragen an 127.0.0.1 und localhost an.

## Neu in 1.8.0

- **Werkstatt** (Menü Handeln): Claude baut Präsentationen, Konzepte, Angebote, Kurzpapiere, Briefe und Protokolle. Art wählen, Kunde und Projekt wählen, Auftrag einsprechen oder schreiben. Rechts schlägt das Cockpit die passenden Notizen vor (Projektnotiz, letzte Gespräche, Daily Notes), dazu kommen Zusagen, Vereinbartes, Ansprechpartner und offene Aufgaben des Kunden.
- **Vorlage wählen:** Hat der Kunde eigene Vorlagen, fragt die Werkstatt, ob Claude die des Kunden oder die eigene der Firma nimmt. Ohne Antwort startet nichts.
- **„In Claude erstellen“** öffnet die Claude-App mit dem fertigen Auftrag. **„Im Hintergrund erstellen“** lässt Claude Code unsichtbar arbeiten und meldet sich, wenn die Datei fertig ist. Ablage: `<Projekt>/Dokumente/JJ-MM-TT_<Titel>.pptx|docx`. Claude arbeitet immer auf einer Kopie der Vorlage, bestehende Dateien werden nie überschrieben.
- **PDF-Export** über Word bzw. PowerPoint: automatisch nach einem Hintergrundauftrag (Schalter „zusätzlich als PDF“) und als Knopf an jedem zuletzt erstellten Dokument. Das PDF entsteht neben der Datei.
- **Einstellungen › Vorlagen:** Firmenname, Vorlagenordner (wird sonst selbst gefunden, z. B. Ressourcen/Vorlagen), Vorlagen hineinziehen, je Vorlage festlegen, wofür sie ist. Eine Notiz im Vorlagenordner, deren Name mit „!“ beginnt, liest Claude vorher als Anleitung. Dazu Modell für Hintergrundaufträge (Sonnet oder Opus) und Schreibregeln.
- **Kunden:** Kasten „Vorlagen des Kunden“ (Ablage in `<Kunde>/Vorlagen`, hineinziehen oder Upload-Zeichen) und Knopf „Dokument erstellen“.

## Neu in 1.7.0

- **Neuer Bereich „Analyse“** in der Seitenleiste:
  - **Radar:** Kunden, Personen, Themen und Projekte auf einen Blick. In der Mitte steht, was gerade aktuell ist, außen, was lange her ist. Die Größe zeigt, wie oft etwas vorkommt, die Farbe den Trend (steigt, neu, gleichbleibend, nimmt ab, still geworden). Klick auf bis zu vier Punkte vergleicht sie: Verlauf über 12 Monate, wer und was sie verbindet und ob sie je zusammen vorkamen.
  - **Was leicht übersehen wird:** ruhig gewordene Kontakte, Themen im Kommen, Brückenpersonen zwischen Kunden, Themen über Kundengrenzen, Projekte aus dem Blick, Kunden, die an einer Person hängen, und ein auffälliger Schwerpunkt.
  - **Wissensnetz:** alle Notizen als Netz wie in Obsidian, mit Filtern nach Art, Zeitraum und Kunde, Personen und Tags als eigene Punkte, Suche, Umfeld einer Notiz aufklappen. Doppelklick öffnet die Notiz.
  - Beim ersten Öffnen liest das Cockpit alle Notizen, das kann bei großen Ordnern eine Minute dauern. Es liest nur.
- **Dateien direkt ins Projekt:** Auf der Kundenseite hat jedes Projekt ein Upload-Zeichen. Dateien landen ohne KI im Ordner „Dokumente“ des Projekts. Du kannst Dateien auch direkt auf ein Projekt ziehen.
- **KI-Zeichen:** Knöpfe, bei denen Claude arbeitet, tragen einen Funken und das Etikett „KI“. Solange Claude gerade arbeitet, leuchten sie.

## Neu in 1.6.7

- **Inbox statt Eingang:** Dateien und ganze Ordner einfach ins Cockpit ziehen, sie landen in Inbox Upload (nichts wird überschrieben). Der Knopf heißt jetzt „Aufräumen“. Auf Wunsch legt das Cockpit eine Desktop-Verknüpfung „Briefing Inbox“ an: Was du darauf ziehst, kommt in die Inbox.
- **Nur noch ein „Öffnen“:** Unter Einstellungen › Allgemein (und im Assistenten) wählst du „Notizen öffnen mit: Cockpit oder Obsidian“. Mit „Cockpit“ öffnet sich die Notiz in einer eingebauten Ansicht, dort kannst du sie auch bearbeiten. Vor jedem Speichern kommt eine Kopie in den Papierkorb. Wurde die Notiz inzwischen woanders geändert, speichert das Cockpit nicht und sagt Bescheid.
- **Einstellungen:** Speicherort und Ordner stehen jetzt unter „Vault & Ordner“, mit Knopf „Auswählen …“ (auch für OneDrive, Nextcloud usw.). Neu sind die Mittagspause (zählt nicht als freie Zeit), die Reihenfolge Name, Schreibweisen, Rolle mit Beispiel und eine Info zum Entwickler unter „Über & Update“.
- **Sicherung:** Unter Einstellungen › Sicherung packt das Cockpit den Vault stündlich, täglich oder wöchentlich als Zip in einen Ordner deiner Wahl. Alte Sicherungen bleiben liegen. Liegt der Vault in einem Cloud-Ordner, gibt es einen Hinweis auf mögliche Konfliktkopien.
- **Spracherkennung:** neues Modell „large-v3-turbo“ (sehr genau, noch flott). Außerdem bekommt die Erkennung Namen von Kunden, Personen und Projekten aus dem Vault mit, damit sie sie richtig schreibt.

## Neu in 1.6.6

- **Einstellungen übersichtlicher:** Die Bereiche sind in Gruppen geordnet (Ich, Arbeitsbereich, Termine, Claude, System). Oben gibt es eine Suche („Einstellung suchen …“), die direkt zur passenden Zeile springt und sie kurz markiert.
- **Neue Seite Ordnerstruktur:** zeigt, welche Ordner das Cockpit erwartet und welche schon da sind. Fehlende Ordner legt ein Knopf an. Nichts wird verschoben oder gelöscht.
- **Entwickleransicht** (einschalten unter „Über & Update“): Arbeitsbereiche wechseln und einen Testarbeitsbereich mit erfundenen Beispielen anlegen. Er liegt außerhalb des Programms und kommt nie ins Export-Paket oder nach GitHub. Solange er aktiv ist, zeigt unten ein oranger Hinweis „Arbeitsbereich: … · zurück wechseln“.
- **Spickzettel nur noch zum Lesen:** Die Gesprächspunkte stehen als einfache Liste unter „Worüber sprechen“, nicht mehr als Kästchen. Offene Aufgaben aus dem Projekt erscheinen dort nicht mehr; Vorbereiten und Bearbeiten passiert im Cockpit.

## Neu in 1.6.5

- **„Ich bringe ein“ und „Ich erwarte“ sind wieder da:** im Spickzettel als blauer und grüner Kasten, in der Terminansicht (Heute und Woche) als eigene Zeilen mit „eintragen“/„ändern“.
  - Deine Angaben stehen fett zuerst, darunter, was Claude in der Vorbereitung unter „Ich bringe ein“/„Ich schulde“ und „Ich erwarte“/„Ich will vom Gegenüber“ geschrieben hat.
  - Gespeichert werden sie wie die Hinweise und stehen in `00 Cockpit/Hinweise für Vorbereitungen.md`. Claude bekommt sie bei der Vorbereitung mit.
- Die mitgelieferte Vorlage für Einzelvorbereitungen nennt die Abschnitte jetzt „Ich bringe ein“ und „Ich erwarte“. Eine eigene Vorlage im Datenordner hat weiter Vorrang, die alten Abschnittsnamen werden ebenso erkannt.

## Neu in 1.6.4

- **„Vereinbart“ statt „Letzte Absprachen“, ohne Doppelungen:** Oben stehen die offenen Zusagen dieses Kunden aus `Zusagen.md` in beide Richtungen (Ich → Person, Person → mir, mit Frist). Darunter Vereinbarungen aus den Daily Notes, markiert als „offen“ oder „entschieden“. Was schon als Aufgabe oder Zusage existiert, erscheint dort nicht noch einmal.
- Die eigene Zusagen-Karte entfällt. Sie blieb vorher durch einen Fehler meist leer, weil die Zusagen nicht dem Kunden zugeordnet wurden. Jetzt zählen dafür die Quelle, die Personen und der Kundenname.
- Die Terminvorbereitung bekommt dieselbe Sicht: offene Zusagen und Vereinbartes.
- Ein eigenes Absprachen-Zeichen braucht es nicht. 🤝 wird weiter erkannt, ist aber nicht nötig.

## Neu in 1.6.3

- **Funktion per Klick eintragen:** Fehlt bei einem Ansprechpartner die Funktion, steht auf der Kundenseite „+ Funktion eintragen“. Das Cockpit schreibt sie in `Institutionen.md › Personen`, vorher kommt eine Kopie in den Papierkorb. Eine vorhandene Funktion wird nie überschrieben.
- **Absprachen sicher markieren:** Eine Zeile mit 🤝 oder beginnend mit `Absprache:` steht immer oben im grünen Kasten „Letzte Absprachen“.
- **Terminvorbereitung kennt den Kundenstand:** Claude bekommt beim Vorbereiten die letzten Absprachen, die Ansprechpartner mit Funktion und die offenen Aufgaben des Kunden mit. Einen eigenen Knopf „Kunde briefen“ gibt es bewusst nicht, damit nichts doppelt entsteht.

## Neu in 1.6.2

- **Kundenseite neu:** Kopf mit Siegel, Institution, Themen-Tags und vier Zahlen (Projekte, Aufgaben, Termine, Personen).
  - **Letzte Absprachen** als grüner Kasten: Sätze aus den Daily Notes mit „vereinbart“, „liefert“, „übernimmt“, „nächster Schritt“ und Ähnlichem.
  - **Projekte** mit Ampelpunkt, Status, offenen Aufgaben, Gesprächen, letzter Aktivität, Tags und Link zu den Folien.
  - **Aus den Daily Notes:** die Abschnitte, die den Kunden oder seine Projekte nennen. Mit Datum, Stichpunkten, Absprachen (grün), Aufgaben (orange) und Personen.
  - **Ansprechpartner** mit Kürzel-Kreis, Funktion und Rolle aus den Institutionen und der Angabe, wann zuletzt erwähnt.
  - Dazu nächste Termine, offene Aufgaben, Zusagen, Gesprächsnotizen und News, jeweils als farbige Karte mit Symbol.
- Die Seite liest nur, sie schreibt nichts in den Vault.

## Neu in 1.6.1

- **Spickzettel aufgeräumt:** Der nächste Termin steht jetzt über die volle Breite (vorher quetschte die Restzeit den Titel nach links). Oben Tag und Uhrzeit, rechts ein Zeit-Abzeichen („in 3 Tagen“, „morgen“, „in 25 Min“, beim laufenden Termin grün „noch 40 Min“). Darunter Kunde und „vorbereitet“ als kleine Etiketten, das Ziel als ruhiger Kasten.
- **Zwei klare Knöpfe:** „Im Cockpit“ und „In Obsidian“ (öffnet die Vorbereitung, sonst die Projektnotiz). Der doppelte Knopf „Unterlagen“ ist weg.
- **Ein Mikrofon statt drei:** Diktieren geht unten neben dem Eingabefeld. Danach wählst du Daily Note, Brain Dump oder Hinweis zum Termin. Läuft gerade ein Termin, wird es direkt eine Notiz dazu. Das Mikrofon oben erscheint nur noch in der kleinen Leiste. Tastenkürzel Strg+Alt+Leertaste bleibt.
- **Weniger Doppeltes:** „Claude abgemeldet“ steht nicht mehr dreimal da. Weitere Termine unter der Überschrift „Danach“.
- **Unten abgeschnitten behoben:** Nach jeder Größenänderung zeichnet sich das Fenster jetzt selbst neu, und es prüft alle paar Sekunden, ob die Höhe zum Inhalt passt.

## Neu in 1.6.0

- **Woche neu gestaltet:** höhere Stunden, eine feste Zeile für ganztägige Termine (dadurch kein Linienversatz mehr, z. B. am Do 17.12.), Kopfzeile mit Wochentag, Datum und freien Stunden, Kalenderwoche links oben, halbe Stunden gestrichelt. „Freie Zeit“ zeigt jeden Tag nur einmal, mit Datum.
- **Energie & Rhythmus (neue Einstellung):** Für jede Stunde hoch, mittel oder niedrig festlegen, mit Vorlagen (Morgenmensch, Mittagstief mit Abendschub, Abendmensch). Die Woche färbt die Stunden leicht und zeigt die Kurve an der Zeitachse. Vorbereitungs-Vorschläge landen bevorzugt in Stunden mit hoher Energie.
- **Quellen leichter erweitern:** Oben in jedem Bereich gibt es jetzt Knöpfe zum Hinzufügen. Sie öffnen ein kleines Fenster mit Testen und Hinzufügen.
  - News: „+ Eigene Quelle“, „+ Google-News-Suche“ (Suchbegriff eingeben, auf Wunsch gleich als Kunde in die Suchbegriffe) und „Aus Katalog wählen“ (Fachmedien, Bund und Verbände, Podcasts; vorhandene sind markiert).
  - Event-Feeds: „+ Event-Feed“ und Katalog.
  - Suchbegriffe: „+ Thema“, „+ Kunde“, „Themen-Vorschläge“ und „Region aus Bundesland“.

## Neu in 1.5.0

- **Einstellungen › Quellen: News & Events.** Drei Bereiche:
  - **News-Quellen:** alle Quellen aus `Quellen.md` mit Stand (Meldungen, leer, Fehler, Webseite ohne Feed). An- und ausschalten, testen, entfernen, neue Quelle hinzufügen (vorher testen geht auch). Ausgeschaltete Quellen bekommen den Status `aus` und werden nicht mehr abgerufen.
  - **Event-Feeds:** die Kalender-Feeds aus `Veranstaltungen.md › Feeds`, ebenso testen, entfernen, hinzufügen.
  - **Suchbegriffe & Region:** Region (Name und Orte), Themen, Kunden, Politik, Ausblenden. Das Cockpit ändert nur die Begriffslisten, deine Erklärtexte bleiben.
- Jede Änderung legt vorher eine Kopie der Datei in den Papierkorb, dort geht auch Rückgängig.
- **Region nicht mehr fest im Programm:** Der Filter bei News und Events heißt nach deiner Region aus den Suchbegriffen. Die Event-Themen kommen aus deinen Themen.
- **Fehler behoben:** Der Erklärtext über den Suchbegriffen in `Quellen.md` wurde bisher als eigenes „Thema“ mitgezählt.
- **Einrichtungsassistent:** neuer Schritt „Region & Themen“ mit Bundesland und Themen zum Ankreuzen.

## Neu in 1.4.4

- **Outlook-Farben im Cockpit:** Der veröffentlichte Kalender liefert keine Kategorien. Darum liest das Cockpit sie jetzt aus dem klassischen Outlook auf diesem PC, aber nur, wenn Outlook ohnehin geöffnet ist (es startet Outlook nie und ändert nichts). Die Termine bekommen in „Der Tag“ einen Farbpunkt und in der Woche einen farbigen Rand. Unter Einstellungen › Kalender stehen die gefundenen Kategorien mit Farbe. Mit dem neuen Outlook geht das nicht, weil es keine Schnittstelle dafür hat.

## Neu in 1.4.3

- **Avatar gleitet weich zurück:** Nach einer Bewegung sprang der Avatar teils hart zurück. Grund war ein Namenskonflikt mit dem Lade-Kreisel und der Diktat-Anzeige. Jetzt enden alle Bewegungen sanft.
- **Outlook-Kategorien:** Das Cockpit fragt Outlook beim Abruf nach den Kategorien (Farben) der Termine. Unter Einstellungen › Kalender steht, welche Kategorien ankommen. Lehnt Outlook das ab, läuft der Kalender wie bisher weiter.

## Neu in 1.4.2

- **Zwei neue Avatare:** hellblond mit kurzen Haaren und hellblond mit langen Haaren.
- **Mehr Verrücktes:** In der Stufe „verrückt“ kommt jetzt auch mal ein Rollo mit „Pause“ herunter. Der Avatar läuft aus dem Bild und kommt von der anderen Seite zurück, ein Ufo beamt ihn kurz weg, eine Blume wächst neben dem Ring, eine Regenwolke zieht über ihn, es gibt Party mit Hut und Konfetti, oder er duckt sich weg und ruft „Buh!“. Blume und Party gibt es auch in „lebhaft“.

## Neu in 1.4.1

- **Runde Ecke:** Der graue Bereich beginnt oben links jetzt mit einer weichen Rundung.
- **Avatar „verrückt“:** neue Stufe unter Einstellungen › Profil & Avatar. Der Avatar winkt mit der Hand aus dem Ring, greift an den Ring, springt heraus, dreht sich, setzt die Sonnenbrille auf, schläft ein, streckt die Zunge raus oder schickt Herzchen.
- **Avatar als App-Symbol:** Dein Avatar oder Foto erscheint in der Taskleiste, bei Alt+Tab, im Infobereich (mit Ampelpunkt) und im Spickzettel. Abschalten unter Einstellungen › Profil & Avatar › „Avatar als App-Symbol“. Ohne Avatar und Foto bleibt das Sechseck.

## Neu in 1.4.0

- **Foto oder Avatar:** Klick auf dein Bild oben links. Fotos lassen sich verschieben und zoomen. Alternativ zwölf Avatare (verschiedene Haut- und Haarfarben, ein Roboter), die blinzeln, zwinkern, den Kopf neigen und mit den Augen der Maus folgen. Wie oft und wie lebhaft: Einstellungen › Profil & Avatar.
- **Handbuch:** eigene Seite unten in der Seitenleiste, jede Seite mit Bildschirmfoto erklärt. Das „?“ oben rechts auf jeder Seite springt an die passende Stelle. Die Bilder zeigen einen Beispiel-Vault mit erfundenen Namen (`werkzeuge/handbuch_demo.py`).
- **Einrichtungsassistent:** startet von selbst, wenn noch kein Vault eingerichtet ist (bestehende Installationen merken nichts davon). Findet die Obsidian-Vaults auf dem Rechner, erkennt Daily Notes, Projekte, Inbox und Cockpit-Ordner, legt fehlende Ordner und Vorlagen an (nie überschreiben), auf Wunsch eine Grund-CLAUDE.md (`vorlagen/CLAUDE-Vorlage.md`), prüft Claude, testet den ICS-Kalenderlink und fragt Name, Rolle und Arbeitszeit ab. Neu starten unter Einstellungen › Über & Update.
- **Export-Paket:** Einstellungen › Über & Update › „Paket erstellen“. Zip mit Programm, Vorlagen, Routinen und Handbuch, ohne Einstellungen, Kalender-Links, Bilder oder Notizen.

## Neu in 1.3.2

- **Dein Cockpit:** Oben in der Seitenleiste stehen dein Foto und dein Name. Ein Klick auf das Bild öffnet den Dialog zum Ändern. Das Bild bleibt nur auf diesem Rechner (Datenordner, profilbild.jpg). Ein altes Bild wird nicht gelöscht, sondern unter backup/ abgelegt.
- **Heute-Kopf neu:** Kalenderblatt mit Kalenderwoche, Begrüßung, Fokus-Satz und drei Zahlen (Termine, zu tun, freie Stunden).
- Der graue Strich zwischen Seitenleiste und Kopfzeile ist weg.

## Neu in 1.3.1

- **Einstellungen im neuen Design:** eigene Seite im Cockpit (Allgemein, Kalender, Vorbereitung & Routinen, Erinnerungen, Spickzettel, Aufnahme & Claude, Über & Update).
- **Alte Oberfläche entfernt:** /vorher gibt es nicht mehr. Die alten Dateien liegen in `_Archiv/`.
- **Fehler behoben:** Sammelaktionen im Board brachen mit „WinError 3“ ab, weil die Kopien im Papierkorb zu lange Dateinamen hatten (Windows erlaubt 260 Zeichen). Kopien heißen jetzt kurz „01 Notizname.txt“, der volle Pfad steht im Protokoll.

## Neu in 1.3.0

- **Ampel:** Grün heißt „läuft“. Rot nur bei echter Störung (Claude abgemeldet, Kalender nicht erreichbar, Routine fehlgeschlagen). Gelb gibt es nicht mehr, auch nicht im Tray-Symbol.
- **Outlook-Abruf:** Oben im Cockpit steht, wann der Kalender zuletzt abgerufen wurde.
- **Seitenleiste:** farbige Symbole je Ebene, Events als Eintrittskarte, „Tage“ heißt jetzt „Daily Notes“.
- **Woche:** Zeitraster, Termine so lang wie ihre Dauer. Ganztägige Blöcke (z. B. PI-Planning) links, Termine darin rechts daneben.
- **Pipeline:** Phase aus dem Feld `status` der Projektnotiz (Idee, Gespräch, Angebot, Beauftragt). Aufgaben direkt abhaken oder auf morgen legen, „Vorbereiten“ öffnet ein Seitenfeld mit Zeitblock und „Plan mit Claude“.
- **Daily Notes:** Filter Woche, Monat, Jahr mit Kalender, Suche, ruhigere Kacheln (Personen, Tags, offene Aufgaben), Öffnen als Symbol. Liest 12 Monate zurück.
- **Spickzettel:** gelber Zielblock, Wer, Offen, Vorbereitet. Mond-Knopf oben für „Nicht stören“ (1 Stunde, bis morgen früh, aus). Wird beim Darüberfahren sofort deckend, auch ohne Klick. Passt seine Höhe an und wird nicht mehr abgeschnitten.
- **Fehler behoben:** Seiten scrollen wieder, Uhrzeit und Titel in der Liste kleben nicht mehr zusammen.

## Neu in 1.2.0: das große Cockpit

- **Hauptfenster neu:** Seitenleiste mit drei Ebenen. Handeln: Heute, Eingang. Planen: Woche, Board, Pipeline. Nachschlagen: Kunden, Tage, Themen, Events, News. Unten Papierkorb und Einstellungen. `Alt+1` bis `Alt+0` springen zu den Bereichen, `Strg+K` sucht.
- **Heute:** links der Tag (lange Termine rahmen die Termine darin ein), in der Mitte der ausgewählte Termin, rechts „Zu tun heute“. Klick auf einen Termin wechselt die Mitte. Den Fokus-Satz oben kannst du mit dem Stift ändern.
- **Vorbereitung großer Termine:** Das Cockpit liest deine Blocker aus Outlook (Vorbereitung, Arbeitsblock, Konzept …), ordnet sie Workshops, Vorträgen und Abgaben der nächsten drei Wochen zu und schlägt fehlende Zeit in freien Lücken vor. „Einplanen“ trägt den Block nur im Cockpit ein, nicht in Outlook.
- **Eingang:** Sprachnotizen, Brain Dump und Inbox Upload an einem Ort, ein Knopf „Alles verarbeiten“ (Auftrag `routinen/eingang.md`).
- **Board:** Sammelaktionen, zum Beispiel alle älteren Aufgaben auf einmal ins Archiv.
- **Papierkorb:** Jede Sammelaktion legt vorher Kopien und ein Protokoll unter `08 Lokale Dateien/Sicherungen/Cockpit-Papierkorb/` ab. Zurücknehmen mit einem Klick. Das Cockpit löscht nichts.
- **Bildschirm teilen:** Auch das Hauptfenster ist beim Teilen unsichtbar (wie der Spickzettel).

## Später etwas ändern

Claude ändert die Dateien in diesem Ordner und erhöht `version.txt`. In der App: Symbol unten rechts, Rechtsklick, „Nach Update suchen“. Vor jedem Update sichert die App das alte Programm unter `%LOCALAPPDATA%\Workplace\backup`.

## Entfernen

`Deinstallieren.cmd` entfernt Programm und Verknüpfungen. Deine Daten bleiben, außer du stimmst ausdrücklich zu.
