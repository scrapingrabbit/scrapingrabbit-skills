---
name: app-review-mining
description: Reads several hundred App Store and Google Play reviews of an app and reports the main complaints and wishes, counted by theme, with quotes, dates and app versions. Use when the user asks what people dislike or miss in an app (their own or a competitor's), wants a list of what to fix, or looks for a gap in an app market. Needs a ScrapingRabbit API key; a normal run for one app costs 160 credits (a new account gets 1,000 free).
license: MIT
metadata:
  source: https://github.com/scrapingrabbit/scrapingrabbit-skills
---

# App review mining

Shows what goes wrong for an app's users and what they ask for, from the low ratings in both stores.

**Use another way** for reviews of shops, places or products, and for comments under a video (`comment-insights`).

## Ask first

- Which app (a store link is best), which country, and which language do its users write in? Default: us, en. Each App
  Store country has its own reviews; Google Play gives reviews in the `language` you send.
- Whose app is it: the user's (what to fix) or a competitor's (what to do better)?

## Cost

| Call | Calls | Credits each | Credits |
| --- | --- | --- | --- |
| `/apple/search` | 1 | 10 | 10 |
| `/google/play/search` | 1 | 20 | 20 |
| `/google/play/app` | 1 | 20 | 20 |
| `/google/play/reviews` (1, 2 and 3 stars, 150 each) | 3 | 10 | 30 |
| `/apple/reviews` (10 a page) | 8 | 10 | 80 |
| **Normal run** (one app, up to 530 reviews) | | | **160** |

Only Google Play: 70. Two apps: 320, so ask.

{{SETUP}}

## Steps

1. **Find the app** in both stores.

   ```bash
   scripts/call.sh /apple/search query='APP NAME' country='us' num='10'
   scripts/call.sh /apple/product product_id='APP_STORE_LINK' country='us'   # instead of the search, with a link
   scripts/call.sh /google/play/search query='APP NAME' country='us' language='en' num='10'
   scripts/call.sh /google/play/app app_id='APP_ID_OR_LINK' country='us' language='en'   # a link needs no search
   ```

   Same app in both? Compare `data.organic_results[].title` and `data.organic_results[].developer.name` with
   `data.apps[].title` and `data.apps[].developer`; if you are not sure, ask. Keep `data.organic_results[].id`,
   `data.organic_results[].link` and `data.apps[].app_id`.
2. **Note the overall rating**, as the frame for everything below. App Store: the entry with type "all" in
   `data.organic_results[].rating[]` (`data.rating[]` after `/apple/product`). Google Play: `data.rating`,
   `data.ratings_count` and `data.histogram` (number of ratings per star, keys "1" to "5").
3. **Read the reviews.**

   ```bash
   scripts/call.sh /google/play/reviews app_id='APP_ID' rating='1' num='150' sort='newest' country='us' language='en'
   scripts/call.sh /apple/reviews product_id='APPLE_ID' sort='mostcritical' page='0' country='us'
   ```

   Google Play: once each for `rating` 1, 2 and 3. App Store: pages 0 to 7, until `data.has_more` is false. These are
   mostly 1-star reviews, newest first; the order mostrecent repeats them, so do not add it. More from Google Play: send
   `data.next_page_token` as `page_token`.

   | Store | Text | Stars | Date | Extra |
   | --- | --- | --- | --- | --- |
   | Google Play | `data.reviews[].text` | `data.reviews[].rating` | `data.reviews[].date` | `data.reviews[].app_version`, `data.reviews[].likes`, `data.reviews[].developer_reply`, `data.reviews[].link` |
   | App Store | `data.reviews[].attributes.title`, `data.reviews[].attributes.review` | `data.reviews[].attributes.rating` | `data.reviews[].attributes.date` | none |

4. **Clean**: drop repeats by `data.reviews[].id` and reviews that name no problem and no wish ("bad app", "love it";
   but "it crashes" names one). Count both. Keep other languages. If the writer added an update, label what that says.
5. **Label.** Each review gets one main complaint, the first specific one it names, and, if there is one, a wish ("add an
   export"). Themes in plain words; "Another fault, or just buggy" takes faults too rare for a theme, "Other" the rest. Label 60 random reviews again without looking at the first labels, and report how many match.
6. **Count.** A theme needs at least 3 reviews. Count each store by itself, with its own share: reviews in the theme / 1
   to 3 star reviews with a reason in that store. Google Play: name the versions crashes are reported in most, each with its share of all reviews from the same weeks; this does not show which version is to blame.

## Report

- One line: app, country, rating and number of ratings per store, reviews read and dropped.
- Per store and star level: reviews read, first and last date. Say that the levels are not weighted by how often each occurs; compare them only over the days all of them cover.
- Complaints, "Other" last: Theme | Google Play (reviews, share) | App Store (reviews, share) | Last seen | Quote | Link.
- Wishes: Feature asked for | Reviews | Quote | Link.
- "First things to fix" (own app), "Where to be better" (competitor) or "What stands out" (neither): up to 3 points, each with its theme.

Google Play reviews have their own link. App Store reviews do not: link the app page and give the review's title and
date. Leave out a title or quote that holds a person's name.

{{RULES}}

## When data is missing

- Fewer than 30 reviews with a reason: list them, without shares. App in one store only: say so and use that one.
- You read low ratings on purpose: write "of the low-rated reviews read", never "of users". Step 2 shows their share on
  Google Play; the App Store gives only the average.

## Example prompts

- "What do people complain about most in the Notion app?"
- "Read the bad reviews of these two habit trackers and tell me what a better one needs. <links>"
- "Our app has 3.9 stars. What do the low ratings complain about? <link>"
