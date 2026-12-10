import asyncio
import datetime
import os
import random
import re
import threading
import time
from collections import defaultdict, deque
from urllib.parse import urlencode

import discord
from discord import TextStyle
from discord.ext import commands
from discord.ui import Modal, Select, TextInput, View
from flask import Flask, redirect, request, session, render_template_string
from pymongo import MongoClient
import requests

# ==========================================
# 1. إعدادات البيئة وقاعدة البيانات MongoDB
# ==========================================
TOKEN = os.getenv("TOKEN")
MONGO_URI = os.getenv("MONGO_URI")
CLIENT_ID = os.getenv("CLIENT_ID")
CLIENT_SECRET = os.getenv("CLIENT_SECRET")
REDIRECT_URI = os.getenv("REDIRECT_URI", "https://t31.onrender.com/callback")
SECRET_KEY = os.getenv("SECRET_KEY", "change_this_secret_key")

DEFAULT_MAP_COLORS = {
    "ماب السرقة": [
        {"label": "لون النيون", "value": "لون النيون", "emoji": "💡"}
    ],
    "ماب النط": [
        {"label": "لون البارتي", "value": "لون البارتي", "emoji": "🎉"},
        {"label": "لون الهلاوين", "value": "لون الهلاوين", "emoji": "🎃"},
        {"label": "لون الرينبو", "value": "لون الرينبو", "emoji": "🌈"},
        {"label": "لون الراديو اكتف", "value": "لون الراديو اكتف", "emoji": "☢️"},
    ],
}

DEFAULT_MODALS = {
    "وسيط": {
        "q1": "وش بتاخذ؟",
        "q2": "وش بتعطي؟",
        "q3": "يوزر الطرف الثاني بالديسكورد",
        "q4": "التيب او الهديه/غير إلزامي",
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

DEFAULT_ALIASES = {
    "ban": "حظر,باند",
    "unban": "فك_حظر",
    "kick": "طرد",
    "timeout": "تايم,ميوت",
    "untimeout": "فك_تايم,فك_ميوت",
    "warn": "تحذير,انذار",
    "warnings": "تحذيرات",
    "clearwarnings": "مسح_تحذيرات",
    "clear": "مسح",
    "lock": "قفل",
    "unlock": "فتح",
    "slowmode": "سلو,بطيء",
    "role": "رتبة,رول",
    "nick": "اسم,لقب",
    "say": "قول",
    "embed": "ايمبد",
    "giveaway": "قيف,قيف_اواي",
    "reroll": "اعادة_سحب",
    "gend": "انهاء_قيف",
    "rank": "رانك,مستوى",
    "voice": "فويس",
}

DEFAULT_CONFIG = {
    "prefix": "!",
    "mod_log_channel_id": 0,
    "vouches_channel_id": 1555521230419922974,
    "level_channel_id": 1578072614964953251,
    "create_vc_id": 1578156269838008360,
    "panel": {
        "title": "نحن هنا لخدمتك",
        "description": (
            "يرجى اختيار نوع طلبك من القائمة أدناه، ثم أجب على الأسئلة المطلوبة"
            " وسيتم إنشاء التذكرة تلقائياً."
        ),
        "color": "#6A0DAD",
    },
    "role_ids": {
        "وسيط": 1555673464470376479,
        "تطوير": 1561565278045736970,
        "دعم": 1555335120582344784,
        "ألوان": 1562309878695985272,
    },
    "category_ids": {
        "وسيط": 1555679947467784212,
        "تطوير": 1556375365314945024,
        "ألوان": 1576555193233969294,
        "دعم": 1556375191980998698,
    },
    "map_colors": {
        "ماب السرقة": list(DEFAULT_MAP_COLORS["ماب السرقة"]),
        "ماب النط": list(DEFAULT_MAP_COLORS["ماب النط"]),
    },
    "modals": {
        k: dict(v) for k, v in DEFAULT_MODALS.items()
    },
    "welcome": {
        "enabled": True,
        "channel_id": 0,
        "auto_role_id": 0,
        "message": "أهلاً بك {user} في سيرفر **{server}**! أنت العضو رقم `#{count}`.",
    },
    "levels": {
        "text_xp": 5,
        "voice_xp_per_min": 5,
        "level_up_msg": "مبروك {user} لقد وصلت الى المستوى {level} 🎉",
    },
    "level_roles": {},
    "custom_aliases": dict(DEFAULT_ALIASES),
    "auto_replies": {},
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
        "whitelist_ids": [],
    },
}

mongo_client = None
config_col = None
levels_col = None
warns_col = None
counters_col = None

if MONGO_URI:
    mongo_client = MongoClient(MONGO_URI)
    db = mongo_client["t31_bot_db"]
    config_col = db["guild_configs"]
    levels_col = db["user_levels"]
    warns_col = db["user_warnings"]
    counters_col = db["ticket_counters"]


def deep_copy_default() -> dict:
    return {
        "prefix": DEFAULT_CONFIG["prefix"],
        "mod_log_channel_id": DEFAULT_CONFIG["mod_log_channel_id"],
        "vouches_channel_id": DEFAULT_CONFIG["vouches_channel_id"],
        "level_channel_id": DEFAULT_CONFIG["level_channel_id"],
        "create_vc_id": DEFAULT_CONFIG["create_vc_id"],
        "panel": dict(DEFAULT_CONFIG["panel"]),
        "role_ids": dict(DEFAULT_CONFIG["role_ids"]),
        "category_ids": dict(DEFAULT_CONFIG["category_ids"]),
        "map_colors": {
            "ماب السرقة": [dict(x) for x in DEFAULT_MAP_COLORS["ماب السرقة"]],
            "ماب النط": [dict(x) for x in DEFAULT_MAP_COLORS["ماب النط"]],
        },
        "modals": {k: dict(v) for k, v in DEFAULT_MODALS.items()},
        "welcome": dict(DEFAULT_CONFIG["welcome"]),
        "levels": dict(DEFAULT_CONFIG["levels"]),
        "level_roles": dict(DEFAULT_CONFIG["level_roles"]),
        "custom_aliases": dict(DEFAULT_ALIASES),
        "auto_replies": {},
        "security": {
            **DEFAULT_CONFIG["security"],
            "whitelist_ids": [],
        },
    }


def get_guild_config(guild_id: int) -> dict:
    cfg = deep_copy_default()
    if config_col is not None:
        saved = config_col.find_one({"_id": str(guild_id)})
        if saved:
            for k, v in saved.items():
                if k == "_id":
                    continue
                if isinstance(v, dict) and isinstance(cfg.get(k), dict):
                    for sub_k, sub_v in v.items():
                        if isinstance(sub_v, dict) and isinstance(cfg[k].get(sub_k), dict):
                            cfg[k][sub_k].update(sub_v)
                        else:
                            cfg[k][sub_k] = sub_v
                else:
                    cfg[k] = v
    return cfg


def save_guild_config(guild_id: int, new_data: dict):
    if config_col is None:
        return
    current = get_guild_config(guild_id)
    for k, v in new_data.items():
        if isinstance(v, dict) and isinstance(current.get(k), dict):
            current[k].update(v)
        else:
            current[k] = v
    config_col.update_one({"_id": str(guild_id)}, {"$set": current}, upsert=True)


def get_next_ticket_number(guild_id: int, section: str) -> int:
    if counters_col is not None:
        doc_id = f"{guild_id}_{section}"
        res = counters_col.find_one_and_update(
            {"_id": doc_id},
            {"$inc": {"seq": 1}},
            upsert=True,
            return_document=True,
        )
        return int(res.get("seq", 1))
    return 1


def get_user_level_data(guild_id: int, user_id: int) -> dict:
    if levels_col is not None:
        doc = levels_col.find_one({"_id": f"{guild_id}_{user_id}"})
        if doc:
            return {"xp": int(doc.get("xp", 0)), "level": int(doc.get("level", 0))}
    return user_levels.get(user_id, {"xp": 0, "level": 0})


def save_user_level_data(guild_id: int, user_id: int, xp: int, level: int):
    user_levels[user_id] = {"xp": xp, "level": level}
    if levels_col is not None:
        levels_col.update_one(
            {"_id": f"{guild_id}_{user_id}"},
            {"$set": {"xp": xp, "level": level}},
            upsert=True,
        )


def get_dynamic_prefix(bot_instance, message: discord.Message):
    if not message.guild:
        return "!"
    return get_guild_config(message.guild.id).get("prefix", "!") or "!"


def parse_duration(duration_str: str) -> int | None:
    match = re.fullmatch(r"(\d+)([smhd])", duration_str.strip().lower())
    if not match:
        return None
    val = int(match.group(1))
    unit = match.group(2)
    return val * {"s": 1, "m": 60, "h": 3600, "d": 86400}[unit]


def parse_hex_color(hex_str: str, default=0x6A0DAD) -> discord.Color:
    try:
        cleaned = str(hex_str).strip().lstrip("#")
        return discord.Color(int(cleaned, 16))
    except Exception:
        return discord.Color(default)


intents = discord.Intents.default()
intents.message_content = True
intents.members = True
intents.voice_states = True

bot = commands.Bot(command_prefix=get_dynamic_prefix, intents=intents, help_command=None)

trade_confirmations = {}
ticket_trade_parties = {}
user_levels = {}
active_temp_vcs = {}
voice_timers = {}
action_tracker = defaultdict(lambda: defaultdict(deque))
join_tracker = defaultdict(deque)
active_giveaways = {}
async def send_mod_log(guild: discord.Guild, title: str, description: str, color=discord.Color.orange()):
    cfg = get_guild_config(guild.id)
    log_id = int(cfg.get("mod_log_channel_id") or 0)
    if not log_id:
        return
    ch = guild.get_channel(log_id)
    if isinstance(ch, discord.TextChannel):
        embed = discord.Embed(title=title, description=description, color=color, timestamp=discord.utils.utcnow())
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
    def __init__(self, section_type: str = "دعم"):
        super().__init__(timeout=None)
        self.section_type = section_type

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
        sec = self._detect_section(interaction)
        cfg = get_guild_config(interaction.guild.id)
        required_role_id = int(cfg.get("role_ids", {}).get(sec) or 0)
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
        sec = self._detect_section(interaction)
        cfg = get_guild_config(interaction.guild.id)
        required_role_id = int(cfg.get("role_ids", {}).get(sec) or 0)
        has_role = required_role_id and any(r.id == required_role_id for r in interaction.user.roles)

        if not has_role and not interaction.user.guild_permissions.manage_channels:
            return await interaction.response.send_message(
                f"❌ عذراً، رتبة هذا القسم (`{sec}`) والإدارة فقط هي من تستطيع إغلاق التكت!",
                ephemeral=True,
            )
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

    await ticket_channel.send(content=mention_text, embed=embed, view=TicketControlView(section_type))
    await interaction.response.send_message(f"✅ تم فتح التذكتك بنجاح في {ticket_channel.mention}", ephemeral=True)
    return ticket_channel


class MiddlemanModal(Modal, title="تفاصيل صفقة الوساطة"):
    def __init__(self, q_cfg: dict):
        super().__init__()
        self.q_cfg = q_cfg
        self.get_item = TextInput(label=q_cfg.get("q1", "وش بتاخذ؟")[:45], style=TextStyle.paragraph, required=True)
        self.give_item = TextInput(label=q_cfg.get("q2", "وش بتعطي؟")[:45], style=TextStyle.paragraph, required=True)
        self.other_user = TextInput(label=q_cfg.get("q3", "يوزر الطرف الثاني")[:45], style=TextStyle.short, required=True)
        self.tip = TextInput(label=q_cfg.get("q4", "التيب او الهدية")[:45], style=TextStyle.short, required=False)
        for item in (self.get_item, self.give_item, self.other_user, self.tip):
            self.add_item(item)

    async def on_submit(self, interaction: discord.Interaction):
        guild = interaction.guild
        cfg = get_guild_config(guild.id)
        num = get_next_ticket_number(guild.id, "وسيط")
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
            cfg["role_ids"].get("وسيط", 0), cfg["category_ids"].get("وسيط", 0),
            discord.Color.gold(), fields, second_member=second_member,
        )
        parties = [interaction.user] + ([second_member] if second_member else [])
        ticket_trade_parties[channel.id] = parties


class DevelopmentModal(Modal, title="تفاصيل تطوير المابات"):
    def __init__(self, q_cfg: dict):
        super().__init__()
        self.q_cfg = q_cfg
        self.dev_target = TextInput(label=q_cfg.get("q1", "اكتب وش تبي اطور")[:45], style=TextStyle.paragraph, required=True)
        self.dev_price = TextInput(label=q_cfg.get("q2", "بكم تبي تطور")[:45], style=TextStyle.short, required=True)
        self.mokaabel = TextInput(label=q_cfg.get("q3", "اكتب المقابل هنا")[:45], style=TextStyle.paragraph, required=True)
        self.account_name = TextInput(label=q_cfg.get("q4", "اكتب اسم حسابك هنا")[:45], style=TextStyle.short, required=True)
        for item in (self.dev_target, self.dev_price, self.mokaabel, self.account_name):
            self.add_item(item)

    async def on_submit(self, interaction: discord.Interaction):
        guild = interaction.guild
        cfg = get_guild_config(guild.id)
        num = get_next_ticket_number(guild.id, "تطوير")
        channel_name = f"تكت-تطوير-{num:03d}"
        await create_ticket_channel(
            interaction, channel_name, "تطوير",
            cfg["role_ids"].get("تطوير", 0), cfg["category_ids"].get("تطوير", 0),
            discord.Color.blue(), [
                (self.q_cfg.get("q1", "المراد التطوير"), self.dev_target.value),
                (self.q_cfg.get("q2", "سعر التطوير"), self.dev_price.value),
                (self.q_cfg.get("q3", "المقابل"), self.mokaabel.value),
                (self.q_cfg.get("q4", "اسم الحساب"), self.account_name.value),
            ],
        )


class HouseColorModal(Modal, title="تفاصيل طلب ألوان البيوت"):
    def __init__(self, map_name: str, color_name: str, q_cfg: dict):
        super().__init__(title=f"ألوان بيوت ({map_name})"[:45])
        self.map_name = map_name
        self.color_name = color_name
        self.q_cfg = q_cfg
        self.daman = TextInput(label=q_cfg.get("q1", "وش ضمانك؟")[:45], style=TextStyle.paragraph, required=True)
        self.mokaabel = TextInput(label=q_cfg.get("q2", "وش مقابلك؟")[:45], style=TextStyle.paragraph, required=True)
        self.ingame_name = TextInput(label=q_cfg.get("q3", "اسمك باللعبة")[:45], style=TextStyle.short, required=True)
        for item in (self.daman, self.mokaabel, self.ingame_name):
            self.add_item(item)

    async def on_submit(self, interaction: discord.Interaction):
        guild = interaction.guild
        cfg = get_guild_config(guild.id)
        num = get_next_ticket_number(guild.id, "ألوان")
        channel_name = f"تكت-ألوان-{num:03d}"
        await create_ticket_channel(
            interaction, channel_name, "ألوان",
            cfg["role_ids"].get("ألوان", 0), cfg["category_ids"].get("ألوان", 0),
            discord.Color.green(), [
                ("نوع الماب", self.map_name),
                ("اللون المطلوب", self.color_name),
                (self.q_cfg.get("q1", "الضمان"), self.daman.value),
                (self.q_cfg.get("q2", "المقابل"), self.mokaabel.value),
                (self.q_cfg.get("q3", "اسم اللاعب"), self.ingame_name.value),
            ],
        )


class SupportModal(Modal, title="الدعم الفني"):
    def __init__(self, q_cfg: dict):
        super().__init__()
        self.q_cfg = q_cfg
        self.issue = TextInput(label=q_cfg.get("q1", "ما هي مشكلتك؟")[:45], style=TextStyle.paragraph, required=True)
        self.add_item(self.issue)

    async def on_submit(self, interaction: discord.Interaction):
        guild = interaction.guild
        cfg = get_guild_config(guild.id)
        num = get_next_ticket_number(guild.id, "دعم")
        channel_name = f"تكت-دعم-{num:03d}"
        await create_ticket_channel(
            interaction, channel_name, "دعم",
            cfg["role_ids"].get("دعم", 0), cfg["category_ids"].get("دعم", 0),
            discord.Color.red(), [(self.q_cfg.get("q1", "وصف المشكلة"), self.issue.value)],
        )


class ColorSelect(Select):
    def __init__(self, map_name: str, guild_id: int = None):
        self.map_name = map_name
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
        await interaction.response.send_modal(HouseColorModal(self.map_name, self.values[0], q_cfg))


class ColorSelectView(View):
    def __init__(self, map_name: str, guild_id: int = None):
        super().__init__(timeout=None)
        self.add_item(ColorSelect(map_name, guild_id))


class MapSelect(Select):
    def __init__(self):
        options = [
            discord.SelectOption(label="ماب السرقة", value="ماب السرقة", description="لطلب ألوان ماب السرقة", emoji="🥷"),
            discord.SelectOption(label="ماب النط", value="ماب النط", description="لطلب ألوان ماب النط", emoji="🦘"),
        ]
        super().__init__(placeholder="يرجى تحديد ماب الألوان...", options=options)

    async def callback(self, interaction: discord.Interaction):
        g_id = interaction.guild.id if interaction.guild else None
        await interaction.response.send_message("يرجى اختيار اللون المطلوب:", view=ColorSelectView(self.values[0], g_id), ephemeral=True)


class MapSelectView(View):
    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(MapSelect())


class TicketTypeSelect(Select):
    def __init__(self):
        options = [
            discord.SelectOption(label="وسيط مضمون", value="وسيط", description="لفتح تكت وساطة وتداول بين طرفين", emoji="⚖️"),
            discord.SelectOption(label="تطوير المابات", value="تطوير", description="لطلب خدمة تطوير مابات", emoji="📊"),
            discord.SelectOption(label="الالوان بيوت", value="ألوان", description="لطلب خدمة الألوان بيوت", emoji="🎨"),
            discord.SelectOption(label="التواصل مع الدعم الفني", value="دعم", description="لأي مشكلة أو استفسار", emoji="🎧"),
        ]
        super().__init__(placeholder="اختر نوع التذكرة...", options=options, custom_id="main_ticket_type_select")

    async def callback(self, interaction: discord.Interaction):
        val = self.values[0]
        g_id = interaction.guild.id if interaction.guild else 0
        modals_cfg = get_guild_config(g_id).get("modals", DEFAULT_MODALS)
        if val == "وسيط":
            await interaction.response.send_modal(MiddlemanModal(modals_cfg.get("وسيط", DEFAULT_MODALS["وسيط"])))
        elif val == "تطوير":
            await interaction.response.send_modal(DevelopmentModal(modals_cfg.get("تطوير", DEFAULT_MODALS["تطوير"])))
        elif val == "ألوان":
            await interaction.response.send_message("يرجى تحديد ماب الألوان:", view=MapSelectView(), ephemeral=True)
        elif val == "دعم":
            await interaction.response.send_modal(SupportModal(modals_cfg.get("دعم", DEFAULT_MODALS["دعم"])))


class MainTicketView(View):
    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(TicketTypeSelect())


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
            msg = w_cfg.get("message", DEFAULT_CONFIG["welcome"]["message"]).format(
                user=member.mention, username=member.name, server=member.guild.name, count=member.guild.member_count
            )
            try:
                await ch.send(msg)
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
                    await lvl_ch.send(lvl_up_template.format(user=member.mention, level=udata["level"], server=member.guild.name))
            else:
                save_user_level_data(member.guild.id, member.id, udata["xp"], udata["level"])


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

    if sec.get("anti_link_enabled", False) and not message.author.guild_permissions.manage_messages and not is_whitelisted(message.guild, message.author.id):
        if re.search(r"(https?://|discord\.gg/|discord\.com/invite/)", message.content, re.IGNORECASE):
            try:
                await message.delete()
                wm = await message.channel.send(f"🚫 {message.author.mention}، يُمنع إرسال الروابط هنا.")
                await asyncio.sleep(4)
                await wm.delete()
            except Exception:
                pass
            return

    if message.content.startswith(prefix):
        without_prefix = message.content[len(prefix):].strip()
        if without_prefix:
            parts = without_prefix.split(" ", 1)
            invoked = parts[0].lower()
            rest = parts[1] if len(parts) > 1 else ""
            for real_cmd, alias_csv in (cfg.get("custom_aliases") or {}).items():
                aliases_list = [a.strip().lower() for a in alias_csv.split(",") if a.strip()]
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

    udata = get_user_level_data(message.guild.id, message.author.id)
    udata["xp"] += text_xp
    if udata["xp"] >= 100:
        udata["xp"] = 0
        udata["level"] += 1
        save_user_level_data(message.guild.id, message.author.id, udata["xp"], udata["level"])
        lvl_ch = message.guild.get_channel(level_ch_id) if level_ch_id else None
        if lvl_ch:
            await lvl_ch.send(lvl_up_template.format(user=message.author.mention, level=udata["level"], server=message.guild.name))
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


@bot.command(name="ban")
@commands.has_permissions(ban_members=True)
async def ban_cmd(ctx: commands.Context, member: discord.Member, *, reason: str = "بدون سبب"):
    if not can_moderate(ctx, member):
        return await ctx.send("❌ لا يمكنك حظر هذا العضو بسبب ترتيب الرتب.")
    await member.ban(reason=f"{reason} | {ctx.author}")
    await ctx.send(f"🔨 تم حظر {member.mention} | **السبب:** {reason}")
    await send_mod_log(ctx.guild, "🔨 حظر عضو", f"**العضو:** {member} (`{member.id}`)\n**المشرف:** {ctx.author.mention}\n**السبب:** {reason}", discord.Color.red())


@bot.command(name="unban")
@commands.has_permissions(ban_members=True)
async def unban_cmd(ctx: commands.Context, user_id: int):
    await ctx.guild.unban(discord.Object(id=user_id), reason=f"By {ctx.author}")
    await ctx.send(f"✅ تم فك الحظر عن `{user_id}`.")


@bot.command(name="kick")
@commands.has_permissions(kick_members=True)
async def kick_cmd(ctx: commands.Context, member: discord.Member, *, reason: str = "بدون سبب"):
    if not can_moderate(ctx, member):
        return await ctx.send("❌ لا يمكنك طرد هذا العضو بسبب ترتيب الرتب.")
    await member.kick(reason=f"{reason} | {ctx.author}")
    await ctx.send(f"👢 تم طرد {member.mention} | **السبب:** {reason}")
    await send_mod_log(ctx.guild, "👢 طرد عضو", f"**العضو:** {member} (`{member.id}`)\n**المشرف:** {ctx.author.mention}\n**السبب:** {reason}", discord.Color.orange())


@bot.command(name="timeout")
@commands.has_permissions(moderate_members=True)
async def timeout_cmd(ctx: commands.Context, member: discord.Member, duration: str, *, reason: str = "بدون سبب"):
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
    await member.timeout(None, reason=f"By {ctx.author}")
    await ctx.send(f"✅ تم فك التايم أوت عن {member.mention}.")


@bot.command(name="warn")
@commands.has_permissions(manage_messages=True)
async def warn_cmd(ctx: commands.Context, member: discord.Member, *, reason: str = "غير محدد"):
    if warns_col is not None:
        warns_col.update_one({"_id": f"{ctx.guild.id}_{member.id}"}, {"$push": {"list": {"reason": reason, "mod": str(ctx.author), "time": int(time.time())}}}, upsert=True)
    await ctx.send(f"⚠️ تم تحذير {member.mention} بسبب: {reason}")


@bot.command(name="warnings")
@commands.has_permissions(manage_messages=True)
async def warnings_cmd(ctx: commands.Context, member: discord.Member):
    doc = warns_col.find_one({"_id": f"{ctx.guild.id}_{member.id}"}) if warns_col is not None else None
    w_list = (doc or {}).get("list", [])
    if not w_list:
        return await ctx.send(f"✅ لا توجد تحذيرات على {member.mention}.")
    lines = [f"`#{i+1}` **{w['reason']}** — `{w['mod']}`" for i, w in enumerate(w_list[-15:])]
    await ctx.send(embed=discord.Embed(title=f"⚠️ تحذيرات {member.display_name}", description="\n".join(lines), color=discord.Color.gold()))


@bot.command(name="clearwarnings")
@commands.has_permissions(administrator=True)
async def clearwarnings_cmd(ctx: commands.Context, member: discord.Member):
    if warns_col is not None:
        warns_col.delete_one({"_id": f"{ctx.guild.id}_{member.id}"})
    await ctx.send(f"🧹 تم مسح تحذيرات {member.mention}.")


@bot.command(name="clear")
@commands.has_permissions(manage_messages=True)
async def clear_cmd(ctx: commands.Context, amount: int):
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
    target = channel or ctx.channel
    await target.set_permissions(ctx.guild.default_role, send_messages=False)
    await ctx.send(f"🔒 تم قفل {target.mention}.")


@bot.command(name="unlock")
@commands.has_permissions(manage_channels=True)
async def unlock_cmd(ctx: commands.Context, channel: discord.TextChannel = None):
    target = channel or ctx.channel
    await target.set_permissions(ctx.guild.default_role, send_messages=True)
    await ctx.send(f"🔓 تم فتح {target.mention}.")


@bot.command(name="slowmode")
@commands.has_permissions(manage_channels=True)
async def slowmode_cmd(ctx: commands.Context, seconds: int):
    if seconds < 0 or seconds > 21600:
        return await ctx.send("⚠️ اختر رقماً بين `0` و `21600`.")
    await ctx.channel.edit(slowmode_delay=seconds)
    await ctx.send(f"⏱️ تم ضبط الوضع البطيء على `{seconds}` ثانية.")


@bot.command(name="role")
@commands.has_permissions(manage_roles=True)
async def role_cmd(ctx: commands.Context, member: discord.Member, role: discord.Role):
    if role in member.roles:
        await member.remove_roles(role)
        await ctx.send(f"➖ تم سحب رتبة **{role.name}** من {member.mention}.")
    else:
        await member.add_roles(role)
        await ctx.send(f"➕ تم إعطاء رتبة **{role.name}** لـ {member.mention}.")


@bot.command(name="nick")
@commands.has_permissions(manage_nicknames=True)
async def nick_cmd(ctx: commands.Context, member: discord.Member, *, nickname: str = None):
    await member.edit(nick=nickname)
    await ctx.send(f"✏️ تم تحديث اسم {member.mention}.")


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


@bot.tree.command(name="ticket", description="إنشاء بنل التكتات مع إمكانية إرفاق صورة")
@discord.app_commands.describe(image_url="ضع رابط الصورة المراد إضافتها في البنل (اختياري)")
async def slash_ticket_setup(interaction: discord.Interaction, image_url: str = None):
    if not interaction.user.guild_permissions.administrator:
        return await interaction.response.send_message("❌ هذا الأمر مخصص للإدارة فقط!", ephemeral=True)
    cfg = get_guild_config(interaction.guild.id).get("panel", {})
    embed = discord.Embed(
        title=cfg.get("title", DEFAULT_CONFIG["panel"]["title"]),
        description=cfg.get("description", DEFAULT_CONFIG["panel"]["description"]),
        color=parse_hex_color(cfg.get("color", "#6A0DAD")),
    )
    if image_url:
        embed.set_image(url=image_url)
    await interaction.channel.send(embed=embed, view=MainTicketView())
    await interaction.response.send_message("✅ تم إنشاء بنل التكتات بنجاح!", ephemeral=True)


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
    bot.add_view(MainTicketView())
    bot.add_view(TicketControlView())
    bot.add_view(VoiceControlView())
    try:
        synced = await bot.tree.sync()
        print(f"Synced {len(synced)} slash commands successfully.")
    except Exception as e:
        print(e)
    print(f"Logged in as {bot.user.name} - Ready & Online!")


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
    <p style="color:#94a3b8;">تحكم كامل في التذاكر، الاستمارات، الألوان، الفويس، المستويات، الاختصارات، القيف أواي، والحماية.</p>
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
  .sidebar { width: 245px; background: #111827; border-left: 1px solid #1f2937; padding: 18px 12px; flex-shrink: 0; }
  .tab-btn { display: block; width: 100%; text-align: right; background: transparent; color: #cbd5e1; border: none; padding: 11px 14px; border-radius: 10px; font-size: 14px; cursor: pointer; margin-bottom: 6px; }
  .tab-btn:hover, .tab-btn.active { background: #1e293b; color: #fff; border-right: 3px solid #6A0DAD; }
  .main { flex: 1; padding: 22px; max-width: 980px; }
  .alert { background: #065f46; border: 1px solid #10b981; padding: 12px 16px; border-radius: 10px; margin-bottom: 16px; }
  .card { background: #111827; border: 1px solid #1f2937; border-radius: 15px; padding: 20px; margin-bottom: 18px; }
  .card h3 { margin-top: 0; color: #c084fc; border-bottom: 1px solid #1f2937; padding-bottom: 8px; }
  .grid-2 { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
  .grid-3 { display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 12px; }
  label { display: block; font-size: 13px; color: #94a3b8; margin-top: 10px; margin-bottom: 4px; }
  input, select, textarea { width: 100%; padding: 9px 11px; background: #090d16; border: 1px solid #334155; border-radius: 8px; color: #fff; font-size: 14px; }
  .tab-panel { display: none; }
  .tab-panel.active { display: block; }
  .color-row { display: grid; grid-template-columns: 2fr 1fr auto; gap: 8px; align-items: end; margin-bottom: 8px; }
  .btn-save { background: linear-gradient(135deg, #10b981, #059669); color: #fff; border: none; padding: 14px; border-radius: 10px; font-size: 16px; font-weight: bold; cursor: pointer; width: 100%; margin-top: 10px; }
  .btn-add { background: #3b82f6; color: #fff; border: none; padding: 8px 14px; border-radius: 8px; cursor: pointer; font-weight: bold; margin-bottom: 10px; }
  .btn-del { background: #ef4444; color: #fff; border: none; padding: 9px 12px; border-radius: 8px; cursor: pointer; }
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
  <div style="font-weight:bold; font-size:18px; color:#c084fc; padding:6px 10px 16px;">⚡ T31 Control</div>
  <button type="button" class="tab-btn active" onclick="openTab('tickets', this)">🎫 التذاكر والاستمارات</button>
  <button type="button" class="tab-btn" onclick="openTab('general', this)">⚙️ الرومات والرتب</button>
  <button type="button" class="tab-btn" onclick="openTab('aliases', this)">⌨️ اختصارات الأوامر</button>
  <button type="button" class="tab-btn" onclick="openTab('giveaway', this)">🎁 القيف أواي</button>
  <button type="button" class="tab-btn" onclick="openTab('welcome', this)">👋 الترحيب والمستويات</button>
  <button type="button" class="tab-btn" onclick="openTab('security', this)">🛡️ الحماية والردود</button>
</div>

<div class="main">
  <a href="/dashboard" style="color:#93c5fd; text-decoration:none; font-size:13px;">← العودة للسيرفرات</a>
  <h2 style="margin:6px 0 16px;">لوحة تحكم السيرفر ({{ guild_id }})</h2>
  {% if msg %}<div class="alert">{{ msg }}</div>{% endif %}

  <form method="POST" action="/guild/{{ guild_id }}">
    <input type="hidden" name="form_type" value="save_settings">

    <div id="tab-tickets" class="tab-panel active">
      <div class="card">
        <h3>📋 بنل التذاكر الرئيسي (/ticket)</h3>
        <div class="grid-2">
          <div><label>عنوان البنل</label><input name="panel_title" value="{{ cfg.panel.title }}"></div>
          <div><label>لون الإيمبد (Hex)</label><input name="panel_color" value="{{ cfg.panel.color }}"></div>
        </div>
        <label>وصف البنل</label>
        <textarea name="panel_description" rows="2">{{ cfg.panel.description }}</textarea>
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

        <hr style="border:none; border-top:1px solid #1f2937; margin:16px 0;">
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

    <div id="tab-general" class="tab-panel">
      <div class="card">
        <h3>🆔 آيديات الرومات العامة</h3>
        <div class="grid-2">
          <div><label>البادئة (Prefix)</label><input name="prefix" value="{{ cfg.prefix }}"></div>
          <div><label>روم إنشاء الفويس المؤقت (Create VC)</label><input name="create_vc_id" value="{{ cfg.create_vc_id }}"></div>
          <div><label>روم التقييمات (Vouches)</label><input name="vouches_channel_id" value="{{ cfg.vouches_channel_id }}"></div>
          <div><label>روم المستويات (Levels)</label><input name="level_channel_id" value="{{ cfg.level_channel_id }}"></div>
          <div><label>روم سجل الإدارة والحماية (Mod Log)</label><input name="mod_log_channel_id" value="{{ cfg.mod_log_channel_id }}"></div>
        </div>
      </div>
      <div class="card">
        <h3>🛡️ رتب أقسام التذاكر (Role IDs)</h3>
        <div class="grid-2">
          <div><label>رتبة الوسيط</label><input name="role_وسيط" value="{{ cfg.role_ids['وسيط'] }}"></div>
          <div><label>رتبة التطوير</label><input name="role_تطوير" value="{{ cfg.role_ids['تطوير'] }}"></div>
          <div><label>رتبة الألوان</label><input name="role_ألوان" value="{{ cfg.role_ids['ألوان'] }}"></div>
          <div><label>رتبة الدعم الفني</label><input name="role_دعم" value="{{ cfg.role_ids['دعم'] }}"></div>
        </div>
      </div>
      <div class="card">
        <h3>📁 كاتيجوريز أقسام التذاكر (Category IDs)</h3>
        <div class="grid-2">
          <div><label>كاتيجوري الوسيط</label><input name="cat_وسيط" value="{{ cfg.category_ids['وسيط'] }}"></div>
          <div><label>كاتيجوري التطوير</label><input name="cat_تطوير" value="{{ cfg.category_ids['تطوير'] }}"></div>
          <div><label>كاتيجوري الألوان</label><input name="cat_ألوان" value="{{ cfg.category_ids['ألوان'] }}"></div>
          <div><label>كاتيجوري الدعم الفني</label><input name="cat_دعم" value="{{ cfg.category_ids['دعم'] }}"></div>
        </div>
      </div>
    </div>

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

    <div id="tab-security" class="tab-panel">
      <div class="card">
        <h3>🛡️ الحماية (Anti-Nuke & Anti-Raid & Anti-Link)</h3>
        <div class="grid-2">
          <div>
            <label>حماية التخريب (Anti-Nuke)</label>
            <select name="anti_nuke_enabled">
              <option value="true" {% if cfg.security.anti_nuke_enabled %}selected{% endif %}>مفعّل</option>
              <option value="false" {% if not cfg.security.anti_nuke_enabled %}selected{% endif %}>معطّل</option>
            </select>
          </div>
          <div>
            <label>الإجراء</label>
            <select name="anti_nuke_action">
              <option value="ban" {% if cfg.security.anti_nuke_action == 'ban' %}selected{% endif %}>حظر (Ban)</option>
              <option value="kick" {% if cfg.security.anti_nuke_action == 'kick' %}selected{% endif %}>طرد (Kick)</option>
              <option value="strip_roles" {% if cfg.security.anti_nuke_action == 'strip_roles' %}selected{% endif %}>سحب الرتب</option>
            </select>
          </div>
          <div>
            <label>حماية هجوم الدخول (Anti-Raid)</label>
            <select name="anti_raid_enabled">
              <option value="true" {% if cfg.security.anti_raid_enabled %}selected{% endif %}>مفعّل</option>
              <option value="false" {% if not cfg.security.anti_raid_enabled %}selected{% endif %}>معطّل</option>
            </select>
          </div>
          <div>
            <label>منع الروابط (Anti-Link)</label>
            <select name="anti_link_enabled">
              <option value="true" {% if cfg.security.anti_link_enabled %}selected{% endif %}>مفعّل</option>
              <option value="false" {% if not cfg.security.anti_link_enabled %}selected{% endif %}>معطّل</option>
            </select>
          </div>
        </div>
        <div class="grid-3">
          <div><label>حد القنوات (10 ثوانٍ)</label><input type="number" name="channel_limit" value="{{ cfg.security.channel_limit }}"></div>
          <div><label>حد الرولات والحظر (10 ثوانٍ)</label><input type="number" name="role_limit" value="{{ cfg.security.role_limit }}"></div>
          <div><label>حد دخول الأعضاء (Raid)</label><input type="number" name="join_limit" value="{{ cfg.security.join_limit }}"></div>
        </div>
        <label>القائمة البيضاء (آيديات مفصولة بفاصلة)</label>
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
        else:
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

            wl_list = [x.strip() for x in request.form.get("whitelist_ids", "").split(",") if x.strip().isdigit()]
            role_lim = int(request.form.get("role_limit") or 3)

            updated = {
                "prefix": request.form.get("prefix", "!").strip() or "!",
                "mod_log_channel_id": int(request.form.get("mod_log_channel_id") or 0),
                "vouches_channel_id": int(request.form.get("vouches_channel_id") or 0),
                "level_channel_id": int(request.form.get("level_channel_id") or 0),
                "create_vc_id": int(request.form.get("create_vc_id") or 0),
                "panel": {
                    "title": request.form.get("panel_title", DEFAULT_CONFIG["panel"]["title"]),
                    "description": request.form.get("panel_description", DEFAULT_CONFIG["panel"]["description"]),
                    "color": request.form.get("panel_color", "#6A0DAD"),
                },
                "modals": modals_updated,
                "role_ids": {
                    "وسيط": int(request.form.get("role_وسيط") or 0),
                    "تطوير": int(request.form.get("role_تطوير") or 0),
                    "ألوان": int(request.form.get("role_ألوان") or 0),
                    "دعم": int(request.form.get("role_دعم") or 0),
                },
                "category_ids": {
                    "وسيط": int(request.form.get("cat_وسيط") or 0),
                    "تطوير": int(request.form.get("cat_تطوير") or 0),
                    "ألوان": int(request.form.get("cat_ألوان") or 0),
                    "دعم": int(request.form.get("cat_دعم") or 0),
                },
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
                "security": {
                    "anti_nuke_enabled": request.form.get("anti_nuke_enabled") == "true",
                    "anti_nuke_action": request.form.get("anti_nuke_action", "ban"),
                    "channel_limit": int(request.form.get("channel_limit") or 3),
                    "role_limit": role_lim,
                    "ban_limit": role_lim,
                    "anti_raid_enabled": request.form.get("anti_raid_enabled") == "true",
                    "join_limit": int(request.form.get("join_limit") or 6),
                    "anti_link_enabled": request.form.get("anti_link_enabled") == "true",
                    "whitelist_ids": wl_list,
                },
            }
            save_guild_config(guild_id, updated)
            status_msg = "✅ تم حفظ جميع التعديلات في قاعدة البيانات بنجاح!"

    cfg = get_guild_config(guild_id)
    auto_replies_text = "\n".join(f"{k} = {v}" for k, v in (cfg.get("auto_replies") or {}).items())
    level_roles_text = "\n".join(f"{k} = {v}" for k, v in (cfg.get("level_roles") or {}).items())
    whitelist_text = ", ".join(str(x) for x in cfg.get("security", {}).get("whitelist_ids", []))

    return render_template_string(
        DASH_HTML,
        guild_id=guild_id,
        cfg=cfg,
        auto_replies_text=auto_replies_text,
        level_roles_text=level_roles_text,
        whitelist_text=whitelist_text,
        msg=status_msg,
    )


def run_flask():
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)


if __name__ == "__main__":
    if not TOKEN:
        raise RuntimeError("TOKEN environment variable is missing!")
    threading.Thread(target=run_flask, daemon=True).start()
    bot.run(TOKEN)
