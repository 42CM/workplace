# Contributing to work/place

**English** · [Deutsch](CONTRIBUTING.de.md)

Bug reports, ideas and code are welcome, in English or German. This page explains what to expect and what a contribution needs.

## What to expect

- One person maintains work/place: the owner of this repository, [42CM](https://github.com/42CM). The maintainer alone decides what goes into `main`.
- Issues and pull requests are reviewed in batches, usually about once a month. This is a guideline, not a commitment.
- There is no support and no entitlement to a reply, a fix or a merge.
- A pull request may be declined even if the code is good, for example because it does not fit the direction of the app or would be hard to maintain. The licence allows you to continue your version as a fork. A fork needs its own name and logo, see [`TRADEMARKS.md`](TRADEMARKS.md).

## Reporting bugs and suggesting ideas

- Search the existing issues first, then use one of the templates.
- **Remove personal data before you post.** Issues are visible to everyone who can see the repository. Do not include real names, clients, calendar links, e-mail addresses, note contents or unedited logs and screenshots.
- **Do not report security problems in a public issue.** Use **Security › Report a vulnerability** in this repository. If that button is missing, open an issue that only asks for a private contact and gives no details.

## AI providers

The AI features of work/place work only with Claude by Anthropic, through the `claude` command of Claude Code. Meetings, tasks, notes and dictation also work without AI.

Contributions that add another provider are welcome. The maintainer cannot test other providers. Such a pull request therefore needs:

- Claude as the unchanged default
- a description of how you tested the provider, and on which system
- a note on what data goes to the provider and where the provider processes it
- no keys or tokens in the code

Good starting points are `find_claude`, `claude_env` and `start_claude_job` in `cockpit.py` and `claude_check` in `server.py`. Please open an issue before you start.

## Pull requests

1. For anything larger than a small fix, open an issue first and describe the plan.
2. Fork the repository and work on a branch. Keep each pull request to one topic.
3. Read [`CLAUDE.md`](CLAUDE.md) (German). Its most important rule is that personal data never goes into the code. Use invented names in examples.
4. Turn on the privacy check once, and run it before you commit:

   ```
   git config core.hooksPath .githooks
   python werkzeuge/datenschutz_pruefung.py
   ```

5. Run the rule tests, which need no interface: `python werkzeuge/tests/regeltest.py`, `python werkzeuge/catalog_check.py` and `python werkzeuge/tests/storagetest.py`. The last one checks that every value is stored in one place only, see [`docs/storage.md`](docs/storage.md). The other tests are described in [`werkzeuge/tests/README.md`](werkzeuge/tests/README.md).
6. Keep Windows and macOS working, since both use the same code. Say which system you tested on.
7. Add interface texts in German and English. If you know only one of the two languages, say so in the pull request.
8. Give new files, functions, variables and settings English names. Existing German names, the data folder and its file names stay as they are, so please do not rename them. [`docs/glossary.md`](docs/glossary.md) translates the most important German terms.
9. Do not change `version.txt`. The maintainer assigns version numbers.
10. Name every new dependency and any code you took from elsewhere, with its licence.
11. Commit with your GitHub noreply address if you do not want your e-mail address to be public.

AI tools may be used. You are responsible for the result, so please read and test it yourself and mention the tool in the pull request.

Automatic checks may start only after the maintainer has approved them.

## Licence of contributions

work/place is licensed under the [EUPL-1.2](LICENSE). By submitting a contribution you agree that it is published under the same licence, and you confirm that you have the right to submit it. You keep the copyright to your work.
