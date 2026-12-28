# What work/place does in the background

[Deutsch](automatik.md) · [Back to the README](../README.md)

work/place prepares things ahead of time and leaves the decision to you. Three rules apply to every automation:

1. **You see what is running.** The status display at the top right shows what is working, what is waiting for your answer, what is planned next and what was finished last.
2. **Suggest first.** What work/place finds out by itself (such as a client's federal state) becomes a suggestion with its source. It is saved once you agree, by button or by voice. Rejected suggestions do not come back.
3. **Nothing gets lost.** work/place never deletes notes or documents. Discarded items go to the bin folder and every change is logged. Old backup files are deleted only if you turn that on in the settings.

| Automation | When | What happens | Source |
|---|---|---|---|
| Morning briefing | early on working days | The AI writes a briefing for the day into the vault | calendar, tasks, notes |
| Meeting preparation | before meetings, within the time window you set | The AI prepares meetings with people, open points and recent conversations | vault |
| File voice notes | several times a day | Dictations are sorted into daily notes and projects. If there is nothing new, the AI is not started | your dictations |
| Requests in a dictation | after each dictation | If you ask for a document (minutes, concept, presentation), work/place starts it with your template and the sources you named. The result is in the project folder under “Dokumente” | dictation, templates |
| AI sign-in | with every AI run | If the sign-in is about to expire, a notice appears 14 days ahead with guided renewal. A permanent key is valid for one year, and the same notice appears 14 days before it ends. The key stays in the data folder (`ki-zugang.txt`) | AI program |
| Weekly review | Fridays | Review, open points, capacity for the next week and three insights | the week in the vault |
| Hint of the day | once a day | One hint on the Today page, for example a client who has gone quiet | vault, database |
| Suggestions | daily from 7 am | Regions of organisations, job titles from the LinkedIn export, old backups to sort out | name, OpenStreetMap, AI web search, LinkedIn export |
| Opportunity radar | daily from 7 am | News with signal words (tender, funding call, new management) becomes a suggestion and, if you like, a task | your news sources |
| Capacity warning | daily from 7 am | If little free time is left before a commitment is due, work/place suggests two hours of writing time. The appointment is created after you agree | calendar, commitments |
| Client early warning | when opened | A green, yellow or red dot per client | conversations, daily notes, commitments, meetings |
| Who knows whom | with the opportunity radar | Names up to three of your contacts who know the organisation | people, organisations, projects |
| Task watcher | every few seconds while the app runs | A new task in a note (also one written by the AI) enters the database once, as soon as the note has been unchanged for half a minute. From then on the database applies. If the tick, the date or the text in the note differs, the difference is shown under “Needs you” with buttons. Nothing is changed on its own | projects, daily notes, inbox |
| Database check | daily before the backup, and by button | Checks the database file, entry numbers, missing tasks and broken references. It changes nothing. Many findings have a button to fix them | database, notes |
| Conversion of the database | once, on the first start of 2.6.0 | Stores a complete copy of the database (`System/kern vor 2.6.0.db`) and reorganises projects and contacts, also from older versions. The figures before and after are compared. If anything differs, the old database stays unchanged. Settings › Database › Check then lists what was merged and what is unclear | database |
| Status of a project | when you send an offer, record an acceptance or book the first hour | The status moves on to “Offer”, “Commissioned” or “In progress”, never back by itself. With the acceptance the rates of the contract count as agreed | offer, acceptance, booking |
| History in the log | with every change to a project | Tasks created, changed, completed and deleted are recorded in the change log of the database, like all other changes to the project. The log page shows them with old and new value, marked “automatic” | database |
| Reminder of interim reports | when you open Controlling, only if you enter an interval under Settings › Controlling › Reports | Running contracts without a recent interim report appear among the deadlines | reports of the project |
| Calendar in the database | with every calendar fetch | Each meeting keeps a fixed number, even when moved. Private appointments stay out | calendar |
| Sort tasks | when opened and after every change to tasks | Looks for projects for open tasks without one and for tasks that might mean the same thing, without AI. Tasks are assigned or merged only after your click, and a “no” is remembered | database |
| Lists for reading | after every change to commitments, events or posts | Writes `Zusagen.md`, `Veranstaltungen.md` and `Workplace Beiträge.md` from the database. Only the section “Feeds” is read from these notes | database |
| Empty inbox folders | after sorting the inbox and at startup | Folders whose files have all been filed move to the bin folder | inbox |
| Topic lead time | daily from 7 am, at most once a week | Suggests a topic that appears more often in your news but rarely in your daily notes | news, daily notes |
| Needs you | all the time | Lists what is waiting: expiring AI sign-in, meetings without a note, overdue commitments, a full inbox | calendar, commitments, inbox |
| work/place learns | when you say “Remember: …” or confirm a suggestion to remember | Saves a rule in `work/place lernt.md`. The AI follows it in every task | your decisions |
| Check contacts | some entries daily from 7 am, shortly after you add one, and on request | Looks for missing details and checks existing ones: organisation, role and work email for people; town, address, website, phone, general email and state for organisations. It reads publicly accessible web pages only, no other databases and no networks that need a login. Every find becomes a suggestion with its source under Contacts › To complete; nothing is entered by itself. The daily check can be switched off | AI web search, OpenStreetMap |
| Post ideas | early on Mondays | The AI suggests up to three LinkedIn posts from your last two weeks. Nothing is posted automatically | daily notes, projects |
| Social media folders | once after the update | `Workplace Beiträge.md` moves to `Social Media/Texte`, new images go to `Social Media/Bilder`. A copy goes to the bin first | posts file |
| Social media figures | when you open the social media pages, at most every six hours | Reads your own posts, followers and reactions from connected channels (LinkedIn, Mastodon, Bluesky) | connected channels, inbox |
| Tidy the inbox | with the inbox run | The app reads every new file, the AI writes notes and names the project, and the app files it there and checks the result. If the AI is not sure, the inbox page asks with a suggestion. Every filing can be undone | inbox, brain dump |
| Write the project plan | after every change to the plan, its tasks or the goal of the project | work/place rewrites “Projektplan <project>.md” from the database. If the file was changed by hand, that version is in the recycle bin afterwards. A note of your own with this name stays untouched | Database |
| Fill a project from what exists | after you click “Fill from notes” in a project or “Prepare all” under “All projects” | The AI reads what already exists about a project and suggests contract data, strands, packages, tasks, milestones, people, decisions and the current state, each with its source. At most about 80,000 characters per project. “Prepare all” leaves out projects marked “private”, and their files and private folders are never read for another project. Nothing changes until you click “Accept” | project note, conversations, daily notes, documents of the project, notes and briefings that carry its name |
| Suggestions for the project plan | when you speak in the “Project management” window or the inbox files a document in a project | The AI suggests work packages, milestones, goals and changes. Nothing enters the plan until you click “Accept” | your recording, the file, the current plan, names of your contacts |
| File reader report | after “Read like the audience” in the editor | The AI reads the file from the point of view of the reader roles you chose. The report is saved as a new note next to it | the file, chosen sources, reader roles |
| Mute a client | when you mark a client as a side project | No more yellow or red dot until you turn warnings on again | your decision |
| Map | when you open Contacts › Map | Counts your organisations per German federal state, without internet access | your contacts |
| Related news | when you open a project | Shows matching news and events, if there are any | your news and event sources |
| Moments of the time travel | once a day in the background, when you open the time travel or a project path, and with the button “Sort now” | work/place finds important moments in the notes itself if the wording is clear (“Offer sent”). The AI sorts unclear lines and checks the clear ones, up to 90 per run and at most 25 runs a day, each line only once. It gives every moment an understandable title and adds why it mattered. The notes stay unchanged, the result is kept in the database. Switch off: Time travel › Signs explained | single lines from daily notes, conversations and project notes |
| Suggest sources | by button under Settings › Sources, optionally every four weeks as well (off by default) | work/place sums up what you are working on. The AI uses this to search the web for matching news sources, event calendars and missing topics. It has web search only and no access to files. work/place then opens every address itself and leaves out what does not respond or is outdated. Sources are added only after you agree, by button or by voice | clients, projects, topics, region, keywords from daily notes, planned events, existing sources; AI web search |
| Google News search | like the other news sources, off by default | If you switch it on for a field of work under Settings › Sources: news & events, work/place asks Google News for its search terms, with “in my region” together with the largest places in your region. Nothing from your notes goes to Google | fields of work and region from `Quellen.md` |
| News and events | regularly | Fetches new items, filtered by region and topic | sources from the settings |
| Backup | on schedule | ZIP of the vault into your backup folder. Optionally notes only on working days and everything on Sundays | vault |
| Delete old backups | after each successful backup, only if turned on | Deletes this vault's backup files that exceed your age or size limits. The newest ones always stay (two of each kind by default). If the newest one cannot be opened or looks incomplete, nothing is deleted. This is permanent and logged | backup folder, your limits |
| Phone | every few minutes | Collects dictations from the phone | your phone folder |
| Logo shows the state | all the time | The symbol at the top right moves while listening, thinking, preparing or saving. Can be switched off | status display |
| Search for updates | daily by default, optionally weekly, monthly or off | Asks GitHub for the latest version and reports a new one under “Needs you” and once as a notification. It is only downloaded and installed after your click | GitHub, optionally your own folder first |
| What’s new after an update | once when a new version starts for the first time | Opens work/place with a window that shows the changes since the previous version, also at automatic start. It appears until you close it | `LIESMICH.md` in the program folder |
| Reminders | before meetings | A short notice, silent during meetings | calendar |

Work that uses the AI sends the task and the notes it reads to Anthropic. See [What leaves your computer](../README.md#what-leaves-your-computer).
