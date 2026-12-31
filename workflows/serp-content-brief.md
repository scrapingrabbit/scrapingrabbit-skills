---
name: serp-content-brief
description: Reads the pages that rank on Google for a search and writes a content brief - what most of them cover, what only some do, which questions none answers, and what the user's own page lacks. Use when the user plans an article or landing page for a keyword, asks why competitors rank above them, or wants to update an existing page. Needs a ScrapingRabbit API key; a normal run costs 165 credits (a new account gets 1,000 free).
license: MIT
metadata:
  source: https://github.com/scrapingrabbit/scrapingrabbit-skills
---

# Search results content brief

Tells a writer what a page must cover for one search, based on the pages that rank today.

**Use another way** for search volume, keyword difficulty, technical SEO, and for writing the article itself.

## Ask first

- Which search, country and language? Who is the page for, and what should they do after reading it?
- Is there a page already? Its link adds a column to the comparison.

## Cost

| Call | Calls | Credits each | Credits |
| --- | --- | --- | --- |
| `/google/search` | 1 | 25 | 25 |
| `/google/autocomplete` | 1 | 10 | 10 |
| `/google/goto` (up to 5) | 5 | 10 | 50 |
| `/scrape/url` (7 ranking pages and the user's own) | 8 | 10 | 80 |
| **Normal run** | | | **165** |

{{SETUP}}

## Steps

1. **Search.**

   ```bash
   scripts/call.sh /google/search query='KEYWORD' country='us' language='en'
   scripts/call.sh /google/autocomplete query='KEYWORD '
   ```

   Results: `data.organic_results[].position`, `data.organic_results[].title`, `data.organic_results[].domain` and
   `data.organic_results[].date`; when `domain` is null, `data.organic_results[].source` has the name. Questions people ask: `data.related_questions[]`, and `data.suggestions[].value` where
   `data.suggestions[].type` is QUERY. Suggestions show wording, not volume. They come from Google's US side: skip that
   call for another country or language.
2. **Note the kind of each result** from title and domain: article, list, product or category page, tool, forum, video.
   If most are product pages or tools, an article will hardly rank. Tell the user that before you spend more. Take
   videos and forums off the list now: they stay in the count of kinds, but you do not pay for their address or text.
3. **Get the addresses.** `data.organic_results[].resolved_url` is the real address, but it is null for many results.
   Start with the pages left that have it. For the others left, from the top down, until you have 7:

   ```bash
   scripts/call.sh /google/goto url='GOOGLE_LINK'
   ```

   GOOGLE_LINK is `data.organic_results[].link`; the address comes back in `data.resolved_url`. Send these one at a
   time, 20 seconds apart, because Google slows them down. After two failures in a row, stop and work with what you
   have. Never build an address from the domain and the title.
4. **Read the pages.**

   ```bash
   scripts/call.sh /scrape/url url='PAGE_LINK' format='markdown'
   ```

   A page counts when `data.metadata.statusCode` is 200 and `data.content` has at least 300 words of real text, not a
   cookie notice or a bot check. Read the user's own page the same way.
5. **List the subtopics.** Take the headings (`#` to `###`) and the main text of each page, and put headings with the
   same meaning together. A page covers a subtopic when it has a heading or a full paragraph on it. With n ranking pages
   read (the user's own page never counts in n):

   - **Must have**: at least half of the pages.
   - **Sets a page apart**: at least one page, but fewer than half.
   - **Gap**: a question from step 1 that no page answers. Search the saved text for its key words before you call it
     one.
6. **Count the words** of the main text with a script: lowest, median, highest. It describes the field, it is not a
   target.

## Report

- One line: search, country, date, pages read (linked) and pages that could not be read.
- What the searcher wants, in one sentence, with the kinds of result behind it.
- Table: Subtopic | Covered by (n of n) | Best example (linked) | User's page (yes, thin, no).
- Gaps: questions that no page answers, and where each came from (`data.related_questions[]` can be empty).
- Outline: working title, headings in order, one line each. Mark what needs the user's own data, photos or experience.
- For an existing page: the 5 changes to make first.

{{RULES}}

## When data is missing

- Fewer than 5 pages read: say the brief is thin, and count in pages, never in percent.
- Ranking has causes this data does not show, such as links and brand. Do not promise a position.
- Use the pages as evidence of what is covered. Do not copy their sentences into the outline.

## Example prompts

- "Write a content brief for 'how to descale an espresso machine' in the US."
- "What do the pages ranking for 'crm for freelancers' cover that ours does not? <link>"
- "I want to update this article. What is missing compared with the top results? <link>"
