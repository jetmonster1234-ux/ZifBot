"""One logging setup for the bot and the panel: a rotating file, optionally the console, optionally the panel."""

import logging
import logging.handlers
import queue
import sys

from zifbot import paths, trace
from zifbot.events import LogEvent

LOG_FILE_NAME = "zifbot.log"
LOG_FILE_BYTES = 1_000_000
LOG_FILE_BACKUPS = 3
LOG_FORMAT = "%(asctime)s %(levelname)-7s [%(name)s] %(message)s"

_configured = False


class PanelHandler(logging.Handler):
    """Sends records to the panel's event queue; the panel thread displays them."""

    def __init__(self, events: queue.Queue):
        super().__init__(level=logging.DEBUG)  # the logger levels decide; DEBUG lines come with "logs détaillés"
        self.events = events
        self.setFormatter(logging.Formatter("%(message)s"))

    def emit(self, record: logging.LogRecord) -> None:
        try:
            self.events.put(
                LogEvent(
                    level=record.levelno,
                    message=self.format(record),
                    created=record.created,
                    source=trace.source_of(record.name),
                )
            )
        except Exception:
            self.handleError(record)


def setup_logging(console: bool = False, panel_events: queue.Queue | None = None) -> None:
    """Configure the 'zifbot' and 'discord' loggers once per process."""
    global _configured
    if _configured:
        return
    _configured = True

    handlers: list[logging.Handler] = [
        logging.handlers.RotatingFileHandler(
            paths.log_dir() / LOG_FILE_NAME, maxBytes=LOG_FILE_BYTES, backupCount=LOG_FILE_BACKUPS, encoding="utf-8"
        )
    ]
    if console:
        handlers.append(logging.StreamHandler(sys.stderr))
    for handler in handlers:
        handler.setFormatter(logging.Formatter(LOG_FORMAT))
    if panel_events is not None:
        handlers.append(PanelHandler(panel_events))

    for logger_name in ("zifbot", "discord"):
        logger = logging.getLogger(logger_name)
        logger.propagate = False
        for handler in handlers:
            logger.addHandler(handler)
    logging.getLogger("zifbot").setLevel(logging.INFO)
    logging.getLogger("discord.http").addFilter(trace.RequestTraceFilter())
    set_discord_verbose(False)


def set_discord_verbose(verbose: bool) -> None:
    """Detailed logs: discord.py's own INFO lines, every gateway event and every HTTP request with its answer."""
    logging.getLogger("discord").setLevel(logging.INFO if verbose else logging.WARNING)
    logging.getLogger("discord.http").setLevel(logging.DEBUG if verbose else logging.NOTSET)
    logging.getLogger(trace.TRACE_ROOT).setLevel(logging.DEBUG if verbose else logging.NOTSET)
