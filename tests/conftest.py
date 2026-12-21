import pytest


@pytest.fixture(autouse=True)
def _keep_logs_out_of_repo(tmp_path, monkeypatch):
    """Write HR tickets and the personal request log to a temp folder during tests."""
    from hr_agent import discord_bot, workflow

    monkeypatch.setattr(workflow, "TICKETS_FILE", tmp_path / "hr_tickets.jsonl")
    monkeypatch.setattr(discord_bot, "AUDIT_LOG_FILE", tmp_path / "personal_requests.jsonl")
    monkeypatch.setattr(discord_bot, "HANDOFF_LOG_FILE", tmp_path / "agent_handoffs.jsonl")
