## Setup

Check first (free): `scripts/call.sh /account/credits`. If it prints a balance, the key is set up: skip this section.

If there is no key, set one up here in the conversation. The user does not need the website, and the key is never
printed, so it never appears in your output or the chat.

1. **Ask one question** that names the service, the cost and what you will do:

   > "To fetch this I need a ScrapingRabbit API key. The API is metered: each successful call costs credits (shown per
   > endpoint), failed calls are free, and a new account gets 1,000 free credits with no card. If you already have a
   > key, don't paste it here; I'll give you a command to save it from your own terminal. Otherwise tell me your email:
   > ScrapingRabbit will email you a 6-digit code, and I'll save the key on this machine so it keeps working later."

   Use only an email the user gives in reply to this question, and send nothing until they have said yes. A name is
   optional: use one only if they offer it. If they already have a key, go to step 4.

2. **Send the code**: `scripts/request_code.sh 'the_user_email'`. `{"success": true, ...}` means it is on its way: ask
   the user for the 6-digit code from their inbox (or spam folder). It expires in 10 minutes. Disposable addresses are
   refused with a clear message. Existing accounts work too and get a new key.

3. **Save the key**: `scripts/save_key.sh 'the_user_email' '123456'` (add `--name 'Their Name'` only if they gave one).
   It exchanges the code, checks the key with the free credits call, saves it to `~/.config/scrapingrabbit/api_key`
   (readable only by the user) and prints the balance, not the key. Tell the user where it was saved. A wrong or expired
   code prints the server's message: relay it and ask again, or send a new code. Never guess codes. If the answer says
   the address has an account to sign in to on the website, go to step 4.

4. **They already have a key, or cannot get the code**: point them to https://scrapingrabbit.com/dashboard/keys, then
   ask them to run this in their own terminal (not to tell it to you):

   ```bash
   printf '%s' '<their key>' | scripts/save_key.sh
   ```

   Never ask for the key in the chat and never type it into a command yourself. A key the API rejects is not saved.

