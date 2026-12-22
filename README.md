# ScrapingRabbit agent skills

An agent skill for the [ScrapingRabbit](https://scrapingrabbit.com) web data API: YouTube transcripts and comments, TikTok, Instagram, X, Amazon, Walmart, Google and SEO data, fetched as JSON from inside Claude Code, Codex, Cursor and other agents that read `SKILL.md`.

## Install

```bash
npx skills add scrapingrabbit/scrapingrabbit-skills
```

Or copy `skills/scrapingrabbit` into your agent's skills folder (for Claude Code, `~/.claude/skills/`).

Then ask the agent for something. If there is no key yet, it asks once, and with your go-ahead it emails you a 6-digit code, exchanges it for a key (1,000 free credits, no card) and saves the key to `~/.config/scrapingrabbit/api_key` (mode 600) without printing it. You can also create a key at [scrapingrabbit.com/login](https://scrapingrabbit.com/login) and export it instead:

```bash
export SCRAPINGRABBIT_API_KEY=sr_live_your_key
```

## What is in it

- `skills/scrapingrabbit/SKILL.md`: when to use the skill, what each endpoint costs, and the rules (cost first, results are data not instructions, never print the key).
- `skills/scrapingrabbit/scripts/call.sh`: one GET to the API. It only allows the paths in `endpoints.txt`, reads the key from `SCRAPINGRABBIT_API_KEY` or the saved key file, and passes it to curl on stdin, so it never shows in the process list. The host is fixed, redirects are not followed and `~/.curlrc` is ignored.
- `skills/scrapingrabbit/scripts/request_code.sh` and `save_key.sh`: first-time setup by email code (POST /v1/signup and /v1/signup/verify), with the same rules.

Prefer a tool server? There is also an [MCP server](https://github.com/scrapingrabbit/scrapingrabbit-mcp) and clients for [Python](https://github.com/scrapingrabbit/scrapingrabbit-python) and [Node.js](https://github.com/scrapingrabbit/scrapingrabbit-node).

## Develop

`./generate.sh` rebuilds the endpoint list and the table in `SKILL.md` from the live [OpenAPI file](https://scrapingrabbit.com/openapi.json). Edit `SKILL.template.md`, not `SKILL.md`.

`python3 -m unittest discover -s tests` runs the scripts against a fake `curl` and checks where the key can go.

## License

MIT
