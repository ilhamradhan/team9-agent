import pytest

from hr_agent.discord_bot import parse_discord_user_map


def test_parse_discord_user_map():
    assert parse_discord_user_map("123=001, 456=002") == {
        "123": "001",
        "456": "002",
    }


def test_rejects_malformed_discord_user_map():
    with pytest.raises(ValueError):
        parse_discord_user_map("not-a-user-map")


def test_maps_discord_account_to_synthetic_employee_record():
    from hr_agent.discord_bot import graph_input_for_user

    assert graph_input_for_user(
        "How many vacation days do I have left?", 123, {"123": "001"}
    ) == {
        "question": "How many vacation days do I have left?",
        "employee_id": "001",
    }


def test_unmapped_discord_account_does_not_get_an_employee_id():
    from hr_agent.discord_bot import graph_input_for_user

    assert graph_input_for_user("What is the policy?", 999, {}) == {
        "question": "What is the policy?"
    }


def test_ask_command_has_no_public_question_argument():
    from hr_agent.discord_bot import HRBot

    bot = HRBot(1, 2, {})
    command = bot.tree.get_command("ask")

    assert command is not None
    assert command.parameters == []
