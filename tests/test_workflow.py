import json
from pathlib import Path

import pytest

from hr_agent.workflow import (
    DEFAULT_DOCUMENTS_DIR,
    DEMO_EMPLOYEES_FILE,
    _load_sections,
    _model_settings,
    build_graph,
)


def fixed_answer(question, retrieved):
    return "You get one paid working day off."


def test_answers_from_retrieved_document_with_source():
    result = build_graph(answerer=fixed_answer).invoke(
        {"question": "How many paid days off do I get for my wedding?"}
    )

    assert result["answer"] == (
        "You get one paid working day off. "
        "[Source: leave_policy.md#Wedding leave]"
    )
    assert result["sources"] == ["leave_policy.md#Wedding leave"]


def test_uncovered_question_gets_hr_ticket_instead_of_guess():
    result = build_graph(answerer=fixed_answer).invoke(
        {"question": "What is the policy for payroll corrections?"}
    )

    assert result["answer"] == (
        "I couldn't find this in the HR documents, so I won't guess. "
        "I saved your question as ticket HR-0001. Please contact HR directly and mention HR-0001."
    )
    assert result["sources"] == []


def test_personal_question_requests_employee_id():
    result = build_graph(answerer=fixed_answer).invoke(
        {"question": "How many vacation days do I have left?"}
    )

    assert result["answer"] == "Please provide your employee ID to look up your leave balance."
    assert result["sources"] == []


def test_personal_question_returns_only_demo_balance_for_known_id():
    result = build_graph(answerer=fixed_answer).invoke(
        {
            "question": "How many vacation days do I have left?",
            "employee_id": "001",
        }
    )

    assert result["answer"] == (
        "Your remaining annual leave balance is 12 days. "
        "[Source: demo_employees.json#001]"
    )
    assert result["sources"] == ["demo_employees.json#001"]


def test_personal_question_does_not_return_data_for_unknown_id():
    result = build_graph(answerer=fixed_answer).invoke(
        {
            "question": "How many vacation days do I have left?",
            "employee_id": "UNKNOWN",
        }
    )

    assert result["answer"] == "No matching employee ID exists in the demo records."
    assert result["sources"] == []


def test_german_personal_question_returns_german_demo_balance():
    result = build_graph(answerer=fixed_answer).invoke(
        {
            "question": "Wie viele Urlaubstage habe ich noch?",
            "employee_id": "001",
        }
    )

    assert result["intent"] == "personal"
    assert result["answer"] == (
        "Dein verbleibender Jahresurlaub beträgt 12 Tage. "
        "[Quelle: demo_employees.json#001]"
    )


def test_german_payslip_question_routes_to_personal_lookup_without_wrong_balance():
    result = build_graph(answerer=fixed_answer).invoke(
        {
            "question": "Ich habe eine Frage zu meiner Gehaltsabrechnung vom letzten Monat.",
            "employee_id": "001",
        }
    )

    assert result["intent"] == "personal"
    assert result["answer"] == (
        "Gehaltsabrechnungen sind in diesem Demo nicht verfügbar. Bitte wende dich an HR."
    )
    assert result["sources"] == []


def test_english_payslip_question_does_not_return_leave_balance():
    result = build_graph(answerer=fixed_answer).invoke(
        {
            "question": "I have a question about my payslip from last month.",
            "employee_id": "001",
        }
    )

    assert result["intent"] == "personal"
    assert result["sources"] == []
    assert "payslip" in result["answer"].lower()


def test_personal_entitlement_question_does_not_return_balance():
    result = build_graph(answerer=fixed_answer).invoke(
        {
            "question": "What is my vacation entitlement?",
            "employee_id": "001",
        }
    )

    assert result["intent"] == "personal"
    assert result["sources"] == []
    assert "entitlement" in result["answer"].lower()


def test_personal_work_hours_question_does_not_use_public_policy_answer():
    result = build_graph(answerer=fixed_answer).invoke(
        {
            "question": "What are my working hours?",
            "employee_id": "001",
        }
    )

    assert result["intent"] == "personal"
    assert result["sources"] == []
    assert "working hours" in result["answer"].lower()


def test_german_question_retrieves_english_policy_section():
    result = build_graph(answerer=fixed_answer).invoke(
        {"question": "Wie viele bezahlte Tage bekomme ich für meine Hochzeit?"}
    )

    assert result["intent"] == "general"
    assert result["sources"] == ["leave_policy.md#Wedding leave"]
    assert result["answer"].endswith("[Quelle: leave_policy.md#Wedding leave]")


def test_german_no_match_uses_german_fallback():
    result = build_graph(answerer=fixed_answer).invoke(
        {"question": "Wie funktioniert die Buchung von Dienstreisen?"}
    )

    assert result["ticket_id"] == "HR-0001"
    assert result["answer"] == (
        "Dazu finde ich in den HR-Dokumenten nichts, deshalb rate ich nicht. "
        "Ich habe deine Frage als Ticket HR-0001 gespeichert. Bitte wende dich direkt an HR "
        "und nenne HR-0001."
    )


def test_unknown_question_creates_numbered_hr_ticket_without_calling_model():
    import json

    from hr_agent import workflow

    def no_model(question, sections):
        raise AssertionError("model must not be called without a policy match")

    graph = build_graph(answerer=no_model)
    first = graph.invoke({
        "question": "What is the policy for payroll corrections?",
        "employee_id": "001",
        "discord_user_id": "123",
    })
    second = graph.invoke({"question": "Who approves business trips abroad?"})

    assert first["ticket_id"] == "HR-0001"
    assert second["ticket_id"] == "HR-0002"
    assert "HR-0001" in first["answer"] and "won't guess" in first["answer"]
    assert "will get back to you" not in first["answer"]
    assert first["sources"] == []
    tickets = [json.loads(line) for line in workflow.TICKETS_FILE.read_text().splitlines()]
    assert tickets[0]["status"] == "open"
    assert tickets[0]["question"] == "What is the policy for payroll corrections?"
    assert tickets[0]["employee_id"] == "001"
    assert tickets[0]["discord_user_id"] == "123"


def test_model_settings_accept_openai_compatible_provider(monkeypatch):
    monkeypatch.setenv("HR_LLM_API_KEY", "sample-key")
    monkeypatch.setenv("HR_LLM_BASE_URL", "https://provider.example/v1")
    monkeypatch.setenv("HR_LLM_MODEL", "provider-chat-model")
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    monkeypatch.delenv("DEEPSEEK_MODEL", raising=False)

    assert _model_settings() == {
        "api_key": "sample-key",
        "base_url": "https://provider.example/v1",
        "model": "provider-chat-model",
    }


def test_model_settings_preserve_legacy_deepseek_configuration(monkeypatch):
    monkeypatch.delenv("HR_LLM_API_KEY", raising=False)
    monkeypatch.delenv("HR_LLM_BASE_URL", raising=False)
    monkeypatch.delenv("HR_LLM_MODEL", raising=False)
    monkeypatch.setenv("DEEPSEEK_API_KEY", "legacy-key")
    monkeypatch.setenv("DEEPSEEK_MODEL", "legacy-model")

    assert _model_settings() == {
        "api_key": "legacy-key",
        "base_url": "https://api.deepseek.com",
        "model": "legacy-model",
    }


def test_demo_employee_fixture_has_four_named_group_members():
    data = json.loads(DEMO_EMPLOYEES_FILE.read_text(encoding="utf-8"))
    records = {record["employee_id"]: record for record in data["employees"]}

    assert {employee_id: record["name"] for employee_id, record in records.items()} == {
        "001": "Ilham",
        "002": "Jannick",
        "003": "My",
        "004": "Tshering",
    }
    for employee_id in records:
        result = build_graph(answerer=fixed_answer).invoke(
            {
                "question": "How many vacation days do I have left?",
                "employee_id": employee_id,
            }
        )
        assert result["sources"] == [f"demo_employees.json#{employee_id}"]


def test_demo_employee_fixture_has_contract_titles_and_hours():
    data = json.loads(DEMO_EMPLOYEES_FILE.read_text(encoding="utf-8"))
    records = {record["employee_id"]: record for record in data["employees"]}

    assert {employee_id: record.get("job_title") for employee_id, record in records.items()} == {
        "001": "Junior Quest Designer",
        "002": "Intern VFX Artist",
        "003": "Senior 3D Environmental Artist",
        "004": "Chief People Officer",
    }
    assert {employee_id: record.get("working_hours_per_week") for employee_id, record in records.items()} == {
        employee_id: 40 for employee_id in records
    }
    assert {employee_id: record.get("salary") for employee_id, record in records.items()} == {
        "001": 40000,
        "002": 30000,
        "003": 70000,
        "004": 120000,
    }


def test_working_hours_question_retrieves_sample_rule():
    result = build_graph(answerer=fixed_answer).invoke(
        {"question": "What are Team9's standard working hours?"}
    )

    assert result["sources"] == ["work_arrangements.md#Working hours"]


def test_overtime_question_retrieves_sample_rule():
    result = build_graph(answerer=fixed_answer).invoke(
        {"question": "How is approved overtime exchanged for time off?"}
    )

    assert result["sources"] == ["work_arrangements.md#Overtime"]


def test_notice_period_question_retrieves_sample_rule():
    result = build_graph(answerer=fixed_answer).invoke(
        {"question": "What is the notice period when leaving Team9?"}
    )

    assert result["sources"] == ["employment_policy.md#Notice period"]


def test_ambiguous_single_word_does_not_choose_a_random_policy():
    result = build_graph(answerer=fixed_answer).invoke({"question": "Tell me about leave"})

    assert result["sources"] == []


def test_contract_request_routes_to_pdf_for_mapped_employee():
    def fail_if_called(question, retrieved):
        raise AssertionError("Contract requests must not call the LLM.")

    result = build_graph(answerer=fail_if_called).invoke(
        {
            "question": "Please send me my employment contract.",
            "employee_id": "001",
        }
    )

    assert result["intent"] == "contract"
    assert isinstance(result.get("contract_pdf"), bytes)
    assert result["sources"] == []


def test_contract_request_without_mapping_returns_no_pdf():
    result = build_graph(answerer=fixed_answer).invoke(
        {"question": "Please send me my employment contract."}
    )

    assert result["intent"] == "contract"
    assert result.get("contract_pdf") is None
    assert "linked" in result["answer"].lower()


def test_german_contract_request_routes_to_pdf():
    result = build_graph(answerer=fixed_answer).invoke(
        {
            "question": "Bitte sende mir meinen Arbeitsvertrag.",
            "employee_id": "004",
        }
    )

    assert result["intent"] == "contract"
    assert result["language"] == "de"
    assert isinstance(result.get("contract_pdf"), bytes)


def _documented_demo_questions():
    guide = Path(__file__).resolve().parents[1] / "docs" / "demo-questions.md"
    cases = []
    for line in guide.read_text(encoding="utf-8").splitlines():
        if not line.startswith("|"):
            continue
        cells = [cell.strip().strip("`") for cell in line.strip("|").split("|")]
        if cells[0] == "Topic" or set(cells[0]) <= {"-"}:
            continue
        _, english, german, expected = cells
        cases.extend(
            [
                ("en", english, expected),
                ("de", german, expected),
            ]
        )
    return cases


def test_demo_question_guide_covers_every_hr_policy_section():
    documented = {
        expected.split(":", 1)[1]
        for _, _, expected in _documented_demo_questions()
        if expected.startswith("policy:")
    }
    actual = {section["source"] for section in _load_sections(DEFAULT_DOCUMENTS_DIR)}

    assert documented == actual


@pytest.mark.parametrize(
    ("language", "question", "expected"),
    _documented_demo_questions(),
)
def test_documented_demo_questions_reach_expected_route(language, question, expected):
    result = build_graph(answerer=fixed_answer).invoke(
        {"question": question, "employee_id": "001"}
    )
    expected_route, detail = expected.split(":", 1)

    assert result["language"] == language
    if expected_route == "policy":
        assert result["intent"] == "general"
        assert result["sources"] == [detail]
    elif expected_route == "personal":
        assert result["intent"] == "personal"
        if detail == "leave_balance":
            assert result["sources"] == ["demo_employees.json#001"]
        else:
            assert detail == "payslip"
            assert result["sources"] == []
            expected_word = "gehaltsabrechnung" if language == "de" else "payslip"
            assert expected_word in result["answer"].lower()
    elif expected_route == "contract":
        assert detail == "private_pdf"
        assert result["intent"] == "contract"
        assert isinstance(result.get("contract_pdf"), bytes)
        assert result["sources"] == []
    else:
        assert expected_route == "ticket"
        assert detail == "hr_ticket"
        assert result["intent"] == "general"
        assert result["sources"] == []
        assert result["ticket_id"].startswith("HR-")
        assert result["ticket_id"] in result["answer"]
