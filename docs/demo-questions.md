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
| Unsupported policy | What is the policy for payroll corrections? | Wie funktioniert die Buchung von Dienstreisen? | `fallback:no_policy_match` |

When a policy section or workflow changes, add one English and one German prompt here and cover both in the automated tests. Personal answers and contract PDFs should stay private.
