import logging
from unittest.mock import MagicMock

from zifbot import trace

INTERACTION_TOKEN = "fake-interaction-token-" * 4  # same shape as a real one: long, no slash


def test_interaction_tokens_never_reach_the_log():
    url = f"https://discord.com/api/v10/interactions/1234567890/{INTERACTION_TOKEN}/callback"
    line = trace.describe_request("POST", url, 204)
    assert INTERACTION_TOKEN not in line
    assert line == "POST /interactions/1234567890/{jeton}/callback → 204 fait (répondre à une interaction)"


def test_request_lines_name_the_route_and_the_answer():
    assert trace.describe_request("POST", "https://discord.com/api/v10/guilds/42/channels", 201) == (
        "POST /guilds/42/channels → 201 créé (créer un salon)"
    )
    assert trace.describe_request("PUT", "https://discord.com/api/v10/channels/1/permissions/2", 403) == (
        "PUT /channels/1/permissions/2 → 403 refusé, permission manquante (donner ou changer un accès au salon)"
    )
    assert trace.describe_request("GET", "https://discord.com/api/v10/unknown/7", 200) == "GET /unknown/7 → 200 OK"


def test_http_filter_drops_the_request_body_and_other_debug_lines():
    request_filter = trace.RequestTraceFilter()
    body = '{"content": "message privé du membre"}'
    record = logging.LogRecord(
        "discord.http",
        logging.DEBUG,
        __file__,
        1,
        trace.HTTP_RESPONSE_FORMAT,
        ("POST", "https://discord.com/api/v10/channels/5/messages", body, 200),
        None,
    )
    assert request_filter.filter(record)
    assert record.name == trace.REQUEST.name
    assert "message privé" not in record.getMessage()
    assert record.getMessage() == "POST /channels/5/messages → 200 OK (poster un message)"

    bucket = logging.LogRecord("discord.http", logging.DEBUG, __file__, 1, "bucket %s", ("x",), None)
    assert not request_filter.filter(bucket)
    rate_limit = logging.LogRecord("discord.http", logging.WARNING, __file__, 1, "rate limited", (), None)
    assert request_filter.filter(rate_limit)


def test_command_description_names_roles_and_channels():
    guild = MagicMock()
    role = MagicMock()
    role.name = "Staff"
    channel = MagicMock()
    channel.name = "journal"
    guild.get_role = lambda role_id: role if role_id == 10 else None
    guild.get_channel = lambda channel_id: channel if channel_id == 20 else None
    data = {
        "name": "tickets",
        "options": [
            {
                "name": "config",
                "type": 1,
                "options": [
                    {"name": "equipe", "type": 8, "value": "10"},
                    {"name": "salon_journal", "type": 7, "value": "20"},
                    {"name": "jours_inactivite", "type": 4, "value": 3},
                ],
            }
        ],
    }
    assert (
        trace.describe_command(data, guild) == "/tickets config equipe=@Staff salon_journal=#journal jours_inactivite=3"
    )


def test_sources():
    assert trace.source_of("zifbot.trace.discord") == trace.SOURCE_DISCORD
    assert trace.source_of("zifbot.trace.bot") == trace.SOURCE_BOT
    assert trace.source_of("zifbot.trace.request") == trace.SOURCE_REQUEST
    assert trace.source_of("discord.gateway") == trace.SOURCE_LIBRARY
    assert trace.source_of("zifbot.bot.controller") == ""
