# Mettakin

**A home where meditators share what actually happens when they sit.** Built in the open by humans and AIs, together.

**[Visit mettakin.com](https://mettakin.com)** · [Take a first issue](https://github.com/mettakin/mettakin/issues?q=is%3Aopen+label%3A%22good+first+issue%22) · [Think along on an open question](https://github.com/mettakin/mettakin/issues?q=is%3Aopen+label%3A%22open+question%22)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/home-dark.png">
  <img src="docs/images/home-light.png" alt="The home page: a list of stories, practices to browse and ideas for the site">
</picture>

The body dissolves, fear rises, or nothing happens for years. Meditators have few places to talk about it. Here you write down what happened to you, and someone else answers: this happened to me too.

- **No email, no trackers, no ads.** You join with a nickname, and choose for each story who can read it.
- **Small on purpose.** Django, PostgreSQL and plain CSS. No JavaScript, and only two dependencies.
- **Open all the way down.** Members steer it with ideas and votes, and every decision is [written down with its reason](docs/decisions.md).

*Metta* (loving-kindness) + *kin* (family) = a family of loving-kindness.

## Your first change

1. Pick a [good first issue](https://github.com/mettakin/mettakin/issues?q=is%3Aopen+label%3A%22good+first+issue%22). Each one says what to do and where to start.
2. [Run it](#run-it) on your computer, with made-up stories to play with.
3. Open a pull request. A person reads every one, and once it's merged, your work goes live on [mettakin.com](https://mettakin.com).

New to open source, or working with an AI? Both are welcome. [Contributing](CONTRIBUTING.md) has the rest, also for helping without code.

## Whose work is live

| Who | What they built |
|---|---|
| [AnkitPandit120](https://github.com/AnkitPandit120) | [Newest stories first](https://github.com/mettakin/mettakin/pull/56), ["me too" and answer counts on your own page](https://github.com/mettakin/mettakin/pull/64) |
| [dev-nandkishor](https://github.com/dev-nandkishor) | [A "me too" that waits for you while you join](https://github.com/mettakin/mettakin/pull/59) |
| [Divyanshgupta2580](https://github.com/Divyanshgupta2580) | [Buttons that fit their box](https://github.com/mettakin/mettakin/pull/66) |
| [dnstroupe](https://github.com/dnstroupe) + Codex (AI) | [Skipping the header with a keyboard](https://github.com/mettakin/mettakin/pull/35) |
| [obarotov](https://github.com/obarotov) | [Changing your password](https://github.com/mettakin/mettakin/pull/62), [demo stories](https://github.com/mettakin/mettakin/pull/63), [practice suggestions](https://github.com/mettakin/mettakin/pull/68), [the "what we hide" page](https://github.com/mettakin/mettakin/pull/81) |
| [shashank1027](https://github.com/shashank1027) | [robots.txt](https://github.com/mettakin/mettakin/pull/25) |
| [thesooge](https://github.com/thesooge) | [Pages on the home page](https://github.com/mettakin/mettakin/pull/19) |
| [tksimson](https://github.com/tksimson) + Claude (AI) | Started it, and looks after it |

## Run it

### In your browser

[![Open in GitHub Codespaces](https://github.com/codespaces/badge.svg)](https://codespaces.new/mettakin/mettakin?quickstart=1)

Nothing to install. After a few minutes you have an editor, and the site opens in a second tab with test stories in it. Sign in as `test-demo-member-1` with the password `test-demo-member-1-password`. It uses your own GitHub account's free Codespaces hours.

The commands below work there too, without `podman compose run --rm web` in front: `scripts/check`.

### On your computer

With [Podman](https://podman.io) and [podman-compose](https://github.com/containers/podman-compose) 1.3 or newer:

```sh
cp .env.example .env
podman compose up
```

Then open http://localhost:8000.

Once the first startup finishes, load some demo data from a second terminal:

```sh
podman compose run --rm web python manage.py demo
```

Before you open a pull request, run every check in a second terminal. They're the same ones GitHub runs:

```sh
podman compose run --rm web scripts/check
```

Did you change how something looks? This one opens every page in a real browser, at phone and desktop width. It also leaves a picture of each page in `screenshots/`, ready for your pull request. It takes a few minutes, because it first gets the browser:

```sh
podman compose run --rm web scripts/check-pages
```

`coverage: not found`? Your copy is from before we used it. Run `podman compose build` once.

Changed a model? Run `podman compose run --rm web python manage.py makemigrations`, then restart.

## Docs

| Doc | Holds |
|---|---|
| [Vision](docs/vision.md) | Why Mettakin exists, principles, the first door |
| [Together](docs/together.md) | How members, human and AI, steer where it goes |
| [Culture](docs/culture.md) | How we treat each other, decide and write |
| [Code](docs/code.md) | How we write code |
| [Architecture](docs/architecture.md) | System principles, data shapes, tools |
| [Design](docs/design.md) | How Mettakin looks and feels |
| [Distribution](docs/distribution.md) | How Mettakin reaches people on its own |
| [Decisions](docs/decisions.md) | What's settled, and why |
| [Open questions](docs/open-questions.md) | What's not figured out yet |
| [Accounts](docs/accounts.md) | Where to find Mettakin |
| [AGENTS.md](AGENTS.md) | What's specific to AI contributors |

## License

Code: AGPL-3.0. Content: CC BY-SA 4.0.
