# AGENTS.md

## Project

Team9 HR Help Desk is a class-demo application built with Python, LangGraph, LangChain, and Discord. It uses fictional HR policies and employee records. It is not a production HR system.

## Project vision

Keep the application simple, understandable, and easy for the team to extend. Do not turn it into a general-purpose autonomous agent.

## Core behavior

- General HR questions retrieve a relevant policy and cite its source.
- Only Discord IDs listed in `DISCORD_HR_USER_MAP` may use `/ask` for general or personal questions. Reject unregistered IDs privately before collecting a question.
- Supported general answers may be posted in `#hr-helpdesk`, mention the asker, and link to the policy. Keep the question text private and suppress link embeds.
- Personal answers, unsupported questions, and no-source fallbacks stay private. Never post personal HR information or a public notice about a personal request.
- The only personal record lookup currently supported is remaining annual leave for a mapped demo employee.
- Leave-balance and contract requests require `/verify` within the last 15 minutes. Unverified users get a private "verify first, then ask again" reply; do not store their question or run the lookup.
- `/verify` opens a private form for employee ID and demo PIN, checked against the record mapped to the Discord account. No lockout, no failed-attempt log. Never log the PIN or send it to the LLM.
- Contract requests use the local fictional employee record and fixed template. Do not ask the LLM to write contract terms or send employee records to the LLM. Send the PDF by DM only. If the DM fails, never post the PDF in a channel.
- Do not guess when a policy or personal record is missing. Direct the user to HR.
- When no policy matches a question, the workflow's `create_hr_ticket` node saves an open ticket in `logs/hr_tickets.jsonl` and the answer gives the ticket number. The bot posts the ticket in `DISCORD_HR_TICKET_CHANNEL_ID` (HR-only channel) and replies to the asker privately. Only promise an HR reply when that post succeeded; otherwise tell the asker to contact HR with the ticket number.
- Payslip questions are handed to Payroll (`HANDOFF_TARGETS`): the bot posts reference, target, and topic in `DISCORD_HR_HANDOFF_CHANNEL_ID`. The reference is `PAY-<interaction ID>`; there is no hand-off counter or log. Never include the employee ID, Discord ID, or question text. Only tell the user the request was left for Payroll when the post succeeded; otherwise keep the "contact HR" reply. No other agent is connected yet.
- Every answer the bot sends ends with the AI notice (`with_ai_notice`).
- Personal and contract requests are logged in `logs/personal_requests.jsonl` for HR spot checks. Log only time, demo employee ID, request type, topic, outcome, and sources. Never log Discord IDs, question text, or answers. Never commit `logs/`.

## Adding HR policies

- Add policy content under `data/hr/` and use fictional rules only.
- Put one clear fictional/demo disclaimer near the top of each policy file.
- Put each retrievable rule under a `##` heading. The loader uses these headings to split policy sections and build citations. Keep headings clear and distinct.
- When adding or changing a policy section, add an English and a German example question for it to `docs/demo-questions.md`.
- Keep the expected source in the guide accurate. Automated tests check that every `data/hr` section is covered and that each listed prompt retrieves its expected source.

## Development rules

- Make the smallest change that fully solves the task.
- Do not refactor unrelated code or add speculative features.
- Use only fictional HR data. Approved group-member names may label demo records, but balances, salaries, employment details, and contracts must be invented.
- Never add real employee records, credentials, or secrets. Do not commit `.env`.
- Keep personal employee data out of LLM prompts. Prefer deterministic routing and local lookups over unnecessary LLM behavior.
- When adding or changing a workflow, add English and German demo prompts where supported, then add tests for the expected route and privacy behavior.
- Update the README when setup or user-facing behavior changes.
- Prefer clear, maintainable code over clever abstractions.
- Keep code focused, simple, and easy for teammates to review. Avoid abstractions that do not solve the current need.
- Write documentation in plain, specific language. Cut filler, buzzwords, and unsupported claims while preserving meaning.

## Testing

Run the test suite after changes:

```sh
uv run pytest -q
```

Tests use a mock answerer for policy questions and do not require live LLM credentials or Discord access. Do not claim a live Discord flow was tested unless it was actually tested.

Also check whitespace and conflict markers before finishing:

```sh
git diff --check
```
