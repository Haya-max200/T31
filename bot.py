import asyncio
import datetime
import io
import os
import random
import re
import threading
import time
import uuid
from collections import defaultdict, deque
from urllib.parse import urlencode

import discord
from discord.ext import commands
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

DEFAULT_TICKET_OPTIONS = [
    {
        "id": "rainbow",
        "label": "رينبو (Rainbow)",
        "emoji": "🌈",
        "description": "فتح تذكرة لطلب أو استفسار بخصوص رينبو",
        "category_id": 0,
        "support_role_id": 0,
        "welcome_msg": "أهلاً {user}، تم فتح تذكرة قسم **رينبو**. فريق الدعم سيخدمك حالاً."
    },
    {
        "id": "radioactive",
        "label": "راديو أكتف (Radioactive)",
        "emoji": "☢️",
        "description": "فتح تذكرة لطلب أو استفسار بخصوص راديو أكتف",
        "category_id": 0,
        "support_role_id": 0,
        "welcome_msg": "أهلاً {user}، تم فتح تذكرة قسم **راديو أكتف**. فريق الدعم سيخدمك حالاً."
    },
    {
        "id": "support",
        "label": "الدعم الفني العام",
        "emoji": "🛠️",
        "description": "تواصل مع الإدارة لأي استفسار أو مشكلة",
        "category_id": 0,
        "support_role_id": 0,
        "welcome_msg": "أهلاً {user}، فريق الدعم الفني معك الآن."
    }
]

DEFAULT_ALIASES = {
    "ban": "حظر,باند",
    "unban": "فك_حظر",
    "kick": "طرد",
    "timeout": "تايم,ميوت",
    "untimeout": "فك_تايم,فك_ميوت",
    "warn": "تحذير,انذار",
    "warnings": "تحذيرات,انذارات",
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
    "ticketpanel": "تكت,تذكرة"
}

DEFAULT_CONFIG = {
    "prefix": "!",
    "mod_log_channel_id": 0,
    "create_vc_id": 1578156269838008360,
    "level_channel_id": 1578072614964953251,
    "level_up_message": "🎉 مبروك {user}! ارتفع مستواك إلى **المستوى {level}**!",
    "level_roles": {},  # {"5": role_id}
    "welcome": {
        "enabled": True,
        "channel_id": 0,
        "message": "أهلاً بك {user} في سيرفر **{server}**! أنت العضو رقم `#{count}`.",
        "embed_enabled": True,
        "embed_color": "#5865F2",
        "image_url": "",
        "auto_role_id": 0
    },
    "tickets": {
        "panel_title": "🎫 مركز الدعم والطلبات",
        "panel_description": "اختر القسم أو اللون المناسب من القائمة بالأسفل لفتح تذكرة خاصة مع الإدارة.",
        "panel_color": "#5865F2",
        "style": "select",  # select or buttons
        "transcript_channel_id": 0,
        "options": DEFAULT_TICKET_OPTIONS
    },
    "custom_aliases": DEFAULT_ALIASES.copy(),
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
        "whitelist_ids": []
    }
}

mongo_client = None
config_col = None
levels_col = None
warns_col = None
giveaways_col = None

if MONGO_URI:
    mongo_client = MongoClient(MONGO_URI)
    db = mongo_client["t31_bot_db"]
    config_col = db["guild_configs"]
    levels_col = db["user_levels"]
    warns_col = db["user_warnings"]
    giveaways_col = db["active_giveaways"]


def deep_copy_default():
    return {
        "prefix": DEFAULT_CONFIG["prefix"],
        "mod_log_channel_id": DEFAULT_CONFIG["mod_log_channel_id"],
        "create_vc_id": DEFAULT_CONFIG["create_vc_id"],
        "level_channel_id": DEFAULT_CONFIG["level_channel_id"],
        "level_up_message": DEFAULT_CONFIG["level_up_message"],
        "level_roles": dict(DEFAULT_CONFIG["level_roles"]),
        "welcome": dict(DEFAULT_CONFIG["welcome"]),
        "tickets": {
            **DEFAULT_CONFIG["tickets"],
            "options": [dict(o) for o in DEFAULT_TICKET_OPTIONS]
        },
        "custom_aliases": dict(DEFAULT_ALIASES),
        "auto_replies": {},
        "security": {
            **DEFAULT_CONFIG["security"],
            "whitelist_ids": []
        }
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
                    cfg[k].update(v)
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


def parse_hex_color(hex_str: str, default=0x5865F2) -> discord.Color:
    try:
        cleaned = hex_str.strip().lstrip("#")
        return discord.Color(int(cleaned, 16))
    except Exception:
        return discord.Color(default)


# ==========================================
# 2. إعداد البوت والحماية واللوق
# ==========================================
intents = discord.Intents.all()
bot = commands.Bot(command_prefix=get_dynamic_prefix, intents=intents, help_command=None)

temp_voice_channels = set()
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
    cfg = get_guild_config(guild.id)
    wl = cfg.get("security", {}).get("whitelist_ids", [])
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
        await send_mod_log(guild, "🛡️ تدخل نظام الحماية (Anti-Nuke)", f"**المستخدم:** <@{user_id}> (`{user_id}`)\n**الإجراء:** `{action_mode}`\n**السبب:** {reason}", discord.Color.red())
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
async def on_ready():
    bot.add_view(DynamicTicketPanelView())
    bot.add_view(TicketControlView())
    print(f"Bot logged in as {bot.user} (ID: {bot.user.id})")


@bot.event
async def on_command_error(ctx: commands.Context, error):
    if isinstance(error, commands.MissingPermissions):
        await ctx.send("❌ ليس لديك الصلاحيات الكافية لتنفيذ هذا الأمر.")
    elif isinstance(error, commands.BotMissingPermissions):
        await ctx.send("❌ تنقصني صلاحيات في السيرفر لتنفيذ هذا الأمر.")
    elif isinstance(error, commands.MissingRequiredArgument):
        await ctx.send(f"⚠️ بيانات الأمر ناقصة. اكتب `{ctx.prefix}اوامر` لعرض طريقة الاستخدام.")
    elif isinstance(error, commands.BadArgument):
        await ctx.send("⚠️ تأكد من كتابة العضو أو الرقم أو المدة بشكل صحيح.")
    elif isinstance(error, commands.CommandNotFound):
        pass
    else:
        print(f"Command error: {error}")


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
        role = member.guild.get_role(auto_role_id)
        if role:
            try:
                await member.add_roles(role, reason="Auto Role on join")
            except Exception:
                pass

    if w_cfg.get("enabled", True):
        w_ch_id = int(w_cfg.get("channel_id") or 0)
        channel = member.guild.get_channel(w_ch_id) if w_ch_id else None
        if isinstance(channel, discord.TextChannel):
            raw_msg = w_cfg.get("message", DEFAULT_CONFIG["welcome"]["message"])
            formatted = raw_msg.format(
                user=member.mention,
                username=member.name,
                server=member.guild.name,
                count=member.guild.member_count
            )
            try:
                if w_cfg.get("embed_enabled", True):
                    emb = discord.Embed(
                        title=f"👋 أهلاً بك في {member.guild.name}",
                        description=formatted,
                        color=parse_hex_color(w_cfg.get("embed_color", "#5865F2"))
                    )
                    emb.set_thumbnail(url=member.display_avatar.url)
                    if w_cfg.get("image_url"):
                        emb.set_image(url=w_cfg["image_url"])
                    await channel.send(content=member.mention, embed=emb)
                else:
                    await channel.send(formatted)
            except Exception:
                pass


@bot.event
async def on_voice_state_update(member: discord.Member, before: discord.VoiceState, after: discord.VoiceState):
    if member.bot:
        return
    cfg = get_guild_config(member.guild.id)
    create_vc_id = int(cfg.get("create_vc_id") or 0)

    if create_vc_id and after.channel and after.channel.id == create_vc_id:
        try:
            new_vc = await member.guild.create_voice_channel(
                name=f"🔊 {member.display_name}",
                category=after.channel.category,
                reason="Temporary voice channel"
            )
            temp_voice_channels.add(new_vc.id)
            await member.move_to(new_vc)
        except Exception as e:
            print(f"Temp VC error: {e}")

    if before.channel and before.channel.id in temp_voice_channels:
        if len(before.channel.members) == 0:
            temp_voice_channels.discard(before.channel.id)
            try:
                await before.channel.delete(reason="Empty temp VC")
            except Exception:
                pass


@bot.event
async def on_message(message: discord.Message):
    if message.author.bot or not message.guild:
        return

    cfg = get_guild_config(message.guild.id)
    prefix = cfg.get("prefix", "!") or "!"
    sec = cfg.get("security", {})

    # منع الروابط (Anti-Link)
    if sec.get("anti_link_enabled", False) and not message.author.guild_permissions.manage_messages and not is_whitelisted(message.guild, message.author.id):
        if re.search(r"(https?://|discord\.gg/|discord\.com/invite/)", message.content, re.IGNORECASE):
            try:
                await message.delete()
                warn_m = await message.channel.send(f"🚫 {message.author.mention}، يُمنع إرسال الروابط هنا.")
                await asyncio.sleep(4)
                await warn_m.delete()
            except Exception:
                pass
            return

    # معالجة الاختصارات المخصصة من الداش بورد (Custom Aliases)
    if message.content.startswith(prefix):
        without_prefix = message.content[len(prefix):].strip()
        if without_prefix:
            parts = without_prefix.split(" ", 1)
            invoked = parts[0].lower()
            rest = parts[1] if len(parts) > 1 else ""
            custom_aliases = cfg.get("custom_aliases") or {}
            for real_cmd, alias_csv in custom_aliases.items():
                aliases_list = [a.strip().lower() for a in alias_csv.split(",") if a.strip()]
                if invoked in aliases_list:
                    message.content = f"{prefix}{real_cmd}" + (f" {rest}" if rest else "")
                    break

    # الردود التلقائية
    if not message.content.startswith(prefix):
        auto_replies = cfg.get("auto_replies") or {}
        content_lower = message.content.strip().lower()
        for trigger, reply_text in auto_replies.items():
            if trigger.strip().lower() == content_lower:
                try:
                    await message.channel.send(reply_text)
                except Exception:
                    pass
                break

    # نظام المستويات + مكافآت الرتب
    if levels_col is not None:
        doc_id = f"{message.guild.id}_{message.author.id}"
        user_data = levels_col.find_one({"_id": doc_id}) or {"xp": 0, "level": 1}
        new_xp = user_data["xp"] + 15
        current_level = user_data["level"]
        xp_needed = current_level * 100

        if new_xp >= xp_needed:
            new_xp -= xp_needed
            current_level += 1
            lvl_ch_id = int(cfg.get("level_channel_id") or 0)
            lvl_channel = message.guild.get_channel(lvl_ch_id) if lvl_ch_id else message.channel
            lvl_msg = cfg.get("level_up_message", DEFAULT_CONFIG["level_up_message"]).format(
                user=message.author.mention,
                level=current_level,
                server=message.guild.name
            )
            if isinstance(lvl_channel, discord.TextChannel):
                try:
                    await lvl_channel.send(lvl_msg)
                except Exception:
                    pass

            # إعطاء رتبة المستوى إن وجدت
            lvl_roles = cfg.get("level_roles") or {}
            reward_role_id = int(lvl_roles.get(str(current_level)) or 0)
            if reward_role_id:
                r = message.guild.get_role(reward_role_id)
                if r:
                    try:
                        await message.author.add_roles(r, reason=f"Reached level {current_level}")
                    except Exception:
                        pass

        levels_col.update_one({"_id": doc_id}, {"$set": {"xp": new_xp, "level": current_level}}, upsert=True)

    await bot.process_commands(message)


@bot.event
async def on_guild_channel_delete(channel: discord.abc.GuildChannel):
    sec = get_guild_config(channel.guild.id).get("security", {})
    if not sec.get("anti_nuke_enabled", True):
        return
    actor_id = await fetch_recent_audit_actor(channel.guild, discord.AuditLogAction.channel_delete)
    if actor_id:
        await record_and_check_abuse(channel.guild, actor_id, "ch_del", int(sec.get("channel_limit", 3)), int(sec.get("window_seconds", 10)), sec.get("anti_nuke_action", "ban"), "حذف قنوات جماعي")


@bot.event
async def on_guild_channel_create(channel: discord.abc.GuildChannel):
    sec = get_guild_config(channel.guild.id).get("security", {})
    if not sec.get("anti_nuke_enabled", True):
        return
    actor_id = await fetch_recent_audit_actor(channel.guild, discord.AuditLogAction.channel_create)
    if actor_id:
        await record_and_check_abuse(channel.guild, actor_id, "ch_crt", int(sec.get("channel_limit", 3)), int(sec.get("window_seconds", 10)), sec.get("anti_nuke_action", "ban"), "إنشاء قنوات جماعي")


@bot.event
async def on_guild_role_delete(role: discord.Role):
    sec = get_guild_config(role.guild.id).get("security", {})
    if not sec.get("anti_nuke_enabled", True):
        return
    actor_id = await fetch_recent_audit_actor(role.guild, discord.AuditLogAction.role_delete)
    if actor_id:
        await record_and_check_abuse(role.guild, actor_id, "rl_del", int(sec.get("role_limit", 3)), int(sec.get("window_seconds", 10)), sec.get("anti_nuke_action", "ban"), "حذف رتب جماعي")


@bot.event
async def on_member_ban(guild: discord.Guild, user: discord.User):
    sec = get_guild_config(guild.id).get("security", {})
    if not sec.get("anti_nuke_enabled", True):
        return
    actor_id = await fetch_recent_audit_actor(guild, discord.AuditLogAction.ban)
    if actor_id:
        await record_and_check_abuse(guild, actor_id, "ban_act", int(sec.get("ban_limit", 3)), int(sec.get("window_seconds", 10)), sec.get("anti_nuke_action", "ban"), "حظر أعضاء جماعي")


# ==========================================
# 3. نظام التذاكر الاحترافي (مثل Ticket Tool)
# ==========================================
async def create_ticket_for_option(interaction: discord.Interaction, option_id: str):
    cfg = get_guild_config(interaction.guild.id)
    t_cfg = cfg.get("tickets", {})
    options = t_cfg.get("options", [])
    selected = next((o for o in options if o.get("id") == option_id), None)
    if not selected:
        selected = {
            "id": "general",
            "label": "تذكرة دعم",
            "category_id": 0,
            "support_role_id": 0,
            "welcome_msg": "أهلاً {user}، سيتواصل معك فريق الدعم قريباً."
        }

    cat_id = int(selected.get("category_id") or 0)
    support_role_id = int(selected.get("support_role_id") or 0)
    category = interaction.guild.get_channel(cat_id) if cat_id else None
    if not isinstance(category, discord.CategoryChannel):
        category = None

    overwrites = {
        interaction.guild.default_role: discord.PermissionOverwrite(view_channel=False),
        interaction.user: discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True, attach_files=True),
        interaction.guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True, manage_channels=True),
    }
    support_mention = ""
    if support_role_id:
        role = interaction.guild.get_role(support_role_id)
        if role:
            overwrites[role] = discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True)
            support_mention = role.mention

    safe_opt = re.sub(r"[^a-zA-Z0-9\u0600-\u06FF-]", "", selected.get("id", "ticket"))[:15] or "ticket"
    safe_user = re.sub(r"[^a-zA-Z0-9-]", "", interaction.user.name.lower())[:15] or str(interaction.user.id)[-4:]
    ch_name = f"{safe_opt}-{safe_user}"

    try:
        ticket_ch = await interaction.guild.create_text_channel(
            name=ch_name,
            category=category,
            overwrites=overwrites,
            topic=f"Owner: {interaction.user.id} | Option: {selected.get('label')}",
            reason=f"Ticket created by {interaction.user}"
        )
        welcome_text = selected.get("welcome_msg", "أهلاً {user}").format(
            user=interaction.user.mention,
            option=selected.get("label", ""),
            server=interaction.guild.name
        )
        emb = discord.Embed(
            title=f"🎫 {selected.get('label', 'تذكرة جديدة')}",
            description=welcome_text,
            color=parse_hex_color(t_cfg.get("panel_color", "#5865F2"))
        )
        emb.set_footer(text=f"صاحب التذكرة: {interaction.user} ({interaction.user.id})")
        await ticket_ch.send(content=f"{interaction.user.mention} {support_mention}".strip(), embed=emb, view=TicketControlView())
        await interaction.response.send_message(f"✅ تم فتح تذكرتك بنجاح: {ticket_ch.mention}", ephemeral=True)
        await send_mod_log(interaction.guild, "🎫 تذكرة جديدة", f"**العضو:** {interaction.user.mention}\n**القسم:** {selected.get('label')}\n**الروم:** {ticket_ch.mention}", discord.Color.blue())
    except Exception as e:
        await interaction.response.send_message(f"❌ تعذر إنشاء التذكرة: {e}", ephemeral=True)


class TicketControlView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="🙋‍♂️ استلام التذكرة", style=discord.ButtonStyle.success, custom_id="t31_ticket_claim")
    async def claim_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.user.guild_permissions.manage_messages:
            await interaction.response.send_message("❌ هذا الزر مخصص لفريق الدعم والإدارة فقط.", ephemeral=True)
            return
        emb = discord.Embed(
            description=f"✅ تم استلام هذه التذكرة بواسطة المشرف {interaction.user.mention}.",
            color=discord.Color.green()
        )
        await interaction.response.send_message(embed=emb)

    @discord.ui.button(label="📄 حفظ المحادثة", style=discord.ButtonStyle.secondary, custom_id="t31_ticket_transcript")
    async def transcript_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)
        lines = []
        async for m in interaction.channel.history(limit=300, oldest_first=True):
            ts = m.created_at.strftime("%Y-%m-%d %H:%M")
            lines.append(f"[{ts}] {m.author} ({m.author.id}): {m.content}")
        text_data = "\n".join(lines) or "لا توجد رسائل."
        file_buf = io.BytesIO(text_data.encode("utf-8"))
        discord_file = discord.File(file_buf, filename=f"{interaction.channel.name}-transcript.txt")

        cfg = get_guild_config(interaction.guild.id)
        tr_ch_id = int(cfg.get("tickets", {}).get("transcript_channel_id") or 0)
        tr_ch = interaction.guild.get_channel(tr_ch_id) if tr_ch_id else None
        if isinstance(tr_ch, discord.TextChannel):
            file_buf.seek(0)
            await tr_ch.send(content=f"📄 نسخة محادثة تذكرة **{interaction.channel.name}** (بواسطة {interaction.user.mention})", file=discord.File(file_buf, filename=f"{interaction.channel.name}-transcript.txt"))
        await interaction.followup.send(content="📄 تم استخراج نسخة المحادثة:", file=discord_file, ephemeral=True)

    @discord.ui.button(label="🔒 إغلاق التذكرة", style=discord.ButtonStyle.danger, custom_id="t31_ticket_close")
    async def close_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_message("🔒 سيتم إغلاق وحذف التذكرة خلال 3 ثوانٍ...")
        await send_mod_log(interaction.guild, "🔒 إغلاق تذكرة", f"**الروم:** `{interaction.channel.name}`\n**بواسطة:** {interaction.user.mention}", discord.Color.red())
        await asyncio.sleep(3)
        try:
            await interaction.channel.delete(reason=f"Ticket closed by {interaction.user}")
        except Exception:
            pass


class TicketCategorySelect(discord.ui.Select):
    def __init__(self, options_data: list):
        select_options = []
        for opt in options_data[:25]:
            emoji_val = opt.get("emoji") or None
            try:
                select_options.append(
                    discord.SelectOption(
                        label=str(opt.get("label", "خيار"))[:100],
                        value=str(opt.get("id", "opt"))[:100],
                        description=str(opt.get("description", ""))[:100] or None,
                        emoji=emoji_val
                    )
                )
            except Exception:
                select_options.append(
                    discord.SelectOption(
                        label=str(opt.get("label", "خيار"))[:100],
                        value=str(opt.get("id", "opt"))[:100],
                        description=str(opt.get("description", ""))[:100] or None
                    )
                )
        if not select_options:
            select_options.append(discord.SelectOption(label="فتح تذكرة", value="default"))
        super().__init__(placeholder="اختر القسم أو اللون المناسب...", min_values=1, max_values=1, options=select_options, custom_id="t31_ticket_select")

    async def callback(self, interaction: discord.Interaction):
        await create_ticket_for_option(interaction, self.values[0])


class DynamicTicketButton(discord.ui.Button):
    def __init__(self, opt: dict):
        super().__init__(
            label=str(opt.get("label", "تذكرة"))[:80],
            style=discord.ButtonStyle.primary,
            emoji=opt.get("emoji") or None,
            custom_id=f"t31_tbtn_{opt.get('id', 'opt')}"[:100]
        )
        self.option_id = opt.get("id", "opt")

    async def callback(self, interaction: discord.Interaction):
        await create_ticket_for_option(interaction, self.option_id)


class DynamicTicketPanelView(discord.ui.View):
    def __init__(self, guild_id: int = None):
        super().__init__(timeout=None)
        if guild_id:
            cfg = get_guild_config(guild_id).get("tickets", {})
            options = cfg.get("options", [])
            if cfg.get("style") == "buttons":
                for opt in options[:25]:
                    self.add_item(DynamicTicketButton(opt))
            else:
                self.add_item(TicketCategorySelect(options))
        else:
            # تسجيل مستمع عام بعد إعادة التشغيل
            self.add_item(TicketCategorySelect(DEFAULT_TICKET_OPTIONS))


@bot.command(name="ticketpanel")
@commands.has_permissions(administrator=True)
async def ticket_panel_cmd(ctx: commands.Context):
    cfg = get_guild_config(ctx.guild.id).get("tickets", {})
    embed = discord.Embed(
        title=cfg.get("panel_title", "🎫 مركز الدعم والطلبات"),
        description=cfg.get("panel_description", "اختر القسم المناسب لفتح تذكرة."),
        color=parse_hex_color(cfg.get("panel_color", "#5865F2"))
    )
    view = DynamicTicketPanelView(ctx.guild.id)
    await ctx.send(embed=embed, view=view)


@bot.command(name="add")
@commands.has_permissions(manage_messages=True)
async def ticket_add_member(ctx: commands.Context, member: discord.Member):
    await ctx.channel.set_permissions(member, view_channel=True, send_messages=True, read_message_history=True)
    await ctx.send(f"✅ تم إضافة {member.mention} إلى التذكرة.")


@bot.command(name="remove")
@commands.has_permissions(manage_messages=True)
async def ticket_remove_member(ctx: commands.Context, member: discord.Member):
    await ctx.channel.set_permissions(member, overwrite=None)
    await ctx.send(f"➖ تم إزالة {member.mention} من التذكرة.")


# ==========================================
# 4. الأوامر الإدارية الكاملة (مثل Nova)
# ==========================================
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
    emb = discord.Embed(description=f"🔨 تم حظر {member.mention}\n**السبب:** {reason}", color=discord.Color.red())
    await ctx.send(embed=emb)
    await send_mod_log(ctx.guild, "🔨 حظر عضو", f"**العضو:** {member} (`{member.id}`)\n**المشرف:** {ctx.author.mention}\n**السبب:** {reason}", discord.Color.red())


@bot.command(name="unban")
@commands.has_permissions(ban_members=True)
async def unban_cmd(ctx: commands.Context, user_id: int):
    await ctx.guild.unban(discord.Object(id=user_id), reason=f"Unbanned by {ctx.author}")
    await ctx.send(f"✅ تم فك الحظر عن `{user_id}`.")
    await send_mod_log(ctx.guild, "✅ فك حظر", f"**الآيدي:** `{user_id}`\n**المشرف:** {ctx.author.mention}", discord.Color.green())


@bot.command(name="kick")
@commands.has_permissions(kick_members=True)
async def kick_cmd(ctx: commands.Context, member: discord.Member, *, reason: str = "بدون سبب"):
    if not can_moderate(ctx, member):
        return await ctx.send("❌ لا يمكنك طرد هذا العضو بسبب ترتيب الرتب.")
    await member.kick(reason=f"{reason} | {ctx.author}")
    emb = discord.Embed(description=f"👢 تم طرد {member.mention}\n**السبب:** {reason}", color=discord.Color.orange())
    await ctx.send(embed=emb)
    await send_mod_log(ctx.guild, "👢 طرد عضو", f"**العضو:** {member} (`{member.id}`)\n**المشرف:** {ctx.author.mention}\n**السبب:** {reason}", discord.Color.orange())


@bot.command(name="timeout")
@commands.has_permissions(moderate_members=True)
async def timeout_cmd(ctx: commands.Context, member: discord.Member, duration: str, *, reason: str = "بدون سبب"):
    seconds = parse_duration(duration)
    if not seconds or seconds <= 0 or seconds > 28 * 86400:
        return await ctx.send("⚠️ اكتب مدة صحيحة مثل `10m` أو `2h` أو `1d`.")
    if not can_moderate(ctx, member):
        return await ctx.send("❌ لا يمكنك إعطاء تايم أوت لهذا العضو بسبب ترتيب الرتب.")
    await member.timeout(discord.utils.utcnow() + datetime.timedelta(seconds=seconds), reason=f"{reason} | {ctx.author}")
    emb = discord.Embed(description=f"⏳ تم إعطاء تايم أوت لـ {member.mention} لمدة `{duration}`\n**السبب:** {reason}", color=discord.Color.gold())
    await ctx.send(embed=emb)
    await send_mod_log(ctx.guild, "⏳ تايم أوت", f"**العضو:** {member.mention}\n**المدة:** `{duration}`\n**المشرف:** {ctx.author.mention}\n**السبب:** {reason}", discord.Color.gold())


@bot.command(name="untimeout")
@commands.has_permissions(moderate_members=True)
async def untimeout_cmd(ctx: commands.Context, member: discord.Member):
    await member.timeout(None, reason=f"Removed by {ctx.author}")
    await ctx.send(f"✅ تم فك التايم أوت عن {member.mention}.")


@bot.command(name="warn")
@commands.has_permissions(manage_messages=True)
async def warn_cmd(ctx: commands.Context, member: discord.Member, *, reason: str = "مخالفة القوانين"):
    if warns_col is None:
        return await ctx.send("⚠️ قاعدة البيانات غير متصلة.")
    doc_id = f"{ctx.guild.id}_{member.id}"
    entry = {"reason": reason, "mod": str(ctx.author), "time": int(time.time())}
    warns_col.update_one({"_id": doc_id}, {"$push": {"list": entry}}, upsert=True)
    data = warns_col.find_one({"_id": doc_id}) or {"list": []}
    count = len(data["list"])
    emb = discord.Embed(description=f"⚠️ تم تحذير {member.mention} (إجمالي التحذيرات: `{count}`)\n**السبب:** {reason}", color=discord.Color.gold())
    await ctx.send(embed=emb)
    await send_mod_log(ctx.guild, "⚠️ تحذير عضو", f"**العضو:** {member.mention}\n**المشرف:** {ctx.author.mention}\n**السبب:** {reason}\n**العدد:** `{count}`", discord.Color.gold())


@bot.command(name="warnings")
@commands.has_permissions(manage_messages=True)
async def warnings_cmd(ctx: commands.Context, member: discord.Member):
    if warns_col is None:
        return await ctx.send("⚠️ قاعدة البيانات غير متصلة.")
    data = warns_col.find_one({"_id": f"{ctx.guild.id}_{member.id}"}) or {"list": []}
    w_list = data.get("list", [])
    if not w_list:
        return await ctx.send(f"✅ {member.mention} ليس لديه أي تحذيرات.")
    lines = [f"`#{i+1}` **{w['reason']}** — بواسطة `{w['mod']}`" for i, w in enumerate(w_list[-15:])]
    emb = discord.Embed(title=f"⚠️ سجل تحذيرات {member.display_name}", description="\n".join(lines), color=discord.Color.gold())
    await ctx.send(embed=emb)


@bot.command(name="clearwarnings")
@commands.has_permissions(administrator=True)
async def clearwarnings_cmd(ctx: commands.Context, member: discord.Member):
    if warns_col is not None:
        warns_col.delete_one({"_id": f"{ctx.guild.id}_{member.id}"})
    await ctx.send(f"🧹 تم مسح جميع تحذيرات {member.mention}.")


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
    ow = target.overwrites_for(ctx.guild.default_role)
    ow.send_messages = False
    await target.set_permissions(ctx.guild.default_role, overwrite=ow)
    await ctx.send(f"🔒 تم قفل {target.mention}.")


@bot.command(name="unlock")
@commands.has_permissions(manage_channels=True)
async def unlock_cmd(ctx: commands.Context, channel: discord.TextChannel = None):
    target = channel or ctx.channel
    ow = target.overwrites_for(ctx.guild.default_role)
    ow.send_messages = None
    await target.set_permissions(ctx.guild.default_role, overwrite=ow)
    await ctx.send(f"🔓 تم فتح {target.mention}.")


@bot.command(name="slowmode")
@commands.has_permissions(manage_channels=True)
async def slowmode_cmd(ctx: commands.Context, seconds: int):
    if seconds < 0 or seconds > 21600:
        return await ctx.send("⚠️ اختر رقماً بين `0` و `21600` ثانية.")
    await ctx.channel.edit(slowmode_delay=seconds)
    await ctx.send(f"⏱️ تم ضبط الوضع البطيء في {ctx.channel.mention} إلى `{seconds}` ثانية.")


@bot.command(name="role")
@commands.has_permissions(manage_roles=True)
async def role_cmd(ctx: commands.Context, member: discord.Member, role: discord.Role):
    if ctx.author.id != ctx.guild.owner_id and role >= ctx.author.top_role:
        return await ctx.send("❌ هذه الرتبة أعلى من أو تساوي رتبتك.")
    if role >= ctx.guild.me.top_role:
        return await ctx.send("❌ هذه الرتبة أعلى من رتبة البوت.")
    if role in member.roles:
        await member.remove_roles(role, reason=f"By {ctx.author}")
        await ctx.send(f"➖ تم سحب رتبة **{role.name}** من {member.mention}.")
    else:
        await member.add_roles(role, reason=f"By {ctx.author}")
        await ctx.send(f"➕ تم إعطاء رتبة **{role.name}** لـ {member.mention}.")


@bot.command(name="nick")
@commands.has_permissions(manage_nicknames=True)
async def nick_cmd(ctx: commands.Context, member: discord.Member, *, nickname: str = None):
    if not can_moderate(ctx, member):
        return await ctx.send("❌ لا يمكنك تغيير اسم هذا العضو.")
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
    emb = discord.Embed(description=text, color=discord.Color.blurple())
    await ctx.send(embed=emb)


# ==========================================
# 5. القيف أواي المتقدم (مثل Nova) والمستويات
# ==========================================
class GiveawayJoinView(discord.ui.View):
    def __init__(self, msg_id: int):
        super().__init__(timeout=None)
        self.msg_id = msg_id

    @discord.ui.button(label="🎉 دخول السحب", style=discord.ButtonStyle.success, custom_id="t31_gw_join")
    async def join_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        gw = active_giveaways.get(self.msg_id)
        if not gw or gw.get("ended"):
            return await interaction.response.send_message("⌛ انتهى هذا القيف أواي.", ephemeral=True)
        req_role_id = int(gw.get("required_role_id") or 0)
        if req_role_id:
            if not any(r.id == req_role_id for r in interaction.user.roles):
                return await interaction.response.send_message(f"❌ هذا السحب يتطلب امتلاك رتبة <@&{req_role_id}>.", ephemeral=True)

        entries = gw["entries"]
        if interaction.user.id in entries:
            entries.remove(interaction.user.id)
            await interaction.response.send_message("❎ تم إلغاء مشاركتك.", ephemeral=True)
        else:
            entries.add(interaction.user.id)
            await interaction.response.send_message(f"✅ تم تسجيل دخولك في السحب! (المشاركون: `{len(entries)}`)", ephemeral=True)


async def run_giveaway_timer(channel: discord.TextChannel, msg_id: int, seconds: int):
    await asyncio.sleep(seconds)
    gw = active_giveaways.get(msg_id)
    if not gw or gw.get("ended"):
        return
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
            emb = discord.Embed(title="🎁 انتهى القيف أواي", description=f"**الجائزة:** {prize}\n❌ لم يشارك أحد.", color=discord.Color.red())
            await gw_msg.edit(embed=emb, view=None)
        return

    chosen = random.sample(participants, min(winners_count, len(participants)))
    mentions = ", ".join(f"<@{u}>" for u in chosen)
    if gw_msg:
        emb = discord.Embed(title="🎉 انتهى القيف أواي!", description=f"**الجائزة:** {prize}\n**الفائزون:** {mentions}", color=discord.Color.green())
        await gw_msg.edit(embed=emb, view=None)
    await channel.send(f"🎊 مبروك للفائزين: {mentions} في قيف أواي **{prize}**!")


@bot.command(name="giveaway")
@commands.has_permissions(manage_guild=True)
async def giveaway_cmd(ctx: commands.Context, duration: str, winners: int, *, prize: str):
    seconds = parse_duration(duration)
    if not seconds or seconds < 5:
        return await ctx.send("⚠️ حدد مدة صحيحة مثل `30s`، `10m`، `2h`، `1d`.")
    if winners < 1:
        return await ctx.send("⚠️ عدد الفائزين 1 على الأقل.")

    req_role_id = 0
    role_match = re.match(r"^<@&(\d+)>\s+(.+)$", prize.strip())
    if role_match:
        req_role_id = int(role_match.group(1))
        prize = role_match.group(2)

    end_ts = int(time.time() + seconds)
    desc = f"**الجائزة:** {prize}\n**عدد الفائزين:** `{winners}`\n**ينتهي:** <t:{end_ts}:R>\n**المستضيف:** {ctx.author.mention}"
    if req_role_id:
        desc += f"\n**الرتبة المطلوبة:** <@&{req_role_id}>"

    emb = discord.Embed(title="🎁 قيف أواي جديد!", description=desc, color=discord.Color.gold())
    msg = await ctx.send(embed=emb)
    await msg.edit(view=GiveawayJoinView(msg.id))

    active_giveaways[msg.id] = {
        "prize": prize,
        "entries": set(),
        "winners_count": winners,
        "required_role_id": req_role_id,
        "ended": False
    }
    asyncio.create_task(run_giveaway_timer(ctx.channel, msg.id, seconds))


@bot.command(name="reroll")
@commands.has_permissions(manage_guild=True)
async def reroll_cmd(ctx: commands.Context, message_id: int):
    gw = active_giveaways.get(message_id)
    if not gw or not gw.get("entries"):
        return await ctx.send("⚠️ لا توجد بيانات مشاركين لهذا القيف أواي.")
    winner = random.choice(list(gw["entries"]))
    await ctx.send(f"🔄 الفائز البديل في قيف أواي **{gw['prize']}** هو: <@{winner}>! مبروك!")


@bot.command(name="gend")
@commands.has_permissions(manage_guild=True)
async def gend_cmd(ctx: commands.Context, message_id: int):
    gw = active_giveaways.get(message_id)
    if not gw or gw.get("ended"):
        return await ctx.send("⚠️ هذا القيف أواي غير نشط أو انتهى بالفعل.")
    await finish_giveaway(ctx.channel, message_id)


@bot.command(name="rank")
async def rank_cmd(ctx: commands.Context, member: discord.Member = None):
    target = member or ctx.author
    if levels_col is None:
        return await ctx.send("⚠️ قاعدة البيانات غير متصلة.")
    data = levels_col.find_one({"_id": f"{ctx.guild.id}_{target.id}"}) or {"xp": 0, "level": 1}
    emb = discord.Embed(
        title=f"📊 مستوى {target.display_name}",
        description=f"**المستوى الحالي:** `{data['level']}`\n**نقاط الخبرة:** `{data['xp']} / {data['level']*100} XP`",
        color=discord.Color.blurple()
    )
    emb.set_thumbnail(url=target.display_avatar.url)
    await ctx.send(embed=emb)


@bot.command(name="commands_list", aliases=["مساعدة", "اوامر"])
async def commands_list_cmd(ctx: commands.Context):
    p = ctx.prefix
    emb = discord.Embed(title="📜 دليل أوامر بوت T31", color=discord.Color.blurple())
    emb.add_field(
        name="🛡️ الإدارة (مثل Nova)",
        value=f"`{p}ban` `{p}unban` `{p}kick` `{p}timeout` `{p}untimeout` `{p}warn` `{p}warnings` `{p}clearwarnings` `{p}clear` `{p}lock` `{p}unlock` `{p}slowmode` `{p}role` `{p}nick` `{p}say` `{p}embed`",
        inline=False
    )
    emb.add_field(
        name="🎫 التذاكر (مثل Ticket Tool)",
        value=f"`{p}ticketpanel` لإرسال اللوحة • `{p}add @عضو` • `{p}remove @عضو`",
        inline=False
    )
    emb.add_field(
        name="🎁 القيف أواي والمستويات",
        value=f"`{p}giveaway 10m 1 [@رتبة] الجائزة` • `{p}reroll آيدي` • `{p}gend آيدي` • `{p}rank`",
        inline=False
    )
    await ctx.send(embed=emb)


# ==========================================
# 6. لوحة تحكم الويب الاحترافية (Multi-Tab Dashboard)
# ==========================================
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
  .card { background: rgba(30, 41, 59, 0.85); border: 1px solid #334155; padding: 42px; border-radius: 20px; text-align:center; max-width:440px; width:90%; box-shadow: 0 20px 50px rgba(0,0,0,0.6); }
  h1 { margin: 0 0 12px; font-size: 28px; }
  p { color: #94a3b8; line-height: 1.6; }
  a.btn { display:inline-block; margin-top:24px; background: linear-gradient(135deg, #5865F2, #4752C4); color:#fff; padding:14px 28px; border-radius:12px; text-decoration:none; font-weight:bold; font-size:16px; }
</style>
</head>
<body>
  <div class="card">
    <h1>⚡ لوحة تحكم T31 Pro</h1>
    <p>تحكم كامل في نظام التذاكر، اختصارات الأوامر، الإدارة، القيف أواي، الترحيب، المستويات، والحماية.</p>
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
<title>اختر السيرفر - T31</title>
<style>
  body { font-family: 'Segoe UI', Tahoma, sans-serif; background: #0b1120; color: #f8fafc; padding: 32px 16px; margin:0; }
  .container { max-width: 1050px; margin: auto; }
  .grid { display:grid; grid-template-columns: repeat(auto-fill, minmax(250px, 1fr)); gap:18px; margin-top:24px; }
  .guild { background:#1e293b; border:1px solid #334155; padding:22px; border-radius:16px; display:flex; flex-direction:column; justify-content:space-between; }
  .guild h3 { margin:0 0 6px; }
  .guild small { color:#94a3b8; }
  .guild a { margin-top:18px; text-align:center; background:#5865F2; color:#fff; padding:11px; border-radius:10px; text-decoration:none; font-weight:bold; }
</style>
</head>
<body>
  <div class="container">
    <h2>🌐 اختر السيرفر لإدارته</h2>
    <div class="grid">
      {% for g in guilds %}
        <div class="guild">
          <div><h3>{{ g.name }}</h3><small>ID: {{ g.id }}</small></div>
          <a href="/guild/{{ g.id }}">فتح لوحة التحكم</a>
        </div>
      {% endfor %}
    </div>
  </div>
</body>
</html>
"""

PRO_DASHBOARD_HTML = """
<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>إدارة السيرفر - T31 Pro</title>
<style>
  * { box-sizing: border-box; }
  body { font-family: 'Segoe UI', Tahoma, sans-serif; background: #090d16; color: #f1f5f9; margin: 0; display: flex; min-height: 100vh; }
  .sidebar { width: 250px; background: #111827; border-left: 1px solid #1f2937; padding: 20px 14px; flex-shrink: 0; }
  .brand { font-size: 20px; font-weight: bold; color: #60a5fa; padding: 8px 12px 20px; border-bottom: 1px solid #1f2937; margin-bottom: 16px; }
  .tab-btn { display: block; width: 100%; text-align: right; background: transparent; color: #cbd5e1; border: none; padding: 12px 14px; border-radius: 10px; font-size: 15px; cursor: pointer; margin-bottom: 6px; font-weight: 500; }
  .tab-btn:hover, .tab-btn.active { background: #1e293b; color: #fff; border-right: 3px solid #5865F2; }
  .main { flex: 1; padding: 24px; max-width: 980px; }
  .top-bar { display: flex; justify-content: space-between; align-items: center; margin-bottom: 20px; flex-wrap: wrap; gap: 10px; }
  .alert { background: #065f46; border: 1px solid #10b981; color: #ecfdf5; padding: 12px 16px; border-radius: 10px; margin-bottom: 18px; }
  .card { background: #111827; border: 1px solid #1f2937; border-radius: 16px; padding: 22px; margin-bottom: 20px; }
  .card h3 { margin-top: 0; color: #93c5fd; border-bottom: 1px solid #1f2937; padding-bottom: 10px; }
  .grid-2 { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; }
  .grid-3 { display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 12px; }
  label { display: block; font-size: 13px; color: #94a3b8; margin-top: 10px; margin-bottom: 5px; }
  input, select, textarea { width: 100%; padding: 10px 12px; background: #090d16; border: 1px solid #334155; border-radius: 9px; color: #fff; font-size: 14px; }
  .tab-panel { display: none; }
  .tab-panel.active { display: block; }
  .option-box { background: #0b1120; border: 1px solid #334155; border-radius: 12px; padding: 16px; margin-bottom: 14px; position: relative; }
  .btn-save { background: linear-gradient(135deg, #10b981, #059669); color: #fff; border: none; padding: 14px 26px; border-radius: 11px; font-size: 16px; font-weight: bold; cursor: pointer; width: 100%; margin-top: 10px; }
  .btn-add { background: #3b82f6; color: #fff; border: none; padding: 10px 16px; border-radius: 9px; cursor: pointer; font-weight: bold; margin-bottom: 14px; }
  .btn-del { background: #ef4444; color: #fff; border: none; padding: 6px 12px; border-radius: 7px; cursor: pointer; font-size: 12px; }
  @media (max-width: 768px) {
    body { flex-direction: column; }
    .sidebar { width: 100%; border-left: none; border-bottom: 1px solid #1f2937; display: flex; overflow-x: auto; gap: 6px; padding: 10px; }
    .brand { display: none; }
    .tab-btn { white-space: nowrap; width: auto; margin: 0; }
    .grid-2, .grid-3 { grid-template-columns: 1fr; }
  }
</style>
</head>
<body>

<div class="sidebar">
  <div class="brand">⚡ T31 Pro Panel</div>
  <button type="button" class="tab-btn active" onclick="openTab('general', this)">⚙️ الإعدادات العامة</button>
  <button type="button" class="tab-btn" onclick="openTab('tickets', this)">🎫 نظام التكت (Ticket Tool)</button>
  <button type="button" class="tab-btn" onclick="openTab('aliases', this)">⌨️ اختصارات الأوامر</button>
  <button type="button" class="tab-btn" onclick="openTab('giveaway', this)">🎁 إنشاء قيف أواي</button>
  <button type="button" class="tab-btn" onclick="openTab('welcome', this)">👋 الترحيب والمستويات</button>
  <button type="button" class="tab-btn" onclick="openTab('security', this)">🛡️ الحماية والردود</button>
</div>

<div class="main">
  <div class="top-bar">
    <div>
      <a href="/dashboard" style="color:#60a5fa; text-decoration:none; font-size:14px;">← العودة للسيرفرات</a>
      <h2 style="margin:4px 0 0;">إدارة السيرفر: {{ guild_id }}</h2>
    </div>
  </div>

  {% if msg %}<div class="alert">{{ msg }}</div>{% endif %}

  <!-- نموذج الإعدادات الرئيسي -->
  <form method="POST" action="/guild/{{ guild_id }}">
    <input type="hidden" name="form_type" value="save_settings">

    <!-- 1. الإعدادات العامة -->
    <div id="tab-general" class="tab-panel active">
      <div class="card">
        <h3>⚙️ الإعدادات الأساسية واللوق</h3>
        <div class="grid-2">
          <div>
            <label>البادئة الافتراضية (Prefix)</label>
            <input name="prefix" value="{{ cfg.prefix }}">
          </div>
          <div>
            <label>آيدي روم سجل الإدارة والحماية (Mod Log Channel ID)</label>
            <input name="mod_log_channel_id" value="{{ cfg.mod_log_channel_id }}">
          </div>
        </div>
        <div class="grid-2">
          <div>
            <label>آيدي روم إنشاء الفويس المؤقت (Create VC ID)</label>
            <input name="create_vc_id" value="{{ cfg.create_vc_id }}">
          </div>
          <div>
            <label>آيدي روم إشعارات المستويات (Level Channel ID)</label>
            <input name="level_channel_id" value="{{ cfg.level_channel_id }}">
          </div>
        </div>
      </div>
    </div>

    <!-- 2. نظام التكت (Ticket Tool) -->
    <div id="tab-tickets" class="tab-panel">
      <div class="card">
        <h3>🎫 تخصيص لوحة التذاكر (Ticket Tool)</h3>
        <div class="grid-2">
          <div>
            <label>عنوان لوحة التذاكر</label>
            <input name="ticket_panel_title" value="{{ cfg.tickets.panel_title }}">
          </div>
          <div>
            <label>لون الإيمبد (Hex)</label>
            <input name="ticket_panel_color" value="{{ cfg.tickets.panel_color }}">
          </div>
        </div>
        <label>وصف لوحة التذاكر</label>
        <textarea name="ticket_panel_description" rows="2">{{ cfg.tickets.panel_description }}</textarea>
        <div class="grid-2">
          <div>
            <label>طريقة اختيار القسم / اللون</label>
            <select name="ticket_style">
              <option value="select" {% if cfg.tickets.style == 'select' %}selected{% endif %}>قائمة منسدلة (Select Menu)</option>
              <option value="buttons" {% if cfg.tickets.style == 'buttons' %}selected{% endif %}>أزرار مباشرة (Buttons)</option>
            </select>
          </div>
          <div>
            <label>آيدي روم حفظ المحادثات (Transcript Channel ID)</label>
            <input name="ticket_transcript_channel_id" value="{{ cfg.tickets.transcript_channel_id }}">
          </div>
        </div>
      </div>

      <div class="card">
        <h3>🎨 أقسام وألوان التذاكر (إضافة / حذف / تعديل)</h3>
        <p style="color:#94a3b8; font-size:13px;">أضف أي لون أو قسم (مثل رينبو، راديو أكتف، دعم فني) وحدد له الكاتيجوري ورتبة الدعم ورسالة الترحيب الخاصة به. بعد الحفظ اكتب <code>!ticketpanel</code> في الروم.</p>
        <button type="button" class="btn-add" onclick="addTicketOption()">➕ إضافة قسم / لون جديد</button>
        <div id="ticket-options-container">
          {% for opt in cfg.tickets.options %}
          <div class="option-box">
            <div style="display:flex; justify-content:space-between; align-items:center;">
              <strong>قسم / خيار تذكرة</strong>
              <button type="button" class="btn-del" onclick="this.closest('.option-box').remove()">🗑️ حذف</button>
            </div>
            <div class="grid-3">
              <div><label>الاسم (Label)</label><input name="opt_label[]" value="{{ opt.label }}" required></div>
              <div><label>الإيموجي (Emoji)</label><input name="opt_emoji[]" value="{{ opt.emoji }}"></div>
              <div><label>الوصف المختصر</label><input name="opt_desc[]" value="{{ opt.description }}"></div>
            </div>
            <div class="grid-2">
              <div><label>آيدي الكاتيجوري (Category ID)</label><input name="opt_cat[]" value="{{ opt.category_id }}"></div>
              <div><label>آيدي رتبة الدعم (Support Role ID)</label><input name="opt_role[]" value="{{ opt.support_role_id }}"></div>
            </div>
            <label>رسالة الترحيب داخل التذكرة ({user}، {option}، {server})</label>
            <input name="opt_welcome[]" value="{{ opt.welcome_msg }}">
          </div>
          {% endfor %}
        </div>
      </div>
    </div>

    <!-- 3. اختصارات الأوامر -->
    <div id="tab-aliases" class="tab-panel">
      <div class="card">
        <h3>⌨️ تخصيص اختصارات الأوامر (مثل Nova)</h3>
        <p style="color:#94a3b8; font-size:13px;">اكتب الاختصارات التي تريدها لكل أمر مفصولة بفاصلة <code>,</code> (مثلاً: <code>ط,طرد</code>). تعمل مع البادئة مباشرة.</p>
        <div class="grid-2">
          {% for cmd_name, alias_val in cfg.custom_aliases.items() %}
          <div>
            <label>اختصارات أمر <strong>{{ cmd_name }}</strong></label>
            <input name="alias_{{ cmd_name }}" value="{{ alias_val }}">
          </div>
          {% endfor %}
        </div>
      </div>
    </div>

    <!-- 5. الترحيب والمستويات -->
    <div id="tab-welcome" class="tab-panel">
      <div class="card">
        <h3>👋 نظام الترحيب والرتبة التلقائية</h3>
        <div class="grid-2">
          <div>
            <label>حالة الترحيب</label>
            <select name="welcome_enabled">
              <option value="true" {% if cfg.welcome.enabled %}selected{% endif %}>مفعّل</option>
              <option value="false" {% if not cfg.welcome.enabled %}selected{% endif %}>معطّل</option>
            </select>
          </div>
          <div>
            <label>آيدي روم الترحيب (Welcome Channel ID)</label>
            <input name="welcome_channel_id" value="{{ cfg.welcome.channel_id }}">
          </div>
        </div>
        <div class="grid-2">
          <div>
            <label>آيدي الرتبة التلقائية عند الدخول (Auto Role ID)</label>
            <input name="welcome_auto_role_id" value="{{ cfg.welcome.auto_role_id }}">
          </div>
          <div>
            <label>عرض الترحيب داخل Embed</label>
            <select name="welcome_embed_enabled">
              <option value="true" {% if cfg.welcome.embed_enabled %}selected{% endif %}>نعم (Embed احترافي)</option>
              <option value="false" {% if not cfg.welcome.embed_enabled %}selected{% endif %}>لا (رسالة نصية فقط)</option>
            </select>
          </div>
        </div>
        <label>رسالة الترحيب ({user}، {username}، {server}، {count})</label>
        <input name="welcome_message" value="{{ cfg.welcome.message }}">
        <div class="grid-2">
          <div><label>لون إيمبد الترحيب</label><input name="welcome_embed_color" value="{{ cfg.welcome.embed_color }}"></div>
          <div><label>رابط صورة الترحيب (اختياري)</label><input name="welcome_image_url" value="{{ cfg.welcome.image_url }}"></div>
        </div>
      </div>

      <div class="card">
        <h3>📈 نظام المستويات ومكافآت الرتب</h3>
        <label>رسالة الترقية ({user}، {level}، {server})</label>
        <input name="level_up_message" value="{{ cfg.level_up_message }}">
        <label>مكافآت الرتب حسب المستوى (كل سطر بصيغة: رقم_المستوى = آيدي_الرتبة)</label>
        <textarea name="level_roles_raw" rows="4" placeholder="5 = 123456789012345678">{{ level_roles_text }}</textarea>
      </div>
    </div>

    <!-- 6. الحماية والردود التلقائية -->
    <div id="tab-security" class="tab-panel">
      <div class="card">
        <h3>🛡️ الحماية المتقدمة (Anti-Nuke & Anti-Raid & Anti-Link)</h3>
        <div class="grid-2">
          <div>
            <label>حماية التخريب (Anti-Nuke)</label>
            <select name="anti_nuke_enabled">
              <option value="true" {% if cfg.security.anti_nuke_enabled %}selected{% endif %}>مفعّل</option>
              <option value="false" {% if not cfg.security.anti_nuke_enabled %}selected{% endif %}>معطّل</option>
            </select>
          </div>
          <div>
            <label>عقوبة المخرب</label>
            <select name="anti_nuke_action">
              <option value="ban" {% if cfg.security.anti_nuke_action == 'ban' %}selected{% endif %}>حظر فوري (Ban)</option>
              <option value="kick" {% if cfg.security.anti_nuke_action == 'kick' %}selected{% endif %}>طرد (Kick)</option>
              <option value="strip_roles" {% if cfg.security.anti_nuke_action == 'strip_roles' %}selected{% endif %}>سحب جميع الرتب</option>
            </select>
          </div>
        </div>
        <div class="grid-3">
          <div><label>حد القنوات (10 ثوانٍ)</label><input type="number" name="channel_limit" value="{{ cfg.security.channel_limit }}"></div>
          <div><label>حد الرولات والحظر (10 ثوانٍ)</label><input type="number" name="role_limit" value="{{ cfg.security.role_limit }}"></div>
          <div><label>حد دخول الأعضاء (Anti-Raid)</label><input type="number" name="join_limit" value="{{ cfg.security.join_limit }}"></div>
        </div>
        <div class="grid-2">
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
        <label>القائمة البيضاء للحماية (Whitelist User IDs مفصولة بفاصلة)</label>
        <input name="whitelist_ids" placeholder="123456789012345678, 987654321098765432" value="{{ whitelist_text }}">
      </div>

      <div class="card">
        <h3>💬 الردود التلقائية (Auto Responder)</h3>
        <label>كل سطر بصيغة: الكلمة = الرد</label>
        <textarea name="auto_replies_raw" rows="4" placeholder="السلام عليكم = وعليكم السلام ورحمة الله">{{ auto_replies_text }}</textarea>
      </div>
    </div>

    <button type="submit" class="btn-save">💾 حفظ جميع الإعدادات</button>
  </form>

  <!-- 4. تبويب القيف أواي المستقل -->
  <div id="tab-giveaway" class="tab-panel">
    <form method="POST" action="/guild/{{ guild_id }}" class="card">
      <input type="hidden" name="form_type" value="start_giveaway">
      <h3>🎁 إطلاق قيف أواي مباشر من الداش بورد</h3>
      <div class="grid-2">
        <div><label>آيدي الروم (Channel ID)</label><input name="gw_channel_id" required placeholder="1578072614964953251"></div>
        <div><label>المدة (مثال: 10m, 2h, 1d)</label><input name="gw_duration" required value="10m"></div>
      </div>
      <div class="grid-2">
        <div><label>عدد الفائزين</label><input type="number" name="gw_winners" required value="1" min="1"></div>
        <div><label>آيدي رتبة مطلوبة للدخول (اختياري)</label><input name="gw_req_role" placeholder="0"></div>
      </div>
      <label>اسم الجائزة</label>
      <input name="gw_prize" required placeholder="Nitro Gaming">
      <button type="submit" class="btn-save" style="background:linear-gradient(135deg,#f59e0b,#d97706);">🎉 بدء القيف أواي الآن</button>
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

function addTicketOption() {
  const container = document.getElementById('ticket-options-container');
  const html = `
  <div class="option-box">
    <div style="display:flex; justify-content:space-between; align-items:center;">
      <strong>قسم / خيار تذكرة جديد</strong>
      <button type="button" class="btn-del" onclick="this.closest('.option-box').remove()">🗑️ حذف</button>
    </div>
    <div class="grid-3">
      <div><label>الاسم (Label)</label><input name="opt_label[]" placeholder="مثال: لون جديد" required></div>
      <div><label>الإيموجي (Emoji)</label><input name="opt_emoji[]" placeholder="🎨"></div>
      <div><label>الوصف المختصر</label><input name="opt_desc[]" placeholder="وصف القسم"></div>
    </div>
    <div class="grid-2">
      <div><label>آيدي الكاتيجوري (Category ID)</label><input name="opt_cat[]" value="0"></div>
      <div><label>آيدي رتبة الدعم (Support Role ID)</label><input name="opt_role[]" value="0"></div>
    </div>
    <label>رسالة الترحيب داخل التذكرة ({user}، {option}، {server})</label>
    <input name="opt_welcome[]" value="أهلاً {user}، تم فتح تذكرة {option}.">
  </div>`;
  container.insertAdjacentHTML('beforeend', html);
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
    params = {
        "client_id": CLIENT_ID,
        "redirect_uri": REDIRECT_URI,
        "response_type": "code",
        "scope": "identify guilds"
    }
    return redirect(f"https://discord.com/api/oauth2/authorize?{urlencode(params)}")


@app.route("/callback")
def callback():
    code = request.args.get("code")
    if not code:
        return "Missing OAuth2 code", 400
    data = {
        "client_id": CLIENT_ID,
        "client_secret": CLIENT_SECRET,
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": REDIRECT_URI,
    }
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
    if not guild:
        return
    ch = guild.get_channel(channel_id)
    if not isinstance(ch, discord.TextChannel):
        return
    seconds = parse_duration(duration_str) or 600
    end_ts = int(time.time() + seconds)
    desc = f"**الجائزة:** {prize}\n**عدد الفائزين:** `{winners}`\n**ينتهي:** <t:{end_ts}:R>"
    if req_role_id:
        desc += f"\n**الرتبة المطلوبة:** <@&{req_role_id}>"
    emb = discord.Embed(title="🎁 قيف أواي جديد!", description=desc, color=discord.Color.gold())
    msg = await ch.send(embed=emb)
    await msg.edit(view=GiveawayJoinView(msg.id))
    active_giveaways[msg.id] = {
        "prize": prize,
        "entries": set(),
        "winners_count": winners,
        "required_role_id": req_role_id,
        "ended": False
    }
    asyncio.create_task(run_giveaway_timer(ch, msg.id, seconds))


@app.route("/guild/<int:guild_id>", methods=["GET", "POST"])
def manage_guild(guild_id: int):
    if "discord_token" not in session:
        return redirect("/")

    status_msg = None
    if request.method == "POST":
        form_type = request.form.get("form_type", "save_settings")

        if form_type == "start_giveaway":
            gw_ch = int(request.form.get("gw_channel_id") or 0)
            gw_dur = request.form.get("gw_duration", "10m")
            gw_win = int(request.form.get("gw_winners") or 1)
            gw_req = int(request.form.get("gw_req_role") or 0)
            gw_prize = request.form.get("gw_prize", "جائزة")
            if gw_ch and bot.loop.is_running():
                asyncio.run_coroutine_threadsafe(
                    launch_dashboard_giveaway(guild_id, gw_ch, gw_dur, gw_win, gw_prize, gw_req),
                    bot.loop
                )
                status_msg = "🎉 تم إرسال القيف أواي إلى الروم بنجاح!"
        else:
            # تجميع أقسام وألوان التذاكر
            labels = request.form.getlist("opt_label[]")
            emojis = request.form.getlist("opt_emoji[]")
            descs = request.form.getlist("opt_desc[]")
            cats = request.form.getlist("opt_cat[]")
            roles = request.form.getlist("opt_role[]")
            welcomes = request.form.getlist("opt_welcome[]")

            ticket_options = []
            for i, lbl in enumerate(labels):
                if lbl.strip():
                    ticket_options.append({
                        "id": f"opt_{i}_{uuid.uuid4().hex[:5]}",
                        "label": lbl.strip(),
                        "emoji": emojis[i].strip() if i < len(emojis) else "",
                        "description": descs[i].strip() if i < len(descs) else "",
                        "category_id": int(cats[i] or 0) if i < len(cats) else 0,
                        "support_role_id": int(roles[i] or 0) if i < len(roles) else 0,
                        "welcome_msg": welcomes[i].strip() if i < len(welcomes) else "أهلاً {user}"
                    })

            # تجميع الاختصارات المخصصة
            aliases_updated = {}
            for cmd_key in DEFAULT_ALIASES.keys():
                aliases_updated[cmd_key] = request.form.get(f"alias_{cmd_key}", "").strip()

            # تجميع الردود التلقائية
            auto_replies_dict = {}
            for line in request.form.get("auto_replies_raw", "").splitlines():
                if "=" in line:
                    k, v = line.split("=", 1)
                    if k.strip():
                        auto_replies_dict[k.strip()] = v.strip()

            # تجميع رتب المستويات
            level_roles_dict = {}
            for line in request.form.get("level_roles_raw", "").splitlines():
                if "=" in line:
                    lvl_k, role_v = line.split("=", 1)
                    if lvl_k.strip().isdigit() and role_v.strip().isdigit():
                        level_roles_dict[lvl_k.strip()] = int(role_v.strip())

            wl_raw = request.form.get("whitelist_ids", "")
            wl_list = [x.strip() for x in wl_raw.split(",") if x.strip().isdigit()]
            role_lim = int(request.form.get("role_limit") or 3)

            updated = {
                "prefix": request.form.get("prefix", "!").strip() or "!",
                "mod_log_channel_id": int(request.form.get("mod_log_channel_id") or 0),
                "create_vc_id": int(request.form.get("create_vc_id") or 0),
                "level_channel_id": int(request.form.get("level_channel_id") or 0),
                "level_up_message": request.form.get("level_up_message", DEFAULT_CONFIG["level_up_message"]),
                "level_roles": level_roles_dict,
                "welcome": {
                    "enabled": request.form.get("welcome_enabled") == "true",
                    "channel_id": int(request.form.get("welcome_channel_id") or 0),
                    "auto_role_id": int(request.form.get("welcome_auto_role_id") or 0),
                    "embed_enabled": request.form.get("welcome_embed_enabled") == "true",
                    "message": request.form.get("welcome_message", DEFAULT_CONFIG["welcome"]["message"]),
                    "embed_color": request.form.get("welcome_embed_color", "#5865F2"),
                    "image_url": request.form.get("welcome_image_url", "").strip()
                },
                "tickets": {
                    "panel_title": request.form.get("ticket_panel_title", "🎫 مركز الدعم"),
                    "panel_description": request.form.get("ticket_panel_description", ""),
                    "panel_color": request.form.get("ticket_panel_color", "#5865F2"),
                    "style": request.form.get("ticket_style", "select"),
                    "transcript_channel_id": int(request.form.get("ticket_transcript_channel_id") or 0),
                    "options": ticket_options
                },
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
                    "whitelist_ids": wl_list
                }
            }
            save_guild_config(guild_id, updated)
            status_msg = "✅ تم حفظ جميع الإعدادات وتحديث البوت بنجاح!"

    cfg = get_guild_config(guild_id)
    auto_replies_text = "\n".join(f"{k} = {v}" for k, v in (cfg.get("auto_replies") or {}).items())
    level_roles_text = "\n".join(f"{k} = {v}" for k, v in (cfg.get("level_roles") or {}).items())
    whitelist_text = ", ".join(str(x) for x in cfg.get("security", {}).get("whitelist_ids", []))

    return render_template_string(
        PRO_DASHBOARD_HTML,
        guild_id=guild_id,
        cfg=cfg,
        auto_replies_text=auto_replies_text,
        level_roles_text=level_roles_text,
        whitelist_text=whitelist_text,
        msg=status_msg
    )


def run_flask():
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)


if __name__ == "__main__":
    if not TOKEN:
        raise RuntimeError("TOKEN environment variable is missing!")
    threading.Thread(target=run_flask, daemon=True).start()
    bot.run(TOKEN)
