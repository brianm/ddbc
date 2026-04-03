# ddbc

CLI tool to access D&D Beyond character data as JSON, designed for LLM consumption.

## Install

### Homebrew (macOS Apple Silicon)

```bash
brew tap brianm/tools
brew install ddbc
```

### From source

```bash
uv sync
uv run playwright install chromium
```

## Usage

```
ddbc login              # one-time browser login
ddbc campaigns          # list campaigns → get campaign ID
ddbc campaign <id>      # list characters → get character ID
ddbc character <id>     # fetch full character data as JSON
ddbc character <id> --raw  # fetch raw D&D Beyond API response
```

All data commands output JSON to stdout. Status and error messages go to stderr so output can be piped (e.g. `ddbc character 123 | jq .name`).

## Authentication

`ddbc login` opens a Chromium browser to dndbeyond.com. Log in with any method (Google, Apple, Wizards ID). The session cookie is saved to `~/.config/ddbc/session.json`.

## License

Apache License 2.0 — see [LICENSE](LICENSE).
