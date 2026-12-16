"""Run the bot without the panel, for a server: `uv run zifbot-bot` or `python -m zifbot.bot`.

Token: DISCORD_TOKEN from the environment or a .env file in the current folder, else the OS keyring.
"""

import logging
import sys
from pathlib import Path

import discord
from dotenv import load_dotenv

from zifbot import logging_setup, token_store
from zifbot.bot.client import BotListener, ZifBot
from zifbot.settings import load_settings

logger = logging.getLogger("zifbot.bot")


def main() -> int:
    load_dotenv(Path.cwd() / ".env")
    logging_setup.setup_logging(console=True)
    settings = load_settings()
    logging_setup.set_discord_verbose(settings.verbose_logs)
    try:
        token = token_store.get_token()
    except token_store.TokenStoreError as error:
        logger.error("%s Définissez plutôt DISCORD_TOKEN.", error)
        return 2
    if not token:
        logger.error("Aucun token : définissez DISCORD_TOKEN, ou enregistrez-le depuis le panneau.")
        return 2
    try:
        ZifBot(listener=BotListener(), settings=settings).run(token, log_handler=None)
    except discord.LoginFailure:
        logger.error("Token refusé par Discord. Vérifiez DISCORD_TOKEN.")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
