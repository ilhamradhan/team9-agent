# Team 9 HR Help Desk prototype

A class-demo HR chatbot for Team9, a fictional 10-person video-game company. It answers questions using fictional HR rules and four demo employee records. It is not a production HR service.

## Problem

Team9's 10 employees need one place to ask HR questions and get consistent answers from company policies. This chatbot is Team9's internal HR help desk.

## What the bot can do

- Answer general questions about annual leave, wedding leave, remote work, equipment, working hours, overtime, and notice periods. It mentions the asker and links to the policy section used.
- Handle questions in English or German.
- Privately look up the remaining annual leave for one of four mapped demo employees.
- Create a one-page fictional contract from a fixed template and send it by DM. The PDF uses the demo employee's name, job title, hours, and salary, plus the generation date and time. The model does not write the contract.
- Give a private fallback when no policy supports an answer.

Payslips and personal work-hour or notice-period records are not included.

See the [demo question guide](docs/demo-questions.md) for tested English and German prompts. The test suite checks that each one reaches its expected policy or workflow.

## How the bot works

1. An employee types `/ask` in `#hr-helpdesk`.
2. The bot opens a private form for the question.
3. For general questions, it looks up a rule, posts the cited answer and source link in `#hr-helpdesk`, and mentions the asker. The question text stays private.
4. For personal questions, it checks the fictional employee record and replies privately. Contract requests create a PDF from the local template and send it by DM only. If the DM fails, the bot reports that privately without posting the file.
5. If it cannot find an answer in the rules, it replies privately.

The prototype does not create HR tickets.

## Workflow
![Excalidraw workflow diagram](media/hr-helpdesk-workflow.svg)

## Requirements

- Python 3.11 or newer
- `uv`
- A Discord application with a bot user, invited to your server
- An API key for an OpenAI-compatible chat-completions provider

## Install on another machine

Clone the repository and install dependencies:

```sh
git clone https://github.com/ilhamradhan/team9-agent.git
cd team9-agent
uv sync --extra dev
```

Create `.env` from the example. On macOS/Linux:

```sh
cp .env.example .env
```

On Windows PowerShell:

```powershell
Copy-Item .env.example .env
```

Edit `.env` with your own provider and Discord settings. Do not commit this file or share its secrets.

## Configure the model

The app uses LangChain's `ChatOpenAI` client. Set the API key, base URL, and model ID in `.env`:

```dotenv
HR_LLM_API_KEY=your-provider-key
HR_LLM_BASE_URL=https://api.deepseek.com
HR_LLM_MODEL=deepseek-flash
```

Use any provider that supports the OpenAI Chat Completions API. Example settings:

| Provider | `HR_LLM_BASE_URL` | `HR_LLM_MODEL` |
| --- | --- | --- |
| DeepSeek | `https://api.deepseek.com` | `deepseek-flash` or another model enabled for your key |
| OpenAI | `https://api.openai.com/v1` | A model ID enabled for your account |
| OpenRouter | `https://openrouter.ai/api/v1` | The provider/model ID shown in OpenRouter |
| Another compatible provider | The endpoint in its API docs | The model ID in its API docs |

Provider model IDs and compatibility can change. If a request fails, check the provider's required endpoint and model ID. Existing `.env` files using `DEEPSEEK_API_KEY` and `DEEPSEEK_MODEL` are still supported when the generic `HR_LLM_*` values are unset.

## Create and invite the Discord bot

1. Create an application in the [Discord Developer Portal](https://discord.com/developers/applications).
2. Open **Bot** and add a bot user. Copy or reset the **Bot Token** and set it as `DISCORD_HR_BOT_TOKEN` in `.env`. Do not use the Application ID or Public Key as the token. The OAuth2 **Public Client** toggle is not needed.
3. Under **OAuth2 → URL Generator**, select the `bot` and `applications.commands` scopes. Grant only `View Channels` and `Send Messages` in `#hr-helpdesk`. Add `Embed Links` only if you want rich embeds. Do not enable the Message Content intent.
4. Invite the bot to your server using the generated URL. Make sure members can use application commands in `#hr-helpdesk`.
5. In Discord, enable Developer Mode. Copy your server ID and `#hr-helpdesk` channel ID into `.env`:

```dotenv
DISCORD_HR_GUILD_ID=your-server-id
DISCORD_HR_CHANNEL_ID=your-hr-helpdesk-channel-id
```

6. Add each demo participant's Discord user ID to the allowlist. Map it to a
   fictional employee number in `data/demo/demo_employees.json`. Only listed IDs
   may use `/ask` for general or personal questions.

```dotenv
DISCORD_HR_USER_MAP=your-discord-user-id=001
```

Separate multiple mappings with commas. This allowlist selects a fictional record, it does not verify a real employment identity. Do not add real HR data.

## Test on the CLI

Run the tests and try a local mock query without an API call:

```sh
uv run pytest -q
uv run team9-agent --mock "How many paid days off do I get for my wedding?"
```

To use your configured model from the CLI:

```sh
uv run team9-agent "How many paid days off do I get for my wedding?"
```

## Run the Discord Bot gateway (to make the Bot Online)
Start the bot from the project directory:

```sh
uv run team9-hr-bot
```

Keep this process running while members use `/ask` in `#hr-helpdesk`. To stop it in the foreground, press `Ctrl+C`. To restart it, stop it and run `uv run team9-hr-bot` again.

If you started it in the background, find its PID with `pgrep -af team9-hr-bot`, stop that PID with `kill <PID>`, then start it again. Run only one instance with this bot token. The bot is not installed as a system service, so it will not start automatically after a machine reboot.

## Data and limits

- `data/hr/` contains fictional policies about leave, remote work, equipment, working hours, overtime, and notice periods. These are demo examples, not legal guidance.
- `data/demo/demo_employees.json` contains four demo records for the fictional 10-person company. The records use team-provided names and fictional salaries and leave balances.
- `templates/employment_contract.md` is filled from the mapped demo record and rendered to a one-page PDF in memory. The PDF is fictional, not legally valid, and sent by DM only.
- Matched policy questions and retrieved policy text are sent to the configured model provider. Personal-record lookups stay local to the app.
- The CLI employee number and Discord user mapping only select a demo record, neither verifies employment.
- The prototype has no real HR ticket system or production authentication. Do not use confidential HR data.
