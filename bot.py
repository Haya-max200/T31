import asyncio
import copy
import datetime
import os
import random
import re
import threading
import time
from collections import defaultdict, deque
from urllib.parse import urlencode

import discord
from discord.ext import commands
from discord.ui import Modal, Select, TextInput, View
from discord import TextStyle
from flask import Flask, redirect, render_template_string, request, session
import requests
from pymongo import MongoClient, ReturnDocument

TOKEN = os.environ.get("TOKEN", "").strip()
CLIENT_ID = os.environ.get("CLIENT_ID", "").strip()
CLIENT_SECRET = os.environ.get("CLIENT_SECRET", "").strip()
REDIRECT_URI = os.environ.get("REDIRECT_URI", "").strip()
SECRET_KEY = os.environ.get("SECRET_KEY", "t31-secret-key-change-me").strip()
MONGO_URI = os.environ.get("MONGO_URI", "").strip()

DEFAULT_MODALS = {
    "وسيط": {
        "q1": "وش بتاخذ؟",
        "q2": "وش بتعطي؟",
        "q3": "يوزر الطرف الثاني",
        "q4": "التيب او الهدية",
    },
    "تطوير": {
        "q1": "اكتب وش تبي اطور",
        "q2": "بكم تبي تطور",
        "q3": "اكتب المقابل هنا",
        "q4": "اكتب اسم حسابك هنا",
    },
    "ألوان": {
        "q1": "وش ضمانك؟",
        "q2": "وش مقابلك؟",
        "q3": "اسمك باللعبة",
    },
    "دعم": {
        "q1": "ما هي مشكلتك؟",
    },
}

DEFAULT_MAP_COLORS = {
    "ماب النط": [
        {"label": "أزرق فاتح", "value": "أزرق فاتح", "emoji": "🩵"},
        {"label": "أزرق غامق", "value": "أزرق غامق", "emoji": "💙"},
        {"label": "سماوي", "value": "سماوي", "emoji": "🌊"},
        {"label": "كحلي", "value": "كحلي", "emoji": "🌌"},
        {"label": "وردي", "value": "وردي", "emoji": "🩷"},
        {"label": "بنفسجي", "value": "بنفسجي", "emoji": "💜"},
        {"label": "أحمر", "value": "أحمر", "emoji": "❤️"},
        {"label": "برتقالي", "value": "برتقالي", "emoji": "🧡"},
        {"label": "أصفر", "value": "أصفر", "emoji": "💛"},
        {"label": "أخضر", "value": "أخضر", "emoji": "💚"},
        {"label": "نعناعي", "value": "نعناعي", "emoji": "🌿"},
        {"label": "فيروزي", "value": "فيروزي", "emoji": "💎"},
        {"label": "أبيض", "value": "أبيض", "emoji": "🤍"},
        {"label": "أسود", "value": "أسود", "emoji": "🖤"},
        {"label": "رمادي", "value": "رمادي", "emoji": "🩶"},
        {"label": "بني", "value": "بني", "emoji": "🤎"},
        {"label": "ذهبي", "value": "ذهبي", "emoji": "🥇"},
    ],
    "ماب السرقة": [
        {"label": "أزرق فاتح", "value": "أزرق فاتح", "emoji": "🩵"},
        {"label": "أزرق غامق", "value": "أزرق غامق", "emoji": "💙"},
        {"label": "سماوي", "value": "سماوي", "emoji": "🌊"},
        {"label": "كحلي", "value": "كحلي", "emoji": "🌌"},
        {"label": "وردي", "value": "وردي", "emoji": "🩷"},
        {"label": "بنفسجي", "value": "بنفسجي", "emoji": "💜"},
        {"label": "أحمر", "value": "أحمر", "emoji": "❤️"},
        {"label": "برتقالي", "value": "برتقالي", "emoji": "🧡"},
        {"label": "أصفر", "value": "أصفر", "emoji": "💛"},
        {"label": "أخضر", "value": "أخضر", "emoji": "💚"},
        {"label": "نعناعي", "value": "نعناعي", "emoji": "🌿"},
        {"label": "فيروزي", "value": "فيروزي", "emoji": "💎"},
        {"label": "أبيض", "value": "أبيض", "emoji": "🤍"},
        {"label": "أسود", "value": "أسود", "emoji": "🖤"},
        {"label": "رمادي", "value": "رمادي", "emoji": "🩶"},
        {"label": "بني", "value": "بني", "emoji": "🤎"},
        {"label": "ذهبي", "value": "ذهبي", "emoji": "🥇"},
    ],
}

DEFAULT_ALIASES = {
    "ban": "حظر, باند",
    "unban": "فك_حظر, فك_باند",
    "kick": "طرد, ابعاد",
    "timeout": "تايم_اوت, اسكات",
    "untimeout": "فك_تايم_اوت, فك_اسكات",
    "warn": "تحذير, انذار",
    "warnings": "تحذيرات, انذارات",
    "clearwarnings": "مسح_تحذيرات",
    "clear": "مسح, كلير",
    "lock": "قفل, لوك",
    "unlock": "فتح, انلوك",
    "slowmode": "بطيء, سلومود",
    "role": "رتبة, رول",
    "nick": "اسم, نك",
    "say": "قل, اكتب",
    "embed": "امبد",
    "giveaway": "قيف_اواي, قيفاواي",
    "reroll": "اعادة_سحب, ريرول",
    "gend": "انهاء_قيف",
    "rank": "مستواي, رانك",
    "voice": "فويس, صوتي",
    "move": "نقل, سحب",
    "moveme": "انقلني, اسحبني",
    "vkick": "طرد_صوتي, فصل",
    "mute": "ميوت, اسكات_كتابي",
    "unmute": "فك_ميوت",
    "vmute": "اسكات_صوتي",
    "vunmute": "فك_اسكات_صوتي",
    "prison": "سجن",
    "unprison": "فك_سجن",
    "temprole": "رتبة_مؤقتة",
    "temproles": "رتب_مؤقتة",
    "remtemprole": "ازالة_مؤقتة",
    "modlist": "قائمة_العقوبات",
    "rar": "ازالة_الرتب",
    "backup": "نسخة_احتياطية",
    "restore": "استرجاع_نسخة",
    "roulette": "روليت",
    "ttt": "اكس_او, xo",
    "mafia": "مافيا",
    "hideandseek": "غميضة",
}

ALL_MANAGED_COMMANDS = [
    "ban", "unban", "kick", "clear", "timeout", "untimeout",
    "move", "moveme", "vkick", "setnickname", "role",
    "mute_text", "unmute_text", "prison", "unprison",
    "mute_voice", "unmute_voice", "lock", "unlock",
    "warn_add", "warn_remove", "warn_list",
    "temprole_add", "temprole_list", "temprole_remove",
    "slowmode", "modlist", "rar",
]

DEFAULT_PANEL_ITEM = {
    "id": "main",
    "name": "البنل الرئيسي",
    "title": "🎫 نظام التذاكر المتكامل",
    "description": "اختر الخدمة المطلوبة من القائمة بالأسفل لفتح تذكرة جديدة وتعبئة البيانات.",
    "color": "#6A0DAD",
    "image_url": "",
    "style": "dropdown",  # dropdown or buttons
    "max_per_user": 3,
    "transcript_channel_id": 0,
    "allow_claim": True,
    "allow_close": True,
    "categories": ["وسيط", "تطوير", "ألوان", "دعم"],
    "role_ids": {"وسيط": 0, "تطوير": 0, "ألوان": 0, "دعم": 0},
    "category_ids": {"وسيط": 0, "تطوير": 0, "ألوان": 0, "دعم": 0},
    "counter": 0,
    "sent_channel_id": 0,
    "sent_message_id": 0,
}

DEFAULT_CONFIG = {
    "prefix": "!",
    "mod_log_channel_id": 0,
    "mod_log_color": "#8A43F9",
    "moderation_enabled": True,
    "vouches_channel_id": 0,
    "level_channel_id": 0,
    "create_vc_id": 0,
    "panel": {
        "title": DEFAULT_PANEL_ITEM["title"],
        "description": DEFAULT_PANEL_ITEM["description"],
        "color": DEFAULT_PANEL_ITEM["color"],
    },
    "ticket_panels": [copy.deepcopy(DEFAULT_PANEL_ITEM)],
    "modals": DEFAULT_MODALS,
    "role_ids": {"وسيط": 0, "تطوير": 0, "ألوان": 0, "دعم": 0},
    "category_ids": {"وسيط": 0, "تطوير": 0, "ألوان": 0, "دعم": 0},
    "map_colors": DEFAULT_MAP_COLORS,
    "welcome": {
        "enabled": True,
        "channel_id": 0,
        "auto_role_id": 0,
        "message": "أهلاً بك {user} في **{server}**! نحن الآن `{count}` أعضاء 🎉",
    },
    "levels": {
        "text_xp": 5,
        "voice_xp_per_min": 5,
        "level_up_msg": "🎉 مبروك {user}، وصلت إلى المستوى **{level}** في **{server}**!",
    },
    "level_roles": {},
    "custom_aliases": DEFAULT_ALIASES,
    "auto_replies": {},
    "disabled_commands": [],
    "security": {
        "anti_nuke_enabled": True,
        "anti_nuke_action": "ban",
        "channel_limit": 3,
        "role_limit": 3,
        "ban_limit": 3,
        "window_seconds": 10,
        "anti_raid_enabled": True,
        "join_limit": 6,
        "anti_link_enabled": False,
        "anti_invite_enabled": False,
        "anti_spam_enabled": False,
        "anti_repeat_enabled": False,
        "anti_badwords_enabled": False,
        "badwords_list": [],
        "anti_mass_mention_enabled": False,
        "anti_mass_emoji_enabled": False,
        "anti_mass_lines_enabled": False,
        "anti_headers_enabled": False,
        "ignored_automod_channels": [],
        "whitelist_ids": [],
    },
    "reports": {
        "enabled": True,
        "allow_users": True,
        "allow_messages": True,
        "channel_id": 0,
        "status_channel_id": 0,
        "mention_role_ids": [],
        "cooldown_enabled": True,
        "cooldown_minutes": 5,
        "accept_role_id": 0,
        "reject_role_id": 0,
        "anonymous_reporter": False,
        "require_reject_reason": True,
        "staff_role_ids": [],
        "blocked_role_ids": [],
    },
    "reaction_roles": [],
    "automations": [],
    "applications": [],
}

mongo_client = None
db = None
configs_col = None
levels_col = None
warns_col = None
temproles_col = None
backups_col = None
custom_embeds_col = None
counters_col = None
reports_col = None

if MONGO_URI:
    try:
        mongo_client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)
        mongo_client.admin.command("ping")
        db = mongo_client["t31_bot_db"]
        configs_col = db["guild_configs"]
        levels_col = db["user_levels"]
        warns_col = db["user_warnings"]
        temproles_col = db["temp_roles"]
        backups_col = db["server_backups"]
        custom_embeds_col = db["custom_embeds"]
        counters_col = db["ticket_counters"]
        reports_col = db["reports_log"]
        print("Connected to MongoDB Atlas successfully.")
    except Exception as e:
        print(f"MongoDB connection error: {e}")
        mongo_client = None

memory_configs = {}
user_levels = {}
active_temp_vcs = {}
voice_timers = {}
trade_confirmations = {}
ticket_trade_parties = {}
action_tracker = defaultdict(lambda: defaultdict(deque))
join_tracker = defaultdict(deque)
message_history = defaultdict(lambda: defaultdict(deque))
active_giveaways = {}
report_cooldowns = {}
active_games = {}


def deep_copy_default():
    return copy.deepcopy(DEFAULT_CONFIG)


def _merge_dict(base: dict, override: dict) -> dict:
    out = copy.deepcopy(base)
    if not isinstance(override, dict):
        return out
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge_dict(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def get_guild_config(guild_id: int) -> dict:
    gid = str(guild_id)
    doc = None
    if configs_col is not None:
        try:
            doc = configs_col.find_one({"_id": gid})
        except Exception as e:
            print(f"get_guild_config error: {e}")
    if doc:
        raw = {k: v for k, v in doc.items() if k != "_id"}
        merged = _merge_dict(DEFAULT_CONFIG, raw)
        if not merged.get("ticket_panels"):
            p = copy.deepcopy(DEFAULT_PANEL_ITEM)
            p["title"] = merged["panel"].get("title", p["title"])
            p["description"] = merged["panel"].get("description", p["description"])
            p["color"] = merged["panel"].get("color", p["color"])
            p["role_ids"] = copy.deepcopy(merged.get("role_ids", p["role_ids"]))
            p["category_ids"] = copy.deepcopy(merged.get("category_ids", p["category_ids"]))
            merged["ticket_panels"] = [p]
        memory_configs[gid] = merged
        return copy.deepcopy(merged)
    if gid not in memory_configs:
        memory_configs[gid] = deep_copy_default()
    return copy.deepcopy(memory_configs[gid])


def save_guild_config(guild_id: int, new_config: dict):
    gid = str(guild_id)
    merged = _merge_dict(DEFAULT_CONFIG, new_config)
    if merged.get("ticket_panels"):
        first_p = merged["ticket_panels"][0]
        merged["panel"] = {
            "title": first_p.get("title", DEFAULT_CONFIG["panel"]["title"]),
            "description": first_p.get("description", DEFAULT_CONFIG["panel"]["description"]),
            "color": first_p.get("color", DEFAULT_CONFIG["panel"]["color"]),
        }
        merged["role_ids"] = _merge_dict(DEFAULT_CONFIG["role_ids"], first_p.get("role_ids", {}))
        merged["category_ids"] = _merge_dict(DEFAULT_CONFIG["category_ids"], first_p.get("category_ids", {}))
    memory_configs[gid] = copy.deepcopy(merged)
    if configs_col is not None:
        try:
            payload = copy.deepcopy(merged)
            payload["_id"] = gid
            configs_col.replace_one({"_id": gid}, payload, upsert=True)
        except Exception as e:
            print(f"save_guild_config error: {e}")


def get_next_ticket_number(guild_id: int, section_name: str, panel_id: str = "main") -> int:
    if counters_col is not None:
        try:
            doc = counters_col.find_one_and_update(
                {"_id": f"{guild_id}_{panel_id}_{section_name}"},
                {"$inc": {"seq": 1}},
                upsert=True,
                return_document=ReturnDocument.AFTER,
            )
            return int(doc.get("seq", 1))
        except Exception:
            pass
    cfg = get_guild_config(guild_id)
    for p in cfg.get("ticket_panels", []):
        if p.get("id") == panel_id:
            p["counter"] = int(p.get("counter", 0)) + 1
            save_guild_config(guild_id, cfg)
            return p["counter"]
    return random.randint(1, 999)


def get_user_level_data(guild_id: int, user_id: int) -> dict:
    key = f"{guild_id}_{user_id}"
    if levels_col is not None:
        try:
            doc = levels_col.find_one({"_id": key})
            if doc:
                data = {"xp": int(doc.get("xp", 0)), "level": int(doc.get("level", 1))}
                user_levels[key] = data
                return dict(data)
        except Exception:
            pass
    if key not in user_levels:
        user_levels[key] = {"xp": 0, "level": 1}
    return dict(user_levels[key])


def save_user_level_data(guild_id: int, user_id: int, xp: int, level: int):
    key = f"{guild_id}_{user_id}"
    user_levels[key] = {"xp": xp, "level": level}
    if levels_col is not None:
        try:
            levels_col.update_one(
                {"_id": key},
                {"$set": {"guild_id": str(guild_id), "user_id": str(user_id), "xp": xp, "level": level}},
                upsert=True,
            )
        except Exception:
            pass


def get_dynamic_prefix(bot_instance, message: discord.Message):
    if not message.guild:
        return "!"
    return get_guild_config(message.guild.id).get("prefix", "!") or "!"


def parse_duration(dur_str: str):
    if not dur_str:
        return None
    s = dur_str.strip().lower()
    if s.isdigit():
        return int(s)
    m = re.match(r"^(\d+)\s*([smhdw])$", s)
    if not m:
        return None
    val = int(m.group(1))
    unit = m.group(2)
    mult = {"s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800}
    return val * mult[unit]


def parse_hex_color(hex_str: str, default=0x6A0DAD) -> discord.Color:
    try:
        cleaned = str(hex_str).strip().lstrip("#")
        return discord.Color(int(cleaned, 16))
    except Exception:
        return discord.Color(default)


def is_command_enabled(guild_id: int, cmd_key: str) -> bool:
    cfg = get_guild_config(guild_id)
    if cmd_key in (cfg.get("disabled_commands") or []):
        return False
    return True


def format_placeholders(template: str, member: discord.Member, guild: discord.Guild, extra: dict = None) -> str:
    txt = str(template or "")
    replacements = {
        "{user}": member.mention if member else "",
        "[user]": member.mention if member else "",
        "{username}": member.name if member else "",
        "[userName]": member.name if member else "",
        "[globalName]": (member.global_name or member.name) if member else "",
        "[displayName]": member.display_name if member else "",
        "[userId]": str(member.id) if member else "",
        "{server}": guild.name if guild else "",
        "{count}": str(guild.member_count) if guild else "0",
    }
    if extra:
        for k, v in extra.items():
            replacements[str(k)] = str(v)
    for k, v in replacements.items():
        txt = txt.replace(k, v)
    return txt


intents = discord.Intents.default()
intents.message_content = True
intents.members = True
intents.voice_states = True
intents.reactions = True
bot = commands.Bot(command_prefix=get_dynamic_prefix, intents=intents, help_command=None)
async def send_mod_log(guild: discord.Guild, title: str, description: str, color=None):
    cfg = get_guild_config(guild.id)
    if not cfg.get("moderation_enabled", True):
        return
    log_id = int(cfg.get("mod_log_channel_id") or 0)
    if not log_id:
        return
    ch = guild.get_channel(log_id)
    if isinstance(ch, discord.TextChannel):
        c = color if color is not None else parse_hex_color(cfg.get("mod_log_color", "#8A43F9"), 0x8A43F9)
        embed = discord.Embed(title=title, description=description, color=c, timestamp=discord.utils.utcnow())
        try:
            await ch.send(embed=embed)
        except Exception:
            pass


def is_whitelisted(guild: discord.Guild, user_id: int) -> bool:
    if guild.owner_id == user_id:
        return True
    if bot.user and bot.user.id == user_id:
        return True
    wl = get_guild_config(guild.id).get("security", {}).get("whitelist_ids", [])
    return str(user_id) in [str(x) for x in wl]


async def punish_actor(guild: discord.Guild, user_id: int, reason: str, action_mode: str = "ban"):
    if is_whitelisted(guild, user_id):
        return
    member = guild.get_member(user_id)
    if not member:
        try:
            member = await guild.fetch_member(user_id)
        except Exception:
            member = None
    if member and member.bot:
        return
    try:
        if action_mode == "kick" and member:
            await member.kick(reason=reason)
        elif action_mode == "strip_roles" and member:
            removable = [r for r in member.roles if r != guild.default_role and r.is_assignable()]
            if removable:
                await member.remove_roles(*removable, reason=reason)
        else:
            await guild.ban(discord.Object(id=user_id), reason=reason)
        await send_mod_log(
            guild,
            "🛡️ تدخل نظام الحماية (Anti-Nuke)",
            f"**المستخدم:** <@{user_id}> (`{user_id}`)\n**الإجراء:** `{action_mode}`\n**السبب:** {reason}",
            discord.Color.red(),
        )
    except Exception as e:
        print(f"Anti-Nuke failed: {e}")


async def record_and_check_abuse(guild: discord.Guild, actor_id: int, action_key: str, limit: int, window: int, action_mode: str, label: str):
    if is_whitelisted(guild, actor_id):
        return
    now = time.time()
    q = action_tracker[guild.id][(actor_id, action_key)]
    q.append(now)
    while q and now - q[0] > window:
        q.popleft()
    if len(q) >= limit:
        q.clear()
        await punish_actor(guild, actor_id, f"Anti-Nuke: {label}", action_mode)


async def fetch_recent_audit_actor(guild: discord.Guild, audit_action: discord.AuditLogAction):
    try:
        async for entry in guild.audit_logs(limit=1, action=audit_action):
            if entry.user and (time.time() - entry.created_at.timestamp()) < 8:
                return entry.user.id
    except Exception:
        pass
    return None


async def run_automations(guild: discord.Guild, event_type: str, member: discord.Member = None, channel: discord.abc.GuildChannel = None, message: discord.Message = None):
    cfg = get_guild_config(guild.id)
    for rule in (cfg.get("automations") or []):
        if not rule.get("enabled", True):
            continue
        if rule.get("event") != event_type:
            continue
        cond_channels = [int(x) for x in (rule.get("channel_ids") or []) if str(x).isdigit()]
        target_ch = channel or (message.channel if message else None)
        if cond_channels and target_ch and target_ch.id not in cond_channels:
            continue
        if event_type == "message_contains":
            kw = (rule.get("keyword") or "").strip().lower()
            if not kw or not message or kw not in message.content.lower():
                continue
        action = rule.get("action", "send_message")
        out_ch_id = int(rule.get("output_channel_id") or (target_ch.id if target_ch else 0))
        out_ch = guild.get_channel(out_ch_id) if out_ch_id else target_ch
        text = format_placeholders(rule.get("text", ""), member or (message.author if message else None), guild)
        if action == "send_message" and isinstance(out_ch, discord.TextChannel) and text:
            try:
                await out_ch.send(text)
            except Exception:
                pass
        elif action == "send_embed" and isinstance(out_ch, discord.TextChannel):
            emb = discord.Embed(
                title=format_placeholders(rule.get("embed_title", "إشعار آلي"), member, guild),
                description=text or "تم تنفيذ الإجراء الآلي.",
                color=parse_hex_color(rule.get("embed_color", "#8A43F9")),
            )
            try:
                await out_ch.send(embed=emb)
            except Exception:
                pass
        elif action == "add_role" and member:
            rid = int(rule.get("role_id") or 0)
            role = guild.get_role(rid) if rid else None
            if role:
                try:
                    await member.add_roles(role, reason="Automation rule")
                except Exception:
                    pass
        elif action == "delete_message" and message:
            try:
                await message.delete()
            except Exception:
                pass


@bot.event
async def on_command_error(ctx: commands.Context, error):
    if isinstance(error, commands.MissingPermissions):
        await ctx.send("❌ ليس لديك الصلاحيات الكافية لتنفيذ هذا الأمر.")
    elif isinstance(error, commands.BotMissingPermissions):
        await ctx.send("❌ تنقصني صلاحيات في السيرفر لتنفيذ هذا الأمر.")
    elif isinstance(error, commands.MissingRequiredArgument):
        await ctx.send("⚠️ بيانات الأمر ناقصة. تأكد من كتابة الأمر بالشكل الصحيح.")
    elif isinstance(error, commands.BadArgument):
        await ctx.send("⚠️ تأكد من كتابة العضو أو الرقم أو المدة بشكل صحيح.")
    elif isinstance(error, commands.CommandNotFound):
        pass
    else:
        print(f"Command error: {error}")


# ---------- نظام البلاغات (Reports System) ----------
class RejectReportModal(Modal, title="سبب رفض البلاغ"):
    def __init__(self, report_id: str, reporter_id: int, target_text: str, reason_text: str, status_ch_id: int, reject_role_id: int):
        super().__init__()
        self.report_id = report_id
        self.reporter_id = reporter_id
        self.target_text = target_text
        self.reason_text = reason_text
        self.status_ch_id = status_ch_id
        self.reject_role_id = reject_role_id
        self.reject_reason = TextInput(label="اكتب سبب الرفض", style=TextStyle.paragraph, required=True, max_length=300)
        self.add_item(self.reject_reason)

    async def on_submit(self, interaction: discord.Interaction):
        guild = interaction.guild
        if self.reject_role_id:
            mem = guild.get_member(self.reporter_id)
            rr = guild.get_role(int(self.reject_role_id))
            if mem and rr:
                try:
                    await mem.add_roles(rr, reason="Report rejected")
                except Exception:
                    pass
        if interaction.message and interaction.message.embeds:
            emb = interaction.message.embeds[0]
            emb.color = discord.Color.red()
            emb.add_field(name="❌ الحالة", value=f"مرفوض بواسطة {interaction.user.mention}\n**السبب:** {self.reject_reason.value}", inline=False)
            await interaction.message.edit(embed=emb, view=None)
        if self.status_ch_id:
            sch = guild.get_channel(int(self.status_ch_id))
            if isinstance(sch, discord.TextChannel):
                await sch.send(embed=discord.Embed(
                    title="❌ تم رفض بلاغ",
                    description=f"**المُبلّغ عليه:** {self.target_text}\n**السبب الأصلي:** {self.reason_text}\n**سبب الرفض:** {self.reject_reason.value}\n**بواسطة:** {interaction.user.mention}",
                    color=discord.Color.red(),
                ))
        await interaction.response.send_message("✅ تم رفض البلاغ وتحديث الحالة.", ephemeral=True)


class ReportActionView(View):
    def __init__(self, report_id: str, reporter_id: int, target_text: str, reason_text: str):
        super().__init__(timeout=None)
        self.report_id = report_id
        self.reporter_id = reporter_id
        self.target_text = target_text
        self.reason_text = reason_text

    def _can_review(self, interaction: discord.Interaction) -> bool:
        if interaction.user.guild_permissions.moderate_members or interaction.user.guild_permissions.administrator:
            return True
        cfg = get_guild_config(interaction.guild.id).get("reports", {})
        staff_ids = [int(x) for x in (cfg.get("staff_role_ids") or []) if str(x).isdigit()]
        return any(r.id in staff_ids for r in interaction.user.roles)

    @discord.ui.button(label="Accept", style=discord.ButtonStyle.green, custom_id="rep_accept")
    async def accept_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not self._can_review(interaction):
            return await interaction.response.send_message("❌ ليس لديك صلاحية مراجعة البلاغات.", ephemeral=True)
        cfg = get_guild_config(interaction.guild.id).get("reports", {})
        acc_role_id = int(cfg.get("accept_role_id") or 0)
        if acc_role_id:
            mem = interaction.guild.get_member(self.reporter_id)
            ar = interaction.guild.get_role(acc_role_id)
            if mem and ar:
                try:
                    await mem.add_roles(ar, reason="Report accepted")
                except Exception:
                    pass
        if interaction.message and interaction.message.embeds:
            emb = interaction.message.embeds[0]
            emb.color = discord.Color.green()
            emb.add_field(name="✅ الحالة", value=f"مقبول بواسطة {interaction.user.mention}", inline=False)
            await interaction.message.edit(embed=emb, view=None)
        status_ch_id = int(cfg.get("status_channel_id") or 0)
        if status_ch_id:
            sch = interaction.guild.get_channel(status_ch_id)
            if isinstance(sch, discord.TextChannel):
                await sch.send(embed=discord.Embed(
                    title="✅ تم قبول بلاغ",
                    description=f"**المُبلّغ عليه:** {self.target_text}\n**السبب:** {self.reason_text}\n**بواسطة:** {interaction.user.mention}",
                    color=discord.Color.green(),
                ))
        await interaction.response.send_message("✅ تم قبول البلاغ.", ephemeral=True)

    @discord.ui.button(label="Reject", style=discord.ButtonStyle.red, custom_id="rep_reject")
    async def reject_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not self._can_review(interaction):
            return await interaction.response.send_message("❌ ليس لديك صلاحية مراجعة البلاغات.", ephemeral=True)
        cfg = get_guild_config(interaction.guild.id).get("reports", {})
        status_ch_id = int(cfg.get("status_channel_id") or 0)
        reject_role_id = int(cfg.get("reject_role_id") or 0)
        if cfg.get("require_reject_reason", True):
            await interaction.response.send_modal(RejectReportModal(self.report_id, self.reporter_id, self.target_text, self.reason_text, status_ch_id, reject_role_id))
        else:
            if reject_role_id:
                mem = interaction.guild.get_member(self.reporter_id)
                rr = interaction.guild.get_role(reject_role_id)
                if mem and rr:
                    try:
                        await mem.add_roles(rr, reason="Report rejected")
                    except Exception:
                        pass
            if interaction.message and interaction.message.embeds:
                emb = interaction.message.embeds[0]
                emb.color = discord.Color.red()
                emb.add_field(name="❌ الحالة", value=f"مرفوض بواسطة {interaction.user.mention}", inline=False)
                await interaction.message.edit(embed=emb, view=None)
            await interaction.response.send_message("✅ تم رفض البلاغ.", ephemeral=True)

    @discord.ui.button(label="Ignore", style=discord.ButtonStyle.secondary, custom_id="rep_ignore")
    async def ignore_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not self._can_review(interaction):
            return await interaction.response.send_message("❌ ليس لديك صلاحية مراجعة البلاغات.", ephemeral=True)
        if interaction.message:
            await interaction.message.edit(view=None)
        await interaction.response.send_message("🔕 تم تجاهل البلاغ.", ephemeral=True)


async def submit_report(interaction: discord.Interaction, target_label: str, reason: str, extra_info: str = ""):
    guild = interaction.guild
    rep_cfg = get_guild_config(guild.id).get("reports", {})
    if not rep_cfg.get("enabled", True):
        return await interaction.response.send_message("❌ نظام البلاغات معطّل حالياً.", ephemeral=True)

    blocked_ids = [int(x) for x in (rep_cfg.get("blocked_role_ids") or []) if str(x).isdigit()]
    if any(r.id in blocked_ids for r in interaction.user.roles):
        return await interaction.response.send_message("🚫 غير مسموح لك بإرسال بلاغات.", ephemeral=True)

    if rep_cfg.get("cooldown_enabled", True):
        cd_mins = int(rep_cfg.get("cooldown_minutes") or 5)
        key = f"{guild.id}_{interaction.user.id}"
        last_t = report_cooldowns.get(key, 0)
        rem = (last_t + cd_mins * 60) - time.time()
        if rem > 0:
            return await interaction.response.send_message(f"⏳ يرجى الانتظار `{int(rem // 60) + 1}` دقيقة قبل إرسال بلاغ آخر.", ephemeral=True)
        report_cooldowns[key] = time.time()

    ch_id = int(rep_cfg.get("channel_id") or 0)
    ch = guild.get_channel(ch_id) if ch_id else None
    if not isinstance(ch, discord.TextChannel):
        return await interaction.response.send_message("⚠️ لم يتم تحديد روم البلاغات في الداش بورد.", ephemeral=True)

    rep_id = f"{guild.id}_{int(time.time())}_{random.randint(100,999)}"
    reporter_display = "مخفي (Anonymous)" if rep_cfg.get("anonymous_reporter", False) else f"{interaction.user.mention} (`{interaction.user.id}`)"
    mentions = " ".join(f"<@&{int(rid)}>" for rid in (rep_cfg.get("mention_role_ids") or []) if str(rid).isdigit())

    embed = discord.Embed(title="🚨 بلاغ جديد", color=discord.Color.orange(), timestamp=discord.utils.utcnow())
    embed.add_field(name="المُبلِّغ", value=reporter_display, inline=False)
    embed.add_field(name="المُبلَّغ عليه", value=target_label, inline=False)
    embed.add_field(name="السبب", value=reason, inline=False)
    if extra_info:
        embed.add_field(name="تفاصيل إضافية", value=extra_info[:1000], inline=False)

    view = ReportActionView(rep_id, interaction.user.id, target_label, reason)
    await ch.send(content=mentions or None, embed=embed, view=view)
    if reports_col is not None:
        try:
            reports_col.insert_one({"_id": rep_id, "guild_id": str(guild.id), "reporter_id": str(interaction.user.id), "target": target_label, "reason": reason, "ts": int(time.time())})
        except Exception:
            pass
    await interaction.response.send_message("✅ تم إرسال بلاغك إلى الإدارة بنجاح.", ephemeral=True)


class ReportCommandModal(Modal, title="تقديم بلاغ"):
    def __init__(self, target_str: str):
        super().__init__()
        self.target_str = target_str
        self.reason_input = TextInput(label="سبب البلاغ", style=TextStyle.paragraph, required=True, max_length=500)
        self.add_item(self.reason_input)

    async def on_submit(self, interaction: discord.Interaction):
        await submit_report(interaction, self.target_str, self.reason_input.value)


@bot.tree.command(name="report", description="الإبلاغ عن عضو أو مخالفة")
@discord.app_commands.describe(member="العضو المراد الإبلاغ عنه (اختياري)", reason="سبب البلاغ (اختياري)")
async def slash_report(interaction: discord.Interaction, member: discord.Member = None, reason: str = None):
    rep_cfg = get_guild_config(interaction.guild.id).get("reports", {})
    if member and not rep_cfg.get("allow_users", True):
        return await interaction.response.send_message("❌ الإبلاغ عن الأعضاء معطّل.", ephemeral=True)
    target_txt = f"{member.mention} (`{member.id}`)" if member else f"مخالفة في {interaction.channel.mention}"
    if reason:
        await submit_report(interaction, target_txt, reason)
    else:
        await interaction.response.send_modal(ReportCommandModal(target_txt))


@bot.tree.context_menu(name="Report Message")
async def ctx_report_message(interaction: discord.Interaction, message: discord.Message):
    rep_cfg = get_guild_config(interaction.guild.id).get("reports", {})
    if not rep_cfg.get("allow_messages", True):
        return await interaction.response.send_message("❌ الإبلاغ عن الرسائل معطّل.", ephemeral=True)
    target_txt = f"رسالة من {message.author.mention} في {message.channel.mention}"
    extra = f"**الرسالة:** {message.content[:500] or '[مرفق/إمبد]'}\n**رابط الرسالة:** {message.jump_url}"
    await submit_report(interaction, target_txt, "بلاغ على رسالة", extra)


# ---------- التقديمات (Applications) ----------
class ApplicationFormModal(Modal):
    def __init__(self, app_cfg: dict):
        super().__init__(title=str(app_cfg.get("name", "تقديم"))[:45])
        self.app_cfg = app_cfg
        self.inputs = []
        for q in (app_cfg.get("questions") or [])[:5]:
            ti = TextInput(label=str(q)[:45], style=TextStyle.paragraph, required=True, max_length=400)
            self.inputs.append(ti)
            self.add_item(ti)

    async def on_submit(self, interaction: discord.Interaction):
        guild = interaction.guild
        out_id = int(self.app_cfg.get("channel_id") or 0)
        ch = guild.get_channel(out_id) if out_id else None
        if not isinstance(ch, discord.TextChannel):
            return await interaction.response.send_message("⚠️ لم يتم تحديد روم استقبال التقديمات.", ephemeral=True)
        emb = discord.Embed(
            title=f"📝 تقديم جديد: {self.app_cfg.get('name', 'تقديم')}",
            color=discord.Color.blurple(),
            timestamp=discord.utils.utcnow(),
        )
        emb.set_author(name=str(interaction.user), icon_url=interaction.user.display_avatar.url)
        emb.add_field(name="المتقدِّم", value=f"{interaction.user.mention} (`{interaction.user.id}`)", inline=False)
        for ti in self.inputs:
            emb.add_field(name=ti.label, value=ti.value, inline=False)
        await ch.send(embed=emb)
        await interaction.response.send_message("✅ تم إرسال تقديمك بنجاح!", ephemeral=True)


class ApplyButtonView(View):
    def __init__(self, app_id: str):
        super().__init__(timeout=None)
        self.app_id = app_id

    @discord.ui.button(label="📝 تقديم الآن", style=discord.ButtonStyle.primary, custom_id="t31_apply_btn")
    async def apply_click(self, interaction: discord.Interaction, button: discord.ui.Button):
        cfg = get_guild_config(interaction.guild.id)
        found = next((a for a in (cfg.get("applications") or []) if str(a.get("id")) == str(self.app_id)), None)
        if not found:
            return await interaction.response.send_message("❌ نموذج التقديم غير موجود.", ephemeral=True)
        await interaction.response.send_modal(ApplicationFormModal(found))


@bot.tree.command(name="apply_panel", description="إرسال بنل تقديم مخصص من الداش بورد")
@discord.app_commands.describe(app_name="اسم التقديم كما هو في الداش بورد")
async def slash_apply_panel(interaction: discord.Interaction, app_name: str):
    if not interaction.user.guild_permissions.administrator:
        return await interaction.response.send_message("❌ للإدارة فقط.", ephemeral=True)
    cfg = get_guild_config(interaction.guild.id)
    found = next((a for a in (cfg.get("applications") or []) if a.get("name", "").strip().lower() == app_name.strip().lower()), None)
    if not found:
        return await interaction.response.send_message("❌ لم يتم العثور على تقديم بهذا الاسم.", ephemeral=True)
    emb = discord.Embed(
        title=f"📋 {found.get('name')}",
        description=found.get("description") or "اضغط على الزر بالأسفل لتعبئة نموذج التقديم.",
        color=discord.Color.purple(),
    )
    await interaction.channel.send(embed=emb, view=ApplyButtonView(str(found.get("id"))))
    await interaction.response.send_message("✅ تم إرسال بنل التقديم.", ephemeral=True)


# ---------- التذاكر متعددة البنلات (Multi-Panel Tickets) ----------
class RenameVcModal(Modal, title="تغيير اسم الروم الصوتي"):
    def __init__(self, vc_channel):
        super().__init__()
        self.vc_channel = vc_channel

    new_name = TextInput(label="اسم الروم الجديد", style=TextStyle.short, placeholder="اكتب الاسم هنا...", required=True, max_length=50)

    async def on_submit(self, interaction: discord.Interaction):
        await self.vc_channel.edit(name=self.new_name.value)
        await interaction.response.send_message(f"✏️ تم تغيير اسم الروم إلى: `{self.new_name.value}`", ephemeral=True)


class LimitVcModal(Modal, title="تحديد عدد الأعضاء في الروم"):
    def __init__(self, vc_channel):
        super().__init__()
        self.vc_channel = vc_channel

    user_limit = TextInput(label="العدد الأقصى (من 0 إلى 99)", style=TextStyle.short, placeholder="اكتب رقماً...", required=True, max_length=2)

    async def on_submit(self, interaction: discord.Interaction):
        try:
            limit = int(self.user_limit.value)
            if 0 <= limit <= 99:
                await self.vc_channel.edit(user_limit=limit)
                await interaction.response.send_message(f"🔢 تم تحديث حد الأعضاء إلى: `{limit}`", ephemeral=True)
            else:
                await interaction.response.send_message("❌ الرجاء إدخال رقم صحيح بين 0 و 99.", ephemeral=True)
        except ValueError:
            await interaction.response.send_message("❌ الرجاء إدخال أرقام صحيحة فقط.", ephemeral=True)


class VoiceControlView(View):
    def __init__(self):
        super().__init__(timeout=None)

    def check_owner(self, interaction: discord.Interaction):
        if not interaction.user.voice or not interaction.user.voice.channel:
            return None
        vc = interaction.user.voice.channel
        if active_temp_vcs.get(vc.id) == interaction.user.id or interaction.user.guild_permissions.manage_channels:
            return vc
        return None

    @discord.ui.button(label="قفل الروم", style=discord.ButtonStyle.grey, emoji="🔒", custom_id="v_lock", row=0)
    async def lock_vc(self, interaction: discord.Interaction, button: discord.ui.Button):
        vc = self.check_owner(interaction)
        if not vc:
            return await interaction.response.send_message("❌ يجب أن تكون مالك الروم الصوتي الحالي لكي تحكمه!", ephemeral=True)
        await vc.set_permissions(interaction.guild.default_role, connect=False)
        await interaction.response.send_message("🔒 تم قفل الروم بنجاح.", ephemeral=True)

    @discord.ui.button(label="فتح الروم", style=discord.ButtonStyle.grey, emoji="🔓", custom_id="v_unlock", row=0)
    async def unlock_vc(self, interaction: discord.Interaction, button: discord.ui.Button):
        vc = self.check_owner(interaction)
        if not vc:
            return await interaction.response.send_message("❌ يجب أن تكون مالك الروم الصوتي الحالي لكي تحكمه!", ephemeral=True)
        await vc.set_permissions(interaction.guild.default_role, connect=True)
        await interaction.response.send_message("🔓 تم فتح الروم بنجاح.", ephemeral=True)

    @discord.ui.button(label="إخفاء الروم", style=discord.ButtonStyle.grey, emoji="🐵", custom_id="v_hide", row=0)
    async def hide_vc(self, interaction: discord.Interaction, button: discord.ui.Button):
        vc = self.check_owner(interaction)
        if not vc:
            return await interaction.response.send_message("❌ يجب أن تكون مالك الروم الصوتي الحالي لكي تحكمه!", ephemeral=True)
        await vc.set_permissions(interaction.guild.default_role, view_channel=False)
        await interaction.response.send_message("🐵 تم إخفاء الروم عن الجميع.", ephemeral=True)

    @discord.ui.button(label="إظهار الروم", style=discord.ButtonStyle.grey, emoji="👁️", custom_id="v_show", row=0)
    async def show_vc(self, interaction: discord.Interaction, button: discord.ui.Button):
        vc = self.check_owner(interaction)
        if not vc:
            return await interaction.response.send_message("❌ يجب أن تكون مالك الروم الصوتي الحالي لكي تحكمه!", ephemeral=True)
        await vc.set_permissions(interaction.guild.default_role, view_channel=True)
        await interaction.response.send_message("👁️ تم إظهار الروم.", ephemeral=True)

    @discord.ui.button(label="حظر عضو", style=discord.ButtonStyle.grey, emoji="🔴", custom_id="v_ban", row=1)
    async def ban_member(self, interaction: discord.Interaction, button: discord.ui.Button):
        vc = self.check_owner(interaction)
        if not vc:
            return await interaction.response.send_message("❌ يجب أن تكون مالك الروم!", ephemeral=True)
        await interaction.response.send_message("🔴 لحظر عضو، اسحب صلاحية الاتصال عنه من إعدادات الروم مباشرة.", ephemeral=True)

    @discord.ui.button(label="فك الحظر", style=discord.ButtonStyle.grey, emoji="✅", custom_id="v_unban", row=1)
    async def unban_member(self, interaction: discord.Interaction, button: discord.ui.Button):
        vc = self.check_owner(interaction)
        if not vc:
            return await interaction.response.send_message("❌ يجب أن تكون مالك الروم!", ephemeral=True)
        await interaction.response.send_message("✅ تم السماح للأعضاء المحظورين بالدخول.", ephemeral=True)

    @discord.ui.button(label="طرد بدون فصل", style=discord.ButtonStyle.grey, emoji="👢", custom_id="v_kick", row=1)
    async def kick_member(self, interaction: discord.Interaction, button: discord.ui.Button):
        vc = self.check_owner(interaction)
        if not vc:
            return await interaction.response.send_message("❌ يجب أن تكون مالك الروم!", ephemeral=True)
        await interaction.response.send_message("👢 لطرد عضو، قم بإخراجه من الروم يدوياً.", ephemeral=True)

    @discord.ui.button(label="نقل الملكية", style=discord.ButtonStyle.grey, emoji="👑", custom_id="v_transfer", row=1)
    async def transfer_owner(self, interaction: discord.Interaction, button: discord.ui.Button):
        vc = self.check_owner(interaction)
        if not vc:
            return await interaction.response.send_message("❌ يجب أن تكون مالك الروم!", ephemeral=True)
        await interaction.response.send_message("👑 نقل الملكية متاح عبر تواجد العضو معك بالروم.", ephemeral=True)

    @discord.ui.button(label="تغيير الاسم", style=discord.ButtonStyle.grey, emoji="✏️", custom_id="v_rename", row=2)
    async def rename_vc(self, interaction: discord.Interaction, button: discord.ui.Button):
        vc = self.check_owner(interaction)
        if not vc:
            return await interaction.response.send_message("❌ يجب أن تكون في رومك الخاص لتغيير اسمه!", ephemeral=True)
        await interaction.response.send_modal(RenameVcModal(vc))

    @discord.ui.button(label="حد الأعضاء", style=discord.ButtonStyle.grey, emoji="🔢", custom_id="v_limit", row=2)
    async def limit_vc(self, interaction: discord.Interaction, button: discord.ui.Button):
        vc = self.check_owner(interaction)
        if not vc:
            return await interaction.response.send_message("❌ يجب أن تكون في رومك الخاص!", ephemeral=True)
        await interaction.response.send_modal(LimitVcModal(vc))

    @discord.ui.button(label="سحب بوت ميوزك", style=discord.ButtonStyle.grey, emoji="🎵", custom_id="v_music", row=2)
    async def music_bot(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_message("🎵 يمكنك دعوة بوت الميوزك لرومك الصوتي مباشرة.", ephemeral=True)

    @discord.ui.button(label="حماية الإدارة", style=discord.ButtonStyle.grey, emoji="🛡️", custom_id="v_shield", row=2)
    async def admin_shield(self, interaction: discord.Interaction, button: discord.ui.Button):
        vc = self.check_owner(interaction)
        if not vc:
            return await interaction.response.send_message("❌ يجب أن تكون مالك الروم!", ephemeral=True)
        await interaction.response.send_message("🛡️ تم تفعيل حماية الإدارة على رومك.", ephemeral=True)


class TicketControlView(View):
    def __init__(self, section_type: str = "دعم", panel_id: str = "main"):
        super().__init__(timeout=None)
        self.section_type = section_type
        self.panel_id = panel_id

    def _get_panel(self, guild_id: int) -> dict:
        cfg = get_guild_config(guild_id)
        for p in cfg.get("ticket_panels", []):
            if p.get("id") == self.panel_id:
                return p
        return (cfg.get("ticket_panels") or [DEFAULT_PANEL_ITEM])[0]

    def _detect_section(self, interaction: discord.Interaction) -> str:
        if self.section_type and self.section_type in DEFAULT_CONFIG["role_ids"]:
            return self.section_type
        ch_name = interaction.channel.name if interaction.channel else ""
        for key in ["وسيط", "تطوير", "ألوان", "دعم"]:
            if key in ch_name:
                return key
        return "دعم"

    @discord.ui.button(label="استلام التكت", style=discord.ButtonStyle.green, emoji="🛡️", custom_id="claim_ticket")
    async def claim_ticket(self, interaction: discord.Interaction, button: discord.ui.Button):
        panel_cfg = self._get_panel(interaction.guild.id)
        if not panel_cfg.get("allow_claim", True):
            return await interaction.response.send_message("❌ ميزة الاستلام معطّلة في هذا البنل.", ephemeral=True)
        sec = self._detect_section(interaction)
        required_role_id = int((panel_cfg.get("role_ids") or {}).get(sec) or 0)
        has_role = required_role_id and any(r.id == required_role_id for r in interaction.user.roles)

        if not has_role and not interaction.user.guild_permissions.manage_channels:
            return await interaction.response.send_message(
                f"❌ عذراً، رتبة هذا القسم (`{sec}`) فقط هي من تستطيع استلام التكت!",
                ephemeral=True,
            )

        claim_embed = discord.Embed(
            description=f"تم استلام التذكره بواسطة {interaction.user.mention}",
            color=discord.Color.green(),
        )
        message = interaction.message
        if message and message.embeds:
            main_embed = message.embeds[0]
            if any(field.name == "📌 حالة التذكرة" for field in main_embed.fields):
                return await interaction.response.send_message("⚠️ هذه التذكرة مستلمة بالفعل!", ephemeral=True)
            main_embed.add_field(
                name="📌 حالة التذكرة",
                value=f"تم استلام التذكرة بواسطة: {interaction.user.mention}",
                inline=False,
            )
            await message.edit(embed=main_embed)

        await interaction.response.send_message(embed=claim_embed, ephemeral=False)

    @discord.ui.button(label="قفل التكت", style=discord.ButtonStyle.red, emoji="🔒", custom_id="close_ticket")
    async def close_ticket(self, interaction: discord.Interaction, button: discord.ui.Button):
        panel_cfg = self._get_panel(interaction.guild.id)
        if not panel_cfg.get("allow_close", True):
            return await interaction.response.send_message("❌ ميزة الإغلاق معطّلة في هذا البنل.", ephemeral=True)
        sec = self._detect_section(interaction)
        required_role_id = int((panel_cfg.get("role_ids") or {}).get(sec) or 0)
        has_role = required_role_id and any(r.id == required_role_id for r in interaction.user.roles)

        if not has_role and not interaction.user.guild_permissions.manage_channels:
            return await interaction.response.send_message(
                f"❌ عذراً، رتبة هذا القسم (`{sec}`) والإدارة فقط هي من تستطيع إغلاق التكت!",
                ephemeral=True,
            )

        tr_ch_id = int(panel_cfg.get("transcript_channel_id") or 0)
        if tr_ch_id and isinstance(interaction.channel, discord.TextChannel):
            tr_ch = interaction.guild.get_channel(tr_ch_id)
            if isinstance(tr_ch, discord.TextChannel):
                msgs = [m async for m in interaction.channel.history(limit=50)]
                msgs.reverse()
                lines = [f"[{m.created_at.strftime('%Y-%m-%d %H:%M')}] {m.author}: {m.content}" for m in msgs if m.content]
                tr_text = "\n".join(lines[-40:]) or "لا توجد رسائل نصية."
                await tr_ch.send(embed=discord.Embed(
                    title=f"📄 سجل تذكرة: {interaction.channel.name}",
                    description=f"**أغلقها:** {interaction.user.mention}\n\n```text\n{tr_text[:3500]}\n```",
                    color=discord.Color.blurple(),
                ))

        await interaction.response.send_message("🛑 جاري إغلاق التكت وحذفه...")
        await send_mod_log(
            interaction.guild,
            "🔒 إغلاق تكت",
            f"**الروم:** `{interaction.channel.name}`\n**بواسطة:** {interaction.user.mention}",
            discord.Color.red(),
        )
        await asyncio.sleep(3)
        try:
            await interaction.channel.delete()
        except Exception:
            pass


async def create_ticket_channel(
    interaction: discord.Interaction,
    channel_name,
    section_type,
    role_id,
    category_id,
    embed_color,
    fields_list,
    second_member=None,
    panel_id="main",
):
    guild = interaction.guild
    user = interaction.user
    role = guild.get_role(int(role_id)) if role_id else None
    category = guild.get_channel(int(category_id)) if category_id else None

    overwrites = {
        guild.default_role: discord.PermissionOverwrite(read_messages=False),
        user: discord.PermissionOverwrite(read_messages=True, send_messages=True, attach_files=True, embed_links=True),
        guild.me: discord.PermissionOverwrite(read_messages=True, send_messages=True, attach_files=True, embed_links=True),
    }
    if role:
        overwrites[role] = discord.PermissionOverwrite(read_messages=True, send_messages=True, attach_files=True, embed_links=True)
    if second_member:
        overwrites[second_member] = discord.PermissionOverwrite(read_messages=True, send_messages=True, attach_files=True, embed_links=True)

    ticket_channel = await guild.create_text_channel(
        name=channel_name,
        category=category if isinstance(category, discord.CategoryChannel) else None,
        overwrites=overwrites,
    )

    service_title = (
        "وسيط مضمون"
        if section_type == "وسيط"
        else ("تطوير المابات" if section_type == "تطوير" else ("ألوان بيوت" if section_type == "ألوان" else "الدعم الفني"))
    )

    embed = discord.Embed(title=f"تفاصيل تذكرة: {service_title}", color=embed_color)
    embed.set_author(name=user.display_name, icon_url=user.display_avatar.url)
    embed.add_field(name="صاحب الطلب", value=user.mention, inline=False)
    for name, value in fields_list:
        embed.add_field(name=name, value=value, inline=False)

    mention_text = f"مرحباً {user.mention}"
    if second_member:
        mention_text += f" {second_member.mention}"
    if role:
        mention_text += f" | {role.mention}"

    await ticket_channel.send(content=mention_text, embed=embed, view=TicketControlView(section_type, panel_id))
    await interaction.response.send_message(f"✅ تم فتح التذكتك بنجاح في {ticket_channel.mention}", ephemeral=True)
    return ticket_channel


def _resolve_panel_for_guild(guild_id: int, panel_id: str = None) -> dict:
    cfg = get_guild_config(guild_id)
    panels = cfg.get("ticket_panels") or [DEFAULT_PANEL_ITEM]
    if panel_id:
        for p in panels:
            if str(p.get("id")) == str(panel_id):
                return p
    return panels[0]


class MiddlemanModal(Modal, title="تفاصيل صفقة الوساطة"):
    def __init__(self, q_cfg: dict, panel_id: str = "main"):
        super().__init__()
        self.q_cfg = q_cfg
        self.panel_id = panel_id
        self.get_item = TextInput(label=q_cfg.get("q1", "وش بتاخذ؟")[:45], style=TextStyle.paragraph, required=True)
        self.give_item = TextInput(label=q_cfg.get("q2", "وش بتعطي؟")[:45], style=TextStyle.paragraph, required=True)
        self.other_user = TextInput(label=q_cfg.get("q3", "يوزر الطرف الثاني")[:45], style=TextStyle.short, required=True)
        self.tip = TextInput(label=q_cfg.get("q4", "التيب او الهدية")[:45], style=TextStyle.short, required=False)
        for item in (self.get_item, self.give_item, self.other_user, self.tip):
            self.add_item(item)

    async def on_submit(self, interaction: discord.Interaction):
        guild = interaction.guild
        p_cfg = _resolve_panel_for_guild(guild.id, self.panel_id)
        num = get_next_ticket_number(guild.id, "وسيط", self.panel_id)
        channel_name = f"تكت-وسيط-{num:03d}"

        second_member = None
        target_username = self.other_user.value.strip().replace("@", "")
        for m in guild.members:
            if m.name.lower() == target_username.lower() or str(m.id) == target_username:
                second_member = m
                break

        fields = [
            (self.q_cfg.get("q1", "وش بتاخذ"), self.get_item.value),
            (self.q_cfg.get("q2", "وش بتعطي"), self.give_item.value),
            (self.q_cfg.get("q3", "يوزر الطرف الثاني"), self.other_user.value + (f" ({second_member.mention})" if second_member else " (لم يتم العثور عليه تلقائياً)")),
            (self.q_cfg.get("q4", "التيب / الهدية"), self.tip.value or "لا يوجد"),
        ]

        channel = await create_ticket_channel(
            interaction, channel_name, "وسيط",
            (p_cfg.get("role_ids") or {}).get("وسيط", 0), (p_cfg.get("category_ids") or {}).get("وسيط", 0),
            discord.Color.gold(), fields, second_member=second_member, panel_id=self.panel_id,
        )
        parties = [interaction.user] + ([second_member] if second_member else [])
        ticket_trade_parties[channel.id] = parties


class DevelopmentModal(Modal, title="تفاصيل تطوير المابات"):
    def __init__(self, q_cfg: dict, panel_id: str = "main"):
        super().__init__()
        self.q_cfg = q_cfg
        self.panel_id = panel_id
        self.dev_target = TextInput(label=q_cfg.get("q1", "اكتب وش تبي اطور")[:45], style=TextStyle.paragraph, required=True)
        self.dev_price = TextInput(label=q_cfg.get("q2", "بكم تبي تطور")[:45], style=TextStyle.short, required=True)
        self.mokaabel = TextInput(label=q_cfg.get("q3", "اكتب المقابل هنا")[:45], style=TextStyle.paragraph, required=True)
        self.account_name = TextInput(label=q_cfg.get("q4", "اكتب اسم حسابك هنا")[:45], style=TextStyle.short, required=True)
        for item in (self.dev_target, self.dev_price, self.mokaabel, self.account_name):
            self.add_item(item)

    async def on_submit(self, interaction: discord.Interaction):
        guild = interaction.guild
        p_cfg = _resolve_panel_for_guild(guild.id, self.panel_id)
        num = get_next_ticket_number(guild.id, "تطوير", self.panel_id)
        channel_name = f"تكت-تطوير-{num:03d}"
        await create_ticket_channel(
            interaction, channel_name, "تطوير",
            (p_cfg.get("role_ids") or {}).get("تطوير", 0), (p_cfg.get("category_ids") or {}).get("تطوير", 0),
            discord.Color.blue(), [
                (self.q_cfg.get("q1", "المراد التطوير"), self.dev_target.value),
                (self.q_cfg.get("q2", "سعر التطوير"), self.dev_price.value),
                (self.q_cfg.get("q3", "المقابل"), self.mokaabel.value),
                (self.q_cfg.get("q4", "اسم الحساب"), self.account_name.value),
            ], panel_id=self.panel_id,
        )


class HouseColorModal(Modal, title="تفاصيل طلب ألوان البيوت"):
    def __init__(self, map_name: str, color_name: str, q_cfg: dict, panel_id: str = "main"):
        super().__init__(title=f"ألوان بيوت ({map_name})"[:45])
        self.map_name = map_name
        self.color_name = color_name
        self.q_cfg = q_cfg
        self.panel_id = panel_id
        self.daman = TextInput(label=q_cfg.get("q1", "وش ضمانك؟")[:45], style=TextStyle.paragraph, required=True)
        self.mokaabel = TextInput(label=q_cfg.get("q2", "وش مقابلك؟")[:45], style=TextStyle.paragraph, required=True)
        self.ingame_name = TextInput(label=q_cfg.get("q3", "اسمك باللعبة")[:45], style=TextStyle.short, required=True)
        for item in (self.daman, self.mokaabel, self.ingame_name):
            self.add_item(item)

    async def on_submit(self, interaction: discord.Interaction):
        guild = interaction.guild
        p_cfg = _resolve_panel_for_guild(guild.id, self.panel_id)
        num = get_next_ticket_number(guild.id, "ألوان", self.panel_id)
        channel_name = f"تكت-ألوان-{num:03d}"
        await create_ticket_channel(
            interaction, channel_name, "ألوان",
            (p_cfg.get("role_ids") or {}).get("ألوان", 0), (p_cfg.get("category_ids") or {}).get("ألوان", 0),
            discord.Color.green(), [
                ("نوع الماب", self.map_name),
                ("اللون المطلوب", self.color_name),
                (self.q_cfg.get("q1", "الضمان"), self.daman.value),
                (self.q_cfg.get("q2", "المقابل"), self.mokaabel.value),
                (self.q_cfg.get("q3", "اسم اللاعب"), self.ingame_name.value),
            ], panel_id=self.panel_id,
        )


class SupportModal(Modal, title="الدعم الفني"):
    def __init__(self, q_cfg: dict, panel_id: str = "main"):
        super().__init__()
        self.q_cfg = q_cfg
        self.panel_id = panel_id
        self.issue = TextInput(label=q_cfg.get("q1", "ما هي مشكلتك؟")[:45], style=TextStyle.paragraph, required=True)
        self.add_item(self.issue)

    async def on_submit(self, interaction: discord.Interaction):
        guild = interaction.guild
        p_cfg = _resolve_panel_for_guild(guild.id, self.panel_id)
        num = get_next_ticket_number(guild.id, "دعم", self.panel_id)
        channel_name = f"تكت-دعم-{num:03d}"
        await create_ticket_channel(
            interaction, channel_name, "دعم",
            (p_cfg.get("role_ids") or {}).get("دعم", 0), (p_cfg.get("category_ids") or {}).get("دعم", 0),
            discord.Color.red(), [(self.q_cfg.get("q1", "وصف المشكلة"), self.issue.value)], panel_id=self.panel_id,
        )


class ColorSelect(Select):
    def __init__(self, map_name: str, guild_id: int = None, panel_id: str = "main"):
        self.map_name = map_name
        self.panel_id = panel_id
        cfg = get_guild_config(guild_id) if guild_id else deep_copy_default()
        raw_opts = cfg.get("map_colors", {}).get(map_name) or DEFAULT_MAP_COLORS.get(map_name, [])
        options = []
        for o in raw_opts[:25]:
            lbl = str(o.get("label", "لون"))[:100]
            val = str(o.get("value") or lbl)[:100]
            emj = o.get("emoji") or None
            try:
                options.append(discord.SelectOption(label=lbl, value=val, emoji=emj))
            except Exception:
                options.append(discord.SelectOption(label=lbl, value=val))
        if not options:
            options.append(discord.SelectOption(label="لون افتراضي", value="لون افتراضي"))
        super().__init__(placeholder="يرجى اختيار اللون المطلوب...", options=options)

    async def callback(self, interaction: discord.Interaction):
        g_id = interaction.guild.id if interaction.guild else 0
        q_cfg = get_guild_config(g_id).get("modals", {}).get("ألوان", DEFAULT_MODALS["ألوان"])
        await interaction.response.send_modal(HouseColorModal(self.map_name, self.values[0], q_cfg, self.panel_id))


class ColorSelectView(View):
    def __init__(self, map_name: str, guild_id: int = None, panel_id: str = "main"):
        super().__init__(timeout=None)
        self.add_item(ColorSelect(map_name, guild_id, panel_id))


class MapSelect(Select):
    def __init__(self, panel_id: str = "main"):
        self.panel_id = panel_id
        options = [
            discord.SelectOption(label="ماب السرقة", value="ماب السرقة", description="لطلب ألوان ماب السرقة", emoji="🥷"),
            discord.SelectOption(label="ماب النط", value="ماب النط", description="لطلب ألوان ماب النط", emoji="🦘"),
        ]
        super().__init__(placeholder="يرجى تحديد ماب الألوان...", options=options)

    async def callback(self, interaction: discord.Interaction):
        g_id = interaction.guild.id if interaction.guild else None
        await interaction.response.send_message("يرجى اختيار اللون المطلوب:", view=ColorSelectView(self.values[0], g_id, self.panel_id), ephemeral=True)


class MapSelectView(View):
    def __init__(self, panel_id: str = "main"):
        super().__init__(timeout=None)
        self.add_item(MapSelect(panel_id))


async def _trigger_ticket_category(interaction: discord.Interaction, val: str, panel_id: str):
    g_id = interaction.guild.id if interaction.guild else 0
    modals_cfg = get_guild_config(g_id).get("modals", DEFAULT_MODALS)
    if val == "وسيط":
        await interaction.response.send_modal(MiddlemanModal(modals_cfg.get("وسيط", DEFAULT_MODALS["وسيط"]), panel_id))
    elif val == "تطوير":
        await interaction.response.send_modal(DevelopmentModal(modals_cfg.get("تطوير", DEFAULT_MODALS["تطوير"]), panel_id))
    elif val == "ألوان":
        await interaction.response.send_message("يرجى تحديد ماب الألوان:", view=MapSelectView(panel_id), ephemeral=True)
    elif val == "دعم":
        await interaction.response.send_modal(SupportModal(modals_cfg.get("دعم", DEFAULT_MODALS["دعم"]), panel_id))


class TicketTypeSelect(Select):
    def __init__(self, categories=None, panel_id="main"):
        self.panel_id = panel_id
        cats = categories or ["وسيط", "تطوير", "ألوان", "دعم"]
        meta = {
            "وسيط": ("وسيط مضمون", "لفتح تكت وساطة وتداول بين طرفين", "⚖️"),
            "تطوير": ("تطوير المابات", "لطلب خدمة تطوير مابات", "📊"),
            "ألوان": ("الالوان بيوت", "لطلب خدمة الألوان بيوت", "🎨"),
            "دعم": ("التواصل مع الدعم الفني", "لأي مشكلة أو استفسار", "🎧"),
        }
        options = []
        for c in cats:
            if c in meta:
                lbl, desc, emj = meta[c]
                options.append(discord.SelectOption(label=lbl, value=c, description=desc, emoji=emj))
        if not options:
            for k, (lbl, desc, emj) in meta.items():
                options.append(discord.SelectOption(label=lbl, value=k, description=desc, emoji=emj))
        super().__init__(placeholder="اختر نوع التذكرة...", options=options, custom_id=f"ticket_sel_{panel_id}"[:100])

    async def callback(self, interaction: discord.Interaction):
        await _trigger_ticket_category(interaction, self.values[0], self.panel_id)


class MainTicketView(View):
    def __init__(self, panel_cfg: dict = None):
        super().__init__(timeout=None)
        p = panel_cfg or DEFAULT_PANEL_ITEM
        pid = str(p.get("id", "main"))
        cats = p.get("categories") or ["وسيط", "تطوير", "ألوان", "دعم"]
        if p.get("style") == "buttons":
            btn_meta = {
                "وسيط": ("وسيط", discord.ButtonStyle.primary, "⚖️"),
                "تطوير": ("تطوير", discord.ButtonStyle.blurple, "📊"),
                "ألوان": ("ألوان", discord.ButtonStyle.success, "🎨"),
                "دعم": ("دعم", discord.ButtonStyle.secondary, "🎧"),
            }
            for c in cats[:4]:
                if c in btn_meta:
                    lbl, st, emj = btn_meta[c]
                    b = discord.ui.Button(label=lbl, style=st, emoji=emj, custom_id=f"tbtn_{pid}_{c}"[:100])

                    async def _cb(inter: discord.Interaction, cat_val=c, panel_key=pid):
                        await _trigger_ticket_category(inter, cat_val, panel_key)

                    b.callback = _cb
                    self.add_item(b)
        else:
            self.add_item(TicketTypeSelect(cats, pid))


def build_panel_embed(panel_cfg: dict) -> discord.Embed:
    emb = discord.Embed(
        title=panel_cfg.get("title", DEFAULT_PANEL_ITEM["title"]),
        description=panel_cfg.get("description", DEFAULT_PANEL_ITEM["description"]),
        color=parse_hex_color(panel_cfg.get("color", "#6A0DAD")),
    )
    img = (panel_cfg.get("image_url") or "").strip()
    if img.startswith("http://") or img.startswith("https://"):
        emb.set_image(url=img)
    return emb


# ---------- الأحداث والرقابة التلقائية ----------
@bot.event
async def on_member_join(member: discord.Member):
    cfg = get_guild_config(member.guild.id)
    sec = cfg.get("security", {})

    if sec.get("anti_raid_enabled", True):
        now = time.time()
        limit = int(sec.get("join_limit", 6))
        window = int(sec.get("window_seconds", 10))
        q = join_tracker[member.guild.id]
        q.append(now)
        while q and now - q[0] > window:
            q.popleft()
        if len(q) >= limit:
            try:
                await member.kick(reason="Anti-Raid: rapid join spike")
            except Exception:
                pass
            return

    w_cfg = cfg.get("welcome", {})
    auto_role_id = int(w_cfg.get("auto_role_id") or 0)
    if auto_role_id:
        r = member.guild.get_role(auto_role_id)
        if r:
            try:
                await member.add_roles(r, reason="Auto Role")
            except Exception:
                pass

    if w_cfg.get("enabled", True):
        w_ch_id = int(w_cfg.get("channel_id") or 0)
        ch = member.guild.get_channel(w_ch_id) if w_ch_id else None
        if isinstance(ch, discord.TextChannel):
            msg = format_placeholders(w_cfg.get("message", DEFAULT_CONFIG["welcome"]["message"]), member, member.guild)
            try:
                await ch.send(msg)
            except Exception:
                pass

    await run_automations(member.guild, "member_join", member=member)


@bot.event
async def on_raw_reaction_add(payload: discord.RawReactionActionEvent):
    if not payload.guild_id or (bot.user and payload.user_id == bot.user.id):
        return
    guild = bot.get_guild(payload.guild_id)
    if not guild:
        return
    member = guild.get_member(payload.user_id)
    if not member or member.bot:
        return
    cfg = get_guild_config(guild.id)
    emoji_str = str(payload.emoji)
    for rr in (cfg.get("reaction_roles") or []):
        if str(rr.get("message_id")) == str(payload.message_id) and str(rr.get("emoji")).strip() == emoji_str.strip():
            role = guild.get_role(int(rr.get("role_id") or 0))
            if role:
                try:
                    await member.add_roles(role, reason="Reaction Role")
                except Exception:
                    pass


@bot.event
async def on_raw_reaction_remove(payload: discord.RawReactionActionEvent):
    if not payload.guild_id or (bot.user and payload.user_id == bot.user.id):
        return
    guild = bot.get_guild(payload.guild_id)
    if not guild:
        return
    member = guild.get_member(payload.user_id)
    if not member or member.bot:
        return
    cfg = get_guild_config(guild.id)
    emoji_str = str(payload.emoji)
    for rr in (cfg.get("reaction_roles") or []):
        if str(rr.get("message_id")) == str(payload.message_id) and str(rr.get("emoji")).strip() == emoji_str.strip():
            role = guild.get_role(int(rr.get("role_id") or 0))
            if role:
                try:
                    await member.remove_roles(role, reason="Reaction Role removed")
                except Exception:
                    pass


@bot.event
async def on_voice_state_update(member, before, after):
    cfg = get_guild_config(member.guild.id)
    create_vc_id = int(cfg.get("create_vc_id") or 0)
    level_ch_id = int(cfg.get("level_channel_id") or 0)
    lvl_cfg = cfg.get("levels", DEFAULT_CONFIG["levels"])
    voice_xp_min = int(lvl_cfg.get("voice_xp_per_min", 5))
    lvl_up_template = lvl_cfg.get("level_up_msg", DEFAULT_CONFIG["levels"]["level_up_msg"])

    if create_vc_id and after.channel and after.channel.id == create_vc_id:
        guild = member.guild
        vc_name = f"روم {member.display_name}"
        overwrites = {
            guild.default_role: discord.PermissionOverwrite(connect=True, speak=True),
            member: discord.PermissionOverwrite(manage_channels=True, connect=True, speak=True, move_members=True),
        }
        try:
            new_vc = await guild.create_voice_channel(name=vc_name, category=after.channel.category, overwrites=overwrites)
            active_temp_vcs[new_vc.id] = member.id
            await member.move_to(new_vc)
        except Exception as e:
            print(f"Error creating voice channel: {e}")

    if before.channel and before.channel.id in active_temp_vcs:
        old_vc = before.channel
        if len(old_vc.members) == 0:
            active_temp_vcs.pop(old_vc.id, None)
            try:
                await old_vc.delete()
            except Exception:
                pass

    if before.channel is None and after.channel is not None and not member.bot:
        voice_timers[member.id] = asyncio.get_event_loop().time()
    elif before.channel is not None and after.channel is None and member.id in voice_timers:
        elapsed = asyncio.get_event_loop().time() - voice_timers.pop(member.id)
        minutes_spent = int(elapsed // 60)
        if minutes_spent > 0:
            udata = get_user_level_data(member.guild.id, member.id)
            udata["xp"] += minutes_spent * voice_xp_min
            if udata["xp"] >= 100:
                udata["level"] += udata["xp"] // 100
                udata["xp"] %= 100
                save_user_level_data(member.guild.id, member.id, udata["xp"], udata["level"])
                lvl_ch = member.guild.get_channel(level_ch_id) if level_ch_id else None
                if lvl_ch:
                    await lvl_ch.send(format_placeholders(lvl_up_template, member, member.guild, {"{level}": str(udata["level"])}))
            else:
                save_user_level_data(member.guild.id, member.id, udata["xp"], udata["level"])


async def _check_automod(message: discord.Message, sec: dict) -> bool:
    if message.author.guild_permissions.manage_messages or is_whitelisted(message.guild, message.author.id):
        return False
    ignored_chs = [int(x) for x in (sec.get("ignored_automod_channels") or []) if str(x).isdigit()]
    if message.channel.id in ignored_chs:
        return False

    content = message.content or ""
    violated = None

    if sec.get("anti_invite_enabled", False) and re.search(r"(discord\.gg/|discord\.com/invite/)", content, re.IGNORECASE):
        violated = "منع روابط السيرفرات"
        if isinstance(message.author, discord.Member):
            try:
                await message.author.timeout(discord.utils.utcnow() + datetime.timedelta(minutes=5), reason="AutoMod: Invite link")
            except Exception:
                pass
    elif sec.get("anti_link_enabled", False) and re.search(r"https?://", content, re.IGNORECASE):
        violated = "منع الروابط"
    elif sec.get("anti_badwords_enabled", False):
        bwords = [w.strip().lower() for w in (sec.get("badwords_list") or []) if w.strip()]
        if any(bw in content.lower() for bw in bwords):
            violated = "الكلمات السيئة"
    elif sec.get("anti_mass_mention_enabled", False) and (len(message.mentions) + len(message.role_mentions)) >= 5:
        violated = "المنشنات الجماعية"
    elif sec.get("anti_mass_emoji_enabled", False) and len(re.findall(r"<a?:\w+:\d+>|[\U0001F300-\U0001FAFF]", content)) >= 8:
        violated = "الإيموجيز الجماعية"
    elif sec.get("anti_mass_lines_enabled", False) and content.count("\n") >= 8:
        violated = "الفواصل الكثيرة"
    elif sec.get("anti_headers_enabled", False) and any(line.lstrip().startswith("### ") for line in content.splitlines()):
        violated = "حظر العناوين النصية"
    elif sec.get("anti_spam_enabled", False) or sec.get("anti_repeat_enabled", False):
        now = time.time()
        q = message_history[message.guild.id][message.author.id]
        q.append((now, content.strip().lower()))
        while q and now - q[0][0] > 7:
            q.popleft()
        if sec.get("anti_spam_enabled", False) and len(q) >= 6:
            violated = "منع سبام الرسائل"
        elif sec.get("anti_repeat_enabled", False) and sum(1 for _, c in q if c == content.strip().lower() and c) >= 3:
            violated = "الرسائل المتكررة"

    if violated:
        try:
            await message.delete()
            wm = await message.channel.send(f"🚫 {message.author.mention}، تم تطبيق الرقابة التلقائية (**{violated}**).")
            await asyncio.sleep(4)
            await wm.delete()
        except Exception:
            pass
        return True
    return False


@bot.event
async def on_message(message):
    if message.author.bot or not message.guild:
        return

    cfg = get_guild_config(message.guild.id)
    prefix = cfg.get("prefix", "!") or "!"
    sec = cfg.get("security", {})
    level_ch_id = int(cfg.get("level_channel_id") or 0)
    vouches_ch_id = int(cfg.get("vouches_channel_id") or 0)
    lvl_cfg = cfg.get("levels", DEFAULT_CONFIG["levels"])
    text_xp = int(lvl_cfg.get("text_xp", 5))
    lvl_up_template = lvl_cfg.get("level_up_msg", DEFAULT_CONFIG["levels"]["level_up_msg"])

    if await _check_automod(message, sec):
        return

    if message.content.startswith(prefix):
        without_prefix = message.content[len(prefix):].strip()
        if without_prefix:
            parts = without_prefix.split(" ", 1)
            invoked = parts[0].lower()
            rest = parts[1] if len(parts) > 1 else ""
            for real_cmd, alias_csv in (cfg.get("custom_aliases") or {}).items():
                aliases_list = [
                    a.strip().lstrip(prefix).lower()
                    for a in re.split(r"[,،]", alias_csv)
                    if a.strip()
                ]
                if invoked in aliases_list:
                    message.content = f"{prefix}{real_cmd}" + (f" {rest}" if rest else "")
                    break

    if not message.content.startswith(prefix):
        content_lower = message.content.strip().lower()
        for trigger, reply_text in (cfg.get("auto_replies") or {}).items():
            if trigger.strip().lower() == content_lower:
                try:
                    await message.channel.send(reply_text)
                except Exception:
                    pass
                break

    await run_automations(message.guild, "message_contains", member=message.author, channel=message.channel, message=message)

    udata = get_user_level_data(message.guild.id, message.author.id)
    udata["xp"] += text_xp
    if udata["xp"] >= 100:
        udata["xp"] = 0
        udata["level"] += 1
        save_user_level_data(message.guild.id, message.author.id, udata["xp"], udata["level"])
        lvl_ch = message.guild.get_channel(level_ch_id) if level_ch_id else None
        if lvl_ch:
            await lvl_ch.send(format_placeholders(lvl_up_template, message.author, message.guild, {"{level}": str(udata["level"])}))
        reward_role_id = int((cfg.get("level_roles") or {}).get(str(udata["level"])) or 0)
        if reward_role_id:
            r = message.guild.get_role(reward_role_id)
            if r:
                try:
                    await message.author.add_roles(r, reason=f"Reached level {udata['level']}")
                except Exception:
                    pass
    else:
        save_user_level_data(message.guild.id, message.author.id, udata["xp"], udata["level"])

    channel_name = message.channel.name
    content = message.content.strip()

    if "وسيط" in channel_name:
        if content == "$تاكيد":
            parties = ticket_trade_parties.get(message.channel.id) or [message.author]
            trade_confirmations[message.channel.id] = {"members": parties, "confirmed": set()}
            mentions_str = " ".join([m.mention for m in parties])
            embed = discord.Embed(
                title="تأكيد التريد",
                description=f"{mentions_str}\n\nيرجى من الطرفين كتابة:\n✅ موافق\nأو\n❌ رفض\nداخل التذكرة.\n\nلن يتم احتساب الرسائل إلا من طرفي التريد.",
                color=discord.Color.gold(),
            )
            await message.channel.send(embed=embed)
            try:
                await message.delete()
            except Exception:
                pass
            return

        if message.channel.id in trade_confirmations:
            data = trade_confirmations[message.channel.id]
            if message.author in data["members"]:
                if content in ["موافق", "✅ موافق", "✅ 1"]:
                    data["confirmed"].add(message.author)
                    try:
                        await message.add_reaction("✅")
                    except Exception:
                        pass
                    if len(data["confirmed"]) >= len(data["members"]):
                        await message.channel.send(embed=discord.Embed(title="تم تأكيد التريد", description="✅ وافق الطرفان على التريد.\nيمكن للوسيط الآن إكمال التريد.", color=discord.Color.green()))
                        del trade_confirmations[message.channel.id]
                    return
                elif content in ["رفض", "❌ رفض"]:
                    del trade_confirmations[message.channel.id]
                    await message.channel.send("❌ تم رفض وإلغاء عملية تأكيد التريد من أحد الطرفين.")
                    return

    if any(x in channel_name for x in ["تكت", "وسيط", "دعم", "تطوير", "ألوان"]):
        team_data = None
        if content == "1":
            team_data = ("كان معكم الوسيط", "🤝", discord.Color.gold())
        elif content == "2":
            team_data = ("كان معكم من فريق الدعم الفني", "🎧", discord.Color.red())
        elif content == "3":
            team_data = ("كان معكم من فريق الرسامين", "🎨", discord.Color.purple())
        elif content == "4":
            team_data = ("كان معكم من فريق التطوير", "📊", discord.Color.blue())

        if team_data:
            title_text, emoji_icon, embed_color = team_data
            async for msg in message.channel.history(limit=20):
                if msg.author == bot.user and msg.embeds:
                    for emb in msg.embeds:
                        if emb.description and "تم استلام التذكره بواسطة" in emb.description:
                            try:
                                await msg.delete()
                            except Exception:
                                pass
            try:
                await message.delete()
            except Exception:
                pass

            vouch_mention = f"<#{vouches_ch_id}>" if vouches_ch_id else "#التقييمات"
            embed = discord.Embed(
                description=f"{emoji_icon} {title_text}: {message.author.mention}\n\nشكراً لتعاملكم معنا! نرجو منكم كتابة تقييمكم للخدمة في روم التقييمات:\n{vouch_mention}\n\nنتمنى لكم يوماً سعيداً! ❤️",
                color=embed_color,
            )
            await message.channel.send(embed=embed)

    await bot.process_commands(message)


@bot.event
async def on_guild_channel_delete(channel: discord.abc.GuildChannel):
    sec = get_guild_config(channel.guild.id).get("security", {})
    if sec.get("anti_nuke_enabled", True):
        actor_id = await fetch_recent_audit_actor(channel.guild, discord.AuditLogAction.channel_delete)
        if actor_id:
            await record_and_check_abuse(channel.guild, actor_id, "ch_del", int(sec.get("channel_limit", 3)), int(sec.get("window_seconds", 10)), sec.get("anti_nuke_action", "ban"), "حذف قنوات جماعي")


@bot.event
async def on_guild_channel_create(channel: discord.abc.GuildChannel):
    sec = get_guild_config(channel.guild.id).get("security", {})
    if sec.get("anti_nuke_enabled", True):
        actor_id = await fetch_recent_audit_actor(channel.guild, discord.AuditLogAction.channel_create)
        if actor_id:
            await record_and_check_abuse(channel.guild, actor_id, "ch_crt", int(sec.get("channel_limit", 3)), int(sec.get("window_seconds", 10)), sec.get("anti_nuke_action", "ban"), "إنشاء قنوات جماعي")


@bot.event
async def on_guild_role_delete(role: discord.Role):
    sec = get_guild_config(role.guild.id).get("security", {})
    if sec.get("anti_nuke_enabled", True):
        actor_id = await fetch_recent_audit_actor(role.guild, discord.AuditLogAction.role_delete)
        if actor_id:
            await record_and_check_abuse(role.guild, actor_id, "rl_del", int(sec.get("role_limit", 3)), int(sec.get("window_seconds", 10)), sec.get("anti_nuke_action", "ban"), "حذف رتب جماعي")


@bot.event
async def on_member_ban(guild: discord.Guild, user: discord.User):
    sec = get_guild_config(guild.id).get("security", {})
    if sec.get("anti_nuke_enabled", True):
        actor_id = await fetch_recent_audit_actor(guild, discord.AuditLogAction.ban)
        if actor_id:
            await record_and_check_abuse(guild, actor_id, "ban_act", int(sec.get("ban_limit", 3)), int(sec.get("window_seconds", 10)), sec.get("anti_nuke_action", "ban"), "حظر أعضاء جماعي")


def can_moderate(ctx: commands.Context, target: discord.Member) -> bool:
    if target.id in (ctx.author.id, ctx.guild.owner_id):
        return False
    if ctx.author.id != ctx.guild.owner_id and target.top_role >= ctx.author.top_role:
        return False
    if target.top_role >= ctx.guild.me.top_role:
        return False
    return True


async def _guard_cmd(ctx: commands.Context, cmd_key: str) -> bool:
    if not is_command_enabled(ctx.guild.id, cmd_key):
        await ctx.send(f"⛔ الأمر `{cmd_key}` معطّل من الداش بورد في هذا السيرفر.")
        return False
    return True


# ---------- أوامر الإشراف والرتب المؤقتة والسجن ----------
@bot.command(name="ban")
@commands.has_permissions(ban_members=True)
async def ban_cmd(ctx: commands.Context, member: discord.Member, *, reason: str = "بدون سبب"):
    if not await _guard_cmd(ctx, "ban"):
        return
    if not can_moderate(ctx, member):
        return await ctx.send("❌ لا يمكنك حظر هذا العضو بسبب ترتيب الرتب.")
    await member.ban(reason=f"{reason} | {ctx.author}")
    await ctx.send(f"🔨 تم حظر {member.mention} | **السبب:** {reason}")
    await send_mod_log(ctx.guild, "🔨 حظر عضو", f"**العضو:** {member} (`{member.id}`)\n**المشرف:** {ctx.author.mention}\n**السبب:** {reason}", discord.Color.red())


@bot.command(name="unban")
@commands.has_permissions(ban_members=True)
async def unban_cmd(ctx: commands.Context, user_id: int):
    if not await _guard_cmd(ctx, "unban"):
        return
    await ctx.guild.unban(discord.Object(id=user_id), reason=f"By {ctx.author}")
    await ctx.send(f"✅ تم فك الحظر عن `{user_id}`.")


@bot.command(name="kick")
@commands.has_permissions(kick_members=True)
async def kick_cmd(ctx: commands.Context, member: discord.Member, *, reason: str = "بدون سبب"):
    if not await _guard_cmd(ctx, "kick"):
        return
    if not can_moderate(ctx, member):
        return await ctx.send("❌ لا يمكنك طرد هذا العضو بسبب ترتيب الرتب.")
    await member.kick(reason=f"{reason} | {ctx.author}")
    await ctx.send(f"👢 تم طرد {member.mention} | **السبب:** {reason}")
    await send_mod_log(ctx.guild, "👢 طرد عضو", f"**العضو:** {member} (`{member.id}`)\n**المشرف:** {ctx.author.mention}\n**السبب:** {reason}", discord.Color.orange())


@bot.command(name="timeout")
@commands.has_permissions(moderate_members=True)
async def timeout_cmd(ctx: commands.Context, member: discord.Member, duration: str, *, reason: str = "بدون سبب"):
    if not await _guard_cmd(ctx, "timeout"):
        return
    seconds = parse_duration(duration)
    if not seconds or seconds <= 0 or seconds > 28 * 86400:
        return await ctx.send("⚠️ اكتب مدة صحيحة مثل `10m` أو `2h` أو `1d`.")
    if not can_moderate(ctx, member):
        return await ctx.send("❌ لا يمكنك إعطاء تايم أوت لهذا العضو.")
    await member.timeout(discord.utils.utcnow() + datetime.timedelta(seconds=seconds), reason=f"{reason} | {ctx.author}")
    await ctx.send(f"⏳ تم إعطاء تايم أوت لـ {member.mention} لمدة `{duration}` | **السبب:** {reason}")


@bot.command(name="untimeout")
@commands.has_permissions(moderate_members=True)
async def untimeout_cmd(ctx: commands.Context, member: discord.Member):
    if not await _guard_cmd(ctx, "untimeout"):
        return
    await member.timeout(None, reason=f"By {ctx.author}")
    await ctx.send(f"✅ تم فك التايم أوت عن {member.mention}.")


@bot.command(name="warn")
@commands.has_permissions(manage_messages=True)
async def warn_cmd(ctx: commands.Context, member: discord.Member, *, reason: str = "غير محدد"):
    if not await _guard_cmd(ctx, "warn_add"):
        return
    if warns_col is not None:
        warns_col.update_one({"_id": f"{ctx.guild.id}_{member.id}"}, {"$push": {"list": {"reason": reason, "mod": str(ctx.author), "time": int(time.time())}}}, upsert=True)
    await ctx.send(f"⚠️ تم تحذير {member.mention} بسبب: {reason}")


@bot.command(name="warnings")
@commands.has_permissions(manage_messages=True)
async def warnings_cmd(ctx: commands.Context, member: discord.Member):
    if not await _guard_cmd(ctx, "warn_list"):
        return
    doc = warns_col.find_one({"_id": f"{ctx.guild.id}_{member.id}"}) if warns_col is not None else None
    w_list = (doc or {}).get("list", [])
    if not w_list:
        return await ctx.send(f"✅ لا توجد تحذيرات على {member.mention}.")
    lines = [f"`#{i+1}` **{w['reason']}** — `{w['mod']}`" for i, w in enumerate(w_list[-15:])]
    await ctx.send(embed=discord.Embed(title=f"⚠️ تحذيرات {member.display_name}", description="\n".join(lines), color=discord.Color.gold()))


@bot.command(name="clearwarnings")
@commands.has_permissions(administrator=True)
async def clearwarnings_cmd(ctx: commands.Context, member: discord.Member):
    if not await _guard_cmd(ctx, "warn_remove"):
        return
    if warns_col is not None:
        warns_col.delete_one({"_id": f"{ctx.guild.id}_{member.id}"})
    await ctx.send(f"🧹 تم مسح تحذيرات {member.mention}.")


@bot.command(name="clear")
@commands.has_permissions(manage_messages=True)
async def clear_cmd(ctx: commands.Context, amount: int):
    if not await _guard_cmd(ctx, "clear"):
        return
    if amount < 1 or amount > 100:
        return await ctx.send("⚠️ اختر عدداً بين `1` و `100`.")
    deleted = await ctx.channel.purge(limit=amount + 1)
    m = await ctx.send(f"🧹 تم مسح `{max(0, len(deleted)-1)}` رسالة.")
    await asyncio.sleep(3)
    try:
        await m.delete()
    except Exception:
        pass


@bot.command(name="lock")
@commands.has_permissions(manage_channels=True)
async def lock_cmd(ctx: commands.Context, channel: discord.TextChannel = None):
    if not await _guard_cmd(ctx, "lock"):
        return
    target = channel or ctx.channel
    await target.set_permissions(ctx.guild.default_role, send_messages=False)
    await ctx.send(f"🔒 تم قفل {target.mention}.")


@bot.command(name="unlock")
@commands.has_permissions(manage_channels=True)
async def unlock_cmd(ctx: commands.Context, channel: discord.TextChannel = None):
    if not await _guard_cmd(ctx, "unlock"):
        return
    target = channel or ctx.channel
    await target.set_permissions(ctx.guild.default_role, send_messages=True)
    await ctx.send(f"🔓 تم فتح {target.mention}.")


@bot.command(name="slowmode")
@commands.has_permissions(manage_channels=True)
async def slowmode_cmd(ctx: commands.Context, seconds: int):
    if not await _guard_cmd(ctx, "slowmode"):
        return
    if seconds < 0 or seconds > 21600:
        return await ctx.send("⚠️ اختر رقماً بين `0` و `21600`.")
    await ctx.channel.edit(slowmode_delay=seconds)
    await ctx.send(f"⏱️ تم ضبط الوضع البطيء على `{seconds}` ثانية.")


@bot.command(name="role")
@commands.has_permissions(manage_roles=True)
async def role_cmd(ctx: commands.Context, member: discord.Member, role: discord.Role):
    if not await _guard_cmd(ctx, "role"):
        return
    if role in member.roles:
        await member.remove_roles(role)
        await ctx.send(f"➖ تم سحب رتبة **{role.name}** من {member.mention}.")
    else:
        await member.add_roles(role)
        await ctx.send(f"➕ تم إعطاء رتبة **{role.name}** لـ {member.mention}.")


@bot.command(name="nick")
@commands.has_permissions(manage_nicknames=True)
async def nick_cmd(ctx: commands.Context, member: discord.Member, *, nickname: str = None):
    if not await _guard_cmd(ctx, "setnickname"):
        return
    await member.edit(nick=nickname)
    await ctx.send(f"✏️ تم تحديث اسم {member.mention}.")


@bot.command(name="move")
@commands.has_permissions(move_members=True)
async def move_cmd(ctx: commands.Context, member: discord.Member, channel: discord.VoiceChannel = None):
    if not await _guard_cmd(ctx, "move"):
        return
    target_vc = channel or (ctx.author.voice.channel if ctx.author.voice else None)
    if not member.voice or not member.voice.channel:
        return await ctx.send("❌ العضو ليس متواجداً في روم صوتي.")
    if not target_vc:
        return await ctx.send("⚠️ حدد الروم الصوتي المراد النقل إليه.")
    await member.move_to(target_vc)
    await ctx.send(f"🔀 تم نقل {member.mention} إلى {target_vc.mention}.")


@bot.command(name="moveme")
async def moveme_cmd(ctx: commands.Context, channel: discord.VoiceChannel):
    if not await _guard_cmd(ctx, "moveme"):
        return
    if not ctx.author.voice or not ctx.author.voice.channel:
        return await ctx.send("❌ يجب أن تكون في روم صوتي أولاً.")
    await ctx.author.move_to(channel)
    await ctx.send(f"🔀 تم نقلك إلى {channel.mention}.")


@bot.command(name="vkick")
@commands.has_permissions(move_members=True)
async def vkick_cmd(ctx: commands.Context, member: discord.Member):
    if not await _guard_cmd(ctx, "vkick"):
        return
    if not member.voice or not member.voice.channel:
        return await ctx.send("❌ العضو ليس في روم صوتي.")
    await member.move_to(None)
    await ctx.send(f"🔇 تم فصل {member.mention} من الروم الصوتي.")


@bot.command(name="mute")
@commands.has_permissions(manage_roles=True)
async def mute_cmd(ctx: commands.Context, member: discord.Member):
    if not await _guard_cmd(ctx, "mute_text"):
        return
    m_role = discord.utils.get(ctx.guild.roles, name="Muted")
    if not m_role:
        m_role = await ctx.guild.create_role(name="Muted")
        for ch in ctx.guild.text_channels:
            try:
                await ch.set_permissions(m_role, send_messages=False)
            except Exception:
                pass
    await member.add_roles(m_role)
    await ctx.send(f"🤐 تم إعطاء إسكات كتابي لـ {member.mention}.")


@bot.command(name="unmute")
@commands.has_permissions(manage_roles=True)
async def unmute_cmd(ctx: commands.Context, member: discord.Member):
    if not await _guard_cmd(ctx, "unmute_text"):
        return
    m_role = discord.utils.get(ctx.guild.roles, name="Muted")
    if m_role and m_role in member.roles:
        await member.remove_roles(m_role)
    await ctx.send(f"🔊 تم فك الإسكات الكتابي عن {member.mention}.")


@bot.command(name="vmute")
@commands.has_permissions(mute_members=True)
async def vmute_cmd(ctx: commands.Context, member: discord.Member):
    if not await _guard_cmd(ctx, "mute_voice"):
        return
    if not member.voice:
        return await ctx.send("❌ العضو ليس في روم صوتي.")
    await member.edit(mute=True)
    await ctx.send(f"🎙️ تم إسكات {member.mention} صوتياً.")


@bot.command(name="vunmute")
@commands.has_permissions(mute_members=True)
async def vunmute_cmd(ctx: commands.Context, member: discord.Member):
    if not await _guard_cmd(ctx, "unmute_voice"):
        return
    if not member.voice:
        return await ctx.send("❌ العضو ليس في روم صوتي.")
    await member.edit(mute=False)
    await ctx.send(f"🎙️ تم فك الإسكات الصوتي عن {member.mention}.")


@bot.command(name="prison")
@commands.has_permissions(manage_roles=True)
async def prison_cmd(ctx: commands.Context, member: discord.Member):
    if not await _guard_cmd(ctx, "prison"):
        return
    p_role = discord.utils.get(ctx.guild.roles, name="Prison")
    if not p_role:
        p_role = await ctx.guild.create_role(name="Prison", color=discord.Color.dark_gray())
        for ch in ctx.guild.channels:
            try:
                await ch.set_permissions(p_role, send_messages=False, view_channel=False)
            except Exception:
                pass
    await member.add_roles(p_role)
    await ctx.send(f"🔒 تم سجن {member.mention}.")


@bot.command(name="unprison")
@commands.has_permissions(manage_roles=True)
async def unprison_cmd(ctx: commands.Context, member: discord.Member):
    if not await _guard_cmd(ctx, "unprison"):
        return
    p_role = discord.utils.get(ctx.guild.roles, name="Prison")
    if p_role and p_role in member.roles:
        await member.remove_roles(p_role)
    await ctx.send(f"🔓 تم فك السجن عن {member.mention}.")


@bot.command(name="temprole")
@commands.has_permissions(manage_roles=True)
async def temprole_cmd(ctx: commands.Context, member: discord.Member, role: discord.Role, duration: str):
    if not await _guard_cmd(ctx, "temprole_add"):
        return
    secs = parse_duration(duration)
    if not secs or secs < 5:
        return await ctx.send("⚠️ حدد مدة صحيحة مثل `10m` أو `2h` أو `1d`.")
    await member.add_roles(role, reason=f"Temp role by {ctx.author}")
    exp = int(time.time() + secs)
    if temproles_col is not None:
        temproles_col.insert_one({"guild_id": str(ctx.guild.id), "user_id": str(member.id), "role_id": str(role.id), "expires_at": exp})
    await ctx.send(f"⏳ تم إعطاء رتبة **{role.name}** لـ {member.mention} حتى <t:{exp}:R>.")

    async def _remove_later():
        await asyncio.sleep(secs)
        try:
            g = bot.get_guild(ctx.guild.id)
            m = g.get_member(member.id) if g else None
            r = g.get_role(role.id) if g else None
            if m and r and r in m.roles:
                await m.remove_roles(r, reason="Temp role expired")
            if temproles_col is not None:
                temproles_col.delete_many({"guild_id": str(ctx.guild.id), "user_id": str(member.id), "role_id": str(role.id)})
        except Exception:
            pass

    asyncio.create_task(_remove_later())


@bot.command(name="temproles")
@commands.has_permissions(manage_roles=True)
async def temproles_cmd(ctx: commands.Context, member: discord.Member = None):
    if not await _guard_cmd(ctx, "temprole_list"):
        return
    query = {"guild_id": str(ctx.guild.id)}
    if member:
        query["user_id"] = str(member.id)
    docs = list(temproles_col.find(query)) if temproles_col is not None else []
    if not docs:
        return await ctx.send("📭 لا توجد رتب مؤقتة مسجلة حالياً.")
    lines = [f"<@{d['user_id']}> — <@&{d['role_id']}> (ينتهي <t:{d['expires_at']}:R>)" for d in docs[:20]]
    await ctx.send(embed=discord.Embed(title="⏳ الرتب المؤقتة", description="\n".join(lines), color=discord.Color.purple()))


@bot.command(name="remtemprole")
@commands.has_permissions(manage_roles=True)
async def remtemprole_cmd(ctx: commands.Context, member: discord.Member, role: discord.Role):
    if not await _guard_cmd(ctx, "temprole_remove"):
        return
    if role in member.roles:
        await member.remove_roles(role)
    if temproles_col is not None:
        temproles_col.delete_many({"guild_id": str(ctx.guild.id), "user_id": str(member.id), "role_id": str(role.id)})
    await ctx.send(f"🗑️ تم إزالة الرتبة المؤقتة **{role.name}** من {member.mention}.")


@bot.command(name="modlist")
@commands.has_permissions(moderate_members=True)
async def modlist_cmd(ctx: commands.Context):
    if not await _guard_cmd(ctx, "modlist"):
        return
    p_role = discord.utils.get(ctx.guild.roles, name="Prison")
    m_role = discord.utils.get(ctx.guild.roles, name="Muted")
    prisoners = [m.mention for m in ctx.guild.members if p_role and p_role in m.roles]
    muted = [m.mention for m in ctx.guild.members if m_role and m_role in m.roles]
    timed_out = [m.mention for m in ctx.guild.members if m.timed_out_until and m.timed_out_until > discord.utils.utcnow()]
    desc = (
        f"**🔒 المسجونون:** {', '.join(prisoners) or 'لا يوجد'}\n"
        f"**🤐 الإسكات الكتابي:** {', '.join(muted) or 'لا يوجد'}\n"
        f"**⏳ التايم أوت:** {', '.join(timed_out) or 'لا يوجد'}"
    )
    await ctx.send(embed=discord.Embed(title="📋 قائمة العقوبات الحالية", description=desc, color=discord.Color.dark_theme()))


@bot.command(name="rar")
@commands.has_permissions(manage_roles=True)
async def rar_cmd(ctx: commands.Context, member: discord.Member):
    if not await _guard_cmd(ctx, "rar"):
        return
    if not can_moderate(ctx, member):
        return await ctx.send("❌ لا يمكنك إزالة رتب هذا العضو.")
    removable = [r for r in member.roles if r != ctx.guild.default_role and r.is_assignable()]
    if not removable:
        return await ctx.send("ℹ️ لا توجد رتب قابلة للإزالة على هذا العضو.")
    await member.remove_roles(*removable, reason=f"Remove all roles by {ctx.author}")
    await ctx.send(f"🧹 تم إزالة جميع الرتب القابلة للإزالة من {member.mention}.")


# ---------- النسخة الاحتياطية (Backup & Restore) ----------
@bot.command(name="backup")
@commands.has_permissions(administrator=True)
async def backup_cmd(ctx: commands.Context):
    g = ctx.guild
    snap = {
        "guild_id": str(g.id),
        "created_at": int(time.time()),
        "roles": [{"name": r.name, "color": r.color.value, "hoist": r.hoist, "mentionable": r.mentionable, "permissions": r.permissions.value} for r in g.roles if r != g.default_role],
        "channels": [{"name": c.name, "type": str(c.type), "category": c.category.name if c.category else None} for c in g.channels],
    }
    if backups_col is not None:
        backups_col.insert_one(snap)
        all_docs = list(backups_col.find({"guild_id": str(g.id)}).sort("created_at", -1))
        for old_doc in all_docs[30:]:
            backups_col.delete_one({"_id": old_doc["_id"]})
    await ctx.send(f"💾 تم حفظ نسخة احتياطية جديدة للسيرفر (`{len(snap['roles'])}` رتبة و `{len(snap['channels'])}` قناة — يُحتفظ بآخر 30 نسخة).")


@bot.command(name="restore")
@commands.has_permissions(administrator=True)
async def restore_cmd(ctx: commands.Context):
    doc = backups_col.find_one({"guild_id": str(ctx.guild.id)}, sort=[("created_at", -1)]) if backups_col is not None else None
    if not doc:
        return await ctx.send("❌ لا توجد نسخة احتياطية محفوظة لهذا السيرفر.")
    await ctx.send("♻️ جاري استرجاع الرتب والقنوات المفقودة من أحدث نسخة احتياطية...")
    existing_roles = {r.name for r in ctx.guild.roles}
    restored_roles = 0
    for r_info in doc.get("roles", []):
        if r_info["name"] not in existing_roles:
            try:
                await ctx.guild.create_role(
                    name=r_info["name"],
                    color=discord.Color(r_info.get("color", 0)),
                    hoist=r_info.get("hoist", False),
                    mentionable=r_info.get("mentionable", False),
                    permissions=discord.Permissions(r_info.get("permissions", 0)),
                )
                restored_roles += 1
            except Exception:
                pass
    existing_ch = {c.name for c in ctx.guild.channels}
    restored_ch = 0
    for c_info in doc.get("channels", []):
        if c_info["name"] not in existing_ch and c_info.get("type") == "text":
            try:
                await ctx.guild.create_text_channel(name=c_info["name"])
                restored_ch += 1
            except Exception:
                pass
    await ctx.send(f"✅ تم الاسترجاع: تمت إضافة `{restored_roles}` رتبة و `{restored_ch}` روم نصي.")


# ---------- ألعاب التسلية ----------
@bot.command(name="roulette")
async def roulette_cmd(ctx: commands.Context, *players: discord.Member):
    pool = list(players) if players else [m for m in ctx.guild.members if not m.bot]
    if len(pool) < 2:
        return await ctx.send("⚠️ نحتاج لاعبين اثنين على الأقل للروليت (مثال: `!roulette @عضو1 @عضو2`).")
    chosen = random.choice(pool)
    await ctx.send(embed=discord.Embed(title="🎡 لعبة الروليت", description=f"دارت العجلة ووقع الاختيار على: {chosen.mention} 🎯", color=discord.Color.gold()))


@bot.command(name="ttt")
async def ttt_cmd(ctx: commands.Context, opponent: discord.Member):
    if opponent.bot or opponent.id == ctx.author.id:
        return await ctx.send("⚠️ اختر عضواً حقيقياً غير نفسك للعب إكس-أو.")
    board = ["⬜"] * 9
    turn_id = ctx.author.id

    class TTTView(View):
        def __init__(self):
            super().__init__(timeout=120)
            self.rebuild()

        def rebuild(self):
            self.clear_items()
            for idx in range(9):
                btn = discord.ui.Button(label="⬜" if board[idx] == "⬜" else board[idx], row=idx // 3, style=discord.ButtonStyle.secondary)

                async def _click(inter: discord.Interaction, pos=idx):
                    nonlocal turn_id
                    if inter.user.id != turn_id:
                        return await inter.response.send_message("⏳ ليس دورك الآن!", ephemeral=True)
                    if board[pos] != "⬜":
                        return await inter.response.send_message("⚠️ الخانة محجوزة!", ephemeral=True)
                    mark = "❌" if turn_id == ctx.author.id else "⭕"
                    board[pos] = mark
                    wins = [(0,1,2),(3,4,5),(6,7,8),(0,3,6),(1,4,7),(2,5,8),(0,4,8),(2,4,6)]
                    winner = None
                    for a, b, c in wins:
                        if board[a] != "⬜" and board[a] == board[b] == board[c]:
                            winner = inter.user
                            break
                    if winner:
                        for item in self.children:
                            item.disabled = True
                        await inter.response.edit_message(content=f"🏆 فاز {winner.mention} ({mark}) في إكس-أو!", view=self)
                    elif "⬜" not in board:
                        for item in self.children:
                            item.disabled = True
                        await inter.response.edit_message(content="🤝 تعادل في لعبة إكس-أو!", view=self)
                    else:
                        turn_id = opponent.id if turn_id == ctx.author.id else ctx.author.id
                        self.rebuild()
                        await inter.response.edit_message(content=f"🎮 الدور الآن على: <@{turn_id}>", view=self)

                btn.callback = _click
                self.add_item(btn)

    await ctx.send(f"🎮 بدأت لعبة إكس-أو بين {ctx.author.mention} (❌) و {opponent.mention} (⭕) — الدور على {ctx.author.mention}", view=TTTView())


@bot.command(name="mafia")
async def mafia_cmd(ctx: commands.Context, *players: discord.Member):
    pool = list(players) if players else [m for m in ctx.guild.members if not m.bot]
    if len(pool) < 3:
        return await ctx.send("⚠️ نحتاج 3 لاعبين على الأقل للمافيا (مثال: `!mafia @م1 @م2 @م3`).")
    mafia_mem = random.choice(pool)
    roles_lines = [f"{m.mention}: **{'🕵️ مافيا' if m.id == mafia_mem.id else '👤 مواطن'}**" for m in pool]
    await ctx.send(embed=discord.Embed(title="🕵️ جولة مافيا سريعة", description="تم توزيع الأدوار سرياً للبدء:\n\n" + "\n".join(roles_lines), color=discord.Color.dark_red()))


@bot.command(name="hideandseek")
async def hide_seek_cmd(ctx: commands.Context, *players: discord.Member):
    pool = list(players) if players else [m for m in ctx.guild.members if not m.bot]
    if len(pool) < 2:
        return await ctx.send("⚠️ نحتاج لاعبين اثنين على الأقل للغميضة.")
    seeker = random.choice(pool)
    await ctx.send(embed=discord.Embed(title="🙈 لعبة الغميضة", description=f"الباحث هو {seeker.mention}! أمام البقية 30 ثانية للاختباء.", color=discord.Color.teal()))


# ---------- أوامر سابقة وأوامر السلاش ----------
@bot.command(name="say")
@commands.has_permissions(manage_messages=True)
async def say_cmd(ctx: commands.Context, *, text: str):
    try:
        await ctx.message.delete()
    except Exception:
        pass
    await ctx.send(text)


@bot.command(name="embed")
@commands.has_permissions(manage_messages=True)
async def embed_cmd(ctx: commands.Context, *, text: str):
    try:
        await ctx.message.delete()
    except Exception:
        pass
    await ctx.send(embed=discord.Embed(description=text, color=discord.Color.blurple()))


class GiveawayJoinView(View):
    def __init__(self, msg_id: int):
        super().__init__(timeout=None)
        self.msg_id = msg_id

    @discord.ui.button(label="🎉 دخول السحب", style=discord.ButtonStyle.success, custom_id="t31_gw_join")
    async def join_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        gw = active_giveaways.get(self.msg_id)
        if not gw or gw.get("ended"):
            return await interaction.response.send_message("⌛ انتهى هذا القيف أواي.", ephemeral=True)
        req_role = int(gw.get("required_role_id") or 0)
        if req_role and not any(r.id == req_role for r in interaction.user.roles):
            return await interaction.response.send_message(f"❌ يتطلب رتبة <@&{req_role}>.", ephemeral=True)
        entries = gw["entries"]
        if interaction.user.id in entries:
            entries.remove(interaction.user.id)
            await interaction.response.send_message("❎ تم إلغاء مشاركتك.", ephemeral=True)
        else:
            entries.add(interaction.user.id)
            await interaction.response.send_message(f"✅ تم تسجيل دخولك! (المشاركون: `{len(entries)}`)", ephemeral=True)


async def run_giveaway_timer(channel: discord.TextChannel, msg_id: int, seconds: int):
    await asyncio.sleep(seconds)
    gw = active_giveaways.get(msg_id)
    if gw and not gw.get("ended"):
        await finish_giveaway(channel, msg_id)


async def finish_giveaway(channel: discord.TextChannel, msg_id: int):
    gw = active_giveaways.get(msg_id)
    if not gw:
        return
    gw["ended"] = True
    participants = list(gw["entries"])
    prize = gw["prize"]
    winners_count = gw["winners_count"]
    try:
        gw_msg = await channel.fetch_message(msg_id)
    except Exception:
        gw_msg = None
    if not participants:
        if gw_msg:
            await gw_msg.edit(embed=discord.Embed(title="🎁 انتهى القيف أواي", description=f"**الجائزة:** {prize}\n❌ لا مشاركين.", color=discord.Color.red()), view=None)
        return
    chosen = random.sample(participants, min(winners_count, len(participants)))
    mentions = ", ".join(f"<@{u}>" for u in chosen)
    if gw_msg:
        await gw_msg.edit(embed=discord.Embed(title="🎉 انتهى القيف أواي!", description=f"**الجائزة:** {prize}\n**الفائزون:** {mentions}", color=discord.Color.green()), view=None)
    await channel.send(f"🎊 مبروك للفائزين: {mentions} في قيف أواي **{prize}**!")


@bot.command(name="giveaway")
@commands.has_permissions(manage_guild=True)
async def giveaway_cmd(ctx: commands.Context, duration: str, winners: int, *, prize: str):
    seconds = parse_duration(duration)
    if not seconds or seconds < 5:
        return await ctx.send("⚠️ حدد مدة صحيحة مثل `30s`، `10m`، `2h`، `1d`.")
    req_role = 0
    m_role = re.match(r"^<@&(\d+)>\s+(.+)$", prize.strip())
    if m_role:
        req_role = int(m_role.group(1))
        prize = m_role.group(2)
    end_ts = int(time.time() + seconds)
    desc = f"**الجائزة:** {prize}\n**عدد الفائزين:** `{winners}`\n**ينتهي:** <t:{end_ts}:R>\n**المستضيف:** {ctx.author.mention}"
    if req_role:
        desc += f"\n**الرتبة المطلوبة:** <@&{req_role}>"
    msg = await ctx.send(embed=discord.Embed(title="🎁 قيف أواي جديد!", description=desc, color=discord.Color.gold()))
    await msg.edit(view=GiveawayJoinView(msg.id))
    active_giveaways[msg.id] = {"prize": prize, "entries": set(), "winners_count": winners, "required_role_id": req_role, "ended": False}
    asyncio.create_task(run_giveaway_timer(ctx.channel, msg.id, seconds))


@bot.command(name="reroll")
@commands.has_permissions(manage_guild=True)
async def reroll_cmd(ctx: commands.Context, message_id: int):
    gw = active_giveaways.get(message_id)
    if not gw or not gw.get("entries"):
        return await ctx.send("⚠️ لا يوجد مشاركون لهذا القيف أواي.")
    winner = random.choice(list(gw["entries"]))
    await ctx.send(f"🔄 الفائز البديل في قيف أواي **{gw['prize']}** هو: <@{winner}>!")


@bot.command(name="gend")
@commands.has_permissions(manage_guild=True)
async def gend_cmd(ctx: commands.Context, message_id: int):
    gw = active_giveaways.get(message_id)
    if not gw or gw.get("ended"):
        return await ctx.send("⚠️ القيف أواي منتهٍ أو غير موجود.")
    await finish_giveaway(ctx.channel, message_id)


@bot.command(name="rank")
async def rank_cmd(ctx: commands.Context, member: discord.Member = None):
    target = member or ctx.author
    data = get_user_level_data(ctx.guild.id, target.id)
    await ctx.send(f"📊 **{target.display_name}** — المستوى: `{data['level']}` | XP: `{data['xp']}/100`")


@bot.command(name="voice")
async def voice_panel(ctx):
    if not ctx.author.guild_permissions.administrator:
        return await ctx.send("❌ هذا الأمر للإدارة فقط.")
    embed = discord.Embed(
        title="رومات صوتية مؤقتة",
        description=(
            "ادخل روم الإنشاء، والبوت بيجهز لك روم صوتي خاص تلقائياً.\n\n"
            "أنت المتحكم الكامل بالروم من خلال الأزرار هنا: تقدر تقفل وتفتح، تخفي وتظهر، تحظر وتفك الحظر، طرد بدون فصل، تغيّر الاسم، تحدد عدد الأعضاء، تسحب بوت ميوزك، تنقل الملكية، وتفعل حماية إدارة.\n\n"
            "🛡️ حماية الإدارة تمنع أي دخول غير مصرح، ويصلك طلب قبول أو رفض قبل السماح بالدخول."
        ),
        color=discord.Color.dark_purple(),
    )
    embed.set_footer(text="Temporary Voice Rooms • Owner Control Panel")
    await ctx.send(embed=embed, view=VoiceControlView())


@bot.tree.command(name="ticket", description="إنشاء أو إرسال بنل التذاكر")
@discord.app_commands.describe(image_url="رابط صورة اختياري", panel_name="اسم البنل من الداش بورد (اختياري)")
async def slash_ticket_setup(interaction: discord.Interaction, image_url: str = None, panel_name: str = None):
    if not interaction.user.guild_permissions.administrator:
        return await interaction.response.send_message("❌ هذا الأمر مخصص للإدارة فقط!", ephemeral=True)
    cfg = get_guild_config(interaction.guild.id)
    panels = cfg.get("ticket_panels") or [DEFAULT_PANEL_ITEM]
    chosen = panels[0]
    if panel_name:
        for p in panels:
            if p.get("name", "").strip().lower() == panel_name.strip().lower():
                chosen = p
                break
    p_copy = copy.deepcopy(chosen)
    if image_url:
        p_copy["image_url"] = image_url
    sent_msg = await interaction.channel.send(embed=build_panel_embed(p_copy), view=MainTicketView(p_copy))
    for p in cfg["ticket_panels"]:
        if p.get("id") == chosen.get("id"):
            p["sent_channel_id"] = interaction.channel.id
            p["sent_message_id"] = sent_msg.id
    save_guild_config(interaction.guild.id, cfg)
    await interaction.response.send_message("✅ تم إرسال بنل التذاكر بنجاح!", ephemeral=True)


@bot.tree.command(name="add", description="إضافة عضو إلى التكت الحالي")
@discord.app_commands.describe(member="العضو المراد إضافته")
async def slash_add(interaction: discord.Interaction, member: discord.Member):
    await interaction.channel.set_permissions(member, read_messages=True, send_messages=True, attach_files=True, embed_links=True)
    await interaction.response.send_message(f"✅ تم إضافة {member.mention} إلى التكت.")


@bot.tree.command(name="remove", description="إزالة عضو من التكت الحالي")
@discord.app_commands.describe(member="العضو المراد إزالته")
async def slash_remove(interaction: discord.Interaction, member: discord.Member):
    await interaction.channel.set_permissions(member, overwrite=None)
    await interaction.response.send_message(f"🚫 تم إزالة {member.mention} من التكت.")


@bot.tree.command(name="rename", description="إعادة تسمية التكت الحالي")
@discord.app_commands.describe(new_name="اسم التكت الجديد")
async def slash_rename(interaction: discord.Interaction, new_name: str):
    await interaction.channel.edit(name=new_name)
    await interaction.response.send_message(f"✏️ تم تغيير اسم التكت إلى: `{new_name}`")


@bot.tree.command(name="close", description="إغلاق وحذف التكت الحالي")
async def slash_close(interaction: discord.Interaction):
    if not interaction.user.guild_permissions.manage_channels:
        return await interaction.response.send_message("❌ عذراً، الإدارة فقط هي من تستطيع إغلاق التكت!", ephemeral=True)
    await interaction.response.send_message("🛑 سيتم حذف التكت خلال 3 ثوانٍ...")
    await asyncio.sleep(3)
    try:
        await interaction.channel.delete()
    except Exception:
        pass


@bot.tree.command(name="lock", description="قفل الروم الحالي")
async def slash_lock(interaction: discord.Interaction):
    if not interaction.user.guild_permissions.manage_channels:
        return
    await interaction.channel.set_permissions(interaction.guild.default_role, send_messages=False)
    await interaction.response.send_message("🔒 تم قفل الروم بنجاح.")


@bot.tree.command(name="unlock", description="فتح الروم الحالي")
async def slash_unlock(interaction: discord.Interaction):
    if not interaction.user.guild_permissions.manage_channels:
        return
    await interaction.channel.set_permissions(interaction.guild.default_role, send_messages=True)
    await interaction.response.send_message("🔓 تم فتح الروم بنجاح.")


@bot.tree.command(name="warn", description="تحذير عضو في السيرفر")
@discord.app_commands.describe(member="العضو", reason="السبب")
async def slash_warn(interaction: discord.Interaction, member: discord.Member, reason: str = "غير محدد"):
    if not interaction.user.guild_permissions.manage_messages:
        return await interaction.response.send_message("❌ لا تمتلك الصلاحية لاستخدام هذا الأمر.", ephemeral=True)
    if warns_col is not None:
        warns_col.update_one({"_id": f"{interaction.guild.id}_{member.id}"}, {"$push": {"list": {"reason": reason, "mod": str(interaction.user), "time": int(time.time())}}}, upsert=True)
    await interaction.response.send_message(f"⚠️ تم تحذير {member.mention} بسبب: {reason}")


@bot.tree.command(name="prison", description="سجن عضو في السيرفر")
@discord.app_commands.describe(member="العضو المراد سجنه")
async def slash_prison(interaction: discord.Interaction, member: discord.Member):
    if not interaction.user.guild_permissions.manage_roles:
        return await interaction.response.send_message("❌ لا تمتلك صلاحية إدارة الرتب.", ephemeral=True)
    prison_role = discord.utils.get(interaction.guild.roles, name="Prison")
    if not prison_role:
        prison_role = await interaction.guild.create_role(name="Prison", color=discord.Color.dark_gray())
        for channel in interaction.guild.channels:
            try:
                await channel.set_permissions(prison_role, send_messages=False)
            except Exception:
                pass
    await member.add_roles(prison_role)
    await interaction.response.send_message(f"🔒 تم سجن {member.mention} بنجاح!")


@bot.event
async def on_ready():
    cfg_any = memory_configs or {}
    for g_dict in cfg_any.values():
        for p in (g_dict.get("ticket_panels") or []):
            bot.add_view(MainTicketView(p))
    bot.add_view(MainTicketView())
    bot.add_view(TicketControlView())
    bot.add_view(VoiceControlView())
    try:
        synced = await bot.tree.sync()
        print(f"Synced {len(synced)} slash commands successfully.")
    except Exception as e:
        print(e)
    print(f"Logged in as {bot.user.name} - Ready & Online!")


# ---------- لوحة التحكم (Flask Dashboard) ----------
app = Flask(__name__)
app.secret_key = SECRET_KEY

LOGIN_HTML = """
<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>T31 Dashboard</title>
<style>
  body { font-family: 'Segoe UI', Tahoma, sans-serif; background: radial-gradient(circle at top, #1e293b, #090d16); color: #f8fafc; display:flex; justify-content:center; align-items:center; min-height:100vh; margin:0; }
  .card { background: rgba(30, 41, 59, 0.9); border: 1px solid #334155; padding: 40px; border-radius: 20px; text-align:center; max-width:440px; width:90%; }
  a.btn { display:inline-block; margin-top:20px; background: #5865F2; color:#fff; padding:13px 26px; border-radius:12px; text-decoration:none; font-weight:bold; }
</style>
</head>
<body>
  <div class="card">
    <h1>⚡ لوحة تحكم T31</h1>
    <p style="color:#94a3b8;">تحكم كامل في البنلات المتعددة للتذاكر، الاستمارات، الألوان، البلاغات، الرياكشن رولز، التقديمات، النسخ الاحتياطي، الإمبدات، والحماية.</p>
    <a class="btn" href="/login">تسجيل الدخول عبر Discord</a>
  </div>
</body>
</html>
"""

GUILDS_HTML = """
<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>اختر السيرفر</title>
<style>
  body { font-family: 'Segoe UI', Tahoma, sans-serif; background: #0b1120; color: #f8fafc; padding: 30px 16px; margin:0; }
  .grid { display:grid; grid-template-columns: repeat(auto-fill, minmax(250px, 1fr)); gap:16px; max-width:1000px; margin:20px auto; }
  .guild { background:#1e293b; border:1px solid #334155; padding:20px; border-radius:14px; display:flex; flex-direction:column; justify-content:space-between; }
  .guild a { margin-top:16px; text-align:center; background:#5865F2; color:#fff; padding:10px; border-radius:9px; text-decoration:none; font-weight:bold; }
</style>
</head>
<body>
  <h2 style="text-align:center;">اختر السيرفر لإدارته</h2>
  <div class="grid">
    {% for g in guilds %}
      <div class="guild">
        <div><strong>{{ g.name }}</strong><br><small style="color:#94a3b8;">ID: {{ g.id }}</small></div>
        <a href="/guild/{{ g.id }}">إدارة السيرفر</a>
      </div>
    {% endfor %}
  </div>
</body>
</html>
"""

DASH_HTML = """
<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>إدارة {{ guild_id }}</title>
<style>
  * { box-sizing: border-box; }
  body { font-family: 'Segoe UI', Tahoma, sans-serif; background: #090d16; color: #f1f5f9; margin: 0; display: flex; min-height: 100vh; }
  .sidebar { width: 250px; background: #111827; border-left: 1px solid #1f2937; padding: 16px 10px; flex-shrink: 0; }
  .tab-btn { display: block; width: 100%; text-align: right; background: transparent; color: #cbd5e1; border: none; padding: 10px 12px; border-radius: 10px; font-size: 13.5px; cursor: pointer; margin-bottom: 5px; }
  .tab-btn:hover, .tab-btn.active { background: #1e293b; color: #fff; border-right: 3px solid #8A43F9; }
  .main { flex: 1; padding: 20px; max-width: 1040px; }
  .alert { background: #065f46; border: 1px solid #10b981; padding: 12px 16px; border-radius: 10px; margin-bottom: 16px; }
  .card { background: #111827; border: 1px solid #1f2937; border-radius: 15px; padding: 18px; margin-bottom: 16px; }
  .card h3 { margin-top: 0; color: #c084fc; border-bottom: 1px solid #1f2937; padding-bottom: 8px; }
  .grid-2 { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
  .grid-3 { display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 12px; }
  label { display: block; font-size: 12.5px; color: #94a3b8; margin-top: 9px; margin-bottom: 4px; }
  input, select, textarea { width: 100%; padding: 8px 10px; background: #090d16; border: 1px solid #334155; border-radius: 8px; color: #fff; font-size: 13.5px; }
  .tab-panel { display: none; }
  .tab-panel.active { display: block; }
  .color-row, .panel-box { border: 1px solid #263244; background: #0c1322; padding: 12px; border-radius: 12px; margin-bottom: 12px; }
  .color-row { display: grid; grid-template-columns: 2fr 1fr auto; gap: 8px; align-items: end; padding: 8px; }
  .btn-save { background: linear-gradient(135deg, #10b981, #059669); color: #fff; border: none; padding: 13px; border-radius: 10px; font-size: 15px; font-weight: bold; cursor: pointer; width: 100%; margin-top: 8px; }
  .btn-add { background: #3b82f6; color: #fff; border: none; padding: 8px 13px; border-radius: 8px; cursor: pointer; font-weight: bold; margin-bottom: 10px; font-size: 13px; }
  .btn-del { background: #ef4444; color: #fff; border: none; padding: 8px 11px; border-radius: 8px; cursor: pointer; font-size: 12.5px; }
  .btn-mini { background: #8A43F9; color: #fff; border: none; padding: 7px 11px; border-radius: 8px; cursor: pointer; font-size: 12.5px; margin-left: 6px; }
  @media (max-width: 768px) {
    body { flex-direction: column; }
    .sidebar { width: 100%; border-left: none; border-bottom: 1px solid #1f2937; display: flex; overflow-x: auto; gap: 6px; padding: 10px; }
    .tab-btn { white-space: nowrap; width: auto; margin: 0; }
    .grid-2, .grid-3, .color-row { grid-template-columns: 1fr; }
  }
</style>
</head>
<body>

<div class="sidebar">
  <div style="font-weight:bold; font-size:17px; color:#c084fc; padding:6px 10px 14px;">⚡ T31 Control</div>
  <button type="button" class="tab-btn active" onclick="openTab('tickets', this)">🎫 التذاكر والبنلات</button>
  <button type="button" class="tab-btn" onclick="openTab('reports', this)">🚨 البلاغات والتقديمات</button>
  <button type="button" class="tab-btn" onclick="openTab('roles_auto', this)">🎭 الرياكشن رولز والآلي</button>
  <button type="button" class="tab-btn" onclick="openTab('embeds', this)">📨 رسائل الأمبد</button>
  <button type="button" class="tab-btn" onclick="openTab('commands_ctrl', this)">🎛️ التحكم بالأوامر</button>
  <button type="button" class="tab-btn" onclick="openTab('general', this)">⚙️ الرومات والرتب</button>
  <button type="button" class="tab-btn" onclick="openTab('aliases', this)">⌨️ الاختصارات</button>
  <button type="button" class="tab-btn" onclick="openTab('welcome', this)">👋 الترحيب والمستويات</button>
  <button type="button" class="tab-btn" onclick="openTab('security', this)">🛡️ الرقابة والحماية</button>
  <button type="button" class="tab-btn" onclick="openTab('giveaway', this)">🎁 القيف أواي</button>
</div>

<div class="main">
  <a href="/dashboard" style="color:#93c5fd; text-decoration:none; font-size:13px;">← العودة للسيرفرات</a>
  <h2 style="margin:6px 0 14px;">لوحة تحكم السيرفر ({{ guild_id }})</h2>
  {% if msg %}<div class="alert">{{ msg }}</div>{% endif %}

  <form method="POST" action="/guild/{{ guild_id }}">
    <input type="hidden" name="form_type" value="save_settings">

    <!-- تبويب التذاكر والبنلات المتعددة -->
    <div id="tab-tickets" class="tab-panel active">
      <div class="card">
        <h3>🎛️ إدارة بنلات التذاكر (إضافة، نسخ، تعديل، حذف، أو إرسال/تحديث)</h3>
        <button type="button" class="btn-add" onclick="addPanelCard()">➕ إنشاء بنل تذاكر جديد</button>
        <div id="panels-container">
          {% for p in cfg.ticket_panels %}
          <div class="panel-box">
            <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px;">
              <strong>البنل: {{ p.name }} (ID: {{ p.id }})</strong>
              <div>
                <button type="button" class="btn-mini" onclick="clonePanelCard(this)">📋 Clone</button>
                <button type="submit" name="action_panel_send" value="{{ p.id }}" class="btn-mini" style="background:#10b981;">📤 Send / Update</button>
                <button type="button" class="btn-del" onclick="this.closest('.panel-box').remove()">🗑️ Delete</button>
              </div>
            </div>
            <input type="hidden" name="panel_id[]" value="{{ p.id }}">
            <input type="hidden" name="panel_sent_ch[]" value="{{ p.sent_channel_id or 0 }}">
            <input type="hidden" name="panel_sent_msg[]" value="{{ p.sent_message_id or 0 }}">
            <div class="grid-3">
              <div><label>اسم البنل (Rename)</label><input name="panel_name[]" value="{{ p.name }}"></div>
              <div><label>عنوان البنل</label><input name="panel_title[]" value="{{ p.title }}"></div>
              <div><label>لون الإيمبد (Hex)</label><input name="panel_color[]" value="{{ p.color }}"></div>
            </div>
            <label>وصف البنل</label>
            <textarea name="panel_description[]" rows="2">{{ p.description }}</textarea>
            <div class="grid-3">
              <div><label>رابط صورة البنل (اختياري)</label><input name="panel_image[]" value="{{ p.image_url or '' }}"></div>
              <div>
                <label>نمط العرض</label>
                <select name="panel_style[]">
                  <option value="dropdown" {% if p.style != 'buttons' %}selected{% endif %}>قائمة منسدلة (DropDown)</option>
                  <option value="buttons" {% if p.style == 'buttons' %}selected{% endif %}>أزرار مباشرة (Buttons)</option>
                </select>
              </div>
              <div><label>روم الترانسكريبت ID</label><input name="panel_transcript_ch[]" value="{{ p.transcript_channel_id or 0 }}"></div>
            </div>
            <label>الأقسام المفعّلة في هذا البنل (مفصولة بفاصلة: وسيط, تطوير, ألوان, دعم)</label>
            <input name="panel_categories[]" value="{{ (p.categories or ['وسيط','تطوير','ألوان','دعم']) | join(', ') }}">
            <div class="grid-2">
              <div><label>رتبة الوسيط / تطوير / ألوان / دعم (IDs مفصولة بفاصلة)</label><input name="panel_roles_csv[]" value="{{ p.role_ids['وسيط'] }}, {{ p.role_ids['تطوير'] }}, {{ p.role_ids['ألوان'] }}, {{ p.role_ids['دعم'] }}"></div>
              <div><label>كاتيجوري الوسيط / تطوير / ألوان / دعم (IDs مفصولة بفاصلة)</label><input name="panel_cats_csv[]" value="{{ p.category_ids['وسيط'] }}, {{ p.category_ids['تطوير'] }}, {{ p.category_ids['ألوان'] }}, {{ p.category_ids['دعم'] }}"></div>
            </div>
          </div>
          {% endfor %}
        </div>
      </div>

      <div class="card">
        <h3>📝 تعديل أسئلة الاستمارات (Modals)</h3>
        <label>أسئلة الوسيط (4 أسئلة)</label>
        <div class="grid-2">
          <input name="mm_q1" value="{{ cfg.modals['وسيط'].q1 }}">
          <input name="mm_q2" value="{{ cfg.modals['وسيط'].q2 }}">
          <input name="mm_q3" value="{{ cfg.modals['وسيط'].q3 }}">
          <input name="mm_q4" value="{{ cfg.modals['وسيط'].q4 }}">
        </div>
        <label>أسئلة التطوير (4 أسئلة)</label>
        <div class="grid-2">
          <input name="dev_q1" value="{{ cfg.modals['تطوير'].q1 }}">
          <input name="dev_q2" value="{{ cfg.modals['تطوير'].q2 }}">
          <input name="dev_q3" value="{{ cfg.modals['تطوير'].q3 }}">
          <input name="dev_q4" value="{{ cfg.modals['تطوير'].q4 }}">
        </div>
        <label>أسئلة الألوان (3 أسئلة)</label>
        <div class="grid-3">
          <input name="col_q1" value="{{ cfg.modals['ألوان'].q1 }}">
          <input name="col_q2" value="{{ cfg.modals['ألوان'].q2 }}">
          <input name="col_q3" value="{{ cfg.modals['ألوان'].q3 }}">
        </div>
        <label>سؤال الدعم الفني</label>
        <input name="sup_q1" value="{{ cfg.modals['دعم'].q1 }}">
      </div>

      <div class="card">
        <h3>🎨 ألوان ماب النط وماب السرقة</h3>
        <button type="button" class="btn-add" onclick="addColorRow('jump-colors', 'jump_')">➕ إضافة لون لماب النط</button>
        <div id="jump-colors">
          {% for c in cfg.map_colors['ماب النط'] %}
          <div class="color-row">
            <input name="jump_label[]" value="{{ c.label }}" placeholder="اسم اللون">
            <input name="jump_emoji[]" value="{{ c.emoji or '' }}" placeholder="إيموجي">
            <button type="button" class="btn-del" onclick="this.closest('.color-row').remove()">🗑️</button>
          </div>
          {% endfor %}
        </div>

        <hr style="border:none; border-top:1px solid #1f2937; margin:14px 0;">
        <button type="button" class="btn-add" onclick="addColorRow('rob-colors', 'rob_')">➕ إضافة لون لماب السرقة</button>
        <div id="rob-colors">
          {% for c in cfg.map_colors['ماب السرقة'] %}
          <div class="color-row">
            <input name="rob_label[]" value="{{ c.label }}" placeholder="اسم اللون">
            <input name="rob_emoji[]" value="{{ c.emoji or '' }}" placeholder="إيموجي">
            <button type="button" class="btn-del" onclick="this.closest('.color-row').remove()">🗑️</button>
          </div>
          {% endfor %}
        </div>
      </div>
    </div>

    <!-- تبويب البلاغات والتقديمات -->
    <div id="tab-reports" class="tab-panel">
      <div class="card">
        <h3>🚨 نظام البلاغات (/report وكليك يمين)</h3>
        <div class="grid-3">
          <div>
            <label>تفعيل نظام البلاغات</label>
            <select name="rep_enabled">
              <option value="true" {% if cfg.reports.enabled %}selected{% endif %}>مفعّل</option>
              <option value="false" {% if not cfg.reports.enabled %}selected{% endif %}>معطّل</option>
            </select>
          </div>
          <div><label>شات البلاغات ID</label><input name="rep_channel_id" value="{{ cfg.reports.channel_id }}"></div>
          <div><label>شات حالة البلاغ ID</label><input name="rep_status_channel_id" value="{{ cfg.reports.status_channel_id }}"></div>
        </div>
        <div class="grid-3">
          <div>
            <label>الإبلاغ عن الأعضاء</label>
            <select name="rep_allow_users">
              <option value="true" {% if cfg.reports.allow_users %}selected{% endif %}>مسموح</option>
              <option value="false" {% if not cfg.reports.allow_users %}selected{% endif %}>معطّل</option>
            </select>
          </div>
          <div>
            <label>الإبلاغ عن الرسائل</label>
            <select name="rep_allow_messages">
              <option value="true" {% if cfg.reports.allow_messages %}selected{% endif %}>مسموح</option>
              <option value="false" {% if not cfg.reports.allow_messages %}selected{% endif %}>معطّل</option>
            </select>
          </div>
          <div><label>مدة الانتظار (دقائق)</label><input type="number" name="rep_cooldown_minutes" value="{{ cfg.reports.cooldown_minutes }}"></div>
        </div>
        <div class="grid-2">
          <div><label>رتبة عند القبول ID</label><input name="rep_accept_role_id" value="{{ cfg.reports.accept_role_id }}"></div>
          <div><label>رتبة عند الرفض ID</label><input name="rep_reject_role_id" value="{{ cfg.reports.reject_role_id }}"></div>
        </div>
        <div class="grid-3">
          <div>
            <label>إخفاء اسم المُبلِّغ</label>
            <select name="rep_anonymous">
              <option value="false" {% if not cfg.reports.anonymous_reporter %}selected{% endif %}>لا</option>
              <option value="true" {% if cfg.reports.anonymous_reporter %}selected{% endif %}>نعم</option>
            </select>
          </div>
          <div>
            <label>تقديم سبب الرفض</label>
            <select name="rep_require_reason">
              <option value="true" {% if cfg.reports.require_reject_reason %}selected{% endif %}>مطلوب</option>
              <option value="false" {% if not cfg.reports.require_reject_reason %}selected{% endif %}>اختياري</option>
            </select>
          </div>
          <div><label>منشن الرتب (IDs مفصولة بفاصلة)</label><input name="rep_mention_roles" value="{{ (cfg.reports.mention_role_ids or []) | join(', ') }}"></div>
        </div>
        <div class="grid-2">
          <div><label>رتب الإدارة المراجعة (IDs مفصولة بفاصلة)</label><input name="rep_staff_roles" value="{{ (cfg.reports.staff_role_ids or []) | join(', ') }}"></div>
          <div><label>الرتب المحظورة من البلاغ (IDs مفصولة بفاصلة)</label><input name="rep_blocked_roles" value="{{ (cfg.reports.blocked_role_ids or []) | join(', ') }}"></div>
        </div>
      </div>

      <div class="card">
        <h3>📝 نماذج التقديمات (يُرسل بنلها عبر /apply_panel)</h3>
        <label>أدخل كل نموذج في سطر: اسم التقديم | روم الاستقبال ID | سؤال1, سؤال2, سؤال3</label>
        <textarea name="applications_raw" rows="5">{{ applications_text }}</textarea>
      </div>
    </div>

    <!-- تبويب الرياكشن رولز والإجراءات الآلية -->
    <div id="tab-roles_auto" class="tab-panel">
      <div class="card">
        <h3>🎭 رياكشن رولز (Reaction Roles)</h3>
        <label>كل سطر: آيدي الرسالة | الإيموجي | آيدي الرتبة</label>
        <textarea name="reaction_roles_raw" rows="4">{{ reaction_roles_text }}</textarea>
      </div>

      <div class="card">
        <h3>🔗 الإجراءات الآلية (Automation)</h3>
        <label>كل سطر: حدث (member_join أو message_contains) | إجراء (send_message أو add_role) | كلمة/قيمة | روم الإخراج ID | النص</label>
        <textarea name="automations_raw" rows="5">{{ automations_text }}</textarea>
      </div>
    </div>

    <!-- تبويب رسائل الأمبد -->
    <div id="tab-embeds" class="tab-panel">
      <div class="card">
        <h3>📨 إنشاء / إرسال / تعديل رسالة أمبد</h3>
        <div class="grid-3">
          <div><label>آيدي الروم</label><input name="emb_channel_id"></div>
          <div><label>آيدي رسالة سابقة لتعديلها (اختياري)</label><input name="emb_edit_msg_id"></div>
          <div><label>لون الأمبد (Hex)</label><input name="emb_color" value="#8A43F9"></div>
        </div>
        <label>عنوان الأمبد</label>
        <input name="emb_title">
        <label>وصف الأمبد</label>
        <textarea name="emb_desc" rows="3"></textarea>
        <label>رابط صورة (اختياري)</label>
        <input name="emb_image">
        <button type="submit" name="action_send_embed" value="1" class="btn-save" style="background:linear-gradient(135deg,#8A43F9,#6D28D9);">📤 إرسال / تعديل الأمبد الآن</button>
      </div>
    </div>

    <!-- تبويب التحكم بالأوامر -->
    <div id="tab-commands_ctrl" class="tab-panel">
      <div class="card">
        <h3>🎛️ تفعيل أو تعطيل الأوامر</h3>
        <div class="grid-3">
          {% for cmd_k in all_commands %}
          <label style="display:flex; align-items:center; gap:8px; background:#0c1322; padding:8px; border-radius:8px; margin:0;">
            <input type="checkbox" name="enabled_cmds[]" value="{{ cmd_k }}" {% if cmd_k not in cfg.disabled_commands %}checked{% endif %} style="width:auto;">
            <span>{{ cmd_k }}</span>
          </label>
          {% endfor %}
        </div>
      </div>
    </div>

    <!-- تبويب الرومات والرتب -->
    <div id="tab-general" class="tab-panel">
      <div class="card">
        <h3>🆔 آيديات الرومات العامة وسجل الإشراف</h3>
        <div class="grid-3">
          <div><label>البادئة (Prefix)</label><input name="prefix" value="{{ cfg.prefix }}"></div>
          <div><label>روم إنشاء الفويس المؤقت</label><input name="create_vc_id" value="{{ cfg.create_vc_id }}"></div>
          <div><label>روم التقييمات (Vouches)</label><input name="vouches_channel_id" value="{{ cfg.vouches_channel_id }}"></div>
          <div><label>روم المستويات (Levels)</label><input name="level_channel_id" value="{{ cfg.level_channel_id }}"></div>
          <div><label>روم سجل الإشراف (Mod Log)</label><input name="mod_log_channel_id" value="{{ cfg.mod_log_channel_id }}"></div>
          <div><label>لون أمبد سجل الإشراف</label><input name="mod_log_color" value="{{ cfg.mod_log_color or '#8A43F9' }}"></div>
        </div>
        <label>تفعيل نظام الإشراف وسجلات الإشراف</label>
        <select name="moderation_enabled">
          <option value="true" {% if cfg.moderation_enabled %}selected{% endif %}>مفعّل</option>
          <option value="false" {% if not cfg.moderation_enabled %}selected{% endif %}>معطّل</option>
        </select>
      </div>
    </div>

    <!-- تبويب الاختصارات -->
    <div id="tab-aliases" class="tab-panel">
      <div class="card">
        <h3>⌨️ تخصيص اختصارات الأوامر (مفصولة بفاصلة ,)</h3>
        <div class="grid-2">
          {% for cmd_name, alias_val in cfg.custom_aliases.items() %}
          <div>
            <label>اختصارات <strong>{{ cmd_name }}</strong></label>
            <input name="alias_{{ cmd_name }}" value="{{ alias_val }}">
          </div>
          {% endfor %}
        </div>
      </div>
    </div>

    <!-- تبويب الترحيب والمستويات -->
    <div id="tab-welcome" class="tab-panel">
      <div class="card">
        <h3>👋 الترحيب والرتبة التلقائية</h3>
        <div class="grid-3">
          <div>
            <label>تفعيل الترحيب</label>
            <select name="welcome_enabled">
              <option value="true" {% if cfg.welcome.enabled %}selected{% endif %}>مفعّل</option>
              <option value="false" {% if not cfg.welcome.enabled %}selected{% endif %}>معطّل</option>
            </select>
          </div>
          <div><label>روم الترحيب ID</label><input name="welcome_channel_id" value="{{ cfg.welcome.channel_id }}"></div>
          <div><label>رتبة تلقائية ID</label><input name="welcome_auto_role_id" value="{{ cfg.welcome.auto_role_id }}"></div>
        </div>
        <label>رسالة الترحيب ({user}، {server}، {count})</label>
        <input name="welcome_message" value="{{ cfg.welcome.message }}">
      </div>

      <div class="card">
        <h3>📈 إعدادات المستويات ورتبها</h3>
        <div class="grid-2">
          <div><label>نقاط XP لكل رسالة</label><input type="number" name="text_xp" value="{{ cfg.levels.text_xp }}"></div>
          <div><label>نقاط XP لكل دقيقة في الفويس</label><input type="number" name="voice_xp_per_min" value="{{ cfg.levels.voice_xp_per_min }}"></div>
        </div>
        <label>رسالة الترقية ({user}، {level}، {server})</label>
        <input name="level_up_msg" value="{{ cfg.levels.level_up_msg }}">
        <label>رتب المستويات (المستوى = آيدي الرتبة)</label>
        <textarea name="level_roles_raw" rows="3">{{ level_roles_text }}</textarea>
      </div>
    </div>

    <!-- تبويب الرقابة والحماية -->
    <div id="tab-security" class="tab-panel">
      <div class="card">
        <h3>🛡️ الرقابة التلقائية (Auto-Mod)</h3>
        <div class="grid-3">
          <div><label>الكلمات السيئة</label><select name="anti_badwords_enabled"><option value="false" {% if not cfg.security.anti_badwords_enabled %}selected{% endif %}>معطّل</option><option value="true" {% if cfg.security.anti_badwords_enabled %}selected{% endif %}>مفعّل</option></select></div>
          <div><label>الرسائل المتكررة</label><select name="anti_repeat_enabled"><option value="false" {% if not cfg.security.anti_repeat_enabled %}selected{% endif %}>معطّل</option><option value="true" {% if cfg.security.anti_repeat_enabled %}selected{% endif %}>مفعّل</option></select></div>
          <div><label>منع روابط السيرفرات</label><select name="anti_invite_enabled"><option value="false" {% if not cfg.security.anti_invite_enabled %}selected{% endif %}>معطّل</option><option value="true" {% if cfg.security.anti_invite_enabled %}selected{% endif %}>مفعّل</option></select></div>
          <div><label>منع الروابط</label><select name="anti_link_enabled"><option value="false" {% if not cfg.security.anti_link_enabled %}selected{% endif %}>معطّل</option><option value="true" {% if cfg.security.anti_link_enabled %}selected{% endif %}>مفعّل</option></select></div>
          <div><label>الإيموجيز الجماعية</label><select name="anti_mass_emoji_enabled"><option value="false" {% if not cfg.security.anti_mass_emoji_enabled %}selected{% endif %}>معطّل</option><option value="true" {% if cfg.security.anti_mass_emoji_enabled %}selected{% endif %}>مفعّل</option></select></div>
          <div><label>المنشنات الجماعية</label><select name="anti_mass_mention_enabled"><option value="false" {% if not cfg.security.anti_mass_mention_enabled %}selected{% endif %}>معطّل</option><option value="true" {% if cfg.security.anti_mass_mention_enabled %}selected{% endif %}>مفعّل</option></select></div>
          <div><label>منع سبام الرسائل</label><select name="anti_spam_enabled"><option value="false" {% if not cfg.security.anti_spam_enabled %}selected{% endif %}>معطّل</option><option value="true" {% if cfg.security.anti_spam_enabled %}selected{% endif %}>مفعّل</option></select></div>
          <div><label>منع الفواصل الكثيرة</label><select name="anti_mass_lines_enabled"><option value="false" {% if not cfg.security.anti_mass_lines_enabled %}selected{% endif %}>معطّل</option><option value="true" {% if cfg.security.anti_mass_lines_enabled %}selected{% endif %}>مفعّل</option></select></div>
          <div><label>حظر العناوين النصية</label><select name="anti_headers_enabled"><option value="false" {% if not cfg.security.anti_headers_enabled %}selected{% endif %}>معطّل</option><option value="true" {% if cfg.security.anti_headers_enabled %}selected{% endif %}>مفعّل</option></select></div>
        </div>
        <label>قائمة الكلمات السيئة (مفصولة بفاصلة)</label>
        <input name="badwords_list" value="{{ (cfg.security.badwords_list or []) | join(', ') }}">
        <label>الرومات المعطلة من الرقابة (IDs مفصولة بفاصلة)</label>
        <input name="ignored_automod_channels" value="{{ (cfg.security.ignored_automod_channels or []) | join(', ') }}">
      </div>

      <div class="card">
        <h3>🔒 حماية التخريب وهجوم الدخول (Anti-Nuke & Anti-Raid)</h3>
        <div class="grid-3">
          <div><label>Anti-Nuke</label><select name="anti_nuke_enabled"><option value="true" {% if cfg.security.anti_nuke_enabled %}selected{% endif %}>مفعّل</option><option value="false" {% if not cfg.security.anti_nuke_enabled %}selected{% endif %}>معطّل</option></select></div>
          <div><label>الإجراء</label><select name="anti_nuke_action"><option value="ban" {% if cfg.security.anti_nuke_action == 'ban' %}selected{% endif %}>حظر</option><option value="kick" {% if cfg.security.anti_nuke_action == 'kick' %}selected{% endif %}>طرد</option><option value="strip_roles" {% if cfg.security.anti_nuke_action == 'strip_roles' %}selected{% endif %}>سحب الرتب</option></select></div>
          <div><label>Anti-Raid</label><select name="anti_raid_enabled"><option value="true" {% if cfg.security.anti_raid_enabled %}selected{% endif %}>مفعّل</option><option value="false" {% if not cfg.security.anti_raid_enabled %}selected{% endif %}>معطّل</option></select></div>
        </div>
        <div class="grid-3">
          <div><label>حد القنوات</label><input type="number" name="channel_limit" value="{{ cfg.security.channel_limit }}"></div>
          <div><label>حد الرولات والحظر</label><input type="number" name="role_limit" value="{{ cfg.security.role_limit }}"></div>
          <div><label>حد دخول الأعضاء</label><input type="number" name="join_limit" value="{{ cfg.security.join_limit }}"></div>
        </div>
        <label>القائمة البيضاء (IDs مفصولة بفاصلة)</label>
        <input name="whitelist_ids" value="{{ whitelist_text }}">
      </div>

      <div class="card">
        <h3>💬 الردود التلقائية (الكلمة = الرد)</h3>
        <textarea name="auto_replies_raw" rows="4">{{ auto_replies_text }}</textarea>
      </div>
    </div>

    <button type="submit" class="btn-save">💾 حفظ جميع التعديلات</button>
  </form>

  <div id="tab-giveaway" class="tab-panel">
    <form method="POST" action="/guild/{{ guild_id }}" class="card">
      <input type="hidden" name="form_type" value="start_giveaway">
      <h3>🎁 إطلاق قيف أواي من الداش بورد</h3>
      <div class="grid-2">
        <div><label>آيدي الروم</label><input name="gw_channel_id" required></div>
        <div><label>المدة (10m, 2h, 1d)</label><input name="gw_duration" value="10m" required></div>
        <div><label>عدد الفائزين</label><input type="number" name="gw_winners" value="1" min="1" required></div>
        <div><label>رتبة مطلوبة ID (اختياري)</label><input name="gw_req_role" value="0"></div>
      </div>
      <label>الجائزة</label>
      <input name="gw_prize" required>
      <button type="submit" class="btn-save" style="background:linear-gradient(135deg,#f59e0b,#d97706);">🎉 بدء القيف أواي</button>
    </form>
  </div>
</div>

<script>
function openTab(name, btn) {
  document.querySelectorAll('.tab-panel').forEach(p => p.classList.remove('active'));
  document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
  document.getElementById('tab-' + name).classList.add('active');
  btn.classList.add('active');
}
function addColorRow(containerId, prefix) {
  const c = document.getElementById(containerId);
  c.insertAdjacentHTML('beforeend', `
    <div class="color-row">
      <input name="${prefix}label[]" placeholder="اسم اللون الجديد" required>
      <input name="${prefix}emoji[]" placeholder="🎨">
      <button type="button" class="btn-del" onclick="this.closest('.color-row').remove()">🗑️</button>
    </div>
  `);
}
function addPanelCard() {
  const pid = 'p_' + Date.now();
  const c = document.getElementById('panels-container');
  c.insertAdjacentHTML('beforeend', `
    <div class="panel-box">
      <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px;">
        <strong>بنل جديد (ID: ${pid})</strong>
        <div>
          <button type="button" class="btn-mini" onclick="clonePanelCard(this)">📋 Clone</button>
          <button type="button" class="btn-del" onclick="this.closest('.panel-box').remove()">🗑️ Delete</button>
        </div>
      </div>
      <input type="hidden" name="panel_id[]" value="${pid}">
      <input type="hidden" name="panel_sent_ch[]" value="0">
      <input type="hidden" name="panel_sent_msg[]" value="0">
      <div class="grid-3">
        <div><label>اسم البنل</label><input name="panel_name[]" value="بنل جديد"></div>
        <div><label>عنوان البنل</label><input name="panel_title[]" value="🎫 نظام التذاكر"></div>
        <div><label>لون الإيمبد (Hex)</label><input name="panel_color[]" value="#6A0DAD"></div>
      </div>
      <label>وصف البنل</label>
      <textarea name="panel_description[]" rows="2">اختر الخدمة المطلوبة من الأسفل.</textarea>
      <div class="grid-3">
        <div><label>رابط صورة البنل (اختياري)</label><input name="panel_image[]" value=""></div>
        <div><label>نمط العرض</label><select name="panel_style[]"><option value="dropdown">قائمة منسدلة (DropDown)</option><option value="buttons">أزرار مباشرة (Buttons)</option></select></div>
        <div><label>روم الترانسكريبت ID</label><input name="panel_transcript_ch[]" value="0"></div>
      </div>
      <label>الأقسام المفعّلة (وسيط, تطوير, ألوان, دعم)</label>
      <input name="panel_categories[]" value="وسيط, تطوير, ألوان, دعم">
      <div class="grid-2">
        <div><label>رتب الأقسام (4 IDs مفصولة بفاصلة)</label><input name="panel_roles_csv[]" value="0, 0, 0, 0"></div>
        <div><label>كاتيجوريز الأقسام (4 IDs مفصولة بفاصلة)</label><input name="panel_cats_csv[]" value="0, 0, 0, 0"></div>
      </div>
    </div>
  `);
}
function clonePanelCard(btn) {
  const box = btn.closest('.panel-box');
  const clone = box.cloneNode(true);
  const newId = 'p_' + Date.now();
  const idInput = clone.querySelector('input[name="panel_id[]"]');
  if (idInput) idInput.value = newId;
  const scInput = clone.querySelector('input[name="panel_sent_ch[]"]');
  const smInput = clone.querySelector('input[name="panel_sent_msg[]"]');
  if (scInput) scInput.value = '0';
  if (smInput) smInput.value = '0';
  const titleEl = clone.querySelector('strong');
  if (titleEl) titleEl.textContent = 'نسخة بنل (ID: ' + newId + ')';
  box.parentNode.appendChild(clone);
}
</script>
</body>
</html>
"""


@app.route("/")
def home():
    if "discord_token" in session:
        return redirect("/dashboard")
    return render_template_string(LOGIN_HTML)


@app.route("/login")
def login():
    params = {"client_id": CLIENT_ID, "redirect_uri": REDIRECT_URI, "response_type": "code", "scope": "identify guilds"}
    return redirect(f"https://discord.com/api/oauth2/authorize?{urlencode(params)}")


@app.route("/callback")
def callback():
    code = request.args.get("code")
    if not code:
        return "Missing OAuth2 code", 400
    data = {"client_id": CLIENT_ID, "client_secret": CLIENT_SECRET, "grant_type": "authorization_code", "code": code, "redirect_uri": REDIRECT_URI}
    res = requests.post("https://discord.com/api/oauth2/token", data=data, headers={"Content-Type": "application/x-www-form-urlencoded"})
    if res.status_code != 200:
        return f"OAuth2 token error: {res.text}", 400
    session["discord_token"] = res.json().get("access_token")
    return redirect("/dashboard")


@app.route("/dashboard")
def dashboard():
    access_token = session.get("discord_token")
    if not access_token:
        return redirect("/")
    res = requests.get("https://discord.com/api/users/@me/guilds", headers={"Authorization": f"Bearer {access_token}"})
    if res.status_code != 200:
        session.clear()
        return redirect("/")
    admin_guilds = [g for g in res.json() if (int(g.get("permissions", 0)) & 0x8) == 0x8 or (int(g.get("permissions", 0)) & 0x20) == 0x20]
    return render_template_string(GUILDS_HTML, guilds=admin_guilds)


async def launch_dashboard_giveaway(guild_id: int, channel_id: int, duration_str: str, winners: int, prize: str, req_role_id: int):
    guild = bot.get_guild(guild_id)
    ch = guild.get_channel(channel_id) if guild else None
    if not isinstance(ch, discord.TextChannel):
        return
    seconds = parse_duration(duration_str) or 600
    end_ts = int(time.time() + seconds)
    desc = f"**الجائزة:** {prize}\n**عدد الفائزين:** `{winners}`\n**ينتهي:** <t:{end_ts}:R>"
    if req_role_id:
        desc += f"\n**الرتبة المطلوبة:** <@&{req_role_id}>"
    msg = await ch.send(embed=discord.Embed(title="🎁 قيف أواي جديد!", description=desc, color=discord.Color.gold()))
    await msg.edit(view=GiveawayJoinView(msg.id))
    active_giveaways[msg.id] = {"prize": prize, "entries": set(), "winners_count": winners, "required_role_id": req_role_id, "ended": False}
    asyncio.create_task(run_giveaway_timer(ch, msg.id, seconds))


async def send_or_edit_dashboard_embed(guild_id: int, ch_id: int, edit_msg_id: int, title: str, desc: str, color_hex: str, img_url: str):
    guild = bot.get_guild(guild_id)
    ch = guild.get_channel(ch_id) if guild else None
    if not isinstance(ch, discord.TextChannel):
        return False
    emb = discord.Embed(title=title or None, description=desc or None, color=parse_hex_color(color_hex, 0x8A43F9))
    if img_url and (img_url.startswith("http://") or img_url.startswith("https://")):
        emb.set_image(url=img_url)
    if edit_msg_id:
        try:
            m = await ch.fetch_message(edit_msg_id)
            await m.edit(embed=emb)
            return True
        except Exception:
            pass
    await ch.send(embed=emb)
    return True


async def send_or_update_ticket_panel_msg(guild_id: int, panel_dict: dict):
    guild = bot.get_guild(guild_id)
    if not guild:
        return None
    sent_ch_id = int(panel_dict.get("sent_channel_id") or 0)
    sent_msg_id = int(panel_dict.get("sent_message_id") or 0)
    if sent_ch_id and sent_msg_id:
        ch = guild.get_channel(sent_ch_id)
        if isinstance(ch, discord.TextChannel):
            try:
                m = await ch.fetch_message(sent_msg_id)
                await m.edit(embed=build_panel_embed(panel_dict), view=MainTicketView(panel_dict))
                return (sent_ch_id, sent_msg_id)
            except Exception:
                pass
    return None


@app.route("/guild/<int:guild_id>", methods=["GET", "POST"])
def manage_guild(guild_id: int):
    if "discord_token" not in session:
        return redirect("/")

    status_msg = None
    if request.method == "POST":
        if request.form.get("form_type") == "start_giveaway":
            gw_ch = int(request.form.get("gw_channel_id") or 0)
            gw_dur = request.form.get("gw_duration", "10m")
            gw_win = int(request.form.get("gw_winners") or 1)
            gw_req = int(request.form.get("gw_req_role") or 0)
            gw_prize = request.form.get("gw_prize", "جائزة")
            if gw_ch and bot.loop.is_running():
                asyncio.run_coroutine_threadsafe(launch_dashboard_giveaway(guild_id, gw_ch, gw_dur, gw_win, gw_prize, gw_req), bot.loop)
                status_msg = "🎉 تم بدء القيف أواي بنجاح!"
        elif request.form.get("action_send_embed"):
            ech = int(request.form.get("emb_channel_id") or 0)
            emsg = int(request.form.get("emb_edit_msg_id") or 0)
            if ech and bot.loop.is_running():
                fut = asyncio.run_coroutine_threadsafe(
                    send_or_edit_dashboard_embed(
                        guild_id, ech, emsg,
                        request.form.get("emb_title", ""),
                        request.form.get("emb_desc", ""),
                        request.form.get("emb_color", "#8A43F9"),
                        request.form.get("emb_image", "").strip(),
                    ),
                    bot.loop,
                )
                ok = fut.result(timeout=10)
                status_msg = "✅ تم إرسال/تعديل رسالة الأمبد!" if ok else "⚠️ تأكد من آيدي الروم وصلاحيات البوت."
        else:
            p_ids = request.form.getlist("panel_id[]")
            p_names = request.form.getlist("panel_name[]")
            p_titles = request.form.getlist("panel_title[]")
            p_colors = request.form.getlist("panel_color[]")
            p_descs = request.form.getlist("panel_description[]")
            p_imgs = request.form.getlist("panel_image[]")
            p_styles = request.form.getlist("panel_style[]")
            p_tr_chs = request.form.getlist("panel_transcript_ch[]")
            p_cats_raw = request.form.getlist("panel_categories[]")
            p_roles_csv = request.form.getlist("panel_roles_csv[]")
            p_cats_csv = request.form.getlist("panel_cats_csv[]")
            p_sent_chs = request.form.getlist("panel_sent_ch[]")
            p_sent_msgs = request.form.getlist("panel_sent_msg[]")

            cat_keys = ["وسيط", "تطوير", "ألوان", "دعم"]
            panels_list = []
            for i, pid in enumerate(p_ids):
                r_parts = [int(x.strip()) if x.strip().isdigit() else 0 for x in (p_roles_csv[i] if i < len(p_roles_csv) else "0,0,0,0").split(",")]
                c_parts = [int(x.strip()) if x.strip().isdigit() else 0 for x in (p_cats_csv[i] if i < len(p_cats_csv) else "0,0,0,0").split(",")]
                while len(r_parts) < 4:
                    r_parts.append(0)
                while len(c_parts) < 4:
                    c_parts.append(0)
                selected_cats = [x.strip() for x in re.split(r"[,،]", (p_cats_raw[i] if i < len(p_cats_raw) else "وسيط, تطوير, ألوان, دعم")) if x.strip() in cat_keys]
                panels_list.append({
                    "id": pid.strip() or f"p_{i}",
                    "name": (p_names[i] if i < len(p_names) else "بنل").strip(),
                    "title": (p_titles[i] if i < len(p_titles) else DEFAULT_PANEL_ITEM["title"]).strip(),
                    "color": (p_colors[i] if i < len(p_colors) else "#6A0DAD").strip(),
                    "description": (p_descs[i] if i < len(p_descs) else DEFAULT_PANEL_ITEM["description"]).strip(),
                    "image_url": (p_imgs[i] if i < len(p_imgs) else "").strip(),
                    "style": p_styles[i] if i < len(p_styles) else "dropdown",
                    "transcript_channel_id": int(p_tr_chs[i] or 0) if i < len(p_tr_chs) else 0,
                    "allow_claim": True,
                    "allow_close": True,
                    "categories": selected_cats or cat_keys,
                    "role_ids": {cat_keys[k]: r_parts[k] for k in range(4)},
                    "category_ids": {cat_keys[k]: c_parts[k] for k in range(4)},
                    "sent_channel_id": int(p_sent_chs[i] or 0) if i < len(p_sent_chs) else 0,
                    "sent_message_id": int(p_sent_msgs[i] or 0) if i < len(p_sent_msgs) else 0,
                })

            if not panels_list:
                panels_list = [copy.deepcopy(DEFAULT_PANEL_ITEM)]

            jump_labels = request.form.getlist("jump_label[]")
            jump_emojis = request.form.getlist("jump_emoji[]")
            rob_labels = request.form.getlist("rob_label[]")
            rob_emojis = request.form.getlist("rob_emoji[]")

            jump_list = [{"label": l.strip(), "value": l.strip(), "emoji": jump_emojis[i].strip() if i < len(jump_emojis) and jump_emojis[i].strip() else None} for i, l in enumerate(jump_labels) if l.strip()]
            rob_list = [{"label": l.strip(), "value": l.strip(), "emoji": rob_emojis[i].strip() if i < len(rob_emojis) and rob_emojis[i].strip() else None} for i, l in enumerate(rob_labels) if l.strip()]

            modals_updated = {
                "وسيط": {
                    "q1": request.form.get("mm_q1", DEFAULT_MODALS["وسيط"]["q1"]).strip(),
                    "q2": request.form.get("mm_q2", DEFAULT_MODALS["وسيط"]["q2"]).strip(),
                    "q3": request.form.get("mm_q3", DEFAULT_MODALS["وسيط"]["q3"]).strip(),
                    "q4": request.form.get("mm_q4", DEFAULT_MODALS["وسيط"]["q4"]).strip(),
                },
                "تطوير": {
                    "q1": request.form.get("dev_q1", DEFAULT_MODALS["تطوير"]["q1"]).strip(),
                    "q2": request.form.get("dev_q2", DEFAULT_MODALS["تطوير"]["q2"]).strip(),
                    "q3": request.form.get("dev_q3", DEFAULT_MODALS["تطوير"]["q3"]).strip(),
                    "q4": request.form.get("dev_q4", DEFAULT_MODALS["تطوير"]["q4"]).strip(),
                },
                "ألوان": {
                    "q1": request.form.get("col_q1", DEFAULT_MODALS["ألوان"]["q1"]).strip(),
                    "q2": request.form.get("col_q2", DEFAULT_MODALS["ألوان"]["q2"]).strip(),
                    "q3": request.form.get("col_q3", DEFAULT_MODALS["ألوان"]["q3"]).strip(),
                },
                "دعم": {
                    "q1": request.form.get("sup_q1", DEFAULT_MODALS["دعم"]["q1"]).strip(),
                },
            }

            aliases_updated = {k: request.form.get(f"alias_{k}", "").strip() for k in DEFAULT_ALIASES}

            auto_replies_dict = {}
            for line in request.form.get("auto_replies_raw", "").splitlines():
                if "=" in line:
                    k, v = line.split("=", 1)
                    if k.strip():
                        auto_replies_dict[k.strip()] = v.strip()

            level_roles_dict = {}
            for line in request.form.get("level_roles_raw", "").splitlines():
                if "=" in line:
                    lk, rv = line.split("=", 1)
                    if lk.strip().isdigit() and rv.strip().isdigit():
                        level_roles_dict[lk.strip()] = int(rv.strip())

            rr_list = []
            for line in request.form.get("reaction_roles_raw", "").splitlines():
                parts = [x.strip() for x in line.split("|")]
                if len(parts) >= 3 and parts[0].isdigit() and parts[2].isdigit():
                    rr_list.append({"message_id": parts[0], "emoji": parts[1], "role_id": int(parts[2])})

            auto_list = []
            for line in request.form.get("automations_raw", "").splitlines():
                parts = [x.strip() for x in line.split("|")]
                if len(parts) >= 2:
                    auto_list.append({
                        "enabled": True,
                        "event": parts[0],
                        "action": parts[1],
                        "keyword": parts[2] if len(parts) > 2 else "",
                        "role_id": int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 0,
                        "output_channel_id": int(parts[3]) if len(parts) > 3 and parts[3].isdigit() else 0,
                        "text": parts[4] if len(parts) > 4 else (parts[2] if len(parts) > 2 else ""),
                    })

            apps_list = []
            for idx_a, line in enumerate(request.form.get("applications_raw", "").splitlines()):
                parts = [x.strip() for x in line.split("|")]
                if len(parts) >= 3 and parts[1].isdigit():
                    qs = [q.strip() for q in re.split(r"[,،]", parts[2]) if q.strip()][:5]
                    apps_list.append({"id": f"app_{idx_a}_{parts[0][:10]}", "name": parts[0], "channel_id": int(parts[1]), "description": f"نموذج تقديم {parts[0]}", "questions": qs or ["لماذا تريد التقديم؟"]})

            enabled_set = set(request.form.getlist("enabled_cmds[]"))
            disabled_cmds = [c for c in ALL_MANAGED_COMMANDS if c not in enabled_set]

            wl_list = [x.strip() for x in re.split(r"[,،]", request.form.get("whitelist_ids", "")) if x.strip().isdigit()]
            bwords = [x.strip() for x in re.split(r"[,،]", request.form.get("badwords_list", "")) if x.strip()]
            ign_chs = [int(x.strip()) for x in re.split(r"[,،]", request.form.get("ignored_automod_channels", "")) if x.strip().isdigit()]
            role_lim = int(request.form.get("role_limit") or 3)

            def _parse_id_list(field_name):
                return [int(x.strip()) for x in re.split(r"[,،]", request.form.get(field_name, "")) if x.strip().isdigit()]

            updated = {
                "prefix": request.form.get("prefix", "!").strip() or "!",
                "mod_log_channel_id": int(request.form.get("mod_log_channel_id") or 0),
                "mod_log_color": request.form.get("mod_log_color", "#8A43F9").strip() or "#8A43F9",
                "moderation_enabled": request.form.get("moderation_enabled", "true") == "true",
                "vouches_channel_id": int(request.form.get("vouches_channel_id") or 0),
                "level_channel_id": int(request.form.get("level_channel_id") or 0),
                "create_vc_id": int(request.form.get("create_vc_id") or 0),
                "ticket_panels": panels_list,
                "modals": modals_updated,
                "map_colors": {
                    "ماب النط": jump_list,
                    "ماب السرقة": rob_list,
                },
                "welcome": {
                    "enabled": request.form.get("welcome_enabled") == "true",
                    "channel_id": int(request.form.get("welcome_channel_id") or 0),
                    "auto_role_id": int(request.form.get("welcome_auto_role_id") or 0),
                    "message": request.form.get("welcome_message", DEFAULT_CONFIG["welcome"]["message"]),
                },
                "levels": {
                    "text_xp": int(request.form.get("text_xp") or 5),
                    "voice_xp_per_min": int(request.form.get("voice_xp_per_min") or 5),
                    "level_up_msg": request.form.get("level_up_msg", DEFAULT_CONFIG["levels"]["level_up_msg"]),
                },
                "level_roles": level_roles_dict,
                "custom_aliases": aliases_updated,
                "auto_replies": auto_replies_dict,
                "disabled_commands": disabled_cmds,
                "reports": {
                    "enabled": request.form.get("rep_enabled", "true") == "true",
                    "allow_users": request.form.get("rep_allow_users", "true") == "true",
                    "allow_messages": request.form.get("rep_allow_messages", "true") == "true",
                    "channel_id": int(request.form.get("rep_channel_id") or 0),
                    "status_channel_id": int(request.form.get("rep_status_channel_id") or 0),
                    "mention_role_ids": _parse_id_list("rep_mention_roles"),
                    "cooldown_enabled": True,
                    "cooldown_minutes": int(request.form.get("rep_cooldown_minutes") or 5),
                    "accept_role_id": int(request.form.get("rep_accept_role_id") or 0),
                    "reject_role_id": int(request.form.get("rep_reject_role_id") or 0),
                    "anonymous_reporter": request.form.get("rep_anonymous", "false") == "true",
                    "require_reject_reason": request.form.get("rep_require_reason", "true") == "true",
                    "staff_role_ids": _parse_id_list("rep_staff_roles"),
                    "blocked_role_ids": _parse_id_list("rep_blocked_roles"),
                },
                "reaction_roles": rr_list,
                "automations": auto_list,
                "applications": apps_list,
                "security": {
                    "anti_nuke_enabled": request.form.get("anti_nuke_enabled") == "true",
                    "anti_nuke_action": request.form.get("anti_nuke_action", "ban"),
                    "channel_limit": int(request.form.get("channel_limit") or 3),
                    "role_limit": role_lim,
                    "ban_limit": role_lim,
                    "anti_raid_enabled": request.form.get("anti_raid_enabled") == "true",
                    "join_limit": int(request.form.get("join_limit") or 6),
                    "anti_link_enabled": request.form.get("anti_link_enabled") == "true",
                    "anti_invite_enabled": request.form.get("anti_invite_enabled") == "true",
                    "anti_spam_enabled": request.form.get("anti_spam_enabled") == "true",
                    "anti_repeat_enabled": request.form.get("anti_repeat_enabled") == "true",
                    "anti_badwords_enabled": request.form.get("anti_badwords_enabled") == "true",
                    "badwords_list": bwords,
                    "anti_mass_mention_enabled": request.form.get("anti_mass_mention_enabled") == "true",
                    "anti_mass_emoji_enabled": request.form.get("anti_mass_emoji_enabled") == "true",
                    "anti_mass_lines_enabled": request.form.get("anti_mass_lines_enabled") == "true",
                    "anti_headers_enabled": request.form.get("anti_headers_enabled") == "true",
                    "ignored_automod_channels": ign_chs,
                    "whitelist_ids": wl_list,
                },
            }

            send_pid = request.form.get("action_panel_send")
            if send_pid and bot.loop.is_running():
                target_p = next((p for p in panels_list if p.get("id") == send_pid), None)
                if target_p and target_p.get("sent_channel_id"):
                    fut = asyncio.run_coroutine_threadsafe(send_or_update_ticket_panel_msg(guild_id, target_p), bot.loop)
                    try:
                        fut.result(timeout=8)
                    except Exception:
                        pass

            save_guild_config(guild_id, updated)
            status_msg = "✅ تم حفظ جميع التعديلات في قاعدة البيانات بنجاح!"

    cfg = get_guild_config(guild_id)
    auto_replies_text = "\n".join(f"{k} = {v}" for k, v in (cfg.get("auto_replies") or {}).items())
    level_roles_text = "\n".join(f"{k} = {v}" for k, v in (cfg.get("level_roles") or {}).items())
    whitelist_text = ", ".join(str(x) for x in cfg.get("security", {}).get("whitelist_ids", []))
    reaction_roles_text = "\n".join(f"{r.get('message_id')} | {r.get('emoji')} | {r.get('role_id')}" for r in (cfg.get("reaction_roles") or []))
    automations_text = "\n".join(
        f"{a.get('event')} | {a.get('action')} | {a.get('role_id') or a.get('keyword') or ''} | {a.get('output_channel_id') or ''} | {a.get('text') or ''}"
        for a in (cfg.get("automations") or [])
    )
    applications_text = "\n".join(
        f"{ap.get('name')} | {ap.get('channel_id')} | {', '.join(ap.get('questions') or [])}"
        for ap in (cfg.get("applications") or [])
    )

    return render_template_string(
        DASH_HTML,
        guild_id=guild_id,
        cfg=cfg,
        all_commands=ALL_MANAGED_COMMANDS,
        auto_replies_text=auto_replies_text,
        level_roles_text=level_roles_text,
        whitelist_text=whitelist_text,
        reaction_roles_text=reaction_roles_text,
        automations_text=automations_text,
        applications_text=applications_text,
        msg=status_msg,
    )
# ---------- أوامر الإشراف والألعاب عبر السلاش (/) ----------
@bot.tree.command(name="ban", description="حظر عضو من السيرفر")
@discord.app_commands.describe(member="العضو", reason="السبب")
async def slash_ban(interaction: discord.Interaction, member: discord.Member, reason: str = "بدون سبب"):
    if not interaction.user.guild_permissions.ban_members:
        return await interaction.response.send_message("❌ ليس لديك صلاحية الحظر.", ephemeral=True)
    if not is_command_enabled(interaction.guild.id, "ban"):
        return await interaction.response.send_message("⛔ أمر الحظر معطّل من الداش بورد.", ephemeral=True)
    await member.ban(reason=f"{reason} | {interaction.user}")
    await interaction.response.send_message(f"🔨 تم حظر {member.mention} | **السبب:** {reason}")
    await send_mod_log(interaction.guild, "🔨 حظر عضو", f"**العضو:** {member} (`{member.id}`)\n**المشرف:** {interaction.user.mention}\n**السبب:** {reason}", discord.Color.red())


@bot.tree.command(name="unban", description="إزالة الحظر عن عضو عبر الآيدي")
@discord.app_commands.describe(user_id="آيدي العضو")
async def slash_unban(interaction: discord.Interaction, user_id: str):
    if not interaction.user.guild_permissions.ban_members:
        return await interaction.response.send_message("❌ ليس لديك صلاحية فك الحظر.", ephemeral=True)
    if not is_command_enabled(interaction.guild.id, "unban"):
        return await interaction.response.send_message("⛔ أمر فك الحظر معطّل من الداش بورد.", ephemeral=True)
    await interaction.guild.unban(discord.Object(id=int(user_id)), reason=f"By {interaction.user}")
    await interaction.response.send_message(f"✅ تم فك الحظر عن `{user_id}`.")


@bot.tree.command(name="kick", description="طرد عضو من السيرفر")
@discord.app_commands.describe(member="العضو", reason="السبب")
async def slash_kick(interaction: discord.Interaction, member: discord.Member, reason: str = "بدون سبب"):
    if not interaction.user.guild_permissions.kick_members:
        return await interaction.response.send_message("❌ ليس لديك صلاحية الطرد.", ephemeral=True)
    if not is_command_enabled(interaction.guild.id, "kick"):
        return await interaction.response.send_message("⛔ أمر الطرد معطّل من الداش بورد.", ephemeral=True)
    await member.kick(reason=f"{reason} | {interaction.user}")
    await interaction.response.send_message(f"👢 تم طرد {member.mention} | **السبب:** {reason}")
    await send_mod_log(interaction.guild, "👢 طرد عضو", f"**العضو:** {member} (`{member.id}`)\n**المشرف:** {interaction.user.mention}\n**السبب:** {reason}", discord.Color.orange())


@bot.tree.command(name="timeout", description="إعطاء وقت مستقطع لعضو")
@discord.app_commands.describe(member="العضو", duration="المدة مثل 10m أو 2h أو 1d", reason="السبب")
async def slash_timeout(interaction: discord.Interaction, member: discord.Member, duration: str, reason: str = "بدون سبب"):
    if not interaction.user.guild_permissions.moderate_members:
        return await interaction.response.send_message("❌ ليس لديك صلاحية التايم أوت.", ephemeral=True)
    if not is_command_enabled(interaction.guild.id, "timeout"):
        return await interaction.response.send_message("⛔ أمر التايم أوت معطّل من الداش بورد.", ephemeral=True)
    seconds = parse_duration(duration)
    if not seconds or seconds <= 0 or seconds > 28 * 86400:
        return await interaction.response.send_message("⚠️ اكتب مدة صحيحة مثل `10m` أو `2h` أو `1d`.", ephemeral=True)
    await member.timeout(discord.utils.utcnow() + datetime.timedelta(seconds=seconds), reason=f"{reason} | {interaction.user}")
    await interaction.response.send_message(f"⏳ تم إعطاء تايم أوت لـ {member.mention} لمدة `{duration}` | **السبب:** {reason}")


@bot.tree.command(name="untimeout", description="إزالة الوقت المستقطع عن عضو")
@discord.app_commands.describe(member="العضو")
async def slash_untimeout(interaction: discord.Interaction, member: discord.Member):
    if not interaction.user.guild_permissions.moderate_members:
        return await interaction.response.send_message("❌ ليس لديك صلاحية.", ephemeral=True)
    if not is_command_enabled(interaction.guild.id, "untimeout"):
        return await interaction.response.send_message("⛔ الأمر معطّل من الداش بورد.", ephemeral=True)
    await member.timeout(None, reason=f"By {interaction.user}")
    await interaction.response.send_message(f"✅ تم فك التايم أوت عن {member.mention}.")


@bot.tree.command(name="clear", description="حذف رسائل من الشات الحالي")
@discord.app_commands.describe(amount="عدد الرسائل (1 إلى 100)")
async def slash_clear(interaction: discord.Interaction, amount: int):
    if not interaction.user.guild_permissions.manage_messages:
        return await interaction.response.send_message("❌ ليس لديك صلاحية مسح الرسائل.", ephemeral=True)
    if not is_command_enabled(interaction.guild.id, "clear"):
        return await interaction.response.send_message("⛔ أمر المسح معطّل من الداش بورد.", ephemeral=True)
    if amount < 1 or amount > 100:
        return await interaction.response.send_message("⚠️ اختر عدداً بين `1` و `100`.", ephemeral=True)
    await interaction.response.defer(ephemeral=True)
    deleted = await interaction.channel.purge(limit=amount)
    await interaction.followup.send(f"🧹 تم مسح `{len(deleted)}` رسالة.", ephemeral=True)


@bot.tree.command(name="slowmode", description="تفعيل أو تعطيل الوضع البطيء")
@discord.app_commands.describe(seconds="عدد الثواني (0 للتعطيل)")
async def slash_slowmode(interaction: discord.Interaction, seconds: int):
    if not interaction.user.guild_permissions.manage_channels:
        return await interaction.response.send_message("❌ ليس لديك صلاحية.", ephemeral=True)
    if not is_command_enabled(interaction.guild.id, "slowmode"):
        return await interaction.response.send_message("⛔ الأمر معطّل من الداش بورد.", ephemeral=True)
    await interaction.channel.edit(slowmode_delay=max(0, min(seconds, 21600)))
    await interaction.response.send_message(f"⏱️ تم ضبط الوضع البطيء على `{seconds}` ثانية.")


@bot.tree.command(name="role", description="إعطاء أو إزالة رتبة من عضو")
@discord.app_commands.describe(member="العضو", role="الرتبة")
async def slash_role(interaction: discord.Interaction, member: discord.Member, role: discord.Role):
    if not interaction.user.guild_permissions.manage_roles:
        return await interaction.response.send_message("❌ ليس لديك صلاحية إدارة الرتب.", ephemeral=True)
    if not is_command_enabled(interaction.guild.id, "role"):
        return await interaction.response.send_message("⛔ الأمر معطّل من الداش بورد.", ephemeral=True)
    if role in member.roles:
        await member.remove_roles(role)
        await interaction.response.send_message(f"➖ تم سحب رتبة **{role.name}** من {member.mention}.")
    else:
        await member.add_roles(role)
        await interaction.response.send_message(f"➕ تم إعطاء رتبة **{role.name}** لـ {member.mention}.")


@bot.tree.command(name="warnings", description="عرض تحذيرات عضو")
@discord.app_commands.describe(member="العضو")
async def slash_warnings(interaction: discord.Interaction, member: discord.Member):
    if not interaction.user.guild_permissions.manage_messages:
        return await interaction.response.send_message("❌ ليس لديك صلاحية.", ephemeral=True)
    doc = warns_col.find_one({"_id": f"{interaction.guild.id}_{member.id}"}) if warns_col is not None else None
    w_list = (doc or {}).get("list", [])
    if not w_list:
        return await interaction.response.send_message(f"✅ لا توجد تحذيرات على {member.mention}.")
    lines = [f"`#{i+1}` **{w['reason']}** — `{w['mod']}`" for i, w in enumerate(w_list[-15:])]
    await interaction.response.send_message(embed=discord.Embed(title=f"⚠️ تحذيرات {member.display_name}", description="\n".join(lines), color=discord.Color.gold()))


@bot.tree.command(name="clearwarnings", description="مسح جميع تحذيرات عضو")
@discord.app_commands.describe(member="العضو")
async def slash_clearwarnings(interaction: discord.Interaction, member: discord.Member):
    if not interaction.user.guild_permissions.administrator:
        return await interaction.response.send_message("❌ للإدارة فقط.", ephemeral=True)
    if warns_col is not None:
        warns_col.delete_one({"_id": f"{interaction.guild.id}_{member.id}"})
    await interaction.response.send_message(f"🧹 تم مسح تحذيرات {member.mention}.")


@bot.tree.command(name="mute", description="إعطاء إسكات كتابي لعضو")
@discord.app_commands.describe(member="العضو")
async def slash_mute(interaction: discord.Interaction, member: discord.Member):
    if not interaction.user.guild_permissions.manage_roles:
        return await interaction.response.send_message("❌ ليس لديك صلاحية.", ephemeral=True)
    m_role = discord.utils.get(interaction.guild.roles, name="Muted")
    if not m_role:
        m_role = await interaction.guild.create_role(name="Muted")
        for ch in interaction.guild.text_channels:
            try:
                await ch.set_permissions(m_role, send_messages=False)
            except Exception:
                pass
    await member.add_roles(m_role)
    await interaction.response.send_message(f"🤐 تم إعطاء إسكات كتابي لـ {member.mention}.")


@bot.tree.command(name="unmute", description="فك الإسكات الكتابي عن عضو")
@discord.app_commands.describe(member="العضو")
async def slash_unmute(interaction: discord.Interaction, member: discord.Member):
    if not interaction.user.guild_permissions.manage_roles:
        return await interaction.response.send_message("❌ ليس لديك صلاحية.", ephemeral=True)
    m_role = discord.utils.get(interaction.guild.roles, name="Muted")
    if m_role and m_role in member.roles:
        await member.remove_roles(m_role)
    await interaction.response.send_message(f"🔊 تم فك الإسكات الكتابي عن {member.mention}.")


@bot.tree.command(name="vmute", description="إسكات صوتي لعضو")
@discord.app_commands.describe(member="العضو")
async def slash_vmute(interaction: discord.Interaction, member: discord.Member):
    if not interaction.user.guild_permissions.mute_members:
        return await interaction.response.send_message("❌ ليس لديك صلاحية.", ephemeral=True)
    if not member.voice:
        return await interaction.response.send_message("❌ العضو ليس في روم صوتي.", ephemeral=True)
    await member.edit(mute=True)
    await interaction.response.send_message(f"🎙️ تم إسكات {member.mention} صوتياً.")


@bot.tree.command(name="vunmute", description="فك الإسكات الصوتي عن عضو")
@discord.app_commands.describe(member="العضو")
async def slash_vunmute(interaction: discord.Interaction, member: discord.Member):
    if not interaction.user.guild_permissions.mute_members:
        return await interaction.response.send_message("❌ ليس لديك صلاحية.", ephemeral=True)
    if not member.voice:
        return await interaction.response.send_message("❌ العضو ليس في روم صوتي.", ephemeral=True)
    await member.edit(mute=False)
    await interaction.response.send_message(f"🎙️ تم فك الإسكات الصوتي عن {member.mention}.")


@bot.tree.command(name="unprison", description="فك السجن عن عضو")
@discord.app_commands.describe(member="العضو")
async def slash_unprison(interaction: discord.Interaction, member: discord.Member):
    if not interaction.user.guild_permissions.manage_roles:
        return await interaction.response.send_message("❌ ليس لديك صلاحية.", ephemeral=True)
    p_role = discord.utils.get(interaction.guild.roles, name="Prison")
    if p_role and p_role in member.roles:
        await member.remove_roles(p_role)
    await interaction.response.send_message(f"🔓 تم فك السجن عن {member.mention}.")


@bot.tree.command(name="move", description="نقل عضو إلى روم صوتي")
@discord.app_commands.describe(member="العضو", channel="الروم الصوتي")
async def slash_move(interaction: discord.Interaction, member: discord.Member, channel: discord.VoiceChannel):
    if not interaction.user.guild_permissions.move_members:
        return await interaction.response.send_message("❌ ليس لديك صلاحية.", ephemeral=True)
    if not member.voice:
        return await interaction.response.send_message("❌ العضو ليس في روم صوتي.", ephemeral=True)
    await member.move_to(channel)
    await interaction.response.send_message(f"🔀 تم نقل {member.mention} إلى {channel.mention}.")


@bot.tree.command(name="vkick", description="طرد عضو من الروم الصوتي")
@discord.app_commands.describe(member="العضو")
async def slash_vkick(interaction: discord.Interaction, member: discord.Member):
    if not interaction.user.guild_permissions.move_members:
        return await interaction.response.send_message("❌ ليس لديك صلاحية.", ephemeral=True)
    if not member.voice:
        return await interaction.response.send_message("❌ العضو ليس في روم صوتي.", ephemeral=True)
    await member.move_to(None)
    await interaction.response.send_message(f"🔇 تم فصل {member.mention} من الروم الصوتي.")


@bot.tree.command(name="nick", description="تغيير أو إزالة الاسم المستعار لعضو")
@discord.app_commands.describe(member="العضو", nickname="الاسم الجديد")
async def slash_nick(interaction: discord.Interaction, member: discord.Member, nickname: str = None):
    if not interaction.user.guild_permissions.manage_nicknames:
        return await interaction.response.send_message("❌ ليس لديك صلاحية.", ephemeral=True)
    await member.edit(nick=nickname)
    await interaction.response.send_message(f"✏️ تم تحديث اسم {member.mention}.")


@bot.tree.command(name="rar", description="إزالة جميع الرتب القابلة للإزالة من عضو")
@discord.app_commands.describe(member="العضو")
async def slash_rar(interaction: discord.Interaction, member: discord.Member):
    if not interaction.user.guild_permissions.manage_roles:
        return await interaction.response.send_message("❌ ليس لديك صلاحية.", ephemeral=True)
    removable = [r for r in member.roles if r != interaction.guild.default_role and r.is_assignable()]
    if not removable:
        return await interaction.response.send_message("ℹ️ لا توجد رتب قابلة للإزالة.", ephemeral=True)
    await member.remove_roles(*removable, reason=f"By {interaction.user}")
    await interaction.response.send_message(f"🧹 تم إزالة جميع الرتب من {member.mention}.")


@bot.tree.command(name="modlist", description="عرض المسجونين والمسكتين والذين عليهم تايم أوت")
async def slash_modlist(interaction: discord.Interaction):
    if not interaction.user.guild_permissions.moderate_members:
        return await interaction.response.send_message("❌ ليس لديك صلاحية.", ephemeral=True)
    p_role = discord.utils.get(interaction.guild.roles, name="Prison")
    m_role = discord.utils.get(interaction.guild.roles, name="Muted")
    prisoners = [m.mention for m in interaction.guild.members if p_role and p_role in m.roles]
    muted = [m.mention for m in interaction.guild.members if m_role and m_role in m.roles]
    timed_out = [m.mention for m in interaction.guild.members if m.timed_out_until and m.timed_out_until > discord.utils.utcnow()]
    desc = (
        f"**🔒 المسجونون:** {', '.join(prisoners) or 'لا يوجد'}\n"
        f"**🤐 الإسكات الكتابي:** {', '.join(muted) or 'لا يوجد'}\n"
        f"**⏳ التايم أوت:** {', '.join(timed_out) or 'لا يوجد'}"
    )
    await interaction.response.send_message(embed=discord.Embed(title="📋 قائمة العقوبات الحالية", description=desc, color=discord.Color.dark_theme()))


# ---------- أوامر الألعاب عبر السلاش (/) ----------
@bot.tree.command(name="roulette", description="لعبة الروليت العشوائية بين أعضاء السيرفر")
async def slash_roulette(interaction: discord.Interaction):
    pool = [m for m in interaction.guild.members if not m.bot]
    if len(pool) < 2:
        return await interaction.response.send_message("⚠️ نحتاج عضوين على الأقل في السيرفر.", ephemeral=True)
    chosen = random.choice(pool)
    await interaction.response.send_message(embed=discord.Embed(title="🎡 لعبة الروليت", description=f"دارت العجلة ووقع الاختيار على: {chosen.mention} 🎯", color=discord.Color.gold()))


@bot.tree.command(name="ttt", description="لعبة إكس-أو (XO) مع عضو")
@discord.app_commands.describe(opponent="الخصم")
async def slash_ttt(interaction: discord.Interaction, opponent: discord.Member):
    if opponent.bot or opponent.id == interaction.user.id:
        return await interaction.response.send_message("⚠️ اختر عضواً حقيقياً غير نفسك.", ephemeral=True)
    board = ["⬜"] * 9
    turn_id = interaction.user.id

    class SlashTTTView(View):
        def __init__(self):
            super().__init__(timeout=120)
            self.rebuild()

        def rebuild(self):
            self.clear_items()
            for idx in range(9):
                btn = discord.ui.Button(label="⬜" if board[idx] == "⬜" else board[idx], row=idx // 3, style=discord.ButtonStyle.secondary)

                async def _click(inter: discord.Interaction, pos=idx):
                    nonlocal turn_id
                    if inter.user.id != turn_id:
                        return await inter.response.send_message("⏳ ليس دورك الآن!", ephemeral=True)
                    if board[pos] != "⬜":
                        return await inter.response.send_message("⚠️ الخانة محجوزة!", ephemeral=True)
                    mark = "❌" if turn_id == interaction.user.id else "⭕"
                    board[pos] = mark
                    wins = [(0,1,2),(3,4,5),(6,7,8),(0,3,6),(1,4,7),(2,5,8),(0,4,8),(2,4,6)]
                    winner = next((inter.user for a, b, c in wins if board[a] != "⬜" and board[a] == board[b] == board[c]), None)
                    if winner:
                        for item in self.children:
                            item.disabled = True
                        await inter.response.edit_message(content=f"🏆 فاز {winner.mention} ({mark}) في إكس-أو!", view=self)
                    elif "⬜" not in board:
                        for item in self.children:
                            item.disabled = True
                        await inter.response.edit_message(content="🤝 تعادل في لعبة إكس-أو!", view=self)
                    else:
                        turn_id = opponent.id if turn_id == interaction.user.id else interaction.user.id
                        self.rebuild()
                        await inter.response.edit_message(content=f"🎮 الدور الآن على: <@{turn_id}>", view=self)

                btn.callback = _click
                self.add_item(btn)

    await interaction.response.send_message(f"🎮 بدأت لعبة إكس-أو بين {interaction.user.mention} (❌) و {opponent.mention} (⭕) — الدور على {interaction.user.mention}", view=SlashTTTView())


@bot.tree.command(name="mafia", description="لعبة المافيا العشوائية")
async def slash_mafia(interaction: discord.Interaction):
    pool = [m for m in interaction.guild.members if not m.bot]
    if len(pool) < 3:
        return await interaction.response.send_message("⚠️ نحتاج 3 أعضاء على الأقل في السيرفر.", ephemeral=True)
    sample = random.sample(pool, min(len(pool), 8))
    mafia_mem = random.choice(sample)
    lines = [f"{m.mention}: **{'🕵️ مافيا' if m.id == mafia_mem.id else '👤 مواطن'}**" for m in sample]
    await interaction.response.send_message(embed=discord.Embed(title="🕵️ جولة مافيا سريعة", description="\n".join(lines), color=discord.Color.dark_red()))


@bot.tree.command(name="hideandseek", description="لعبة الغميضة العشوائية")
async def slash_hideandseek(interaction: discord.Interaction):
    pool = [m for m in interaction.guild.members if not m.bot]
    if len(pool) < 2:
        return await interaction.response.send_message("⚠️ نحتاج عضوين على الأقل.", ephemeral=True)
    seeker = random.choice(pool)
    await interaction.response.send_message(embed=discord.Embed(title="🙈 لعبة الغميضة", description=f"الباحث هو {seeker.mention}! أمام البقية 30 ثانية للاختباء.", color=discord.Color.teal()))

def run_flask():
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)


if __name__ == "__main__":
    if not TOKEN:
        raise RuntimeError("TOKEN environment variable is missing!")
    threading.Thread(target=run_flask, daemon=True).start()
    bot.run(TOKEN)
