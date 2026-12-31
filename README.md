<img src="web/bilder/workplace-logo.svg" alt="work/place" width="240">

# work/place

**English** · [Deutsch](README.de.md)

A desktop app for Windows and macOS (preview) that reads your Obsidian vault and your calendar and uses Claude to prepare meetings, file dictated notes and draft documents.

**More on the website: [www.workplace-app.de](https://www.workplace-app.de/en/)**

- [All features](https://www.workplace-app.de/en/features.html) with pictures and explanations
- [Films](https://www.workplace-app.de/en/#filme): a day with work/place and the features explained (captions in German, no sound)
- [Complete manual](https://www.workplace-app.de/en/manual/index.html), including every setting
- [Download](https://www.workplace-app.de/en/download.html)

![Project page with sample data](website/bilder/en/wp.jpg)

*All screenshots show a sample vault with invented names. Its notes are in German, the interface is set to English.*

## The idea

work/place was created to make a second brain of Markdown files visible and to work in it. Notes, meetings, people, tasks and documents of a project are kept together. You work on the content, and documents and presentations are results of it. If you already keep an Obsidian vault, you can use it as it is.

- **Who it is for:** people with many meetings, clients and projects who keep their notes in Markdown.
- **What it works on:** an ordinary folder of Markdown files. Obsidian is not required. Both programs can work on the same folder side by side.
- **AI:** Claude by Anthropic, through Claude Code and your own paid account. Meetings, tasks, notes and dictation also work without AI.
- **Licence:** EUPL-1.2, free of charge, no support.

## What it does

- **Prepares meetings:** goal, people, open points and the last conversation are ready before the meeting. A small window (the cheat sheet) shows them while you talk.
- **Takes dictation:** one button for everything, and speech recognition runs on your computer. Claude turns it into tasks, meetings, notes and orders for documents in the right project. Only what you confirm is saved.
- **Records conversations:** with the consent of everybody involved, a transcript with separate voices is created on your computer. Claude summarises and suggests tasks, meetings and notes, and only what you accept is saved. If you like, a conversation stays entirely without AI.
- **Tracks tasks and commitments:** the open items of all projects on one page. Ticks made in Obsidian, on the phone and in the app are kept in sync.
- **Gathers projects:** situation, open items, documents, meetings and people of a project on one page, plus planning with work packages, board, team and evaluation.
- **Controlling:** offers, order backlog, revenue, open invoices and utilisation of all projects, plus all offers and invoices by year and client.
- **Drafts documents:** texts and presentations from your notes and templates. You say what should change, and work/place keeps a copy first.
- **Looks after contacts:** last contact, open commitments and next meeting for each client, with a hint when things have gone quiet. Existing address books from iPhone and Outlook come in as a file. An address book in a Nextcloud can be read every hour, without changing anything there.
- **Radar:** news, events and tenders from sources you choose.
- **Time travel and work review:** fly through your past weeks, view a project as a path, rediscover important moments as pictures and think ahead, play your own year as a jump-and-run, see where your work went.
- **Phone:** a web app on your own web space, end-to-end encrypted. It is currently in German only.

| Cheat sheet | Editor |
|---|---|
| ![Cheat sheet](website/bilder/en/spick.jpg) | ![Editor](website/bilder/en/dokfenster.jpg) |

What runs automatically, when, and from which source is listed in [docs/automation.md](docs/automation.md). Suggestions are saved only after you agree.

## What leaves your computer

- Notes, database and settings stay on your computer. work/place has no account, no server and no usage statistics.
- **AI tasks send content to Anthropic in the USA.** That includes the task and the notes Claude reads for it, personal data among them. It also applies to automatic routines, which you can switch off one by one. Your contract and account settings determine what Anthropic may do with the data.
- You set up the other connections yourself: calendar link, news sources, connected social media channels, phone app. work/place queries OpenStreetMap for the locations of organisations. By default it asks GitHub for the latest version once a day (adjustable, or off, under Settings › About & update). It downloads a speech model once, at the first dictation, and at the first recorded conversation the parts that tell voices apart (from PyPI and GitHub).

## Requirements

- **Windows 10 or 11**, or **macOS 12 (Monterey) or later** (the Mac version is a preview, see [On a Mac](#on-a-mac-preview))
- **Python 3.10 to 3.13.** If it is missing, the installer offers to install Python 3.12 with `winget`.
- **A folder for your notes.** An existing Obsidian vault works. The setup assistant can also create the folders it needs.
- **Claude with a paid plan** (Pro, Max, Team or Enterprise) or a Console account with credit, for preparations, briefings and documents. The free plan is not enough. The setup assistant installs Claude Code with one click, without administrator rights, and you sign in once in the browser.
- **Other AI providers** are not built in. work/place calls the `claude` command. Contributions that add another provider are welcome.
- **Optional:** a calendar link (published Outlook calendar or ICS).
- About 1 GB of free space. The speech model takes about 500 MB of it.

## Install

1. [Download the latest version](https://github.com/42cm/workplace/releases/latest/download/workplace-main.zip) and unpack it, for example to `Documents\Workplace`.
2. Double-click **`Installieren.cmd`** (German for “install”). Windows may ask whether the file is allowed to run.
3. An installation window opens. It looks for Python, sets up its own environment, creates shortcuts (Start menu, desktop, autostart if you like) and starts the app. The first time takes a few minutes.
4. The **setup assistant** opens on first launch:
   - It asks for the language: German, English or the system language.
   - You decide whether to look at an **example** first or start with your own notes right away. The example is an invented consulting firm in its own folder; a tour with eight stations shows the most important pages. It needs neither AI, calendar nor notes of your own.
   - For your own notes it finds the vaults on your computer; you choose one or create a new folder.
   - It recognises daily notes, projects and inbox, and adds missing folders and templates. It never overwrites existing files.
   - On request it adds a basic `CLAUDE.md` with rules for the AI to your vault.
   - It installs Claude Code if needed, opens the sign-in and runs a short test.
   - If your folder already holds notes about clients, projects and people, it reads them once on request and suggests entries for the database, each with its source. It makes a backup and takes over only what you confirm.
   - It then covers profile, appearance, energy & rhythm, calendar, news & events and backup. A guide explains where to find the calendar link in Outlook, Google, Apple and Nextcloud.
   - It ends with an overview of preparation, routines, reminders and the cheat sheet. You can skip every step except the notes folder.

You can restart the assistant under **Settings › About & update**.

## On a Mac (preview)

The Mac version uses the same code as Windows. It is installed and started automatically on a GitHub Mac runner to check changes, but has had little everyday use.

1. Install **Python 3.10 to 3.13** from [python.org](https://www.python.org/downloads/macos/) or with `brew install python@3.12`.
2. [Download the latest version](https://github.com/42cm/workplace/releases/latest/download/workplace-main.zip) and unpack it.
3. Right-click **`Installieren (Mac).command`** and choose Open, or run `sh install.sh` in the folder.
4. The script builds **Workplace.app** in `~/Applications`, turns on autostart and starts the app.
5. macOS asks for the **microphone** at the first dictation. For the **keyboard shortcuts** (⌃⌥ Space, ⌃⌥N, ⌃⌥C, ⌃⌥H), allow work/place under System Settings › Privacy & Security › Accessibility. It may be listed as “Python”.

Differences from Windows:

- Calendars come in through an ICS link. A calendar published from Outlook works too.
- Notifications have no buttons.
- PDFs from Word and PowerPoint files need LibreOffice.
- The app is not signed by Apple. The installer builds it on your Mac and removes the download mark so that macOS lets it start.

## Where your data is stored

| What | Windows | Mac |
|---|---|---|
| Program | `%LOCALAPPDATA%\Programs\Workplace` | `~/Applications/Workplace.app` |
| Settings, calendar link, news, logs | `%LOCALAPPDATA%\Workplace` | `~/Library/Application Support/Workplace` |
| Your notes | in your vault, as before | in your vault, as before |

The program runs only on your computer (`http://127.0.0.1:8765`). work/place writes to the vault for tasks, dictation, conversation notes, contacts, calendar and news overviews, and files that the AI creates or changes. It never permanently deletes notes or documents. Discarded items go to a bin folder. [`config.beispiel.json`](config.beispiel.json) shows how the settings are structured.

## Update and remove

- **Update:** right-click the icon next to the clock (Mac: in the menu bar) and choose “Check for update”. work/place gets the latest version from GitHub. By default it also looks once a day and tells you about a new version. It is only installed after your click. Or download and unpack it yourself and run `Installieren.cmd` (Mac: `install.sh`) again. Only the program is replaced. Settings and data stay.
- **Remove (Windows):** `Deinstallieren.cmd` removes the program and shortcuts. Your data stays unless you explicitly agree to delete it.

## Documentation

The manual is part of the app: **Handbook** in the sidebar, or the “?” at the top right of every page. You can also read it [on the website](https://www.workplace-app.de/en/manual/index.html). Keyboard shortcuts and release notes are in [`LIESMICH.md`](LIESMICH.md) (German). Code comments and commit messages are in German too. Issues in English are welcome.

## Licence

Copyright (c) 2026 Christian Mainka (www.workplace-app.de)

work/place is open source under the **EUPL-1.2** (European Union Public Licence 1.2), see [`LICENSE`](LICENSE) and [`NOTICE`](NOTICE). To cite it: [`CITATION.cff`](CITATION.cff). Name and logo: [`TRADEMARKS.md`](TRADEMARKS.md).

Obsidian and Claude are trademarks of their owners. work/place is an independent project and is not affiliated with Obsidian or Anthropic.

## Legal notes

**Free and without warranty.** work/place is provided free of charge and as is. There is no promise that the app works without errors, fits a particular purpose or will be developed further.

**No support.** There is no support and no personal help for work/place, neither for setup nor for errors. There is no entitlement to answers, fixes or updates. Bug reports and suggestions are welcome on GitHub, but are read without any promise of a reply.

**Liability.** You use the app at your own risk. To the extent permitted by law, the publisher is not liable for damage arising from the use of the app. This applies in particular to loss of data, damaged or changed files, missed appointments, incorrect content and consequential damage. Liability for intent and gross negligence and for injury to life, body or health remains unaffected.

**Your own backups.** work/place reads and writes in your notes folder. Back up your data regularly yourself, independently of the app.

**AI content.** Texts, suggestions and summaries from the AI can be wrong or incomplete. Check them before you rely on them or pass them on. work/place does not replace professional, legal or tax advice.

**Third-party services.** work/place uses programs and services from other providers, for example for the AI and the calendar. Their own terms and privacy rules apply. The publisher takes no responsibility for their availability or results.

**Name and logo.** “work/place” is an independent project and is not connected to other products or companies with the same or a similar name. Name and logo are not part of the source code licence. Modified versions must use a different name and a different logo. The note “based on work/place” is allowed.

**Licence.** The source code is licensed under the European Union Public Licence 1.2 (EUPL-1.2). The full text is in the file LICENSE; all language versions of the EUPL are equally valid. Name and logo are not part of the licence (file TRADEMARKS.md). Bundled components by other authors remain under their own licences (file THIRD-PARTY-NOTICES.md).

## Contributing

Bug reports and improvements are welcome on GitHub. A reply or merge is not promised (see “No support”). Please read [`CONTRIBUTING.md`](CONTRIBUTING.md) first. Its main rule: personal data never goes into the code. Before every commit:

```
git config core.hooksPath .githooks          # once: run the check before every commit
python werkzeuge/datenschutz_pruefung.py     # run it by hand
```

Put names, clients and places that must never appear into a local file `.privat-woerter.txt` in the main folder, one per line. It is not uploaded.
