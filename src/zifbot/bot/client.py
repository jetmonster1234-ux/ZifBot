"""The Discord client: loads the cogs, syncs slash commands only when they changed, reports to a listener."""

import hashlib
import json
from collections.abc import Callable

import discord
from discord.ext import commands

from zifbot import paths, trace
from zifbot.settings import Settings
from zifbot.storage import Storage

EXTENSIONS = ("zifbot.bot.cogs.tickets",)

# What the ticket system needs on a server: create and delete ticket channels, set who sees them, post and read.
INVITE_PERMISSIONS = discord.Permissions(
    view_channel=True,
    manage_channels=True,
    manage_roles=True,
    send_messages=True,
    embed_links=True,
    attach_files=True,
    read_message_history=True,
)


def invite_url(application_id: int) -> str:
    """Link a server admin opens to add the bot, with its slash commands and the permissions above."""
    return discord.utils.oauth_url(
        application_id, permissions=INVITE_PERMISSIONS, scopes=("bot", "applications.commands")
    )


COMMANDS_HASH_FILE_NAME = "commands.sha256"


class BotListener:
    """What the client reports. The controller overrides these; the headless runner keeps the defaults."""

    def on_ready(self, guild_count: int) -> None: ...

    def on_guild_count(self, guild_count: int) -> None: ...

    def on_command_used(self, command_name: str) -> None: ...


def bot_intents(transcripts_enabled: bool) -> discord.Intents:
    """No privileged intent by default. Ticket transcripts need Message Content, enabled in the developer portal."""
    intents = discord.Intents.default()
    intents.message_content = transcripts_enabled
    return intents


class ZifBot(commands.Bot):
    def __init__(self, listener: BotListener | None = None, settings: Settings | None = None, **kwargs):
        settings = settings or Settings()
        super().__init__(
            command_prefix=commands.when_mentioned,
            intents=bot_intents(settings.ticket_transcripts),
            activity=discord.Game(settings.activity) if settings.activity else None,
            **kwargs,
        )
        self.listener = listener or BotListener()
        self.transcripts_enabled = settings.ticket_transcripts
        self.storage: Storage | None = None

    async def setup_hook(self) -> None:
        # Runs after login (Discord accepted the token) and before the gateway connection opens.
        trace.DISCORD.info("token accepté : le bot est connecté à l'API en tant que %s", self.user)
        self.storage = await Storage.open()
        trace.BOT.info("base de données ouverte (tickets et réglages par serveur)")
        for extension in EXTENSIONS:
            await self.load_extension(extension)
            trace.BOT.info(
                "module %s chargé : ses commandes slash et ses boutons sont prêts", extension.rsplit(".", 1)[-1]
            )
        await self.sync_commands_if_changed()
        trace.REQUEST.info("ouvre la connexion permanente (gateway) pour recevoir les événements")

    def commands_signature(self) -> str:
        payload = sorted(
            (command.to_dict(self.tree) for command in self.tree.get_commands()), key=lambda item: item["name"]
        )
        # The application id is part of it: a new token for another bot application must sync again.
        signed = {"application_id": self.application_id, "commands": payload}
        return hashlib.sha256(json.dumps(signed, sort_keys=True).encode()).hexdigest()

    async def sync_commands_if_changed(self) -> None:
        """Global sync is slow and rate limited: do it only when the command definitions changed."""
        hash_file = paths.data_dir() / COMMANDS_HASH_FILE_NAME
        signature = self.commands_signature()
        if hash_file.exists() and hash_file.read_text(encoding="utf-8").strip() == signature:
            trace.BOT.info("commandes slash identiques à celles déjà publiées : rien à envoyer à Discord")
            return
        trace.BOT.info("les commandes slash ont changé depuis la dernière publication")
        await self.sync_commands()
        hash_file.write_text(signature, encoding="utf-8")

    async def sync_commands(self) -> int:
        names = ", ".join(f"/{command.name}" for command in self.tree.get_commands())
        trace.REQUEST.info(
            "publie les commandes slash (%s) : Discord les affiche ensuite dans tous ses serveurs", names
        )
        synced = await self.tree.sync()
        trace.DISCORD.info("%d commande(s) slash enregistrée(s)", len(synced))
        return len(synced)

    async def close(self) -> None:
        await super().close()
        if self.storage is not None:
            await self.storage.close()
            self.storage = None

    # ── What Discord sends ─────────────────────────────────────────────
    async def on_connect(self) -> None:
        trace.DISCORD.info("connexion gateway ouverte, Discord envoie l'état des serveurs")

    async def on_ready(self) -> None:
        names = ", ".join(f"« {guild.name} »" for guild in self.guilds) or "aucun"
        trace.DISCORD.info("prêt : %s est membre de %d serveur(s) : %s", self.user, len(self.guilds), names)
        self.listener.on_ready(len(self.guilds))

    async def on_resumed(self) -> None:
        trace.DISCORD.info("session reprise après une coupure, les événements manqués sont rejoués")

    async def on_disconnect(self) -> None:
        trace.DISCORD.info("connexion gateway coupée ; discord.py se reconnecte seul")

    async def on_guild_join(self, guild: discord.Guild) -> None:
        trace.DISCORD.info(
            "le bot a été ajouté au serveur « %s » (%s membres) par un admin, via le lien d'invitation",
            guild.name,
            guild.member_count,
        )
        self.listener.on_guild_count(len(self.guilds))

    async def on_guild_remove(self, guild: discord.Guild) -> None:
        trace.DISCORD.info("le bot n'est plus sur le serveur « %s » (exclu, serveur supprimé ou départ)", guild.name)
        self.listener.on_guild_count(len(self.guilds))

    def dispatch(self, event_name: str, /, *args, **kwargs) -> None:
        # Logged here, synchronously, rather than in on_interaction: discord.py starts the command or button task
        # before the "interaction" event, so a listener would print what the bot did before what Discord sent.
        if event_name == "socket_event_type" and args:
            trace.DISCORD.debug("%s", trace.describe_gateway_event(str(args[0])))
        elif event_name == "interaction" and args and isinstance(args[0], discord.Interaction):
            description = trace.describe_interaction(args[0])
            if description:
                trace.DISCORD.info("%s", description)
        super().dispatch(event_name, *args, **kwargs)

    async def on_app_command_completion(self, interaction: discord.Interaction, command) -> None:
        trace.BOT.info("commande /%s terminée pour %s", command.qualified_name, interaction.user)
        self.listener.on_command_used(command.qualified_name)


ClientFactory = Callable[[BotListener, Settings], ZifBot]


def create_client(listener: BotListener, settings: Settings) -> ZifBot:
    return ZifBot(listener=listener, settings=settings)
