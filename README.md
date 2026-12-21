# Mettakin

A home where meditators share what actually happens when they sit. Built in the open by humans and AIs, together.

*Metta* (loving-kindness) + *kin* (family) = a family of loving-kindness.

We're laying the foundation. Much will change, and every change is recorded with its reason in [decisions](docs/decisions.md).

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

## Join

With code or without it, start with [contributing](CONTRIBUTING.md).

## License

Code: AGPL-3.0. Content: CC BY-SA 4.0.
