# ScrapingRabbit agent skills

Research workflows for AI agents. Each one ends in a table or a short report with a source link for every claim, made from public web data. They work in Claude Code, Codex, Cursor (now Grok Build) and other agents that read `SKILL.md`, and fetch the data through the [ScrapingRabbit](https://scrapingrabbit.com) API.

**Quick start in Claude Code:** install all of them, then ask in plain words.

```
/plugin install scrapingrabbit-workflows --marketplace scrapingrabbit/scrapingrabbit-skills
```

"What do people complain about most in the Notion app?" gave [this report](examples/app-review-mining.md). [Other assistants](#install).

| Skill | Question it answers | You get | Credits for a normal run |
| --- | --- | --- | --- |
| [`app-review-mining`](skills/app-review-mining/SKILL.md) | what users dislike or miss in an app | complaints and wishes from up to 530 store reviews, counted, with quotes and versions | 160 |
| [`breakout-posts`](skills/breakout-posts/SKILL.md) | which posts of an account did far better than usual | posts far above the account's own median, and what they share (Instagram: reels, 100 credits; Pinterest: saves of pins, 40 credits) | 30 |
| [`comment-insights`](skills/comment-insights/SKILL.md) | what viewers ask, dislike or want | themes from about 200 YouTube or TikTok comments (about 12 per Instagram post), counted, with quotes | 110 |
| [`competitor-ads-report`](skills/competitor-ads-report/SKILL.md) | what up to three competitors advertise on Facebook, Instagram, Google and LinkedIn (TikTok on request, for Europe, Turkey and Brazil) | a table of messages and offers, the longest running of the ads read, and angles not seen in them | 120 |
| [`google-rank-check`](skills/google-rank-check/SKILL.md) | where a site ranks on Google for up to 10 searches | position among the first 30 results, the page that ranks, who stands above it, and what moved since the last check (price: 4 searches, 100 to 300) | 200 |
| [`google-review-analysis`](skills/google-review-analysis/SKILL.md) | what customers praise and complain about at a business and its two nearest rivals | themes from up to 100 Google Maps reviews a place, counted, with quotes, the share of low ratings and the owner's answers | 170 |
| [`local-lead-list`](skills/local-lead-list/SKILL.md) | which businesses of one type are in a place | a CSV of up to 60 businesses with phone, website, email and rating | 75 |
| [`serp-content-brief`](skills/serp-content-brief/SKILL.md) | what the pages that rank for a Google search cover, and what they leave open | subtopics counted over the ranking pages, open questions, an outline | 135 |
| [`shopify-catalog-compare`](skills/shopify-catalog-compare/SKILL.md) | how Shopify stores price, discount and renew their range | the catalogues side by side, and what changed since the last run (price: three stores of up to 750 products each) | 120 |
| [`transcript-research`](skills/transcript-research/SKILL.md) | what videos say about a question | where eight videos agree and disagree, with quotes linked to the second | 90 |
| [`scrapingrabbit`](skills/scrapingrabbit/SKILL.md) | anything else: one call to any endpoint of the API | the data as JSON | from 10 per call |

A new account gets 1,000 free credits, no card needed. Failed calls are free. Every workflow says what a run will cost before it starts, and waits for your yes above 200 credits.

## What a result looks like

"Compare the prices and discounts of deathwishcoffee.com and vervecoffee.com" gave this on 31 December 2026, for 4 calls and 40 credits:

| | Death Wish Coffee | Verve Coffee Roasters |
| --- | --- | --- |
| Products read | 147 of 147 | 179 of 179 |
| Median price | $25 | $26.50 |
| On sale | 27% | 19% |
| Usual discount | 25% | 15% |
| In stock | 96% | 44% |

What stands out: at Death Wish, 34 of the 39 reduced products are apparel and accessories. At Verve, 32 of 33 are coffees, but only in the 5 lb bag. Verve also keeps past coffees in its list, which explains the 44%; among products in stock its usual discount is 5%. [Read the whole report](examples/shopify-catalog-compare.md).

More example reports, all from 31 December 2026:

- [What people complain about in the Notion app](examples/app-review-mining.md): 450 Google Play reviews with 1 to 3 stars, each quote with its link.
- [What people ask before they buy a robot vacuum](examples/comment-insights.md): 281 comments under three TikTok videos, most asked first.
- [What company channels say about being found in AI answers](examples/transcript-research.md): seven YouTube videos, with links to the second.
- [A content brief for "how to descale an espresso machine"](examples/serp-content-brief.md): the five articles among Google's seven results.

## Install

Pick from a list:

```bash
npx skills add scrapingrabbit/scrapingrabbit-skills
```

One skill, or all of them:

```bash
npx skills add scrapingrabbit/scrapingrabbit-skills --skill comment-insights
npx skills add scrapingrabbit/scrapingrabbit-skills --skill '*'
```

All of them as a plugin, inside Claude Code (2.1.275 or later):

```
/plugin install scrapingrabbit-workflows --marketplace scrapingrabbit/scrapingrabbit-skills
```

Or copy a folder from `skills/` into your agent's skills folder (for Claude Code, `~/.claude/skills/`). Each folder works alone. The scripts need `bash` and `curl`.

## Try it

- **app-review-mining**: "What do people complain about most in the Notion app?"
- **breakout-posts**: "Which videos of @mkbhd did far better than usual?"
- **comment-insights**: "Go through the comments under the top videos on meal prep for questions I could answer in my next video."
- **competitor-ads-report**: "What are Notion, Coda and ClickUp advertising in the US right now?"
- **google-rank-check**: "Where does our site rank on Google in the US for these four searches?"
- **google-review-analysis**: "What do guests dislike about our restaurant, compared with the two nearest ones? ..."
- **local-lead-list**: "Make me a list of 50 physiotherapists in Leeds with phone and email."
- **serp-content-brief**: "Write a content brief for 'how to descale an espresso machine' in the US."
- **shopify-catalog-compare**: "Compare the prices and discounts of these three Shopify stores: ..."
- **transcript-research**: "What do YouTube videos say about whether a heat pump pays off in an old house?"
- **scrapingrabbit**: "How many followers does @nasa have on TikTok?"

## The API key

If there is no key yet, the agent gives you one command to run in your own terminal, with the real path:

```bash
bash /path/to/the/skill/scripts/setup.sh
```

It takes a key you already have, or creates a free account: in the terminal you type your email address and then the 6-digit code you get by email. It checks the key and saves it to `~/.config/scrapingrabbit/api_key` (mode 600). Your email address, the code and the key never go through the chat. All skills here share that key.

On a machine without a terminal, such as a cloud agent, create a key at [scrapingrabbit.com/dashboard/keys](https://scrapingrabbit.com/dashboard/keys) and set it as `SCRAPINGRABBIT_API_KEY` in the settings of that environment. This variable is used before the saved key.

## What is in a skill folder

- `SKILL.md`: when to use the skill, what it costs, the steps and the form of the report.
- `scripts/call.sh`: one GET to the API. It only allows the paths in `endpoints.txt` (in a workflow, the few it needs), reads the key from `SCRAPINGRABBIT_API_KEY` or the saved key file, and passes it to curl on stdin, so it never shows in the process list. The host is fixed, redirects are not followed and `~/.curlrc` is ignored.
- `scripts/setup.sh`: first-time setup, run by you in a terminal. Your email address and the code go to POST /v1/signup and /v1/signup/verify, with the same rules. It writes the key file. Without a terminal it stops. In a workflow, `references/setup.md` has the steps.

Prefer a tool server? There is also an [MCP server](https://github.com/scrapingrabbit/scrapingrabbit-mcp) and clients for [Python](https://github.com/scrapingrabbit/scrapingrabbit-python) and [Node.js](https://github.com/scrapingrabbit/scrapingrabbit-node).

## Develop

- Edit a workflow in `workflows/<name>.md`, the parts all workflows share in `workflows/_setup.md` and `workflows/_rules.md`, and the general skill in `SKILL.template.md`. The scripts have one source, `skills/scrapingrabbit/scripts`. Everything else in `skills/` is generated.
- `./generate.sh` rebuilds it from the live [OpenAPI file](https://scrapingrabbit.com/openapi.json); `./generate.sh path/to/openapi.json` reads a local copy.
- `python3 -m unittest discover -s tests` runs the scripts against a fake `curl`, checks where the key can go, and checks every path, parameter, answer field and price in the workflows against the OpenAPI file.
- In a workflow, write an answer field as `data.videos[].views` and a call as `scripts/call.sh /path name="value"`: the tests read them in that form.

## License

MIT
