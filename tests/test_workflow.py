from hr_agent.workflow import _model_settings, build_graph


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


def test_falls_back_when_documents_do_not_cover_question():
    result = build_graph(answerer=fixed_answer).invoke(
        {"question": "What is the policy for payroll corrections?"}
    )

    assert result["answer"] == (
        "I couldn't find this information in the provided HR documents. "
        "Please ask HR."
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

    assert result["answer"] == (
        "Dazu finde ich in den bereitgestellten HR-Dokumenten keine Information. "
        "Bitte wende dich an HR."
    )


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
