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
| Payslip request | Can I see my payslip? | Kann ich meine Gehaltsabrechnung sehen? | `personal:payslip` |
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

## AI notice and request log

- Every answer the bot sends ends with a small line saying it is an AI assistant and that HR gives binding answers.
- Every personal or contract request is written to `logs/personal_requests.jsonl` (time, demo employee ID, request type, topic, outcome) so HR can spot-check personal lookups. It holds no Discord IDs, question text, or answers.

When a policy section or workflow changes, add one English and one German prompt here and cover both in the automated tests. Personal answers and contract PDFs should stay private.
