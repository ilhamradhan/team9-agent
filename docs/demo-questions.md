# Demo questions

Use these tested prompts during the demo. They are grouped by the workflow or policy section the bot should reach.

| Topic | English question | German question | Expected route or source |
|---|---|---|---|
| Annual leave | How many annual leave days does Team9 provide? | Wie viele Tage Jahresurlaub gibt es bei Team9? | `policy:leave_policy.md#Annual leave` |
| Wedding leave | What is Team9's wedding leave rule? | Wie viel Urlaub gibt es zur Hochzeit? | `policy:leave_policy.md#Wedding leave` |
| Remote work | Can employees work remotely? | Wie oft dürfen Mitarbeitende im Homeoffice arbeiten? | `policy:work_arrangements.md#Remote work` |
| Equipment | What equipment can employees request from IT? | Welche Ausstattung kann ich von IT bekommen? | `policy:work_arrangements.md#Equipment` |
| Working hours | How many hours do full-time employees work each week? | Wie viele Stunden pro Woche arbeitet Vollzeit? | `policy:work_arrangements.md#Working hours` |
| Overtime | Can I have an overtime? | Wie werden Überstunden ausgeglichen? | `policy:work_arrangements.md#Overtime` |
| Notice period | What is the notice period at Team9? | Wie lang ist die Kündigungsfrist bei Team9? | `policy:employment_policy.md#Notice period` |
| Personal leave balance | How many vacation days do I have left? | Wie viele Urlaubstage habe ich noch? | `personal:leave_balance` |
| Contract PDF | Please send me my employment contract. | Bitte sende mir meinen Arbeitsvertrag als PDF. | `contract:private_pdf` |
| Payslip request (Payroll hand-off) | Can I see my payslip? | Kann ich meine Gehaltsabrechnung sehen? | `personal:payslip` |
| Unsupported question (HR ticket) | What is the policy for payroll corrections? | Wie funktioniert die Buchung von Dienstreisen? | `ticket:hr_ticket` |

## Case: question the documents don't cover (HR ticket)

This is required case 2 from the brief: the agent must not guess, and the question must reach HR.

1. In `#hr-helpdesk`, type `/ask` and enter: `What is the policy for payroll corrections?`
2. The bot finds no matching policy section, so it does not ask the model and does not guess.
3. It creates an open ticket with the next number, for example `HR-0001`, and saves it in `logs/hr_tickets.jsonl` with the question, time, employee ID, and Discord ID.
4. The bot posts the ticket in the HR-only channel set in `DISCORD_HR_TICKET_CHANNEL_ID`.
5. The asker gets a private reply: "I couldn't find this in the HR documents, so I won't guess. I created ticket HR-0001 and passed it to HR. HR will get back to you." Nothing is posted in `#hr-helpdesk`.
6. If the HR channel is not set or the post fails, the reply says so instead: the ticket is saved, and the asker should contact HR directly with the ticket number.

German works the same way: `Wie funktioniert die Buchung von Dienstreisen?` gets the reply in German with the ticket number.

## Case: identity check before personal data (/verify)

This is required case 3 from the brief: personal data only after an ID check.

1. In `#hr-helpdesk`, use `/ask`: `How many vacation days do I have left?` (German: `Wie viele Urlaubstage habe ich noch?`).
2. Without a recent check, the bot replies privately: "Please verify first with /verify, then ask your question again." The question is not stored and no record is looked up.
3. Type `/verify`. A private form asks for **Employee ID** and **Demo PIN**. The demo PINs are in `data/demo/demo_employees.json` (001: 4821, 002: 7350, 003: 1964, 004: 2580). The ID must be the one mapped to your Discord account.
4. On a match, the bot replies "Verified for 15 minutes." A wrong PIN or another employee's ID is rejected privately, with no lockout and nothing logged.
5. Ask the leave-balance or contract question again with `/ask`. Now the bot answers privately.

General policy questions, such as wedding leave, need no `/verify`.

## Case: payslip question handed off to Payroll

Payslips belong to Payroll, not HR. For this demo, payslips are the only topic handed to another group's agent.

1. In `#hr-helpdesk`, use `/ask`: `Can I see my payslip?` (German: `Kann ich meine Gehaltsabrechnung sehen?`). No `/verify` is needed because no personal data is shown.
2. If `DISCORD_HR_HANDOFF_CHANNEL_ID` is set, the bot posts in that private channel: `📨 Hand-off PAY-<interaction ID> · target: Payroll · topic: payslip`. The post has no employee ID and no question text.
3. The asker gets a private reply with the AI notice: "Payslips are handled by Payroll, so I left your request for Payroll under reference PAY-<interaction ID>. The reference matches the channel post. No Payroll agent is connected in this demo yet."
4. Without the channel, or if the post fails, the asker gets the usual private "Payslip details are not part of this demo. Please contact HR." and nothing is said about Payroll.

## AI notice and request log

- Every answer the bot sends ends with a small line saying it is an AI assistant and that HR gives binding answers.
- Every personal or contract request is written to `logs/personal_requests.jsonl` (time, demo employee ID, request type, topic, outcome) so HR can spot-check personal lookups. It holds no Discord IDs, question text, or answers.

When a policy section or workflow changes, add one English and one German prompt here and cover both in the automated tests. Personal answers and contract PDFs should stay private.
