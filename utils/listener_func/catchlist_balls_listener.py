import discord

from utils.cache.catchlist_cache import get_user_data_in_catchlist
from utils.essentials.balls_to_bring import build_balls_to_bring_embed
from utils.logs.debug_log import debug_log, enable_debug


async def catchlist_balls_listener(message: discord.Message):
    user_id = message.author.id
    from utils.cache.user_alert_cache import fetch_user_alert_notify_cache

    catchlist_alert_type = fetch_user_alert_notify_cache(user_id, "catchlist")

    if not catchlist_alert_type:
        debug_log(f"No catchlist alert info for member {user_id}")
        return

    catchlist = get_user_data_in_catchlist(message.author.id)
    if not catchlist or not catchlist["catchlist_mons"]:
        await message.reply(
            "No catchlist data found. Use `;catchlist` and scroll through all the pages so I can save it.",
            mention_author=False,
        )
        return

    embed = build_balls_to_bring_embed(catchlist["catchlist_mons"], message.author)
    if embed:
        await message.reply(embed=embed, mention_author=False)
    else:
        await message.reply(
            "No balls are needed for `;p` or `;fish` on your catchlist.",
            mention_author=False,
        )
