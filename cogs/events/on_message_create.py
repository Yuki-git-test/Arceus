import re
from datetime import datetime, timezone

import discord
from discord.ext import commands

from Constants.clan_wars_constants import CLAN_WARS_SERVER_ID, CLAN_WARS_TEXT_CHANNELS
from Constants.variables import (
    CC_BUMP_CHANNEL_ID,
    CC_GUILD_ID,
    CC_PROMO_CHANNEL_ID,
    POKEMEOW_APPLICATION_ID,
    PublicChannels,
    Server,
)
from Constants.vn_allstars_constants import (
    CC_WB_SPAWN_CHANNEL_ID,
    VN_ALLSTARS_TEXT_CHANNELS,
)
from utils.AR.promo import promo_team
from utils.clan_wars.stats_listener import stats_command_listener

# ————————————————————————————————
# 🩵 Import Listener Functions
# ————————————————————————————————
from utils.listener_func import promo_claim_listener
from utils.listener_func.auto_wb_spawn import (
    check_cc_bump_reminder,
    check_cc_other_wb_reminder,
    check_ee_near_spawn_alert,
    extract_boss_from_wb_command_embed,
    extract_boss_from_wb_spawn_command,
)
from utils.listener_func.battle_timer import battle_timer_handler
from utils.listener_func.berry_listener import berry_listener
from utils.listener_func.berry_water_listener import (
    handle_berry_water_message,
    handle_mulch_message,
)
from utils.listener_func.bud_ev_listener import handle_pokemeow_embed_sync
from utils.listener_func.catchlist_balls_listener import catchlist_balls_listener
from utils.listener_func.catchlist_cl_compact_listener import (
    is_catchlist_compact_embed,
    parse_catchlist_cl_compact,
)
from utils.listener_func.catchlist_cl_listener import (
    is_catchlist_noncompact_embed,
    parse_catchlist_cl_noncompact,
)
from utils.listener_func.cc_promo_team_listener import promo_team_listener
from utils.listener_func.cl_pokemon_spawn_listener import catchlist_spawn_listener
from utils.listener_func.code_use_listener import send_code_claim_to_rs
from utils.listener_func.ev_tracker_listener import handle_pokemeow_battle_message
from utils.listener_func.faction_ball_listener import (
    extract_faction_ball_from_daily,
    extract_faction_ball_from_fa,
)
from utils.listener_func.fish_timer import fish_timer_handler
from utils.listener_func.golden_stone_listener import golden_stone_listener
from utils.listener_func.icon_unlock_listener import icon_unlock_listener
from utils.listener_func.incense_listener import (
    incense_command_handler,
    incense_depleted_handler,
    incense_use_handler,
    server_has_incense_handler,
)
from utils.listener_func.market_view_listener import market_view_listener
from utils.listener_func.missing_numbers_rs import send_missing_number_claim_to_rs
from utils.listener_func.monthly_stats_listener import monthly_stats_listener
from utils.listener_func.pin_command_listener import pin_command_listener
from utils.listener_func.pokemon_pin_numbers_listener import (
    pokemon_pin_numbers_listener,
)
from utils.listener_func.pokemon_spawn_listener import pokemon_spawn_listener
from utils.listener_func.pokemon_timer import pokemon_timer_handler
from utils.listener_func.pokespawn_listener import as_spawn_ping
from utils.listener_func.res_egg_listener import handle_res_egg_hatch
from utils.listener_func.secret_santa_listener import (
    secret_santa_listener,
    secret_santa_timer_listener,
)
from utils.listener_func.shiny_bonus_listener import (
    handle_pokemeow_global_bonus,
    read_shiny_bonus_timestamp_from_cc_channel,
)
from utils.listener_func.special_battle_npc_listener import (
    challenge_unavailable_listener,
    special_battle_npc_listener,
    special_battle_npc_timer_listener,
)
from utils.listener_func.unown_unlocks import process_unown_unlock
from utils.listener_func.wb_reg_listener import register_wb_battle_reminder
from utils.listener_func.wb_rs import handle_wb_rewards
from utils.listener_func.weekly_stats_listener import weekly_stats_listener

# ————————————————————————————————
# 🩵 Import DB Functions
#  ———————————————————————————————
from utils.logs.pretty_log import pretty_log

# ️────────────────────────────────────────────
#        ⚔️ Faction Names and Market Feed Channels
# ️────────────────────────────────────────────
FACTIONS = ["aqua", "flare", "galactic", "magma", "plasma", "rocket", "skull", "yell"]

MARKET_FEED_CHANNEL_IDS = {
    VN_ALLSTARS_TEXT_CHANNELS.c_u_r_s_feed,
    VN_ALLSTARS_TEXT_CHANNELS.golden_feed,
    VN_ALLSTARS_TEXT_CHANNELS.shiny_feed,
    VN_ALLSTARS_TEXT_CHANNELS.l_m_gmax_feed,
}
# ️────────────────────────────────────────────
#        ⚔️ Message Triggers
# ️────────────────────────────────────────────
triggers = {
    "bud_info_trigger": "**Level**:",
    "ev_training": "won the battle",
    "wb_spawn": "spawned a world boss using 1x <:boss_coin:1249165805095092356>",
    "wb_command": "a world boss has spawned! register now!",
    "ee_vote_checker": "there is no active world boss",
    "incense_command": "Incense charges are shared & used by every player in this server",
    "has_incense": "<:incense:1202436296874922065> An `;incense` is currently active in this server!",
    "incense_depleted": "your server's incense has run out!",
    "incense_use": "Incense. Your server has received the following benefits",
    "global_bonus": "Global bonuses",
    "weekly_stats_command": "**Clan Weekly Stats — VN Allstar**",
    "monthly_stats_command": "**Clan Monthly Stats — VN Allstar**",
    "golden_stone": "to claim your <:golden_",
    "battle_frontier_ach": "🎖️ you may continue your",
    "icon_unlock": "as your icon with `/battle set-icon",
}
secret_santa_phrases = [
    "You sent <:PokeCoin:666879070650236928>",
    "to a random user!",
    "Your odds to receive items were boosted by",
    "You received",
]
CODE_USE_PATTERN = re.compile(r"\byou used a code to claim\b", re.IGNORECASE)

CC_SHINY_BONUS_CHANNEL_ID = 1457171231445876746
UNOWN_NPC_NA_LINE = ":x: You can only challenge the **Alph Scientist** once every"

# Guard against duplicate on_message dispatch for the same Discord message ID.
_recent_processed_message_ids: dict[int, datetime] = {}
_MESSAGE_DEDUP_TTL_SECONDS = 180


def get_number_after_exclamation(text):
    match = re.search(r"!\s*(\d+)", text)
    return match.group(1) if match else None

SPECIAL_NPC_NAME = "XMAS Red"
# 🐾────────────────────────────────────────────
#        🌸 Message Create Listener Cog
# 🐾────────────────────────────────────────────
class MessageCreateListener(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    # 🦋────────────────────────────────────────────
    #           👂 Message Listener Event
    # 🦋────────────────────────────────────────────
    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        now_utc = datetime.now(timezone.utc)
        # Opportunistically prune stale IDs to avoid unbounded growth.
        stale_ids = [
            msg_id
            for msg_id, seen_at in _recent_processed_message_ids.items()
            if (now_utc - seen_at).total_seconds() > _MESSAGE_DEDUP_TTL_SECONDS
        ]
        for msg_id in stale_ids:
            _recent_processed_message_ids.pop(msg_id, None)

        if message.id in _recent_processed_message_ids:
            pretty_log(
                "debug",
                f"Skipped duplicate on_message processing for message_id={message.id}",
                label="MESSAGE",
                bot=self.bot,
            )
            return
        _recent_processed_message_ids[message.id] = now_utc

        # ————————————————————————————————
        # 🏰 Guild Check — Route by server
        # ————————————————————————————————
        guild = message.guild
        if not guild:
            return  # Skip DMs

        try:
            content = message.content
            if not message.author.bot and content.strip().lower() == "!cl_balls":
                await catchlist_balls_listener(message)
                return
            # ————————————————————————————————
            # 🩵 CC Bump Reminder Listener
            # ————————————————————————————————
            if guild.id == CC_GUILD_ID:
                if message.channel.id == CC_BUMP_CHANNEL_ID:
                    pretty_log(
                        "info",
                        f"Detected message in CC bump channel: Message ID {message.id}",
                        label="CC Bump Reminder Listener",
                    )
                    await check_cc_bump_reminder(self.bot, message)
                if message.channel.id == CC_WB_SPAWN_CHANNEL_ID:
                    pretty_log(
                        "info",
                        f"Detected message in CC WB spawn channel: Message ID {message.id}",
                        label="CC WB Spawn Listener",
                    )
                    await check_cc_other_wb_reminder(bot=self.bot, message=message)

                if message.channel.id == CC_SHINY_BONUS_CHANNEL_ID:
                    pretty_log(
                        "info",
                        f"Detected message in CC shiny bonus channel: Message ID {message.id}",
                        label="CC Shiny Bonus Listener",
                    )
                    await read_shiny_bonus_timestamp_from_cc_channel(
                        bot=self.bot, message=message
                    )
                if message.channel.id == CC_PROMO_CHANNEL_ID:
                    pretty_log(
                        "info",
                        f"Detected message in CC promo channel: Message ID {message.id}",
                        label="CC Promo Team Listener",
                    )
                    await promo_team_listener(bot=self.bot, message=message)

            # ————————————————————————————————
            # 🩵 Pin Command Listener
            # ————————————————————————————————
            if content and content.lower().startswith("!pins"):
                pretty_log(
                    "info",
                    f"Detected !pins command message: Message ID {message.id}",
                    label="Pin Command Listener",
                )
                await pin_command_listener(bot=self.bot, message=message)
            # ————————————————————————————————
            # 🏰 Ignore non-PokéMeow bot messages
            # ————————————————————————————————
            # 🚫 Ignore all bots except PokéMeow to prevent loops
            if (
                message.author.bot
                and message.author.id != POKEMEOW_APPLICATION_ID
                and not message.webhook_id
            ):
                return

            first_embed = message.embeds[0] if message.embeds else None
            first_embed_author = (
                first_embed.author.name if first_embed and first_embed.author else ""
            )
            first_embed_description = (
                first_embed.description
                if first_embed and first_embed.description
                else ""
            )
            first_embed_footer = (
                first_embed.footer.text if first_embed and first_embed.footer else ""
            )
            first_embed_title = (
                first_embed.title if first_embed and first_embed.title else ""
            )
            lowered_content = content.lower() if content else ""
            # ————————————————————————————————
            # 🩵 Special Battle NPC Listeners (XMAS RED)
            # ————————————————————————————————
            if first_embed:
                if (
                    first_embed.description
                    and "challenged" in first_embed.description
                    and f"**{SPECIAL_NPC_NAME}** to a battle!" in first_embed.description
                ):
                    pretty_log(
                        "info",
                        f"🔹 Matched Special Battle NPC Listener | message_id={message.id}",
                    )
                    await special_battle_npc_listener(
                        bot=self.bot, message=message, npc_name=SPECIAL_NPC_NAME.lower()
                    )
            if first_embed:
                if (
                    first_embed.title
                    and f"Battle {SPECIAL_NPC_NAME}!" in first_embed.title
                ):
                    if (
                        first_embed.description
                        and f"You can battle {SPECIAL_NPC_NAME} in"
                        in first_embed.description
                    ):
                        pretty_log(
                            "info",
                            f"🔹 Matched Special Battle NPC Timer Listener for {SPECIAL_NPC_NAME} | message_id={message.id}",
                        )
                        await challenge_unavailable_listener(
                            bot=self.bot, message=message, npc_name=SPECIAL_NPC_NAME.lower()
                        )
            # ————————————————————————————————
            # 🩵 Clan wars server message logic
            # ————————————————————————————————
            if guild.id == CLAN_WARS_SERVER_ID:
                if first_embed:
                    if "Stats" in first_embed_author:
                        pretty_log(
                            "info",
                            f"Detected stats command embed from PokéMeow bot: Message ID {message.id}",
                            label="Clan Wars Stats Listener",
                        )
                        await stats_command_listener(
                            bot=self.bot, before_message=message, after_message=message
                        )
                if message.channel.id == CLAN_WARS_TEXT_CHANNELS.autospawn:
                    await as_spawn_ping(self.bot, message)

            # ————————————————————————————————
            # 🩵 General message logic (all guilds)
            # ————————————————————————————————
            # ————————————————————————————————
            # 🩵 Berry Command Listener
            # ————————————————————————————————
            if first_embed:
                if (
                    first_embed_description
                    and "garden overview" in first_embed_description.lower()
                ):
                    pretty_log(
                        "info",
                        "Detected Garden Overview embed, processing berry reminders...",
                    )
                    await berry_listener(
                        bot=self.bot,
                        before_message=message,
                        message=message,
                    )
            # ————————————————————————————————
            # 🩵 Berry Water Listener
            # ————————————————————————————————
            if message.content:
                if "Watered" in message.content and "Next stage" in message.content:
                    pretty_log(
                        "info",
                        "Detected Berry Water message, processing berry water reminders...",
                    )
                    await handle_berry_water_message(bot=self.bot, message=message)
            # ————————————————————————————————
            # 🩵 Berry Mulch Listener
            # ————————————————————————————————
            if message.content:
                if (
                    "Applied" in message.content
                    and "Mulch" in message.content
                    and "to Slot" in message.content
                ):
                    pretty_log(
                        "info",
                        "Detected Mulch message, processing growth mulch reminders...",
                    )
                    await handle_mulch_message(bot=self.bot, message=message)

            # ————————————————————————————————
            # 🩵 Pokemon Spawn
            # ————————————————————————————————
            if content and "found a wild" in content.lower():
                await pokemon_timer_handler(message)
                await pokemon_spawn_listener(self.bot, message)
                await catchlist_spawn_listener(self.bot, message, message, ";p")

                # ————————————————————————————————
                # ⚡ Pin Number Alerts
                # ————————————————————————————————
                pin_number = get_number_after_exclamation(first_embed_author)
                if pin_number:
                    pretty_log(
                        "info",
                        f"Detected pin number: {pin_number} for message ID: {message.id}",
                    )
                    await pokemon_pin_numbers_listener(
                        bot=self.bot,
                        message=message,
                        pin_number=pin_number,
                        source="pokemon",
                    )

            # ————————————————————————————————
            # 🩵 Fish Timer
            # ————————————————————————————————
            if message.embeds and message.embeds[0]:
                embed = message.embeds[0]
                embed_description = embed.description if embed else None
                if (
                    embed_description
                    and "cast a" in embed_description
                    and "into the water" in embed_description
                ):
                    await fish_timer_handler(message)
            # ————————————————————————————————
            # 🩵 Battle Timer
            # ————————————————————————————————
            if first_embed_author and "PokeMeow Battles" in first_embed_author:
                await battle_timer_handler(bot=self.bot, message=message)

            # ————————————————————————————————
            # 🩵 Autospawn
            # ————————————————————————————————
            if message.channel.id == PublicChannels.Poke_Spawn:
                await as_spawn_ping(self.bot, message)

            # ————————————————————————————————
            # 🩵 Weekly Stats Listener
            # ————————————————————————————————
            if first_embed:
                if triggers["weekly_stats_command"] in first_embed_title:
                    pretty_log(
                        "info",
                        f"Detected weekly stats embed from PokéMeow bot: Message ID {message.id}",
                        label="Weekly Stats Listener",
                    )
                    await weekly_stats_listener(
                        bot=self.bot, before_message=message, after_message=message
                    )
            # ————————————————————————————————
            # 🩵 Monthly Stats Listener
            # ————————————————————————————————
            if first_embed:
                if triggers["monthly_stats_command"] in first_embed_title:
                    pretty_log(
                        "info",
                        f"Detected monthly stats embed from PokéMeow bot: Message ID {message.id}",
                        label="Monthly Stats Listener",
                    )
                    await monthly_stats_listener(
                        bot=self.bot, before_message=message, after_message=message
                    )

            # ————————————————————————————————
            # ⚡ Daily Command Faction Ball Extraction
            # ————————————————————————————————
            if first_embed:
                if first_embed.title and "daily streak" in first_embed.title.lower():
                    await extract_faction_ball_from_daily(bot=self.bot, message=message)

            # 🔧───────────────────────────────────────────────🔧
            # 🔧 🩵 Faction Ball Listener from ;fa
            # 🔧───────────────────────────────────────────────🔧
            if first_embed:
                if first_embed.author and any(
                    f in first_embed.author.name.lower() for f in FACTIONS
                ):
                    await extract_faction_ball_from_fa(bot=self.bot, message=message)
            # 🔧───────────────────────────────────────────────🔧
            # 🔧    🩵 WB Battle Reminder Registration Listener
            # 🔧───────────────────────────────────────────────🔧
            if first_embed:
                if first_embed_description:
                    if (
                        "<:checkedbox:752302633141665812> You are registered for this fight"
                        in first_embed_description
                        and ";wb fight" in first_embed_description
                    ):
                        await register_wb_battle_reminder(bot=self.bot, message=message)
            # ————————————————————————————————
            # 🩵 Special Battle NPC Listeners (ALph Scientist)
            # ————————————————————————————————
            if first_embed:
                if (
                    first_embed.description
                    and "challenged <:alph_scientist:1504637214217470032> **Alph Scientist** to a battle!"
                    in first_embed.description
                ):
                    pretty_log(
                        "info",
                        f"🔹 Matched Special Battle NPC Listener | message_id={message.id}",
                    )
                    await special_battle_npc_listener(
                        bot=self.bot, message=message, npc_name="alph_scientist"
                    )
            if content and UNOWN_NPC_NA_LINE in content:
                pretty_log(
                    "info",
                    f"🔹 Matched Special Battle NPC Timer Listener for Alph Scientist | message_id={message.id}",
                )
                await special_battle_npc_timer_listener(
                    bot=self.bot, message=message, npc_name="alph_scientist"
                )

            # ————————————————————————————————
            # ⚡ EV Tracker Bud Info
            # ————————————————————————————————
            if (
                first_embed_description
                and triggers["bud_info_trigger"] in first_embed_description
            ):
                pretty_log(
                    "info",
                    f"Matched EV Tracker Bud Info Listener | Message ID: {message.id} | Channel: {message.channel.name}",
                )
                try:
                    await handle_pokemeow_embed_sync(bot=self.bot, message=message)
                except Exception as e:
                    pretty_log(
                        "error",
                        f"Error in EV Tracker Bud Info Listener for message {message.id}: {e}",
                    )

            # ————————————————————————————————
            # ⚡ EV Training Listener
            # ————————————————————————————————
            if content and triggers["ev_training"] in content:
                try:
                    await handle_pokemeow_battle_message(bot=self.bot, message=message)
                except Exception as e:
                    pretty_log(
                        "error",
                        f"Error in EV Training Listener for message {message.id}: {e}",
                    )

            # ————————————————————————————————
            # ⚡ MARKET VIEW LISTENER
            # ————————————————————————————————
            if (
                first_embed
                and "PokeMeow Global Market" in first_embed_author
                and not "Recent" in first_embed_author
                and not "Rarity" in first_embed_author
            ):
                pretty_log(
                    tag="info",
                    message=f"Processing market view message with embed author: {first_embed_author}",
                )
                await market_view_listener(self.bot, message)

            # 💙───────────────────────────────────────────────💙
            # 🫧 Research Lab Egg Hatch Processing
            # 💙───────────────────────────────────────────────💙
            if first_embed and "research lab hatch" in first_embed_author.lower():
                try:
                    pretty_log(
                        "ready",
                        f"Processing Research Lab egg hatch from message ID {getattr(message, 'id', 'unknown')}",
                    )
                    await handle_res_egg_hatch(bot=self.bot, message=message)
                    pretty_log(
                        "ready",
                        f"Successfully processed Research Lab egg hatch from message ID {getattr(message, 'id', 'unknown')}",
                    )
                except Exception as e:
                    pretty_log(
                        "critical",
                        f"Failed processing Research Lab egg hatch from message ID {getattr(message, 'id', 'unknown')}: {e}",
                    )
            # ————————————————————————————————
            # 🩵 Golden Stone Listener
            # ————————————————————————————————
            if content and triggers["golden_stone"] in content.lower():
                try:
                    await golden_stone_listener(bot=self.bot, message=message)
                    pretty_log(
                        "ready",
                        f"Successfully processed golden stone claim from message ID {getattr(message, 'id', 'unknown')}",
                    )
                except Exception as e:
                    pretty_log(
                        "critical",
                        f"Failed processing golden stone claim from message ID {getattr(message, 'id', 'unknown')}: {e}",
                    )

            # ————————————————————————————————
            # 🩵 Icon Unlock Handler
            # ————————————————————————————————
            if triggers["icon_unlock"].lower() in first_embed_description.lower():
                pretty_log(
                    tag="info",
                    message=f"Detected icon unlock message in {message.channel.name}",
                )
                await icon_unlock_listener(self.bot, message)

            # 💙───────────────────────────────────────────────💙
            # 🫧 Promo Claim Processing
            # 💙───────────────────────────────────────────────💙
            if first_embed and first_embed_author and first_embed_description:
                if (
                    "spent" in first_embed_description.lower()
                    and "claimed a" in first_embed_description.lower()
                    and "PokeMeow Special Golden Promotionals" in first_embed_author
                ):
                    try:
                        pretty_log(
                            "ready",
                            f"Processing promo claim from message ID {getattr(message, 'id', 'unknown')}",
                        )
                        await promo_claim_listener(bot=self.bot, message=message)
                        pretty_log(
                            "ready",
                            f"Successfully processed promo claim from message ID {getattr(message, 'id', 'unknown')}",
                        )
                    except Exception as e:
                        pretty_log(
                            "❌ ERROR",
                            f"Failed processing promo claim from message ID {getattr(message, 'id', 'unknown')}: {e}",
                        )
            # ————————————————————————————————
            # 🩵 Code Claim Listener
            # ————————————————————————————————
            if content and CODE_USE_PATTERN.search(content):
                try:
                    await send_code_claim_to_rs(bot=self.bot, message=message)
                    pretty_log(
                        "ready",
                        f"Successfully processed code claim from message ID {getattr(message, 'id', 'unknown')}",
                    )
                except Exception as e:
                    pretty_log(
                        "critical",
                        f"Failed processing code claim from message ID {getattr(message, 'id', 'unknown')}: {e}",
                    )
            # 🌟────────────────────────────────────────────
            #   💠 Unown Unlock Handler
            # 🌟────────────────────────────────────────────
            if (
                content
                and "unown ruins reward:" in lowered_content
                and ("<:superrare:" in lowered_content or "<:shiny:" in lowered_content)
            ):
                try:
                    await process_unown_unlock(bot=self.bot, message=message)
                    pretty_log(
                        "ready",
                        f"Successfully processed Unown unlock from message ID {getattr(message, 'id', 'unknown')}",
                    )
                except Exception as e:
                    pretty_log(
                        "critical",
                        f"Failed processing Unown unlock from message ID {getattr(message, 'id', 'unknown')}: {e}",
                    )

            # ————————————————————————————————
            # 🩵 Missing Number Claim Handler
            # ————————————————————————————————
            if first_embed and first_embed_title:
                if "the missing numbers completed" in first_embed_title.lower():
                    try:
                        await send_missing_number_claim_to_rs(
                            bot=self.bot, message=message
                        )
                        pretty_log(
                            "ready",
                            f"Successfully processed missing number claim from message ID {getattr(message, 'id', 'unknown')}",
                        )
                    except Exception as e:
                        pretty_log(
                            "critical",
                            f"Failed processing missing number claim from message ID {getattr(message, 'id', 'unknown')}: {e}",
                        )
            # ————————————————————————————————
            #   🎣 Catchlist Parser (Compact)
            # ————————————————————————————————
            if (
                message.author.id == POKEMEOW_APPLICATION_ID
                and is_catchlist_compact_embed(first_embed)
            ):
                pretty_log(
                    "debug",
                    f"Parsing catchlist embed for message ID {message.id}",
                    label="CatchlistListener",
                )
                await parse_catchlist_cl_compact(self.bot, message, message)

            # ————————————————————————————————
            #   🎣 Catchlist Parser (Non-Compact)
            # ————————————————————————————————
            elif (
                message.author.id == POKEMEOW_APPLICATION_ID
                and is_catchlist_noncompact_embed(first_embed)
            ):
                pretty_log(
                    "debug",
                    f"Parsing non-compact catchlist embed for message ID {message.id}",
                    label="CatchlistListener",
                )
                await parse_catchlist_cl_noncompact(self.bot, message, message)

            # 🔧───────────────────────────────────────────────🔧
            # 🔧    🩵 World Boss Spawn Listener
            # 🔧───────────────────────────────────────────────🔧
            if message.content:
                if triggers["wb_spawn"] in message.content.lower():
                    pretty_log(
                        "info",
                        f"Detected world boss spawn message from PokéMeow bot: Message ID {message.id}",
                        label="World Boss Spawn Listener",
                    )
                    await extract_boss_from_wb_spawn_command(
                        bot=self.bot, message=message
                    )

            # 🔧───────────────────────────────────────────────🔧
            # 🔧    🩵 World Boss Command Embed Listener
            # 🔧───────────────────────────────────────────────🔧
            if message.embeds:
                embed_title = message.embeds[0].title if message.embeds[0].title else ""
                if triggers["wb_command"] in embed_title.lower():
                    pretty_log(
                        "info",
                        f"Detected world boss command embed from PokéMeow bot: Message ID {message.id}",
                        label="World Boss Command Embed Listener",
                    )
                    await extract_boss_from_wb_command_embed(
                        bot=self.bot, message=message
                    )

            # 🔧───────────────────────────────────────────────🔧
            # 🔧    🩵 EE Near Spawn Alert Checker
            # 🔧───────────────────────────────────────────────🔧
            if message.embeds:
                embed_title = message.embeds[0].title if message.embeds[0].title else ""
                if triggers["ee_vote_checker"] in embed_title.lower():
                    pretty_log(
                        "info",
                        f"Detected EE vote checker embed from PokéMeow bot: Message ID {message.id}",
                        label="EE Near Spawn Alert Checker",
                    )
                    await check_ee_near_spawn_alert(bot=self.bot, message=message)

            # ————————————————————————————————
            # 🩵 Secret Santa Listeners
            # ————————————————————————————————
            if message.content:
                # Check if all ss phrases are in the message content
                if all(phrase in message.content for phrase in secret_santa_phrases):
                    pretty_log(
                        "info",
                        f"🎅 Matched Secret Santa Listener | Message ID: {message.id} | Channel: {message.channel.name}",
                    )
                    await secret_santa_listener(bot=self.bot, message=message)
            # Secret Santa Timer Listener
            if message.content:
                if "❌ You may send out another gift on" in message.content:
                    pretty_log(
                        "info",
                        f"🎅 Matched Secret Santa Timer Listener | Message ID: {message.id} | Channel: {message.channel.name}",
                    )
                    await secret_santa_timer_listener(bot=self.bot, message=message)
            # ————————————————————————————————
            # 🐢 World Boss Rewards Handler
            # ————————————————————————————————
            if first_embed:
                if (
                    "Here are your rewards" in first_embed_title
                    and "Boss id:" in first_embed_title
                ):
                    pretty_log(
                        tag="info",
                        message=f"Detected world boss rewards message in {message.channel.name}",
                    )
                    await handle_wb_rewards(self.bot, message)
            # ————————————————————————————————
            # 🩵 VNA-only Listeners
            # ————————————————————————————————
            if guild.id == Server.VNA_ID:
                # ————————————————————————————————
                # 🩵 Incense Listeners
                # ————————————————————————————————
                if first_embed:
                    # Incense Command Handler
                    if triggers["incense_command"] in first_embed_footer:
                        pretty_log(
                            "info",
                            f"Detected incense command embed from PokéMeow bot: Message ID {message.id}",
                            label="Incense Command Handler",
                        )
                        await incense_command_handler(bot=self.bot, message=message)
                if message.content and triggers["incense_use"] in message.content:
                    pretty_log(
                        "info",
                        f"Detected incense use message from PokéMeow bot: Message ID {message.id}",
                        label="Incense Use Handler",
                    )
                    await incense_use_handler(bot=self.bot, message=message)

                if message.content and triggers["has_incense"] in message.content:
                    await server_has_incense_handler(bot=self.bot, message=message)

                if message.content and triggers["incense_depleted"] in message.content:
                    pretty_log(
                        "info",
                        f"Detected incense depleted message from PokéMeow bot: Message ID {message.id}",
                        label="Incense Depleted Handler",
                    )
                    await incense_depleted_handler(bot=self.bot, message=message)

                # ————————————————————————————————
                # 🩵 Shiny Bonus Listener
                # ————————————————————————————————
                if first_embed:
                    if triggers["global_bonus"] in first_embed_title:
                        pretty_log(
                            "info",
                            f"Detected global bonus embed from PokéMeow bot: Message ID {message.id}",
                            label="Shiny Bonus Listener",
                        )
                        await handle_pokemeow_global_bonus(
                            bot=self.bot, message=message
                        )
        except Exception as e:
            # 🛑────────────────────────────────────────────
            #        Unhandled on_message Error Handler
            # 🛑────────────────────────────────────────────
            pretty_log(
                "critical",
                f"Unhandled exception in on_message: {e}",
                label="MESSAGE",
                bot=self.bot,
                include_trace=True,
            )


# 🌈────────────────────────────────────────────
#        🛠️ Setup function to add cog to bot
# 🌈────────────────────────────────────────────
async def setup(bot: commands.Bot):
    await bot.add_cog(MessageCreateListener(bot))
