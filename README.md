# TDS P2 agent for Railway

A Telegram agent that reads tasks from [@tdsiitmbot](https://t.me/tdsiitmbot) and solves them by itself, day and night.
It runs on [Railway](https://railway.com) with your own Telegram account and your own free AI keys.

> **Before you use it:** follow your course's rules on what you may share and reuse. The agent acts under **your** name.
> Your Telegram login and keys are stored as variables in **your** Railway project: never put them in GitHub, and never
> let someone else set this up with your login.

## What you need

| Thing | Where |
|---|---|
| Railway account | https://railway.com (sign up with GitHub) |
| Telegram API ID and hash | https://my.telegram.org → API development tools |
| At least one free AI key | https://aistudio.google.com/apikey (more: NVIDIA, OpenRouter, Groq) |
| Optional: GitHub classic token with **only** `repo`, `workflow`, `gist` | https://github.com/settings/tokens |
| Python 3.10+ on your computer, once, for the login | https://python.org |

Railway's [trial](https://docs.railway.com/pricing/free-trial) is 30 days with a one-time $5 credit and no card. Accounts
that Railway cannot verify get restricted internet access. Check your usage page now and then: when the credit is used
up, the agent stops.

## Set up

**1. Copy the code.** Press **Fork** at the top of this page. On your computer, download the fork (Code → Download ZIP)
and unzip it.

**2. Log in on your computer.** In a terminal in that folder:

```bash
pip install telethon
python login.py
```

Answer the questions. It writes `railway-variables.txt`. **That file controls your Telegram account.**

**3. Create the service.** Railway → **New Project** → **Deploy from GitHub repo** → your fork. The first deploy stops
with "Run login.py": that is expected, the variables are still missing.

**4. Add a volume** (recommended). Right-click the service → **Attach volume** → mount path `/data`. It keeps settings
and progress. Without it the agent works, but forgets `!auto` and `!alert` changes and tasks in progress at each deploy.

**5. Paste the variables.** Service → **Variables** → **Raw Editor** → paste all lines of `railway-variables.txt` →
save → **Deploy**. Then delete the file from your computer.

**6. Check.** The deploy log ends with `agent up as @you`. In Telegram, a new group **🤖 TDS P2 Agent** appears:

- send `!status` there: it should answer
- send `/test_agent` to the bot: the agent should solve it by itself
- send `!alert` there to set up loud phone alerts (optional)

No domain or port is needed. Keep **one** replica and do not turn on serverless/app sleeping.

## Commands (in the status group)

`!status` · `!trail` (last actions) · `!pause` / `!resume` · `!stop` (current task) · `!auto on` / `!auto off` ·
`!alert` · `!shutdown` · `!help`

## Settings (Railway variables)

| Variable | Meaning |
|---|---|
| `TG_API_ID`, `TG_API_HASH`, `TG_SESSION` | Telegram login, from `login.py` |
| `P2_GROUP` | numeric id of your P2 group, from `login.py` |
| `LLM_CHAIN` | order of AI services, e.g. `gemini,nvidia,openrouter` |
| `GEMINI_API_KEY`, `NVIDIA_API_KEY`, `OPENROUTER_API_KEY`, `GROQ_API_KEY` | AI keys |
| `GITHUB_TOKEN` | optional |
| `AUTO_MODE` | `on`: act without asking. `off`: ask in Telegram first; no answer means no |

## If something goes wrong

| Log says | Do this |
|---|---|
| `Run login.py on your computer` | variables are missing or cut off: step 5 |
| `Telegram does not accept this login` | run `login.py` again and replace `TG_SESSION` |
| `NOT STARTING: task commands could not be locked away` | Railway blocked switching users; the agent refuses to run unprotected |
| connection errors to Telegram | your trial may have restricted network access: verify the account with Railway |
| `every LLM failed` | free limits are used up: add another key and put its name in `LLM_CHAIN` |

Run only **one** copy per Telegram account. Telegram can cancel a login that is used from two places at once.

## How your login is protected

Commands that the AI runs for a task use a separate Linux user without any rights. It cannot read the data folder, the
code or the agent's variables, and nothing it starts survives the command. The agent checks this at every start and
refuses to run if it is not true. `tests/container_test.py` proves it on every push (Actions tab). Secret values are also
blocked from every message, file and commit the agent sends.

This is weaker than a virtual machine of your own: task commands still have internet access and share the container.

## When the project is over

Railway → project → Settings → **Delete project**. In Telegram: Settings → Devices → end "TDS P2 agent (Railway)". Delete
the AI keys and the GitHub token.

## Licence

MIT. Built on a course template, Copyright (c) 2026 Atul Pandey; see [LICENSE](LICENSE).
