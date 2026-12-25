"""Impressum und Datenschutzerklärung der Website.

Die persönlichen Angaben des Anbieters stehen NICHT im Repository (Regel in CLAUDE.md), sondern in
website/recht.local.json (steht in .gitignore). Fehlt die Datei oder ein Feld, erscheint ein
gelber Platzhalter, damit nichts Unvollständiges unbemerkt online geht.

Felder in recht.local.json (alle Text):
  name, strasse, plz_ort, land, email, telefon (optional), website (z. B. https://www.example.org),
  website_text (Anzeigetext), hoster (Name und Anschrift des Hosters, sobald gewählt),
  aufsicht_name, aufsicht_url (Datenschutz-Aufsichtsbehörde am Sitz des Anbieters)
"""
import html
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
E = html.escape
STAND = {"de": "Stand: Dezember 2026", "en": "Last updated: December 2026"}


# Wortlaut abgestimmt mit README, LIESMICH und Handbuch-Kapitel „rechtliches“ (gleicher Text überall).
LIZENZ = "EUPL-1.2"  # Name der Lizenz, sobald gewählt und als LICENSE-Datei im Repo (z. B. "EUPL-1.2")
# Quelle: Hinweistexte des Namens-Threads vom 19.12.2026 (gleicher Wortlaut in README und Handbuch).
HINWEISE = {'de': [('Kostenlos und ohne Gewähr.', 'work/place wird unentgeltlich und so, wie es ist, zur Verfügung gestellt. Es gibt keine Zusage, dass die App fehlerfrei arbeitet, für einen bestimmten Zweck geeignet ist oder weiterentwickelt wird.'), ('Kein Support.', 'Für work/place gibt es weder Support noch persönliche Hilfe, weder bei der Einrichtung noch bei Fehlern. Ein Anspruch auf Beantwortung von Fragen, auf Fehlerbehebung oder auf Updates besteht nicht. Fehlerberichte und Vorschläge sind über GitHub willkommen, werden aber ohne Zusage einer Antwort gelesen.'), ('Haftung.', 'Die Nutzung geschieht auf eigene Verantwortung. Soweit gesetzlich zulässig, haftet der Herausgeber nicht für Schäden, die aus der Nutzung der App entstehen. Das gilt insbesondere für Datenverlust, beschädigte oder veränderte Dateien, entgangene Termine, fehlerhafte Inhalte und Folgeschäden. Die Haftung für Vorsatz und grobe Fahrlässigkeit sowie für Schäden aus der Verletzung von Leben, Körper oder Gesundheit bleibt unberührt.'), ('Eigene Datensicherung.', 'work/place liest und schreibt in deinem Notizordner. Sichere deine Daten regelmäßig selbst und unabhängig von der App.'), ('Inhalte der KI.', 'Texte, Vorschläge und Zusammenfassungen der KI können falsch oder unvollständig sein. Prüfe sie, bevor du dich darauf verlässt oder sie weitergibst. work/place ersetzt keine fachliche, rechtliche oder steuerliche Beratung.'), ('Dienste Dritter.', 'work/place nutzt Programme und Dienste anderer Anbieter, zum Beispiel für die KI und den Kalender. Für diese gelten deren eigene Bedingungen und Datenschutzregeln. Für deren Verfügbarkeit und Ergebnisse übernimmt der Herausgeber keine Verantwortung.'), ('Name und Logo.', '„work/place“ ist ein eigenständiges Projekt und steht in keiner Verbindung zu anderen Produkten oder Unternehmen mit gleichem oder ähnlichem Namen. Name und Logo sind nicht Teil der Lizenz für den Quellcode. Abgewandelte Fassungen müssen einen anderen Namen und ein anderes Logo tragen. Der Hinweis „basiert auf work/place“ ist erlaubt.'), ('Lizenz.', 'Der Quellcode steht unter der Lizenz [LIZENZ EINSETZEN]. Der vollständige Text liegt in der Datei LICENSE; alle Sprachfassungen der EUPL, auch die deutsche, sind gleich gültig. Name und Logo sind nicht Teil der Lizenz (Datei TRADEMARKS.md). Mitgelieferte Bestandteile anderer Urheber stehen unter ihren eigenen Lizenzen (Datei THIRD-PARTY-NOTICES.md).')], 'en': [('Free and without warranty.', 'work/place is provided free of charge and as is. There is no promise that the app works without errors, fits a particular purpose or will be developed further.'), ('No support.', 'There is no support and no personal help for work/place, neither for setup nor for errors. There is no entitlement to answers, fixes or updates. Bug reports and suggestions are welcome on GitHub, but are read without any promise of a reply.'), ('Liability.', 'You use the app at your own risk. To the extent permitted by law, the publisher is not liable for damage arising from the use of the app. This applies in particular to loss of data, damaged or changed files, missed appointments, incorrect content and consequential damage. Liability for intent and gross negligence and for injury to life, body or health remains unaffected.'), ('Your own backups.', 'work/place reads and writes in your notes folder. Back up your data regularly yourself, independently of the app.'), ('AI content.', 'Texts, suggestions and summaries from the AI can be wrong or incomplete. Check them before you rely on them or pass them on. work/place does not replace professional, legal or tax advice.'), ('Third-party services.', 'work/place uses programs and services from other providers, for example for the AI and the calendar. Their own terms and privacy rules apply. The publisher takes no responsibility for their availability or results.'), ('Name and logo.', '“work/place” is an independent project and is not connected to other products or companies with the same or a similar name. Name and logo are not part of the source code licence. Modified versions must use a different name and a different logo. The note “based on work/place” is allowed.'), ('Licence.', 'The source code is licensed under [INSERT LICENCE]. The full text is in the file LICENSE; all language versions of the EUPL are equally valid. Name and logo are not part of the licence (file TRADEMARKS.md). Bundled components by other authors remain under their own licences (file THIRD-PARTY-NOTICES.md).')]}
KURZ = {'de': 'work/place ist kostenlos und wird ohne Gewähr bereitgestellt. Es gibt keinen Support. Die Nutzung geschieht auf eigene Verantwortung. Soweit gesetzlich zulässig, haftet der Herausgeber nicht für Schäden oder Datenverluste. Bitte sichere deine Daten selbst. Mehr unter „Rechtliche Hinweise“.', 'en': 'work/place is free and provided without warranty. There is no support. You use it at your own risk. To the extent permitted by law, the publisher is not liable for damage or loss of data. Please back up your data yourself. More under “Legal notes”.'}


def gewaehr(lang):
    """Lange Fassung „Rechtliche Hinweise“; der Lizenzsatz bekommt den Platzhalter, bis LIZENZ gesetzt ist."""
    out = []
    for h, p in HINWEISE[lang]:
        p = E(p).replace("unter der Lizenz [LIZENZ EINSETZEN]", "unter der " + lizenz(lang)).replace("under [INSERT LICENCE]", "under the " + lizenz(lang))
        p = p.replace("[LIZENZ EINSETZEN]", lizenz(lang)).replace("[INSERT LICENCE]", lizenz(lang))
        out.append("<p><b>%s</b> %s</p>" % (E(h), p))
    return "".join(out)


def kurz(lang):
    """Kurzfassung ohne den Satz „Mehr unter …“, weil die Seite selbst darauf verlinkt."""
    k = KURZ[lang]
    for cut in (" Mehr unter", " More under"):
        if cut in k:
            k = k[:k.index(cut)]
    return E(k)


def lizenz(lang):
    if LIZENZ == "EUPL-1.2":
        url = "https://interoperable-europe.ec.europa.eu/collection/eupl/eupl-text-eupl-12"
        return '<a href="%s" rel="noopener">European Union Public Licence 1.2 (EUPL-1.2)</a>' % url
    if LIZENZ:
        return E(LIZENZ)
    return '<mark class="todo">%s</mark>' % ("[Lizenz noch offen]" if lang == "de" else "[licence not yet chosen]")


def load():
    f = HERE / "recht.local.json"
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _v(R, k, lang):
    if R.get(k):
        return E(R[k])
    return '<mark class="todo">%s</mark>' % ("[fehlt: %s]" % k if lang == "de" else "[missing: %s]" % k)


def _addr(R, lang):
    lines = [_v(R, "name", lang), _v(R, "strasse", lang), _v(R, "plz_ort", lang)]
    if R.get("land"):
        land = R["land"]
        if lang == "en":
            land = {"Deutschland": "Germany", "Österreich": "Austria", "Schweiz": "Switzerland"}.get(land, land)
        lines.append(E(land))
    return "<br>".join(lines)


def _mail(R, lang):
    if R.get("email"):
        enc = "".join("&#%d;" % ord(c) for c in R["email"])  # gegen einfache Adress-Sammler
        return '<a href="&#109;&#97;&#105;&#108;&#116;&#111;&#58;%s">%s</a>' % (enc, enc)
    return _v(R, "email", lang)


def _web(R, lang):
    if R.get("website"):
        return '<a href="%s" rel="noopener">%s</a>' % (E(R["website"]), E(R.get("website_text") or R["website"]))
    return _v(R, "website", lang)


def _missing(R):
    return [k for k in ("name", "strasse", "plz_ort", "email") if not R.get(k)]


def imprint(lang, repo_url):
    R = load()
    miss = _missing(R)
    tel = ""
    if R.get("telefon"):
        tel = ("<br>Telefon: %s" if lang == "de" else "<br>Phone: %s") % E(R["telefon"])
    if lang == "de":
        warn = "<p class='note'>Angaben unvollständig: %s. Vor der Veröffentlichung ergänzen.</p>" % ", ".join(miss) if miss else ""
        return f"""{warn}
<h2>Angaben gemäß § 5 Digitale-Dienste-Gesetz (DDG)</h2>
<p>{_addr(R, lang)}</p>
<h2>Kontakt</h2>
<p>E-Mail: {_mail(R, lang)}{tel}</p>
<p>Mehr über mich und meine Arbeit: {_web(R, lang)}</p>
<p class="note">Für die App gibt es keinen Support und keine Hilfe per E-Mail. Fehler kannst du auf <a href="{repo_url}/issues" rel="noopener">GitHub</a> melden.</p>
<h2>Verantwortlich für den Inhalt nach § 18 Abs. 2 MStV</h2>
<p>{_v(R, "name", lang)}, Anschrift wie oben.</p>
<h2>work/place ist kostenlose Open-Source-Software</h2>
<p>work/place wird kostenlos angeboten. Es gibt keinen Verkauf, kein Abonnement und kein Kundenkonto. Quellcode und Fehlermeldungen findest du auf <a href="{repo_url}" rel="noopener">GitHub</a>.</p>
<h2 id="rechtliches">Rechtliche Hinweise zur App</h2>
{gewaehr(lang)}
<h2>Haftung für Inhalte und Links</h2>
<p>Die Inhalte dieser Website wurden mit Sorgfalt erstellt. Für Richtigkeit, Vollständigkeit und Aktualität kann ich trotzdem keine Gewähr übernehmen. Diese Website verlinkt auf Seiten Dritter, vor allem auf GitHub. Für deren Inhalte sind die jeweiligen Anbieter verantwortlich. Zum Zeitpunkt der Verlinkung waren keine Rechtsverstöße erkennbar. Werde ich auf einen Rechtsverstoß hingewiesen, entferne ich den Link umgehend.</p>
<h2>Verbraucherstreitbeilegung</h2>
<p>Ich bin nicht bereit und nicht verpflichtet, an Streitbeilegungsverfahren vor einer Verbraucherschlichtungsstelle teilzunehmen.</p>
<h2>Urheberrecht und Bildnachweise</h2>
<p>Texte, Bilder und Filme dieser Website sind urheberrechtlich geschützt, soweit nicht anders angegeben. Alle Bildschirmfotos und Filme zeigen work/place mit erfundenen Beispieldaten, Namen und Firmen; Ähnlichkeiten mit echten Personen oder Unternehmen sind zufällig.</p>
<ul><li>Piktogramme: Fluent Emoji von Microsoft, MIT-Lizenz</li><li>Schriften: Inter und Inter Tight von Rasmus Andersson, SIL Open Font License 1.1, auf dieser Website selbst ausgeliefert</li></ul>
<p class="mute">{STAND[lang]}</p>"""
    warn = "<p class='note'>Details incomplete: %s. Complete before publication.</p>" % ", ".join(miss) if miss else ""
    return f"""{warn}
<h2>Information according to § 5 of the German Digital Services Act (DDG)</h2>
<p>{_addr(R, lang)}</p>
<h2>Contact</h2>
<p>Email: {_mail(R, lang)}{tel}</p>
<p>More about me and my work: {_web(R, lang)}</p>
<p class="note">There is no support and no help by email for the app. You can report bugs on <a href="{repo_url}/issues" rel="noopener">GitHub</a>.</p>
<h2>Responsible for the content under § 18(2) MStV</h2>
<p>{_v(R, "name", lang)}, address as above.</p>
<h2>work/place is free open-source software</h2>
<p>work/place is offered free of charge. There is no sale, no subscription and no customer account. Source code and bug reports are on <a href="{repo_url}" rel="noopener">GitHub</a>.</p>
<h2 id="rechtliches">Legal notes on the app</h2>
{gewaehr(lang)}
<h2>Liability for content and links</h2>
<p>The content of this website was created with care. Even so, I cannot guarantee that it is correct, complete and up to date. This website links to third-party sites, above all GitHub. Their providers are responsible for their content. No legal violations were apparent at the time of linking. If I am made aware of one, I will remove the link immediately.</p>
<h2>Consumer dispute resolution</h2>
<p>I am neither willing nor obliged to take part in dispute resolution proceedings before a consumer arbitration board.</p>
<h2>Copyright and credits</h2>
<p>Texts, images and films on this website are protected by copyright unless stated otherwise. All screenshots and films show work/place with made-up sample data, names and companies; any resemblance to real people or companies is coincidental.</p>
<ul><li>Pictograms: Fluent Emoji by Microsoft, MIT licence</li><li>Fonts: Inter and Inter Tight by Rasmus Andersson, SIL Open Font License 1.1, served from this website</li></ul>
<p class="mute">{STAND[lang]}</p>"""


def privacy(lang, repo_url):
    R = load()
    miss = _missing(R) + ([] if R.get("hoster") else ["hoster"])
    # Stand der Anbieterangaben 19.12.2026: umami.is/subprocessors und umami.is/umami-dpa.pdf (EU-Standardvertragsklauseln)
    umami_ort = {"de": "in den USA und in der EU. Umami nutzt dafür Unterauftragsverarbeiter wie Amazon Web Services, Cloudflare und ClickHouse. Umami verarbeitet die Daten in meinem Auftrag nach seinem Vertrag zur Auftragsverarbeitung (Art. 28 DSGVO). Grundlage für die Übermittlung in die USA sind die Standardvertragsklauseln der EU-Kommission (Art. 46 DSGVO)",
                 "en": "in the USA and the EU. Umami uses subprocessors such as Amazon Web Services, Cloudflare and ClickHouse. Umami processes the data on my behalf under its data processing agreement (Art. 28 GDPR). Transfers to the USA are based on the European Commission's standard contractual clauses (Art. 46 GDPR)"}[lang]
    hoster = E(R["hoster"]) if R.get("hoster") else _v(R, "hoster", lang)
    if R.get("aufsicht_name"):
        auf = '<a href="%s" rel="noopener">%s</a>' % (E(R.get("aufsicht_url") or "#"), E(R["aufsicht_name"]))
    else:
        auf = _v(R, "aufsicht_name", lang)
    if lang == "de":
        warn = "<p class='note'>Angaben unvollständig: %s. Vor der Veröffentlichung ergänzen.</p>" % ", ".join(miss) if miss else ""
        return f"""{warn}
<h2>Kurz gesagt</h2>
<p>Diese Website setzt keine Cookies und zeigt keine Werbung. Für eine zusammengefasste Besucherstatistik nutzt sie den Dienst Umami, der ohne Cookies arbeitet (Abschnitt 3). Du kannst die Statistik in deinem Browser abschalten. Schriften und Filme liefert die Website selbst aus. Die App work/place läuft auf deinem Rechner und hat kein Konto und keinen Server.</p>
<h2>1. Verantwortlicher</h2>
<p>{_addr(R, lang)}<br>E-Mail: {_mail(R, lang)}</p>
<p>Ein Datenschutzbeauftragter ist nicht vorgeschrieben und nicht benannt.</p>
<h2>2. Aufruf der Website und Server-Protokolle</h2>
<p>Beim Aufruf jeder Seite verarbeitet der Hoster technisch notwendige Daten: IP-Adresse, Datum und Uhrzeit, aufgerufene Adresse, übertragene Datenmenge, Statuscode, Browser und Betriebssystem sowie die zuvor besuchte Seite, sofern dein Browser sie mitschickt. Das ist nötig, um die Seiten auszuliefern und die Sicherheit und Stabilität des Betriebs zu gewährleisten.</p>
<p>Rechtsgrundlage ist Art. 6 Abs. 1 lit. f DSGVO (berechtigtes Interesse an einem sicheren, funktionsfähigen Angebot). Die Protokolle werden nach spätestens 14 Tagen gelöscht, außer ein Sicherheitsvorfall muss aufgeklärt werden.</p>
<p>Hoster: {hoster}. Mit dem Hoster besteht ein Vertrag zur Auftragsverarbeitung nach Art. 28 DSGVO.</p>
<h2>3. Besucherstatistik mit Umami</h2>
<p>Diese Website nutzt den Analysedienst Umami Cloud (Anbieter: Umami Software, Inc., USA; <a href="https://umami.is/privacy" rel="noopener">Datenschutzhinweise des Anbieters</a>). Beim Aufruf einer Seite lädt dein Browser ein Skript von cloud.umami.is. Dabei erhält der Anbieter technisch bedingt deine IP-Adresse. Das Skript übermittelt die aufgerufene Seite, die zuvor besuchte Seite, Browser, Betriebssystem, Gerätetyp, Bildschirmgröße, Spracheinstellung und das ungefähre Land.</p>
<p>Umami setzt keine Cookies und legt nichts auf deinem Gerät ab. Nach Angaben des Anbieters wird die IP-Adresse nicht gespeichert und es entstehen keine seitenübergreifenden Profile. Ich sehe die Ergebnisse nur zusammengefasst, zum Beispiel wie oft eine Seite aufgerufen wurde und über welche Seiten Besucher kommen.</p>
<p>Zweck ist, das Angebot anhand der Nutzung zu verbessern. Rechtsgrundlage ist Art. 6 Abs. 1 lit. f DSGVO (berechtigtes Interesse an einer datensparsamen Reichweitenmessung). Ort der Verarbeitung: {umami_ort}.</p>
<p>Du kannst der Statistik jederzeit widersprechen. Der folgende Knopf schaltet sie für diesen Browser ab. Er legt dazu im Speicher deines Browsers den Eintrag „umami.disabled“ an, danach sendet das Skript keine Daten mehr. Auch Werbe- und Trackingblocker verhindern die Messung.</p>
<p><button type="button" class="btn s" data-umami-optout data-on="Statistik wieder einschalten" data-off="Statistik in diesem Browser abschalten">Statistik in diesem Browser abschalten</button> <span class="mute" data-umami-state data-a="Die Statistik ist in diesem Browser eingeschaltet." data-d="Die Statistik ist in diesem Browser abgeschaltet."></span></p>
<h2>4. Keine Cookies, keine Werbung, keine weiteren fremden Inhalte</h2>
<p>Die Website setzt keine Cookies. Außer Umami bindet sie keine Inhalte von Drittanbietern ein: keine Werbung, keine Karten, Videos oder Schriften fremder Anbieter und keine Social-Media-Knöpfe.</p>
<h2>5. Download und Links zu GitHub</h2>
<p>Download, Quellcode und Fehlermeldungen liegen bei GitHub (GitHub, Inc., USA, ein Unternehmen von Microsoft). Erst wenn du einen Link zu GitHub anklickst, baut dein Browser eine Verbindung dorthin auf. Dann gelten die Datenschutzbestimmungen von GitHub. GitHub ist unter dem EU-US Data Privacy Framework zertifiziert. Diese Website überträgt selbst keine Daten an GitHub.</p>
<h2>6. Kontakt per E-Mail</h2>
<p>Schreibst du mir, verarbeite ich deine Adresse und deine Nachricht, um zu antworten (Art. 6 Abs. 1 lit. b oder f DSGVO). Ich lösche die Nachricht, wenn sie erledigt ist und keine Aufbewahrungspflicht besteht.</p>
<h2>7. Die App work/place</h2>
<p>work/place läuft auf deinem Rechner. Es gibt kein Konto und keinen Server von work/place, und work/place sendet keine Nutzungsdaten an mich. Deine Notizen, Einstellungen und die Datenbank bleiben auf deinem Gerät.</p>
<p>Ins Internet gehen nur die Suche nach Updates bei GitHub (ab Werk täglich, abschaltbar) und die Abrufe, die du selbst einrichtest: Kalender-Link, News-Quellen, verbundene soziale Netzwerke und der KI-Assistent, wenn du ihn angemeldet hast. Für diese Dienste gelten die Bedingungen und Datenschutzbestimmungen des jeweiligen Anbieters. Verantwortlich für deren Nutzung bist du selbst, so wie bei jeder anderen Software auf deinem Rechner.</p>
<h2>8. Deine Rechte</h2>
<p>Du hast das Recht auf Auskunft (Art. 15 DSGVO), Berichtigung (Art. 16), Löschung (Art. 17), Einschränkung der Verarbeitung (Art. 18), Datenübertragbarkeit (Art. 20) und Widerspruch gegen Verarbeitungen auf Grundlage berechtigter Interessen (Art. 21). Eine formlose E-Mail genügt.</p>
<p>Du kannst dich außerdem bei einer Datenschutz-Aufsichtsbehörde beschweren (Art. 77 DSGVO), etwa bei der für mich zuständigen: {auf}.</p>
<h2>9. Pflicht zur Bereitstellung und automatisierte Entscheidungen</h2>
<p>Du musst keine Daten angeben. Ohne die technischen Daten aus Abschnitt 2 lässt sich die Website aber nicht ausliefern. Automatisierte Entscheidungen oder Profiling finden nicht statt.</p>
<p class="mute">{STAND[lang]}</p>"""
    warn = "<p class='note'>Details incomplete: %s. Complete before publication.</p>" % ", ".join(miss) if miss else ""
    return f"""{warn}
<h2>In short</h2>
<p>This website sets no cookies and shows no advertising. For aggregated visitor statistics it uses the cookieless service Umami (section 3). You can switch the statistics off in your browser. Fonts and films are served by the website itself. The work/place app runs on your computer and has no account and no server.</p>
<h2>1. Controller</h2>
<p>{_addr(R, lang)}<br>Email: {_mail(R, lang)}</p>
<p>A data protection officer is not required and has not been appointed.</p>
<h2>2. Visiting the website and server logs</h2>
<p>Whenever a page is requested, the host processes technically necessary data: IP address, date and time, requested address, amount of data transferred, status code, browser and operating system, and the referring page if your browser sends it. This is needed to deliver the pages and to keep the service secure and stable.</p>
<p>The legal basis is Art. 6(1)(f) GDPR (legitimate interest in a secure, working service). Logs are deleted after 14 days at the latest unless a security incident has to be investigated.</p>
<p>Host: {hoster}. A data processing agreement under Art. 28 GDPR is in place with the host.</p>
<h2>3. Visitor statistics with Umami</h2>
<p>This website uses the analytics service Umami Cloud (provider: Umami Software, Inc., USA; <a href="https://umami.is/privacy" rel="noopener">provider's privacy notice</a>). When you open a page, your browser loads a script from cloud.umami.is, and the provider technically receives your IP address. The script transmits the page you open, the referring page, browser, operating system, device type, screen size, language setting and approximate country.</p>
<p>Umami sets no cookies and stores nothing on your device. According to the provider, the IP address is not stored and no cross-site profiles are created. I only see aggregated results, for example how often a page was viewed and which sites visitors come from.</p>
<p>The purpose is to improve the website based on how it is used. The legal basis is Art. 6(1)(f) GDPR (legitimate interest in privacy-friendly audience measurement). Place of processing: {umami_ort}.</p>
<p>You can object to the statistics at any time. The following button switches them off for this browser. It stores the entry “umami.disabled” in your browser's storage, after which the script sends no data. Ad and tracking blockers also prevent the measurement.</p>
<p><button type="button" class="btn s" data-umami-optout data-on="Switch statistics back on" data-off="Switch off statistics in this browser">Switch off statistics in this browser</button> <span class="mute" data-umami-state data-a="Statistics are switched on in this browser." data-d="Statistics are switched off in this browser."></span></p>
<h2>4. No cookies, no advertising, no other third-party content</h2>
<p>The website sets no cookies. Apart from Umami it embeds no third-party content: no advertising, no maps, videos or fonts from other providers and no social media buttons.</p>
<h2>5. Download and links to GitHub</h2>
<p>Download, source code and bug reports are hosted on GitHub (GitHub, Inc., USA, a Microsoft company). Only when you click a link to GitHub does your browser connect there, and GitHub's privacy policy then applies. GitHub is certified under the EU-US Data Privacy Framework. This website itself sends no data to GitHub.</p>
<h2>6. Contact by email</h2>
<p>If you write to me, I process your address and message in order to reply (Art. 6(1)(b) or (f) GDPR). I delete the message once it has been dealt with and no retention obligation applies.</p>
<h2>7. The work/place app</h2>
<p>work/place runs on your computer. There is no work/place account and no work/place server, and work/place sends no usage data to me. Your notes, settings and database stay on your device.</p>
<p>Only the connections you set up yourself go online: calendar link, news sources, the update check on GitHub, connected social networks and the AI assistant if you have signed in. The terms and privacy policies of the respective providers apply to these services. You are responsible for using them, as with any other software on your computer.</p>
<h2>8. Your rights</h2>
<p>You have the right of access (Art. 15 GDPR), rectification (Art. 16), erasure (Art. 17), restriction of processing (Art. 18), data portability (Art. 20) and to object to processing based on legitimate interests (Art. 21). An informal email is enough.</p>
<p>You may also lodge a complaint with a data protection supervisory authority (Art. 77 GDPR), for example the one responsible for me: {auf}.</p>
<h2>9. Obligation to provide data and automated decisions</h2>
<p>You do not have to provide any data. Without the technical data in section 2, however, the website cannot be delivered. There is no automated decision-making or profiling.</p>
<p class="mute">{STAND[lang]}</p>"""
