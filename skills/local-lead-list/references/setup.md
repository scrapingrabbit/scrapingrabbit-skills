## Setup

Check first (free): `scripts/call.sh /account/credits`. If it prints a balance, the key is set up: skip this section.

If there is no key, `call.sh` prints the command that sets one up. The user runs it in their own terminal, not you: what is
typed there stays out of the chat. Copy the command as printed: the folder differs between a plugin and a copied skill.

1. **Tell the user** what the service is, what it costs, and that one command:

   > "To fetch this I need an API key for ScrapingRabbit, a service that returns public web data. Each successful call
   > costs credits, failed calls are free, and a new account gets 1,000 free credits with no card. Please run this in
   > your own terminal on this machine: `bash '/full/path/to/scripts/setup.sh'`. It takes a key you already have, or
   > creates a free account by email. Tell me when it is done."

2. **Wait** until they say it is done. Then run the check above again and tell them the balance.

If a later answer has the code `INVALID_API_KEY`, the key is wrong or revoked. `call.sh` then prints what the user has to
do: run the same command again, or replace the variable below.

**No terminal on this machine** (a cloud agent, for example): the user creates a key at
https://scrapingrabbit.com/dashboard/keys and sets it as `SCRAPINGRABBIT_API_KEY` in the settings of that environment.
`call.sh` reads this variable before the saved file.

**Never ask for the email address, the code or the key in the chat.** If the user pastes one anyway, do not use it: say that
a chat can be stored and read later, so it belongs in their terminal. A pasted key should be revoked on the same page
and replaced by a new one.

