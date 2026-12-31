---
name: local-lead-list
description: Builds a table (CSV) of local businesses from Google Maps with phone, website, rating and the public email and social links from each business's own website. Use when the user needs a list of businesses of one type in a town or region for sales, partnerships or market research, such as dentists in Austin or gyms in Leeds. Needs a ScrapingRabbit API key; a normal run of up to 60 businesses costs 75 credits (a new account gets 1,000 free).
license: MIT
metadata:
  source: https://github.com/scrapingrabbit/scrapingrabbit-skills
---

# Local lead list

Gives the user a file of businesses they can contact, with the page each email address came from.

**Use another way** for private people, for online companies without a place on the map, and for one known business.

## Ask first

- What type of business, and where?
- How many are needed? Must they have a website, an email address, a minimum rating?

## Cost

| Call | Calls | Credits each | Credits |
| --- | --- | --- | --- |
| `/google/maps/leads` (up to 20 businesses a call) | 3 | 25 | 75 |
| **Normal run** (three searches, up to 60 businesses) | | | **75** |

Only about half of the businesses have both a phone and an email address. For 50 such leads plan 6 searches: 150
credits. Optional: checking one email address costs 10 credits.

{{SETUP}}

## Steps

1. **Plan the searches.** One call gives at most 20 places, often fewer, and there is no next page. For
   more, split the area (districts, suburbs, nearby towns) or the type ("dentist", "orthodontist"). Show the user the
   list of searches with the cost.
2. **Run them one by one.**

   ```bash
   scripts/call.sh /google/maps/leads query='dentists in South Austin TX' num='20' country='us'
   ```

   `country` is the two-letter code: us, gb, de. A call can take a minute, because it opens each website. After each one,
   count only the new businesses that meet the user's conditions (steps 3 to 7). Stop when there are enough, or when a
   search brings fewer than 5 of these. More searches than you announced: ask first.
3. **Remove repeats**: the same `data.leads[].place_id`, or the same phone and address. Businesses with the same
   `data.leads[].domain` are branches: keep them, with "chain" in the contact note. Not when the domain is null or the
   status is service_page: that domain is the booking site's.
4. **Drop what was not asked for**: businesses whose `data.leads[].types` and title both do not match the type the user
   wants. Google Maps mixes in related ones, such as massage in a search for physiotherapists. Say how many.
5. **Choose one email per business** from `data.leads[].emails[]`. Ignore template addresses (example@,
   email@website.com, anything @mysite.com). The business's own domain is `data.leads[].domain`, and also
   `data.leads[].redirected_to` when it is there (the website moved to a new name). First choice: a general address on it
   (info@, office@, hello@), then another address on it, then a mailbox at a public provider such as gmail.com. An
   address on any other domain may be the business's own or the web designer's: leave the cell empty and write
   "ADDRESS is on another domain, check" in the contact note. The page it was found on is in
   `data.leads[].email_sources`, under the address.
6. **Say why contact data is missing**, in the contact note, from `data.leads[].contacts_status`:

   | Status | Write |
   | --- | --- |
   | ok, but no email | website read, no address shown |
   | no_website | no website on Google Maps |
   | social_only | only a social page |
   | service_page | only a booking or form page |
   | blocked, failed | website could not be read |
   | skipped | not read, the call ran out of time |

7. **Filter** by the user's conditions, with the rating (`data.leads[].rating`) and the number of reviews
   (`data.leads[].reviews`). Sort by number of reviews, highest first. Say how many each condition removed.
8. **Write the CSV** in the user's folder, `leads-TYPE-PLACE.csv`, with these columns: name (`data.leads[].title`), type
   (`data.leads[].type`), address (`data.leads[].address`), phone (`data.leads[].phone`), website
   (`data.leads[].website`), email, email found on, contact note, rating, reviews, social links
   (`data.leads[].social_profiles[].url`), map link (`data.leads[].place_link`).
9. **Optional, ask first**: check the addresses with `scripts/call.sh /email/verify email='ADDRESS'`.

## Report

- One line: searches run, businesses found, left after repeats, after dropping other types, and after the filters.
- The file holds every match, not exactly the number asked for: say so, with both numbers.
- Coverage: how many have a phone, a website, an email.
- The first 10 rows: Name | Phone | Email | Rating (reviews) | Website. Then the path of the CSV.

{{RULES}}

## When data is missing

- A missing phone or website means the business did not publish it on Google Maps. Leave the cell empty.
- Never build an address from a pattern such as info@ plus the domain. Only addresses found on a page count.
- Some "skipped": the same search with `num='20'` and `contact_pages='0'` reads only the homepages, so it gets further.
  It costs 25 again, so ask. Fill in only the skipped rows, matched by `data.leads[].place_id`.
- Google Maps does not show every business. Call it "businesses found", not "all businesses".

## Example prompts

- "Make me a list of 50 physiotherapists in Leeds with phone and email."
- "Find independent coffee shops in Austin with at least 4.5 stars that have a website."
- "Which plumbers in Tampa have no website? I build websites."
