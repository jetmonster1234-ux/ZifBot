"""Who does what, for the terminal and the log file.

Three loggers, one per responsibility:
- DISCORD: what Discord sends to the bot (connection, a member's click or command, a new message, a deleted channel).
- BOT: what the bot checks and decides on its own, and what it reads or writes in its database.
- REQUEST: what the bot asks Discord to do through its API (create a channel, post a message, change an access).

INFO lines tell the story of each action. DEBUG lines, shown with "logs détaillés", add every raw gateway event
and every HTTP request with Discord's answer code.
"""

import logging
import re

import discord

DISCORD = logging.getLogger("zifbot.trace.discord")
BOT = logging.getLogger("zifbot.trace.bot")
REQUEST = logging.getLogger("zifbot.trace.request")
TRACE_ROOT = "zifbot.trace"

SOURCE_DISCORD, SOURCE_BOT, SOURCE_REQUEST, SOURCE_LIBRARY = "discord", "bot", "request", "library"


def source_of(logger_name: str) -> str:
    """Which responsibility a log line belongs to, from its logger name; "" for the panel's own lines."""
    if logger_name == DISCORD.name:
        return SOURCE_DISCORD
    if logger_name == BOT.name:
        return SOURCE_BOT
    if logger_name == REQUEST.name:
        return SOURCE_REQUEST
    if logger_name == "discord" or logger_name.startswith("discord."):
        return SOURCE_LIBRARY
    return ""


# ── Gateway events (DEBUG) ─────────────────────────────────────────────
GATEWAY_EVENTS = {
    "READY": "session ouverte, liste des serveurs du bot",
    "RESUMED": "session reprise après une coupure",
    "GUILD_CREATE": "données complètes d'un serveur (au démarrage, ou bot ajouté)",
    "GUILD_DELETE": "serveur indisponible, ou bot retiré",
    "GUILD_UPDATE": "un serveur a changé",
    "CHANNEL_CREATE": "un salon a été créé",
    "CHANNEL_UPDATE": "un salon a changé (nom, sujet, accès)",
    "CHANNEL_DELETE": "un salon a été supprimé",
    "MESSAGE_CREATE": "nouveau message",
    "MESSAGE_UPDATE": "message modifié",
    "MESSAGE_DELETE": "message supprimé",
    "INTERACTION_CREATE": "un membre a utilisé une commande, un bouton ou un formulaire",
    "TYPING_START": "quelqu'un écrit",
    "GUILD_MEMBER_ADD": "un membre a rejoint un serveur",
    "GUILD_MEMBER_REMOVE": "un membre a quitté un serveur",
    "GUILD_MEMBER_UPDATE": "un membre a changé (rôles, pseudo)",
    "GUILD_ROLE_CREATE": "un rôle a été créé",
    "GUILD_ROLE_UPDATE": "un rôle a changé",
    "GUILD_ROLE_DELETE": "un rôle a été supprimé",
    "APPLICATION_COMMAND_PERMISSIONS_UPDATE": "droits d'une commande slash changés par un admin",
}


def describe_gateway_event(event_type: str) -> str:
    meaning = GATEWAY_EVENTS.get(event_type)
    return f"événement {event_type} : {meaning}" if meaning else f"événement {event_type}"


# ── HTTP requests (DEBUG) ──────────────────────────────────────────────
API_PREFIX = re.compile(r"^https?://(?:\w+\.)?discord(?:app)?\.com/api/v\d+")
# Interaction and webhook tokens sit in the URL and let anyone answer in the bot's name for 15 minutes: never log them.
SECRET_SEGMENT = re.compile(r"/[A-Za-z0-9_\-.]{40,}")
NUMBER_SEGMENT = re.compile(r"/\d+")
MASKED_SEGMENT = "{jeton}"

ROUTE_NAMES = {
    ("GET", "/gateway/bot"): "adresse de la passerelle",
    ("GET", "/users/@me"): "identité du bot",
    ("GET", "/oauth2/applications/@me"): "infos de l'application",
    ("PUT", "/applications/{id}/commands"): "publier les commandes slash",
    ("POST", "/interactions/{id}/{jeton}/callback"): "répondre à une interaction",
    ("POST", "/webhooks/{id}/{jeton}"): "message de suivi d'une interaction",
    ("PATCH", "/webhooks/{id}/{jeton}/messages/@original"): "modifier la réponse à une interaction",
    ("DELETE", "/webhooks/{id}/{jeton}/messages/@original"): "effacer la réponse à une interaction",
    ("POST", "/guilds/{id}/channels"): "créer un salon",
    ("PATCH", "/channels/{id}"): "modifier un salon",
    ("DELETE", "/channels/{id}"): "supprimer un salon",
    ("POST", "/channels/{id}/messages"): "poster un message",
    ("GET", "/channels/{id}/messages"): "lire l'historique d'un salon",
    ("PUT", "/channels/{id}/permissions/{id}"): "donner ou changer un accès au salon",
    ("DELETE", "/channels/{id}/permissions/{id}"): "retirer un accès au salon",
    ("DELETE", "/users/@me/guilds/{id}"): "quitter un serveur",
}
STATUS_MEANINGS = {
    200: "OK",
    201: "créé",
    204: "fait",
    400: "requête refusée, données invalides",
    401: "token refusé",
    403: "refusé, permission manquante",
    404: "introuvable",
    429: "trop de requêtes, discord.py attend et réessaie",
}


def redact_path(url: str) -> str:
    """API path without the host and with tokens hidden: /interactions/123/{jeton}/callback."""
    return SECRET_SEGMENT.sub("/" + MASKED_SEGMENT, API_PREFIX.sub("", str(url)))


def describe_request(method: str, url: str, status: int) -> str:
    path = redact_path(url)
    template = NUMBER_SEGMENT.sub("/{id}", path)
    route = ROUTE_NAMES.get((method, template.split("?")[0]))
    meaning = STATUS_MEANINGS.get(status, "")
    answer = f"{status} {meaning}".strip()
    return f"{method} {path} → {answer}" + (f" ({route})" if route else "")


HTTP_RESPONSE_FORMAT = "%s %s with %s has returned %s"  # discord.py's DEBUG line, in discord/http.py


class RequestTraceFilter(logging.Filter):
    """On the 'discord.http' logger: keeps warnings, turns each "has returned" line into a REQUEST line without
    the request body (it can hold message text), and drops the other debug lines (rate limit buckets)."""

    def filter(self, record: logging.LogRecord) -> bool:
        if record.levelno >= logging.WARNING:
            return True
        if record.msg != HTTP_RESPONSE_FORMAT or not isinstance(record.args, tuple) or len(record.args) != 4:
            return False
        method, url, _body, status = record.args
        record.name = REQUEST.name
        record.msg = describe_request(str(method), str(url), int(str(status)))
        record.args = ()
        return True


# ── Interactions (INFO) ────────────────────────────────────────────────
BUTTON_NAMES = {
    "create_ticket": "Créer un ticket",
    "claim_ticket": "Prendre en charge",
    "close_ticket": "Fermer le ticket",
}
_SUBCOMMAND_TYPES = (1, 2)  # sub command, sub command group
_USER, _CHANNEL, _ROLE = 6, 7, 8
VALUE_MAX_LENGTH = 80


def where(channel: object, guild: discord.Guild | None) -> str:
    name = getattr(channel, "name", None)
    if guild is None:
        return "en message privé"
    return f"dans #{name} sur « {guild.name} »" if name else f"sur « {guild.name} »"


def _option_value(option: dict, guild: discord.Guild | None) -> str:
    value = option.get("value")
    kind = option.get("type")
    if guild is not None and isinstance(value, str) and value.isdigit():
        if kind == _ROLE and (role := guild.get_role(int(value))):
            return f"@{role.name}"
        if kind == _CHANNEL and (channel := guild.get_channel(int(value))):
            return f"#{channel.name}"
        if kind == _USER and (member := guild.get_member(int(value))):
            return str(member)
    text = str(value)
    return text if len(text) <= VALUE_MAX_LENGTH else text[: VALUE_MAX_LENGTH - 1] + "…"


def describe_command(data: dict, guild: discord.Guild | None) -> str:
    """/tickets config equipe=@Staff jours_inactivite=3, from the raw interaction data."""
    parts = [str(data.get("name", "?"))]
    options = data.get("options") or []
    while options and options[0].get("type") in _SUBCOMMAND_TYPES:
        parts.append(str(options[0].get("name", "?")))
        options = options[0].get("options") or []
    parts += [f"{option.get('name')}={_option_value(option, guild)}" for option in options]
    return "/" + " ".join(parts)


def describe_interaction(interaction: discord.Interaction) -> str | None:
    """One line for what a member did, or None for interactions not worth a line (autocomplete)."""
    data: dict = dict(interaction.data or {})
    place = where(interaction.channel, interaction.guild)
    user = interaction.user
    if interaction.type is discord.InteractionType.application_command:
        return f"{user} a lancé {describe_command(data, interaction.guild)} {place}"
    if interaction.type is discord.InteractionType.component:
        button = BUTTON_NAMES.get(str(data.get("custom_id", "")))
        if button:
            return f"{user} a cliqué « {button} » {place}"
        return f"{user} a cliqué un bouton d'un message temporaire {place}"
    if interaction.type is discord.InteractionType.modal_submit:
        return f"{user} a envoyé un formulaire {place}"
    return None
