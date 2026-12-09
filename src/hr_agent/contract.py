from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime
from html import escape
from io import BytesIO
from pathlib import Path

import markdown
from xhtml2pdf import pisa

CONTRACT_TEMPLATE = Path(__file__).resolve().parents[2] / "templates" / "employment_contract.md"


def render_contract_pdf(employee: Mapping[str, object]) -> bytes:
    name = str(employee.get("name", "")).strip()
    job_title = str(employee.get("job_title", "")).strip()
    salary = employee.get("salary")
    hours = employee.get("working_hours_per_week")
    local_now = datetime.now().astimezone()
    offset = local_now.strftime("%z")
    date = f"{local_now.strftime('%B %d, %Y at %I:%M %p')} UTC{offset[:3]}:{offset[3:]}"
    if not name or not job_title or not isinstance(hours, int) or isinstance(hours, bool) or hours <= 0:
        raise ValueError("The demo employee record is missing contract details.")
    if (
        not isinstance(salary, (int, float))
        or isinstance(salary, bool)
        or salary < 0
    ):
        raise ValueError("The demo employee record is missing a valid salary.")

    template = CONTRACT_TEMPLATE.read_text(encoding="utf-8")
    values = {
        "{{name}}": escape(name),
        "{{job_title}}": escape(job_title),
        "{{working_hours}}": f"{hours} hours per week",
        "{{salary}}": f"${salary:,.2f} per year",
        "{{date}}": escape(date),
    }
    for placeholder, value in values.items():
        template = template.replace(placeholder, value)

    body = markdown.markdown(template)
    document = f"""<!doctype html>
<html>
<head>
<meta charset="utf-8" />
<style>
@page {{ size: A4; margin: 14mm 17mm; }}
body {{ font-family: Helvetica, sans-serif; font-size: 10pt; color: #222; }}
h1 {{ font-size: 19pt; margin: 8pt 0 10pt; }}
h2 {{ font-size: 12pt; margin: 10pt 0 4pt; }}
p {{ margin: 5pt 0; }}
li {{ margin: 2pt 0; }}
</style>
</head>
<body>{body}</body>
</html>"""

    output = BytesIO()
    result = pisa.CreatePDF(document, dest=output, encoding="utf-8")
    if result.err:
        raise RuntimeError("The fictional contract PDF could not be rendered.")
    return output.getvalue()
