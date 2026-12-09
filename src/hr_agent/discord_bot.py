from __future__ import annotations

import asyncio
import logging
import os
import re
from io import BytesIO
from urllib.parse import quote

import discord
from discord import app_commands
from discord.ext import commands
from dotenv import load_dotenv

from hr_agent.workflow import PROJECT_ROOT, build_graph

logger = logging.getLogger(__name__)
REGISTRATION_DENIAL = "This HR demo is available to registered Team9 members only."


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
    state = {"question": question}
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

        await interaction.response.defer(ephemeral=True)
        question = str(self.question.value).strip()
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
        if intent == "contract":
            pdf = result.get("contract_pdf")
            if not isinstance(pdf, bytes) or not pdf:
                await interaction.followup.send(
                    result.get("answer", "Your contract is unavailable."),
                    ephemeral=True,
                )
                return
            employee_id = state.get("employee_id", "demo")
            try:
                await interaction.user.send(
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
            await self._send_privately(interaction, answer)
            return

        source = sources[0]
        language = result.get("language", "en")
        citation_label = "Quelle" if language == "de" else "Source"
        citation = f" [{citation_label}: {source}]"
        answer = result["answer"]
        if answer.endswith(citation):
            answer = answer[:-len(citation)]
        source_link = policy_source_link(source, language)
        public_answer = f"{interaction.user.mention} {answer} {source_link}"
        private_answer = f"{answer} {source_link}"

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

    async def _send_privately(self, interaction: discord.Interaction, answer: str) -> None:
        try:
            await interaction.user.send(answer)
        except discord.Forbidden:
            await interaction.followup.send(answer, ephemeral=True)
            return

        await interaction.followup.send("Check your DMs.", ephemeral=True)


class HRBot(commands.Bot):
    def __init__(self, guild_id: int, channel_id: int, user_map: dict[str, str]) -> None:
        super().__init__(command_prefix=commands.when_mentioned, intents=discord.Intents.default())
        self.guild_id = guild_id
        self.channel_id = channel_id
        self.user_map = user_map
        self.graph = build_graph()
        self.tree.add_command(app_commands.Command(name="ask", description="Ask the HR agent privately", callback=self.ask))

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

    HRBot(int(guild_id), int(channel_id), user_map).run(token)
