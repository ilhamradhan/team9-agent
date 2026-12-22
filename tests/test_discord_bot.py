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
        "discord_user_id": "123",
        "employee_id": "001",
    }


def test_unmapped_discord_account_does_not_get_an_employee_id():
    from hr_agent.discord_bot import graph_input_for_user

    assert graph_input_for_user("What is the policy?", 999, {}) == {
        "question": "What is the policy?",
        "discord_user_id": "999",
    }


def test_ask_command_has_no_public_question_argument():
    from hr_agent.discord_bot import HRBot

    bot = HRBot(1, 2, {})
    command = bot.tree.get_command("ask")

    assert command is not None
    assert command.parameters == []


def test_unregistered_user_is_denied_before_ask_modal():
    import asyncio
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    from hr_agent.discord_bot import HRBot

    bot = HRBot(1, 2, {})
    interaction = SimpleNamespace(
        guild_id=1,
        channel_id=2,
        user=SimpleNamespace(id=999),
        response=SimpleNamespace(send_message=AsyncMock(), send_modal=AsyncMock()),
    )

    asyncio.run(bot.ask(interaction))

    interaction.response.send_modal.assert_not_awaited()
    interaction.response.send_message.assert_awaited_once_with(
        "This HR demo is available to registered Team9 members only.",
        ephemeral=True,
    )


def test_registered_user_can_open_ask_modal():
    import asyncio
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    from hr_agent.discord_bot import HRBot

    bot = HRBot(1, 2, {"123": "001"})
    interaction = SimpleNamespace(
        guild_id=1,
        channel_id=2,
        user=SimpleNamespace(id=123),
        response=SimpleNamespace(send_message=AsyncMock(), send_modal=AsyncMock()),
    )

    asyncio.run(bot.ask(interaction))

    interaction.response.send_modal.assert_awaited_once()
    interaction.response.send_message.assert_not_awaited()


def test_contract_is_not_a_separate_slash_command():
    from hr_agent.discord_bot import HRBot

    bot = HRBot(1, 2, {})

    assert bot.tree.get_command("my-contract") is None


def test_contract_pdf_is_one_page_and_contains_demo_fields():
    from io import BytesIO
    import re

    from hr_agent.contract import render_contract_pdf
    from pypdf import PdfReader

    pdf = render_contract_pdf(
        {
            "name": "Ilham",
            "job_title": "Junior Quest Designer",
            "working_hours_per_week": 40,
            "salary": 40000,
        }
    )
    reader = PdfReader(BytesIO(pdf))
    text = reader.pages[0].extract_text()

    assert len(reader.pages) == 1
    assert "Team9 Games" in text
    assert "Ilham" in text
    assert "Junior Quest Designer" in text
    assert "40 hours per week" in text
    assert "Annual salary: $40,000.00 per year" in text
    assert re.search(
        r"Date: [A-Z][a-z]+ \d{2}, \d{4} at \d{2}:\d{2} [AP]M UTC[+-]\d{2}:\d{2}",
        text,
    )
    assert "forever" in text.lower()
    assert "fictional signature" in text.lower()
    assert "not a real or legally valid" in text.lower()
    assert "{{" not in text


def test_contract_pdf_requires_salary_in_demo_record():
    from hr_agent.contract import render_contract_pdf

    with pytest.raises(ValueError, match="salary"):
        render_contract_pdf(
            {
                "name": "Ilham",
                "job_title": "Junior Quest Designer",
                "working_hours_per_week": 40,
            }
        )


def test_ask_modal_sends_contract_pdf_by_dm_without_channel_post():
    import asyncio
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    from hr_agent.discord_bot import AskHRModal, HRBot

    bot = HRBot(1, 2, {"123": "001"})

    bot.mark_verified(123)
    modal = AskHRModal(bot)
    modal.question._value = "Please send me my employment contract."
    user = SimpleNamespace(id=123, mention="<@123>", send=AsyncMock())
    channel = SimpleNamespace(send=AsyncMock())
    interaction = SimpleNamespace(
        guild_id=1,
        channel_id=2,
        user=user,
        channel=channel,
        response=SimpleNamespace(defer=AsyncMock()),
        followup=SimpleNamespace(send=AsyncMock()),
    )

    asyncio.run(modal.on_submit(interaction))

    interaction.response.defer.assert_awaited_once_with(ephemeral=True)
    user.send.assert_awaited_once()
    assert user.send.await_args.kwargs["file"].filename.endswith(".pdf")
    channel.send.assert_not_awaited()
    interaction.followup.send.assert_awaited_once_with(
        "I sent your fictional contract by DM.", ephemeral=True
    )


def test_unmapped_contract_request_is_denied_before_processing():
    import asyncio
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    from hr_agent.discord_bot import AskHRModal, HRBot

    bot = HRBot(1, 2, {})
    modal = AskHRModal(bot)
    modal.question._value = "Please send me my employment contract."
    user = SimpleNamespace(id=999, mention="<@999>", send=AsyncMock())
    channel = SimpleNamespace(send=AsyncMock())
    interaction = SimpleNamespace(
        guild_id=1,
        channel_id=2,
        user=user,
        channel=channel,
        response=SimpleNamespace(send_message=AsyncMock(), defer=AsyncMock()),
        followup=SimpleNamespace(send=AsyncMock()),
    )

    asyncio.run(modal.on_submit(interaction))

    user.send.assert_not_awaited()
    channel.send.assert_not_awaited()
    interaction.response.send_message.assert_awaited_once_with(
        "This HR demo is available to registered Team9 members only.",
        ephemeral=True,
    )
    interaction.response.defer.assert_not_awaited()
    interaction.followup.send.assert_not_awaited()


def test_unregistered_modal_submit_is_denied_without_processing():
    import asyncio
    from types import SimpleNamespace
    from unittest.mock import AsyncMock, Mock

    from hr_agent.discord_bot import AskHRModal, HRBot

    bot = HRBot(1, 2, {})
    bot.graph = SimpleNamespace(invoke=Mock(side_effect=AssertionError("workflow ran")))
    modal = AskHRModal(bot)
    modal.question._value = "What is the overtime policy?"
    user = SimpleNamespace(id=999, mention="<@999>", send=AsyncMock())
    channel = SimpleNamespace(send=AsyncMock())
    interaction = SimpleNamespace(
        guild_id=1,
        channel_id=2,
        user=user,
        channel=channel,
        response=SimpleNamespace(send_message=AsyncMock(), defer=AsyncMock()),
        followup=SimpleNamespace(send=AsyncMock()),
    )

    asyncio.run(modal.on_submit(interaction))

    interaction.response.send_message.assert_awaited_once_with(
        "This HR demo is available to registered Team9 members only.",
        ephemeral=True,
    )
    interaction.response.defer.assert_not_awaited()
    bot.graph.invoke.assert_not_called()
    user.send.assert_not_awaited()
    channel.send.assert_not_awaited()


def test_contract_dm_failure_never_posts_pdf_in_channel(monkeypatch):
    import asyncio
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    from hr_agent import discord_bot

    class FakeForbidden(Exception):
        pass

    monkeypatch.setattr(discord_bot.discord, "Forbidden", FakeForbidden)
    bot = discord_bot.HRBot(1, 2, {"123": "001"})
    bot.mark_verified(123)
    modal = discord_bot.AskHRModal(bot)
    modal.question._value = "Please send me my employment contract."
    user = SimpleNamespace(id=123, mention="<@123>", send=AsyncMock(side_effect=FakeForbidden()))
    channel = SimpleNamespace(send=AsyncMock())
    interaction = SimpleNamespace(
        guild_id=1,
        channel_id=2,
        user=user,
        channel=channel,
        response=SimpleNamespace(defer=AsyncMock()),
        followup=SimpleNamespace(send=AsyncMock()),
    )

    asyncio.run(modal.on_submit(interaction))

    channel.send.assert_not_awaited()
    interaction.followup.send.assert_awaited_once_with(
        "I couldn't DM the contract. Enable DMs from this server and try again. "
        "No contract was posted in the channel.",
        ephemeral=True,
    )


def test_general_answer_mentions_asker_and_links_policy_source():
    import asyncio
    from types import SimpleNamespace
    from unittest.mock import AsyncMock, Mock

    from hr_agent.discord_bot import AskHRModal, HRBot

    bot = HRBot(1, 2, {"123": "001"})
    bot.graph = SimpleNamespace(
        invoke=Mock(
            return_value={
                "intent": "general",
                "language": "en",
                "answer": "Team9 grants 25 paid annual leave days. [Source: leave_policy.md#Annual leave]",
                "sources": ["leave_policy.md#Annual leave"],
            }
        )
    )
    modal = AskHRModal(bot)
    modal.question._value = "How many annual leave days are available?"
    user = SimpleNamespace(id=123, mention="<@123>", send=AsyncMock())
    channel = SimpleNamespace(send=AsyncMock())
    interaction = SimpleNamespace(
        guild_id=1,
        channel_id=2,
        user=user,
        channel=channel,
        response=SimpleNamespace(defer=AsyncMock()),
        followup=SimpleNamespace(send=AsyncMock()),
    )

    asyncio.run(modal.on_submit(interaction))

    posted = channel.send.await_args.args[0]
    assert posted.startswith("<@123> ")
    assert "[Source: Annual leave](https://github.com/ilhamradhan/team9-agent/blob/main/data/hr/leave_policy.md#annual-leave)" in posted
    assert "leave_policy.md#Annual leave]" not in posted
    allowed_mentions = channel.send.await_args.kwargs["allowed_mentions"]
    assert allowed_mentions.users == [user]
    assert allowed_mentions.roles is False
    assert allowed_mentions.everyone is False
    assert channel.send.await_args.kwargs["suppress_embeds"] is True


def test_personal_answer_stays_private_without_channel_notice():
    import asyncio
    from types import SimpleNamespace
    from unittest.mock import AsyncMock, Mock

    from hr_agent.discord_bot import AskHRModal, HRBot

    bot = HRBot(1, 2, {"123": "001"})

    bot.mark_verified(123)
    bot.graph = SimpleNamespace(
        invoke=Mock(
            return_value={
                "intent": "personal",
                "answer": "Your remaining annual leave balance is 12 days.",
                "sources": [],
            }
        )
    )
    modal = AskHRModal(bot)
    modal.question._value = "How many vacation days do I have left?"
    user = SimpleNamespace(id=123, mention="<@123>", send=AsyncMock())
    channel = SimpleNamespace(send=AsyncMock())
    interaction = SimpleNamespace(
        guild_id=1,
        channel_id=2,
        user=user,
        channel=channel,
        response=SimpleNamespace(defer=AsyncMock()),
        followup=SimpleNamespace(send=AsyncMock()),
    )

    asyncio.run(modal.on_submit(interaction))

    sent = user.send.await_args.args[0]
    assert sent.startswith("Your remaining annual leave balance is 12 days.")
    assert "I'm an AI assistant" in sent
    channel.send.assert_not_awaited()
    interaction.followup.send.assert_awaited_once_with("Check your DMs.", ephemeral=True)


def test_general_answer_ends_with_ai_notice():
    import asyncio
    from types import SimpleNamespace
    from unittest.mock import AsyncMock, Mock

    from hr_agent.discord_bot import AskHRModal, HRBot

    bot = HRBot(1, 2, {"123": "001"})
    bot.graph = SimpleNamespace(
        invoke=Mock(
            return_value={
                "intent": "general",
                "language": "de",
                "answer": "Es gibt 2 Tage. [Quelle: leave_policy.md#Wedding leave]",
                "sources": ["leave_policy.md#Wedding leave"],
            }
        )
    )
    modal = AskHRModal(bot)
    modal.question._value = "Wie viel Urlaub gibt es zur Hochzeit?"
    user = SimpleNamespace(id=123, mention="<@123>", send=AsyncMock())
    channel = SimpleNamespace(send=AsyncMock())
    interaction = SimpleNamespace(
        guild_id=1, channel_id=2, user=user, channel=channel,
        response=SimpleNamespace(defer=AsyncMock()),
        followup=SimpleNamespace(send=AsyncMock()),
    )

    asyncio.run(modal.on_submit(interaction))

    posted = channel.send.await_args.args[0]
    assert posted.endswith("-# 🤖 Ich bin ein KI-Assistent, kein Mensch. Verbindliche Auskünfte gibt dir HR.")


def test_unknown_question_creates_ticket_posts_to_hr_and_replies_privately():
    import asyncio
    import json
    from types import SimpleNamespace
    from unittest.mock import AsyncMock, Mock

    from hr_agent import workflow
    from hr_agent.discord_bot import AskHRModal, HRBot

    bot = HRBot(1, 2, {"123": "001"}, ticket_channel_id=77)
    ticket_channel = SimpleNamespace(send=AsyncMock())
    bot.get_channel = Mock(return_value=ticket_channel)
    modal = AskHRModal(bot)
    modal.question._value = "What is the policy for payroll corrections?"
    user = SimpleNamespace(id=123, mention="<@123>", send=AsyncMock())
    channel = SimpleNamespace(send=AsyncMock())
    interaction = SimpleNamespace(
        guild_id=1, channel_id=2, user=user, channel=channel,
        response=SimpleNamespace(defer=AsyncMock()),
        followup=SimpleNamespace(send=AsyncMock()),
    )

    asyncio.run(modal.on_submit(interaction))

    channel.send.assert_not_awaited()
    bot.get_channel.assert_called_once_with(77)
    hr_post = ticket_channel.send.await_args.args[0]
    assert "HR-0001" in hr_post and "payroll corrections" in hr_post and "001" in hr_post
    reply = user.send.await_args.args[0]
    assert "I created ticket HR-0001 and passed it to HR. HR will get back to you." in reply
    assert "I'm an AI assistant" in reply
    ticket = json.loads(workflow.TICKETS_FILE.read_text().splitlines()[0])
    assert ticket["discord_user_id"] == "123"


def test_personal_request_is_logged_for_spot_checks():
    import asyncio
    import json
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    from hr_agent import discord_bot
    from hr_agent.discord_bot import AskHRModal, HRBot

    bot = HRBot(1, 2, {"123": "001"})

    bot.mark_verified(123)
    modal = AskHRModal(bot)
    modal.question._value = "How many vacation days do I have left?"
    user = SimpleNamespace(id=123, mention="<@123>", send=AsyncMock())
    channel = SimpleNamespace(send=AsyncMock())
    interaction = SimpleNamespace(
        guild_id=1, channel_id=2, user=user, channel=channel,
        response=SimpleNamespace(defer=AsyncMock()),
        followup=SimpleNamespace(send=AsyncMock()),
    )

    asyncio.run(modal.on_submit(interaction))

    raw = discord_bot.AUDIT_LOG_FILE.read_text()
    entry = json.loads(raw.splitlines()[0])
    assert entry["employee_id"] == "001"
    assert entry["request_type"] == "personal"
    assert entry["topic"] == "leave_balance"
    assert entry["record_found"] is True
    assert "123" not in raw
    assert "vacation" not in raw
    assert "12" not in raw.replace(entry["time"], "")
    channel.send.assert_not_awaited()


@pytest.mark.parametrize("ticket_channel_id, send_error", [(None, None), (77, RuntimeError("down"))])
def test_ticket_reply_makes_no_hr_promise_without_successful_handoff(ticket_channel_id, send_error):
    import asyncio
    from types import SimpleNamespace
    from unittest.mock import AsyncMock, Mock

    from hr_agent.discord_bot import AskHRModal, HRBot

    bot = HRBot(1, 2, {"123": "001"}, ticket_channel_id=ticket_channel_id)
    bot.get_channel = Mock(return_value=SimpleNamespace(send=AsyncMock(side_effect=send_error)))
    modal = AskHRModal(bot)
    modal.question._value = "What is the policy for payroll corrections?"
    user = SimpleNamespace(id=123, mention="<@123>", send=AsyncMock())
    channel = SimpleNamespace(send=AsyncMock())
    interaction = SimpleNamespace(
        guild_id=1, channel_id=2, user=user, channel=channel,
        response=SimpleNamespace(defer=AsyncMock()),
        followup=SimpleNamespace(send=AsyncMock()),
    )

    asyncio.run(modal.on_submit(interaction))

    reply = user.send.await_args.args[0]
    assert "HR-0001" in reply
    assert "will get back to you" not in reply
    assert "contact HR directly" in reply
    channel.send.assert_not_awaited()


def _verify_modal(bot, employee_id, pin):
    import asyncio
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    from hr_agent.discord_bot import VerifyModal

    modal = VerifyModal(bot)
    modal.employee_id._value = employee_id
    modal.pin._value = pin
    interaction = SimpleNamespace(
        guild_id=1, channel_id=2, user=SimpleNamespace(id=123),
        response=SimpleNamespace(send_message=AsyncMock()),
    )
    asyncio.run(modal.on_submit(interaction))
    return interaction.response.send_message.await_args


def test_unverified_leave_balance_request_asks_for_verify_without_lookup():
    import asyncio
    from types import SimpleNamespace
    from unittest.mock import AsyncMock, Mock

    from hr_agent import discord_bot
    from hr_agent.discord_bot import AskHRModal, HRBot

    for question, expected in [
        ("How many vacation days do I have left?", discord_bot.VERIFY_FIRST),
        ("Bitte sende mir meinen Arbeitsvertrag als PDF.", discord_bot.VERIFY_FIRST_DE),
    ]:
        bot = HRBot(1, 2, {"123": "001"})
        bot.graph = SimpleNamespace(invoke=Mock(side_effect=AssertionError("lookup ran")))
        modal = AskHRModal(bot)
        modal.question._value = question
        user = SimpleNamespace(id=123, mention="<@123>", send=AsyncMock())
        channel = SimpleNamespace(send=AsyncMock())
        interaction = SimpleNamespace(
            guild_id=1, channel_id=2, user=user, channel=channel,
            response=SimpleNamespace(send_message=AsyncMock(), defer=AsyncMock()),
            followup=SimpleNamespace(send=AsyncMock()),
        )

        asyncio.run(modal.on_submit(interaction))

        interaction.response.send_message.assert_awaited_once_with(expected, ephemeral=True)
        bot.graph.invoke.assert_not_called()
        user.send.assert_not_awaited()
        channel.send.assert_not_awaited()


def test_general_question_needs_no_verification():
    from hr_agent.discord_bot import needs_verification

    assert not needs_verification("What is Team9's wedding leave rule?")
    assert not needs_verification("Can I see my payslip?")
    assert needs_verification("Wie viele Urlaubstage habe ich noch?")


def test_verify_command_opens_private_form_in_helpdesk_only():
    import asyncio
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    from hr_agent.discord_bot import HRBot, VerifyModal

    bot = HRBot(1, 2, {"123": "001"})
    assert bot.tree.get_command("verify").parameters == []

    interaction = SimpleNamespace(
        guild_id=1, channel_id=2, user=SimpleNamespace(id=123),
        response=SimpleNamespace(send_message=AsyncMock(), send_modal=AsyncMock()),
    )
    asyncio.run(bot.verify(interaction))
    assert isinstance(interaction.response.send_modal.await_args.args[0], VerifyModal)

    elsewhere = SimpleNamespace(
        guild_id=1, channel_id=99, user=SimpleNamespace(id=123),
        response=SimpleNamespace(send_message=AsyncMock(), send_modal=AsyncMock()),
    )
    asyncio.run(bot.verify(elsewhere))
    elsewhere.response.send_modal.assert_not_awaited()


def test_correct_id_and_pin_verify_for_15_minutes():
    from hr_agent.discord_bot import HRBot, VERIFY_OK

    now = [1000.0]
    bot = HRBot(1, 2, {"123": "001"})
    bot.clock = lambda: now[0]

    reply = _verify_modal(bot, " 001 ", "4821")

    assert reply.args[0] == VERIFY_OK and reply.kwargs["ephemeral"] is True
    assert bot.is_verified(123)
    now[0] += 15 * 60 - 1
    assert bot.is_verified(123)
    now[0] += 2
    assert not bot.is_verified(123)


def test_wrong_pin_or_other_employee_id_is_rejected_without_logging(caplog):
    from hr_agent import discord_bot
    from hr_agent.discord_bot import HRBot, VERIFY_FAILED

    bot = HRBot(1, 2, {"123": "001"})

    assert _verify_modal(bot, "001", "0000").args[0] == VERIFY_FAILED
    # Another employee's correct ID and PIN must not work for this Discord account.
    assert _verify_modal(bot, "002", "7350").args[0] == VERIFY_FAILED
    assert not bot.is_verified(123)
    assert not discord_bot.AUDIT_LOG_FILE.exists()
    assert "0000" not in caplog.text and "7350" not in caplog.text


@pytest.fixture
def temp_employee(tmp_path, monkeypatch):
    """A temporary demo record with a known balance and PIN, independent of the shared demo file."""
    import json

    from hr_agent import discord_bot, workflow

    employees_file = tmp_path / "employees.json"
    employees_file.write_text(
        json.dumps(
            {
                "employees": [
                    {
                        "employee_id": "T01",
                        "pin": "9999",
                        "name": "Test",
                        "job_title": "Tester",
                        "working_hours_per_week": 40,
                        "annual_leave_days_remaining": 7,
                        "salary": 1,
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(workflow, "DEMO_EMPLOYEES_FILE", employees_file)
    monkeypatch.setattr(discord_bot, "DEMO_EMPLOYEES_FILE", employees_file)
    return {"employee_id": "T01", "pin": "9999", "balance": 7}


def test_verified_user_gets_leave_balance(temp_employee):
    import asyncio
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    from hr_agent.discord_bot import AskHRModal, HRBot

    bot = HRBot(1, 2, {"123": temp_employee["employee_id"]})
    _verify_modal(bot, temp_employee["employee_id"], temp_employee["pin"])
    assert bot.is_verified(123)
    modal = AskHRModal(bot)
    modal.question._value = "How many vacation days do I have left?"
    user = SimpleNamespace(id=123, mention="<@123>", send=AsyncMock())
    interaction = SimpleNamespace(
        guild_id=1, channel_id=2, user=user, channel=SimpleNamespace(send=AsyncMock()),
        response=SimpleNamespace(send_message=AsyncMock(), defer=AsyncMock()),
        followup=SimpleNamespace(send=AsyncMock()),
    )

    asyncio.run(modal.on_submit(interaction))

    sent = user.send.await_args.args[0]
    assert f"{temp_employee['balance']} days" in sent
    assert temp_employee["pin"] not in sent


def _payslip_interaction(interaction_id=1452000000000000001):
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    user = SimpleNamespace(id=123, mention="<@123>", send=AsyncMock())
    return SimpleNamespace(
        id=interaction_id,
        guild_id=1, channel_id=2, user=user, channel=SimpleNamespace(send=AsyncMock()),
        response=SimpleNamespace(send_message=AsyncMock(), defer=AsyncMock()),
        followup=SimpleNamespace(send=AsyncMock()),
    )


def _ask(bot, interaction, question):
    import asyncio

    from hr_agent.discord_bot import AskHRModal

    modal = AskHRModal(bot)
    modal.question._value = question
    asyncio.run(modal.on_submit(interaction))


def test_payslip_question_is_handed_off_to_payroll_without_personal_data():
    from types import SimpleNamespace
    from unittest.mock import AsyncMock, Mock

    from hr_agent.discord_bot import HRBot

    bot = HRBot(1, 2, {"123": "001"}, handoff_channel_id=88)
    handoff_channel = SimpleNamespace(send=AsyncMock())
    bot.get_channel = Mock(return_value=handoff_channel)
    interaction = _payslip_interaction()

    _ask(bot, interaction, "Can I see my payslip?")

    bot.get_channel.assert_called_once_with(88)
    post = handoff_channel.send.await_args.args[0]
    assert post == "📨 Hand-off **PAY-1452000000000000001** · target: Payroll · topic: payslip"
    assert "employee" not in post and "<@123>" not in post and "see my" not in post
    reply = interaction.user.send.await_args.args[0]
    assert "left your request for Payroll under reference PAY-1452000000000000001" in reply
    assert "No Payroll agent is connected" in reply
    assert "I'm an AI assistant" in reply
    interaction.channel.send.assert_not_awaited()


def test_german_payslip_handoff_reply():
    from types import SimpleNamespace
    from unittest.mock import AsyncMock, Mock

    from hr_agent.discord_bot import HRBot

    bot = HRBot(1, 2, {"123": "001"}, handoff_channel_id=88)
    bot.get_channel = Mock(return_value=SimpleNamespace(send=AsyncMock()))
    interaction = _payslip_interaction(1452000000000000002)

    _ask(bot, interaction, "Kann ich meine Gehaltsabrechnung sehen?")

    reply = interaction.user.send.await_args.args[0]
    assert "unter der Referenz PAY-1452000000000000002 für Payroll hinterlegt" in reply
    assert "Ich bin ein KI-Assistent" in reply


def test_two_interactions_get_different_handoff_references():
    from types import SimpleNamespace
    from unittest.mock import AsyncMock, Mock

    from hr_agent.discord_bot import HRBot

    bot = HRBot(1, 2, {"123": "001"}, handoff_channel_id=88)
    handoff_channel = SimpleNamespace(send=AsyncMock())
    bot.get_channel = Mock(return_value=handoff_channel)
    first = _payslip_interaction(1452000000000000011)
    second = _payslip_interaction(1452000000000000012)

    _ask(bot, first, "Can I see my payslip?")
    _ask(bot, second, "Can I see my payslip?")

    posts = [call.args[0] for call in handoff_channel.send.await_args_list]
    assert "PAY-1452000000000000011" in posts[0]
    assert "PAY-1452000000000000012" in posts[1]
    assert "PAY-1452000000000000011" in first.user.send.await_args.args[0]
    assert "PAY-1452000000000000012" in second.user.send.await_args.args[0]


@pytest.mark.parametrize("handoff_channel_id, send_error", [(None, None), (88, RuntimeError("down"))])
def test_payslip_without_working_handoff_channel_points_to_hr(handoff_channel_id, send_error):
    from types import SimpleNamespace
    from unittest.mock import AsyncMock, Mock

    from hr_agent.discord_bot import HRBot

    bot = HRBot(1, 2, {"123": "001"}, handoff_channel_id=handoff_channel_id)
    bot.get_channel = Mock(return_value=SimpleNamespace(send=AsyncMock(side_effect=send_error)))
    interaction = _payslip_interaction()

    _ask(bot, interaction, "Can I see my payslip?")

    reply = interaction.user.send.await_args.args[0]
    assert "Please contact HR" in reply
    assert "Payroll" not in reply and "PAY-" not in reply


def test_payslip_handoff_needs_no_verify():
    from hr_agent.discord_bot import needs_verification

    assert not needs_verification("Can I see my payslip?")
