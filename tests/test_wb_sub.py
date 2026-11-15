import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import discord

from Constants.wb_constants import WBEmojis
from utils.cache.cache_list import WB_PING_CACHE
from utils.listener_func.wb_sub import ping_wb_subscribers


class WorldBossSubscriberTests(unittest.IsolatedAsyncioTestCase):
    async def assert_urshifu_spawn_notifies(self, boss_name, variant, emoji):
        channel = SimpleNamespace(send=AsyncMock())
        bot = SimpleNamespace(get_channel=Mock(return_value=channel))
        embed = discord.Embed(
            title="A WORLD BOSS HAS SPAWNED!",
            description=f"**BOSS:** {emoji} {boss_name.upper()}",
        )
        message = SimpleNamespace(
            content=boss_name.upper(),
            embeds=[embed],
        )
        subscription = {
            "variant": variant,
            "mode": "channel",
            "channel_id": 456,
        }

        with patch.dict(
            WB_PING_CACHE,
            {123: {boss_name: subscription}},
            clear=True,
        ):
            await ping_wb_subscribers(bot=bot, message=message)

        channel.send.assert_awaited_once()
        sent_content = channel.send.await_args.args[0]
        self.assertIn(f"{boss_name.title()} has spawned", sent_content)

    async def test_regular_urshifu_singlestrike_spawn_notifies_subscriber(self):
        await self.assert_urshifu_spawn_notifies(
            "urshifu-singlestrike",
            "regular",
            WBEmojis.Gmax,
        )

    async def test_shiny_urshifu_rapidstrike_spawn_notifies_subscriber(self):
        await self.assert_urshifu_spawn_notifies(
            "urshifu-rapidstrike",
            "shiny",
            WBEmojis.Sgmax,
        )


if __name__ == "__main__":
    unittest.main()
