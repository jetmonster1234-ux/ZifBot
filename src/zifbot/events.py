"""Messages the bot thread sends to the panel through a queue. Plain data, safe to pass between threads."""

import enum
from dataclasses import dataclass


class BotState(enum.Enum):
    STOPPED = "stopped"
    CONNECTING = "connecting"
    ONLINE = "online"
    STOPPING = "stopping"
    ERROR = "error"


@dataclass(frozen=True)
class LogEvent:
    level: int
    message: str
    created: float
    source: str = ""  # trace.SOURCE_*: who acted (Discord, the bot, a bot request, discord.py); "" = the panel


@dataclass(frozen=True)
class StateEvent:
    state: BotState
    detail: str = ""


@dataclass(frozen=True)
class GuildCountEvent:
    count: int


@dataclass(frozen=True)
class CommandUsedEvent:
    command_name: str


@dataclass(frozen=True)
class GuildInfo:
    guild_id: int
    name: str
    member_count: int | None
    icon_png: bytes | None = None  # 64 px, fetched by the bot; None when the server has no icon
