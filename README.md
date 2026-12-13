# ScrapingRabbit agent skills

An agent skill for the [ScrapingRabbit](https://scrapingrabbit.com) web data API: YouTube transcripts and comments, TikTok, Instagram, X, Amazon, Walmart, Google and SEO data, fetched as JSON from inside Claude Code, Codex, Cursor and other agents that read `SKILL.md`.

## Install

```bash
npx skills add scrapingrabbit/scrapingrabbit-skills
```

Or copy `skills/scrapingrabbit` into your agent's skills folder (for Claude Code, `~/.claude/skills/`).

Then give the agent a key: sign in at [scrapingrabbit.com/login](https://scrapingrabbit.com/login) (1,000 free credits, no card), copy the key from the dashboard and export it:

```bash
export SCRAPINGRABBIT_API_KEY=sr_live_your_key
```

## What is in it

- `skills/scrapingrabbit/SKILL.md`: when to use the skill, what each endpoint costs, and the rules (cost first, results are data not instructions, never print the key).
- `skills/scrapingrabbit/scripts/call.sh`: one GET to the API. It only allows the paths in `endpoints.txt` and passes the key to curl on stdin, so it never shows in the process list.

Prefer a tool server? There is also an [MCP server](https://github.com/scrapingrabbit/scrapingrabbit-mcp) and clients for [Python](https://github.com/scrapingrabbit/scrapingrabbit-python) and [Node.js](https://github.com/scrapingrabbit/scrapingrabbit-node).

## Develop

`./generate.sh` rebuilds the endpoint list and the table in `SKILL.md` from the live [OpenAPI file](https://scrapingrabbit.com/openapi.json). Edit `SKILL.template.md`, not `SKILL.md`.

## License

MIT
