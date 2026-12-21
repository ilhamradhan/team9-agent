from __future__ import annotations

import asyncio
import hmac
import logging
import os
import json
import re
import time
from datetime import datetime, timezone
from io import BytesIO
from urllib.parse import quote

import discord
from discord import app_commands
from discord.ext import commands
from dotenv import load_dotenv

from hr_agent.workflow import (
    DEMO_EMPLOYEES_FILE,
    PROJECT_ROOT,
    TICKET_HANDED_OFF,
    TICKET_HANDED_OFF_DE,
    _classify_question,
    build_graph,
)

logger = logging.getLogger(__name__)
REGISTRATION_DENIAL = "This HR demo is available to registered Team9 members only."
AUDIT_LOG_FILE = PROJECT_ROOT / "logs" / "personal_requests.jsonl"
HANDOFF_LOG_FILE = PROJECT_ROOT / "logs" / "agent_handoffs.jsonl"
VERIFIED_SECONDS = 15 * 60
# Topics owned by another group's agent. For the demo only payslips go to Payroll.
HANDOFF_TARGETS = {"payslip": "Payroll"}
HANDOFF_REPLY = (
    "Payslips are handled by Payroll, so I left your request for Payroll "
    "under reference {reference}. No Payroll agent is connected in this demo yet."
)
HANDOFF_REPLY_DE = (
    "Gehaltsabrechnungen bearbeitet Payroll. Ich habe deine Anfrage unter der Referenz "
    "{reference} für Payroll hinterlegt. Ein Payroll-Agent ist in dieser Demo noch nicht angebunden."
)
VERIFY_FIRST = "Please verify first with /verify, then ask your question again."
VERIFY_FIRST_DE = "Bitte bestätige dich zuerst mit /verify und stelle deine Frage danach noch einmal."
VERIFY_OK = (
    "Verified for 15 minutes. You can now ask about your leave balance or contract with /ask."
)
VERIFY_FAILED = (
    "Employee ID and PIN don't match the demo record linked to your Discord account. "
    "Please try again."
)


def needs_verification(question: str) -> bool:
    """Leave balance and contract requests show personal data, so they need /verify first."""
    route = _classify_question({"question": question})
    return route["intent"] == "contract" or route.get("personal_topic") == "leave_balance"


def pin_matches(employee_id: str, pin: str) -> bool:
    """Compare a demo PIN with the record. Never log the PIN or send it to the LLM."""
    data = json.loads(DEMO_EMPLOYEES_FILE.read_text(encoding="utf-8"))
    record = next((r for r in data["employees"] if r["employee_id"] == employee_id), None)
    expected = str(record.get("pin", "")) if record else ""
    return bool(expected) and hmac.compare_digest(pin.strip().encode(), expected.encode())
AI_NOTICE = "-# 🤖 I'm an AI assistant, not a person. For binding answers, contact HR."
AI_NOTICE_DE = "-# 🤖 Ich bin ein KI-Assistent, kein Mensch. Verbindliche Auskünfte gibt dir HR."


def with_ai_notice(text: str, language: str = "en") -> str:
    return f"{text}\n{AI_NOTICE_DE if language == 'de' else AI_NOTICE}"


def log_personal_request(**fields: object) -> None:
    """Append one personal request to the HR spot-check log.

    Pass only metadata. Never pass Discord IDs, question text, or answers.
    """
    entry = {"time": datetime.now(timezone.utc).isoformat(timespec="seconds"), **fields}
    try:
        AUDIT_LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
        with AUDIT_LOG_FILE.open("a", encoding="utf-8") as log_file:
            log_file.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except OSError:
        logger.exception("Could not write the personal request log")


def next_handoff_reference() -> str:
    existing = (
        HANDOFF_LOG_FILE.read_text(encoding="utf-8").splitlines()
        if HANDOFF_LOG_FILE.exists()
        else []
    )
    return f"PAY-{len([line for line in existing if line.strip()]) + 1:04d}"


def save_handoff(reference: str, target: str, topic: str) -> None:
    """Record a hand-off with target, topic and reference only: no employee ID, no question."""
    entry = {
        "reference": reference,
        "time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "target": target,
        "topic": topic,
    }
    HANDOFF_LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    with HANDOFF_LOG_FILE.open("a", encoding="utf-8") as log_file:
        log_file.write(json.dumps(entry, ensure_ascii=False) + "\n")


def parse_discord_user_map(value: str) -> dict[str, str]:
    mapping: dict[str, str] = {}
    for item in filter(None, (part.strip() for part in value.split(","))):
        user_id, separator, employee_id = item.partition("=")
        user_id = user_id.strip()
        employee_id = employee_id.strip()
        if not separator or not user_id.isdecimal() or not re.fullmatch(r"[A-Za-z0-9_-]+", employee_id):
            raise ValueError("DISCORD_HR_USER_MAP entries must look like DISCORD_USER_ID=001.")
        mapping[user_id] = employee_id
    return mapping


def graph_input_for_user(question: str, user_id: int, user_map: dict[str, str]) -> dict[str, str]:
    state = {"question": question, "discord_user_id": str(user_id)}
    employee_id = user_map.get(str(user_id))
    if employee_id:
        state["employee_id"] = employee_id
    return state


def policy_source_link(source: str, language: str) -> str:
    policy_file, _, heading = source.partition("#")
    anchor = re.sub(r"\s+", "-", re.sub(r"[^a-z0-9 -]", "", heading.lower()).strip())
    label = "Quelle" if language == "de" else "Source"
    url = (
        "https://github.com/ilhamradhan/team9-agent/blob/main/data/hr/"
        f"{quote(policy_file, safe='/')}#{anchor}"
    )
    return f"[{label}: {heading}]({url})"


class AskHRModal(discord.ui.Modal, title="Ask HR"):
    question = discord.ui.TextInput(
        label="Your HR question",
        style=discord.TextStyle.paragraph,
        max_length=1000,
        required=True,
    )

    def __init__(self, bot: HRBot) -> None:
        super().__init__(timeout=300)
        self.bot = bot

    async def on_submit(self, interaction: discord.Interaction) -> None:
        if str(interaction.user.id) not in self.bot.user_map:
            await interaction.response.send_message(REGISTRATION_DENIAL, ephemeral=True)
            return

        question = str(self.question.value).strip()
        if needs_verification(question) and not self.bot.is_verified(interaction.user.id):
            route = _classify_question({"question": question})
            await interaction.response.send_message(
                VERIFY_FIRST_DE if route["language"] == "de" else VERIFY_FIRST,
                ephemeral=True,
            )
            return

        await interaction.response.defer(ephemeral=True)
        state = graph_input_for_user(question, interaction.user.id, self.bot.user_map)

        try:
            result = await asyncio.to_thread(self.bot.graph.invoke, state)
        except Exception:
            logger.exception("HR workflow failed")
            await interaction.followup.send(
                "I couldn't process that request. Please try again or contact HR.",
                ephemeral=True,
            )
            return

        intent = result.get("intent", "general")
        language = result.get("language", "en")
        if intent in {"personal", "contract"}:
            log_personal_request(
                employee_id=state.get("employee_id", ""),
                request_type=intent,
                topic=result.get("personal_topic", ""),
                record_found=bool(result.get("sources") or result.get("contract_pdf")),
                sources=result.get("sources", []),
            )
        if intent == "contract":
            pdf = result.get("contract_pdf")
            if not isinstance(pdf, bytes) or not pdf:
                await interaction.followup.send(
                    with_ai_notice(result.get("answer", "Your contract is unavailable."), language),
                    ephemeral=True,
                )
                return
            employee_id = state.get("employee_id", "demo")
            try:
                await interaction.user.send(
                    with_ai_notice("Here is your fictional contract.", language),
                    file=discord.File(
                        BytesIO(pdf), filename=f"team9-contract-{employee_id}.pdf"
                    )
                )
            except discord.Forbidden:
                await interaction.followup.send(
                    "I couldn't DM the contract. Enable DMs from this server and try again. "
                    "No contract was posted in the channel.",
                    ephemeral=True,
                )
                return
            except Exception:
                logger.exception("Contract DM failed")
                await interaction.followup.send(
                    "I couldn't send the contract by DM. No contract was posted in the channel.",
                    ephemeral=True,
                )
                return
            await interaction.followup.send(
                "I sent your fictional contract by DM.", ephemeral=True
            )
            return

        sources = result.get("sources", [])
        if intent == "personal" or not sources:
            answer = result.get("answer", "Please contact HR.")
            if intent == "personal" and "employee_id" not in state:
                answer = (
                    "Dein Discord-Konto ist keinem fiktiven Demo-Datensatz zugeordnet."
                    if result.get("language") == "de"
                    else "Your Discord account is not linked to a fictional demo record."
                )
            topic = result.get("personal_topic", "")
            if intent == "personal" and topic in HANDOFF_TARGETS:
                reference = await self._hand_off(topic)
                if reference:
                    template = HANDOFF_REPLY_DE if language == "de" else HANDOFF_REPLY
                    answer = template.format(reference=reference)
            ticket_id = result.get("ticket_id")
            if ticket_id and await self._post_ticket(interaction, result, state):
                template = TICKET_HANDED_OFF_DE if language == "de" else TICKET_HANDED_OFF
                answer = template.format(ticket_id=ticket_id)
            await self._send_privately(interaction, with_ai_notice(answer, language))
            return

        source = sources[0]
        language = result.get("language", "en")
        citation_label = "Quelle" if language == "de" else "Source"
        citation = f" [{citation_label}: {source}]"
        answer = result["answer"]
        if answer.endswith(citation):
            answer = answer[:-len(citation)]
        source_link = policy_source_link(source, language)
        public_answer = with_ai_notice(f"{interaction.user.mention} {answer} {source_link}", language)
        private_answer = with_ai_notice(f"{answer} {source_link}", language)

        channel = interaction.channel
        if channel is None:
            await interaction.followup.send(private_answer, ephemeral=True)
            return
        try:
            await channel.send(
                public_answer,
                allowed_mentions=discord.AllowedMentions(
                    users=[interaction.user], roles=False, everyone=False
                ),
                suppress_embeds=True,
            )
        except discord.Forbidden:
            await interaction.followup.send(private_answer, ephemeral=True)
            return
        await interaction.followup.send("Answer posted in #hr-helpdesk.", ephemeral=True)

    async def _post_ticket(
        self, interaction: discord.Interaction, result: dict, state: dict[str, str]
    ) -> bool:
        """Post the new ticket in the HR-only channel. Return True only if HR received it."""
        employee_id = state.get("employee_id", "unknown")
        message = (
            f"🎫 **{result['ticket_id']}** (open) from {interaction.user.mention}, "
            f"employee {employee_id}:\n> {state.get('question', '')}"
        )
        return await self._post_to_channel(
            self.bot.ticket_channel_id, message, f"ticket {result['ticket_id']}"
        )

    async def _hand_off(self, topic: str) -> str | None:
        """Leave a request for another group's agent. Return the reference only if the post worked."""
        target = HANDOFF_TARGETS[topic]
        reference = next_handoff_reference()
        message = f"📨 Hand-off **{reference}** · target: {target} · topic: {topic}"
        if not await self._post_to_channel(
            self.bot.handoff_channel_id, message, f"hand-off {reference}"
        ):
            return None
        try:
            save_handoff(reference, target, topic)
        except OSError:
            logger.exception("Could not save hand-off %s", reference)
        return reference

    async def _post_to_channel(self, channel_id: int | None, message: str, label: str) -> bool:
        """Post to a private bot channel. Return True only if the post succeeded."""
        if not channel_id:
            return False
        bot = self.bot
        try:
            channel = bot.get_channel(channel_id) or await bot.fetch_channel(channel_id)
            await channel.send(message, allowed_mentions=discord.AllowedMentions.none())
        except Exception:
            logger.exception("Could not post %s to channel %s", label, channel_id)
            return False
        return True

    async def _send_privately(self, interaction: discord.Interaction, answer: str) -> None:
        try:
            await interaction.user.send(answer)
        except discord.Forbidden:
            await interaction.followup.send(answer, ephemeral=True)
            return

        await interaction.followup.send("Check your DMs.", ephemeral=True)


class VerifyModal(discord.ui.Modal, title="Verify your identity"):
    employee_id = discord.ui.TextInput(
        label="Employee ID", placeholder="e.g. 001", max_length=10, required=True
    )
    pin = discord.ui.TextInput(label="Demo PIN", max_length=8, required=True)

    def __init__(self, bot: HRBot) -> None:
        super().__init__(timeout=300)
        self.bot = bot

    async def on_submit(self, interaction: discord.Interaction) -> None:
        mapped_id = self.bot.user_map.get(str(interaction.user.id))
        if not mapped_id:
            await interaction.response.send_message(REGISTRATION_DENIAL, ephemeral=True)
            return
        typed_id = str(self.employee_id.value).strip()
        if typed_id == mapped_id and pin_matches(mapped_id, str(self.pin.value)):
            self.bot.mark_verified(interaction.user.id)
            await interaction.response.send_message(VERIFY_OK, ephemeral=True)
            return
        await interaction.response.send_message(VERIFY_FAILED, ephemeral=True)


class HRBot(commands.Bot):
    def __init__(
        self,
        guild_id: int,
        channel_id: int,
        user_map: dict[str, str],
        ticket_channel_id: int | None = None,
        handoff_channel_id: int | None = None,
    ) -> None:
        super().__init__(command_prefix=commands.when_mentioned, intents=discord.Intents.default())
        self.guild_id = guild_id
        self.channel_id = channel_id
        self.user_map = user_map
        self.ticket_channel_id = ticket_channel_id
        self.handoff_channel_id = handoff_channel_id
        self.graph = build_graph()
        # Discord user ID -> monotonic time until which the /verify check counts. Memory only.
        self.verified_until: dict[int, float] = {}
        self.clock = time.monotonic
        self.tree.add_command(app_commands.Command(name="ask", description="Ask the HR agent privately", callback=self.ask))
        self.tree.add_command(
            app_commands.Command(
                name="verify",
                description="Confirm your employee ID and demo PIN before personal answers",
                callback=self.verify,
            )
        )

    def is_verified(self, user_id: int) -> bool:
        return self.verified_until.get(user_id, 0) > self.clock()

    def mark_verified(self, user_id: int) -> None:
        self.verified_until[user_id] = self.clock() + VERIFIED_SECONDS

    async def setup_hook(self) -> None:
        guild = discord.Object(id=self.guild_id)
        self.tree.copy_global_to(guild=guild)
        await self.tree.sync(guild=guild)

    async def ask(self, interaction: discord.Interaction) -> None:
        if interaction.guild_id != self.guild_id or interaction.channel_id != self.channel_id:
            await interaction.response.send_message(
                "Use /ask in the #hr-helpdesk channel.", ephemeral=True
            )
            return
        if str(interaction.user.id) not in self.user_map:
            await interaction.response.send_message(REGISTRATION_DENIAL, ephemeral=True)
            return
        await interaction.response.send_modal(AskHRModal(self))

    async def verify(self, interaction: discord.Interaction) -> None:
        if interaction.guild_id != self.guild_id or interaction.channel_id != self.channel_id:
            await interaction.response.send_message(
                "Use /verify in the #hr-helpdesk channel.", ephemeral=True
            )
            return
        if str(interaction.user.id) not in self.user_map:
            await interaction.response.send_message(REGISTRATION_DENIAL, ephemeral=True)
            return
        await interaction.response.send_modal(VerifyModal(self))


def main() -> None:
    load_dotenv(PROJECT_ROOT / ".env")
    token = os.getenv("DISCORD_HR_BOT_TOKEN")
    guild_id = os.getenv("DISCORD_HR_GUILD_ID", "")
    channel_id = os.getenv("DISCORD_HR_CHANNEL_ID", "")
    if not token:
        raise SystemExit("Set DISCORD_HR_BOT_TOKEN in the local .env file.")
    if not guild_id.isdecimal() or not channel_id.isdecimal():
        raise SystemExit("Set DISCORD_HR_GUILD_ID and DISCORD_HR_CHANNEL_ID in the local .env file.")

    try:
        user_map = parse_discord_user_map(os.getenv("DISCORD_HR_USER_MAP", ""))
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc

    ticket_channel_id = os.getenv("DISCORD_HR_TICKET_CHANNEL_ID", "").strip()
    if ticket_channel_id and not ticket_channel_id.isdecimal():
        raise SystemExit("DISCORD_HR_TICKET_CHANNEL_ID must be a channel ID.")
    handoff_channel_id = os.getenv("DISCORD_HR_HANDOFF_CHANNEL_ID", "").strip()
    if handoff_channel_id and not handoff_channel_id.isdecimal():
        raise SystemExit("DISCORD_HR_HANDOFF_CHANNEL_ID must be a channel ID.")

    HRBot(
        int(guild_id),
        int(channel_id),
        user_map,
        ticket_channel_id=int(ticket_channel_id) if ticket_channel_id else None,
        handoff_channel_id=int(handoff_channel_id) if handoff_channel_id else None,
    ).run(token)
