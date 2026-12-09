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

    user.send.assert_awaited_once_with("Your remaining annual leave balance is 12 days.")
    channel.send.assert_not_awaited()
    interaction.followup.send.assert_awaited_once_with("Check your DMs.", ephemeral=True)
