# Code

How we write code. The same rules apply to every contributor, human or AI.

## The spirit

1. Simple beats clever.
2. Readable beats short.
3. Fewer parts beat more parts.
4. The standard library first, Django second, a dependency last.
5. Good names make most comments unnecessary.
6. There should be one obvious way to do each thing here.
7. If it has no test, it doesn't work.
8. Deleting code is progress.
9. Boring is a feature.
10. Leave the code cleaner than you found it.

## Dependencies

Every dependency is code we didn't write, can't fully see, and have to keep updated. Zero is the target.

- First ask: can Python or Django already do this? Usually they can.
- If not, a new dependency needs an issue that says why before any code is written. It has to be well known, maintained and small.
- No JavaScript framework. Server-rendered HTML, HTMX and plain CSS.
- Link static files with `{% static %}`, never a hand-written path. In production their names carry a content hash and browsers cache them for a year, so a fixed path would serve stale CSS.
- The development tools: `ruff` for formatting and linting, `coverage` to see which code the tests never reach, `playwright` and `axe` to check pages in a real browser. None of them runs on the server.

## Python and Django

- Follow PEP 8. `ruff` settles every style question, so we don't argue about style.
- Use what Django gives you first: the ORM, forms, auth, admin, the test runner.
- Logic lives in models and plain functions. Views stay thin. Templates only display.
- Name things after the [core concepts](architecture.md#core-concepts): `Experience`, `Resonance`, `Phenomenon`. One vocabulary from the database to the interface.
- Small functions, small files. If something needs a long explanation, split it.
- A public page says what it is: its own `title`, its own `description` and one `<h1>`. That's what people see on Google. Anything else for the `<head>` goes in `{% block head %}`.

## Comments

- Comment *why*, never *what*. The code already says what.
- A docstring only where the name and signature aren't enough.
- No commented-out code. Git remembers.

## Tests

- New behavior comes with tests, written with Django's built-in test runner.
- A bug gets a failing test first, then the fix.
- Test what the code does, not how it does it.
- No network in tests. Replace outside services with a fake that returns recorded responses.
- `scripts/check` runs every check: style, lint, migrations, tests and coverage. Run it before you open a pull request. GitHub runs the same one, and also scans the history for leaked secrets. A red check means no merge, without exception.
- `scripts/check-pages` opens every page in a real browser, as a visitor and as a member. It fails when something sticks out of its box, when buttons touch, or when a page breaks the accessibility standard (WCAG AA). A new page goes into the list in `browser/check_pages.py`, and the check fails until it's there. On GitHub, the pictures of all pages are under the run's artifacts.
- The checks only get stricter. Coverage may go up, never down. Need to ignore a lint rule? Do it on that one line, name the rule and say why: `# noqa: T201 (why)`. Changing the checks themselves is its own pull request.
- To catch style errors and secrets before they leave your machine, run `git config core.hooksPath scripts/hooks` once in your clone. Optional, needs `ruff` and [gitleaks](https://github.com/gitleaks/gitleaks).

## Errors and security

- Fail loudly. Never swallow an exception you don't understand.
- Treat every input as untrusted, including input from agents.
- Secrets live in environment variables, never in the repository, a URL or a log line.
- Every call to an outside service has a timeout.
- Members-only content never appears in logs, error reports or anything public. See [architecture](architecture.md).

### Community experiences leak through side doors

A page can check visibility correctly while something next to it leaks. Every one of these applies the same visibility filter as the page itself, inside the query, before anything is counted or shown:

- Counts and totals ("3 experiences" when a visitor can open 2), resonance counts, tag pages.
- Titles and links of other experiences, like the one an answer responds to.
- Search, suggestions and autocomplete.
- Sitemaps, feeds, `robots`-visible pages, and the read-only MCP server at `/mcp`.
- Error pages. "Not found" and "not allowed" look the same to a visitor, so a URL can't confirm that something exists.
- Exports, admin actions and anything an agent can call.

The filter is `visible_to(member)`, on stories, ideas and comments. It also leaves out posts the steward has [hidden](specs/reports.md). Through a relation, like the answers to a story, use `readable_by` with a prefix.

## How a change lands

1. **An issue first** for anything bigger than a small fix. Describe the plan before writing code. Want an existing issue? Say so in a comment. `good first issue`? Just start. Anything bigger: post your plan in the issue and wait for a thumbs-up. If it touches experiences, members, sign-in or `/mcp`, the plan says in a few lines what could leak and how the change prevents it. For a bigger feature, the agreed plan becomes a short [spec](specs/TEMPLATE.md).
2. **Fork, branch from `main`, open your pull request against `main`.** There's no `dev` branch. `main` is always deployable.
3. **One change per pull request,** small enough to review in five minutes.
4. **Explain the why** in the pull request: what changed, why, how you checked it. If you're unsure about something, say so. The [template](../.github/pull_request_template.md) asks for the same things. Something looks different? Add before and after screenshots.
5. **Docs follow code.** If a doc describes what you changed, update it in the same pull request.
6. **Review.** At the start, the steward reviews and merges everything. A slow review isn't a no.
7. **Commits** are short, present tense, describing the change: `Add resonance button to experience page`.
