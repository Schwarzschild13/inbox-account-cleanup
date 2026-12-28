# Inbox account cleanup

A [Claude](https://claude.ai) skill that finds the online accounts and newsletters tied to your Gmail, then builds a private page to work through them.

![The Account cleanup page: names in columns like an address book, with one account open beside them](docs/screenshot.png)

*The accounts in this picture are invented.*

## What you get

- **Accounts tab:** every service you seem to have signed up for, with its status and last sign of use. Mark each one Keep, Update or Delete. Anything that needs attention, such as a sign-in alert or a deletion deadline, comes first. Deleted names get a red line through them, and the page moves on to the next account.
- **Emails tab:** every newsletter and notification sender. Unsubscribe with the sender's own link, or move all of that sender's emails to Trash after a count and a confirm step.

The page works on phones and computers, in light and dark.

## You need

- Claude with skills and artifacts
- Gmail connected to Claude

## Set it up

1. Download this repository and zip the `inbox-account-cleanup` folder inside it.
2. Add the zip as a skill in Claude.
3. Ask: "Find all my online accounts and build the cleanup page."

Ask "refresh my Account cleanup page" later to add new accounts. Your marks stay.

## Before you delete emails

- Emails can be restored from Gmail's Trash for 30 days, **unless you empty the Trash**. Nothing in this project can bring them back after that.
- Delete emails takes everything from that sender, including receipts, statements and security alerts. You can untick individual sender addresses first.
- Each run covers about 1,000 threads. The page tells you when there are more.

## Limits

- It finds only what is still in the mailbox. Accounts made with another address, or whose emails you deleted, will not show up.
- Marks are a plan. The page cannot close an account for you.
- Claude judges what counts as an account, so expect a few mistakes.

## Privacy

- Claude reads your email through your own Gmail connection to build the lists.
- Your lists are stored in the page's private database, not in the page's code. The page is private until you share it.
- The page can search Gmail and move emails to Trash. It cannot send email or delete it for good.
- Unsubscribe links contain personal tokens. `.gitignore` blocks the data files the script writes. If you contribute, check that no real email data is in your changes.

## What is in here

| Path | What it does |
|---|---|
| `inbox-account-cleanup/SKILL.md` | The steps Claude follows |
| `inbox-account-cleanup/scripts/cleanup.py` | Merges saved Gmail results, finds unsubscribe links and builds the page's data. Python 3.9 or later, standard library only |
| `inbox-account-cleanup/assets/account-cleanup.html` | The page, with no data in it |

## Contributing

Issues and pull requests are welcome. Use invented data in bug reports, never real emails or unsubscribe links.

## License

[MIT](LICENSE). This is an independent project, not affiliated with Anthropic or Google.
