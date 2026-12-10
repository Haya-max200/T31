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

DEFAULT_CONFIG = {
    "prefix": "!",
    "create_vc_id": 1578156269838008360,
    "level_channel_id": 1578072614964953251,
    "welcome_channel_id": 0,
    "welcome_message": "أهلاً بك {user} في سيرفر {server}! أنت العضو رقم #{count}.",
    "ticket_category_id": 0,
    "ticket_support_role_id": 0,
    "auto_replies": {},
    "anti_nuke": {
        "enabled": True,
        "channel_limit": 3,
        "role_limit": 3,
        "ban_limit": 3,
        "window_seconds": 10,
        "action": "ban"
    },
    "anti_raid": {
        "enabled": True,
        "join_limit": 6,
        "window_seconds": 10
    }
}

mongo_client = None
config_col = None
levels_col = None

if MONGO_URI:
    mongo_client = MongoClient(MONGO_URI)
    db = mongo_client["t31_bot_db"]
    config_col = db["guild_configs"]
    levels_col = db["user_levels"]


def get_guild_config(guild_id: int) -> dict:
    cfg = DEFAULT_CONFIG.copy()
    cfg["anti_nuke"] = DEFAULT_CONFIG["anti_nuke"].copy()
    cfg["anti_raid"] = DEFAULT_CONFIG["anti_raid"].copy()
    cfg["auto_replies"] = DEFAULT_CONFIG["auto_replies"].copy()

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
    cfg = get_guild_config(message.guild.id)
    return cfg.get("prefix", "!") or "!"


def parse_duration(duration_str: str) -> int | None:
    """يحول مدد مثل 10s, 5m, 2h, 1d إلى ثوانٍ."""
    match = re.fullmatch(r"(\d+)([smhd])", duration_str.strip().lower())
    if not match:
        return None
    val = int(match.group(1))
    unit = match.group(2)
    mult = {"s": 1, "m": 60, "h": 3600, "d": 86400}[unit]
    return val * mult


# ==========================================
# 2. إعداد بوت ديسكورد وحمايته وميزاته
# ==========================================
intents = discord.Intents.all()
bot = commands.Bot(command_prefix=get_dynamic_prefix, intents=intents)

temp_voice_channels = set()
action_tracker = defaultdict(lambda: defaultdict(deque))
join_tracker = defaultdict(deque)
active_giveaways = {}  # message_id -> {"prize": str, "entries": set[int], "end_time": float, "winners_count": int}


def is_protected_actor(guild: discord.Guild, user: discord.Member | discord.User | None) -> bool:
    if not user or getattr(user, "bot", False):
        return True
    if guild.owner_id == user.id:
        return True
    if bot.user and user.id == bot.user.id:
        return True
    return False


async def punish_actor(guild: discord.Guild, user_id: int, reason: str, action_mode: str = "ban"):
    member = guild.get_member(user_id)
    if not member:
        try:
            member = await guild.fetch_member(user_id)
        except Exception:
            member = None

    if member and is_protected_actor(guild, member):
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
    except Exception as e:
        print(f"Anti-Nuke punishment failed in {guild.id}: {e}")


async def record_and_check_abuse(guild: discord.Guild, actor_id: int, action_key: str, limit: int, window: int, action_mode: str, label: str):
    if is_protected_actor(guild, guild.get_member(actor_id) or discord.Object(id=actor_id)):
        return
    now = time.time()
    q = action_tracker[guild.id][(actor_id, action_key)]
    q.append(now)
    while q and now - q[0] > window:
        q.popleft()
    if len(q) >= limit:
        q.clear()
        await punish_actor(guild, actor_id, f"Anti-Nuke triggered: {label}", action_mode)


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
    bot.add_view(TicketOpenView())
    bot.add_view(TicketCloseView())
    print(f"Bot logged in as {bot.user} (ID: {bot.user.id})")


@bot.event
async def on_command_error(ctx: commands.Context, error):
    if isinstance(error, commands.MissingPermissions):
        await ctx.send("❌ ليس لديك الصلاحيات الكافية لاستخدام هذا الأمر.")
    elif isinstance(error, commands.BotMissingPermissions):
        await ctx.send("❌ تنقصني صلاحيات في السيرفر لتنفيذ هذا الأمر.")
    elif isinstance(error, commands.MissingRequiredArgument):
        await ctx.send(f"⚠️ تنقصك بعض البيانات في الأمر. اكتب `{ctx.prefix}help` أو راجع طريقة استخدام الأمر.")
    elif isinstance(error, commands.BadArgument):
        await ctx.send("⚠️ تأكد من كتابة العضو أو الرقم أو المدة بشكل صحيح.")
    elif isinstance(error, commands.CommandNotFound):
        pass
    else:
        print(f"Command error in {ctx.command}: {error}")


@bot.event
async def on_member_join(member: discord.Member):
    cfg = get_guild_config(member.guild.id)

    raid_cfg = cfg.get("anti_raid", {})
    if raid_cfg.get("enabled", True):
        now = time.time()
        limit = int(raid_cfg.get("join_limit", 6))
        window = int(raid_cfg.get("window_seconds", 10))
        q = join_tracker[member.guild.id]
        q.append(now)
        while q and now - q[0] > window:
            q.popleft()
        if len(q) >= limit:
            try:
                await member.kick(reason="Anti-Raid: rapid join spike detected")
            except Exception:
                pass
            return

    w_ch_id = int(cfg.get("welcome_channel_id") or 0)
    if w_ch_id:
        channel = member.guild.get_channel(w_ch_id)
        if isinstance(channel, discord.TextChannel):
            msg = cfg.get("welcome_message", DEFAULT_CONFIG["welcome_message"])
            formatted = msg.format(
                user=member.mention,
                username=member.name,
                server=member.guild.name,
                count=member.guild.member_count
            )
            try:
                await channel.send(formatted)
            except Exception:
                pass


@bot.event
async def on_voice_state_update(member: discord.Member, before: discord.VoiceState, after: discord.VoiceState):
    if member.bot:
        return
    cfg = get_guild_config(member.guild.id)
    create_vc_id = int(cfg.get("create_vc_id") or 1578156269838008360)

    if after.channel and after.channel.id == create_vc_id:
        category = after.channel.category
        try:
            new_vc = await member.guild.create_voice_channel(
                name=f"🔊 {member.display_name}",
                category=category,
                reason="Temporary voice channel created"
            )
            temp_voice_channels.add(new_vc.id)
            await member.move_to(new_vc)
        except Exception as e:
            print(f"Error creating temp VC: {e}")

    if before.channel and before.channel.id in temp_voice_channels:
        if len(before.channel.members) == 0:
            temp_voice_channels.discard(before.channel.id)
            try:
                await before.channel.delete(reason="Temporary voice channel empty")
            except Exception:
                pass


@bot.event
async def on_message(message: discord.Message):
    if message.author.bot or not message.guild:
        return

    cfg = get_guild_config(message.guild.id)
    prefix = cfg.get("prefix", "!") or "!"

    # الردود التلقائية (تُتجاهل إذا كانت الرسالة أمراً يبدأ بالبادئة)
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

    # نظام المستويات
    if levels_col is not None:
        doc_id = f"{message.guild.id}_{message.author.id}"
        user_data = levels_col.find_one({"_id": doc_id}) or {"xp": 0, "level": 1}
        xp_gain = 15
        new_xp = user_data["xp"] + xp_gain
        current_level = user_data["level"]
        xp_needed = current_level * 100

        if new_xp >= xp_needed:
            new_xp -= xp_needed
            current_level += 1
            lvl_ch_id = int(cfg.get("level_channel_id") or 1578072614964953251)
            lvl_channel = message.guild.get_channel(lvl_ch_id)
            if isinstance(lvl_channel, discord.TextChannel):
                try:
                    await lvl_channel.send(
                        f"🎉 مبروك {message.author.mention}! وصلت إلى **المستوى {current_level}**!"
                    )
                except Exception:
                    pass

        levels_col.update_one(
            {"_id": doc_id},
            {"$set": {"xp": new_xp, "level": current_level}},
            upsert=True
        )

    await bot.process_commands(message)


# مراقبة التخريب (Anti-Nuke)
@bot.event
async def on_guild_channel_delete(channel: discord.abc.GuildChannel):
    cfg = get_guild_config(channel.guild.id)
    an = cfg.get("anti_nuke", {})
    if not an.get("enabled", True):
        return
    actor_id = await fetch_recent_audit_actor(channel.guild, discord.AuditLogAction.channel_delete)
    if actor_id:
        await record_and_check_abuse(
            channel.guild, actor_id, "ch_del",
            int(an.get("channel_limit", 3)), int(an.get("window_seconds", 10)),
            an.get("action", "ban"), "mass channel deletion"
        )


@bot.event
async def on_guild_channel_create(channel: discord.abc.GuildChannel):
    cfg = get_guild_config(channel.guild.id)
    an = cfg.get("anti_nuke", {})
    if not an.get("enabled", True):
        return
    actor_id = await fetch_recent_audit_actor(channel.guild, discord.AuditLogAction.channel_create)
    if actor_id:
        await record_and_check_abuse(
            channel.guild, actor_id, "ch_crt",
            int(an.get("channel_limit", 3)), int(an.get("window_seconds", 10)),
            an.get("action", "ban"), "mass channel creation"
        )


@bot.event
async def on_guild_role_delete(role: discord.Role):
    cfg = get_guild_config(role.guild.id)
    an = cfg.get("anti_nuke", {})
    if not an.get("enabled", True):
        return
    actor_id = await fetch_recent_audit_actor(role.guild, discord.AuditLogAction.role_delete)
    if actor_id:
        await record_and_check_abuse(
            role.guild, actor_id, "rl_del",
            int(an.get("role_limit", 3)), int(an.get("window_seconds", 10)),
            an.get("action", "ban"), "mass role deletion"
        )


@bot.event
async def on_member_ban(guild: discord.Guild, user: discord.User):
    cfg = get_guild_config(guild.id)
    an = cfg.get("anti_nuke", {})
    if not an.get("enabled", True):
        return
    actor_id = await fetch_recent_audit_actor(guild, discord.AuditLogAction.ban)
    if actor_id:
        await record_and_check_abuse(
            guild, actor_id, "ban_act",
            int(an.get("ban_limit", 3)), int(an.get("window_seconds", 10)),
            an.get("action", "ban"), "mass member ban"
        )


# ==========================================
# 3. التذاكر والمستويات والأوامر الإدارية والقيف أواي
# ==========================================
class TicketCloseView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="إغلاق التذكرة", style=discord.ButtonStyle.danger, custom_id="close_ticket_btn")
    async def close_ticket(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_message("🔒 سيتم إغلاق التذكرة خلال 3 ثوانٍ...", ephemeral=True)
        await asyncio.sleep(3)
        try:
            await interaction.channel.delete(reason=f"Closed by {interaction.user}")
        except Exception:
            pass


class TicketOpenView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="📩 فتح تذكرة", style=discord.ButtonStyle.primary, custom_id="open_ticket_btn")
    async def open_ticket(self, interaction: discord.Interaction, button: discord.ui.Button):
        cfg = get_guild_config(interaction.guild.id)
        cat_id = int(cfg.get("ticket_category_id") or 0)
        support_role_id = int(cfg.get("ticket_support_role_id") or 0)

        category = interaction.guild.get_channel(cat_id) if cat_id else None
        if not isinstance(category, discord.CategoryChannel):
            category = None

        overwrites = {
            interaction.guild.default_role: discord.PermissionOverwrite(view_channel=False),
            interaction.user: discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True),
            interaction.guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True, manage_channels=True),
        }
        if support_role_id:
            role = interaction.guild.get_role(support_role_id)
            if role:
                overwrites[role] = discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True)

        channel_name = f"ticket-{interaction.user.name}".lower().replace(" ", "-")[:90]
        try:
            ticket_ch = await interaction.guild.create_text_channel(
                name=channel_name,
                category=category,
                overwrites=overwrites,
                reason=f"Ticket opened by {interaction.user}"
            )
            await ticket_ch.send(
                f"أهلاً {interaction.user.mention}، سيقوم فريق الدعم بالرد عليك قريباً.",
                view=TicketCloseView()
            )
            await interaction.response.send_message(f"✅ تم إنشاء تذكرتك: {ticket_ch.mention}", ephemeral=True)
        except Exception as e:
            await interaction.response.send_message(f"❌ تعذر إنشاء التذكرة: {e}", ephemeral=True)


@bot.command(name="ticketpanel")
@commands.has_permissions(administrator=True)
async def ticket_panel(ctx: commands.Context):
    embed = discord.Embed(
        title="🎫 نظام التذاكر والدعم الفني",
        description="اضغط على الزر بالأسفل لفتح تذكرة خاصة والتواصل مع الإدارة.",
        color=discord.Color.blurple()
    )
    await ctx.send(embed=embed, view=TicketOpenView())


@bot.command(name="rank")
async def rank_cmd(ctx: commands.Context, member: discord.Member = None):
    target = member or ctx.author
    if levels_col is None:
        await ctx.send("⚠️ قاعدة البيانات غير متصلة حالياً.")
        return
    data = levels_col.find_one({"_id": f"{ctx.guild.id}_{target.id}"}) or {"xp": 0, "level": 1}
    await ctx.send(f"📊 **{target.display_name}** — المستوى: `{data['level']}` | الخبرة: `{data['xp']}/{data['level']*100} XP`")


# --- الأوامر الإدارية ---
def can_moderate_member(ctx: commands.Context, target: discord.Member) -> bool:
    if target.id == ctx.author.id:
        return False
    if target.id == ctx.guild.owner_id:
        return False
    if ctx.author.id != ctx.guild.owner_id and target.top_role >= ctx.author.top_role:
        return False
    if target.top_role >= ctx.guild.me.top_role:
        return False
    return True


@bot.command(name="kick", aliases=["طرد"])
@commands.has_permissions(kick_members=True)
async def kick_cmd(ctx: commands.Context, member: discord.Member, *, reason: str = "لم يتم تحديد سبب"):
    if not can_moderate_member(ctx, member):
        await ctx.send("❌ لا يمكنك طرد هذا العضو بسبب ترتيب الرتب أو الصلاحيات.")
        return
    await member.kick(reason=f"{reason} | بواسطة {ctx.author}")
    await ctx.send(f"👢 تم طرد {member.mention} بنجاح. السبب: **{reason}**")


@bot.command(name="ban", aliases=["حظر"])
@commands.has_permissions(ban_members=True)
async def ban_cmd(ctx: commands.Context, member: discord.Member, *, reason: str = "لم يتم تحديد سبب"):
    if not can_moderate_member(ctx, member):
        await ctx.send("❌ لا يمكنك حظر هذا العضو بسبب ترتيب الرتب أو الصلاحيات.")
        return
    await member.ban(reason=f"{reason} | بواسطة {ctx.author}")
    await ctx.send(f"🔨 تم حظر {member.mention} بنجاح. السبب: **{reason}**")


@bot.command(name="unban", aliases=["فك_حظر"])
@commands.has_permissions(ban_members=True)
async def unban_cmd(ctx: commands.Context, user_id: int):
    try:
        await ctx.guild.unban(discord.Object(id=user_id), reason=f"Unbanned by {ctx.author}")
        await ctx.send(f"✅ تم فك الحظر عن المستخدم صاحب الآيدي `{user_id}`.")
    except Exception as e:
        await ctx.send(f"❌ تعذر فك الحظر: {e}")


@bot.command(name="timeout", aliases=["تايم", "ميوت"])
@commands.has_permissions(moderate_members=True)
async def timeout_cmd(ctx: commands.Context, member: discord.Member, duration: str, *, reason: str = "لم يتم تحديد سبب"):
    seconds = parse_duration(duration)
    if seconds is None or seconds <= 0 or seconds > 28 * 86400:
        await ctx.send("⚠️ صيغة المدة غير صحيحة. استخدم مثل: `10m` أو `1h` أو `2d` (الحد الأقصى 28 يوماً).")
        return
    if not can_moderate_member(ctx, member):
        await ctx.send("❌ لا يمكنك إعطاء تايم أوت لهذا العضو بسبب ترتيب الرتب.")
        return
    until = discord.utils.utcnow() + datetime.timedelta(seconds=seconds)
    await member.timeout(until, reason=f"{reason} | بواسطة {ctx.author}")
    await ctx.send(f"⏳ تم إعطاء {member.mention} تايم أوت لمدة `{duration}`. السبب: **{reason}**")


@bot.command(name="untimeout", aliases=["فك_تايم", "فك_ميوت"])
@commands.has_permissions(moderate_members=True)
async def untimeout_cmd(ctx: commands.Context, member: discord.Member):
    await member.timeout(None, reason=f"Timeout removed by {ctx.author}")
    await ctx.send(f"✅ تم إزالة التايم أوت عن {member.mention}.")


@bot.command(name="clear", aliases=["مسح", "purge"])
@commands.has_permissions(manage_messages=True)
async def clear_cmd(ctx: commands.Context, amount: int):
    if amount < 1 or amount > 100:
        await ctx.send("⚠️ يرجى تحديد عدد رسائل بين `1` و `100`.")
        return
    deleted = await ctx.channel.purge(limit=amount + 1)
    msg = await ctx.send(f"🧹 تم مسح `{max(0, len(deleted) - 1)}` رسالة.")
    await asyncio.sleep(4)
    try:
        await msg.delete()
    except Exception:
        pass


@bot.command(name="lock", aliases=["قفل"])
@commands.has_permissions(manage_channels=True)
async def lock_cmd(ctx: commands.Context, channel: discord.TextChannel = None):
    target = channel or ctx.channel
    overwrite = target.overwrites_for(ctx.guild.default_role)
    overwrite.send_messages = False
    await target.set_permissions(ctx.guild.default_role, overwrite=overwrite)
    await ctx.send(f"🔒 تم قفل الروم {target.mention}.")


@bot.command(name="unlock", aliases=["فتح"])
@commands.has_permissions(manage_channels=True)
async def unlock_cmd(ctx: commands.Context, channel: discord.TextChannel = None):
    target = channel or ctx.channel
    overwrite = target.overwrites_for(ctx.guild.default_role)
    overwrite.send_messages = None
    await target.set_permissions(ctx.guild.default_role, overwrite=overwrite)
    await ctx.send(f"🔓 تم فتح الروم {target.mention}.")


@bot.command(name="role", aliases=["رتبة"])
@commands.has_permissions(manage_roles=True)
async def role_cmd(ctx: commands.Context, member: discord.Member, role: discord.Role):
    if ctx.author.id != ctx.guild.owner_id and role >= ctx.author.top_role:
        await ctx.send("❌ لا يمكنك إدارة رتبة أعلى من أو تساوي أعلى رتبة لديك.")
        return
    if role >= ctx.guild.me.top_role:
        await ctx.send("❌ هذه الرتبة أعلى من أو تساوي رتبة البوت.")
        return
    if role in member.roles:
        await member.remove_roles(role, reason=f"Removed by {ctx.author}")
        await ctx.send(f"➖ تم سحب رتبة **{role.name}** من {member.mention}.")
    else:
        await member.add_roles(role, reason=f"Added by {ctx.author}")
        await ctx.send(f"➕ تم إعطاء رتبة **{role.name}** إلى {member.mention}.")


# --- نظام القيف أواي (Giveaway) ---
class GiveawayJoinView(discord.ui.View):
    def __init__(self, msg_id: int):
        super().__init__(timeout=None)
        self.msg_id = msg_id

    @discord.ui.button(label="🎉 دخول السحب", style=discord.ButtonStyle.success, custom_id="giveaway_join_btn")
    async def join_giveaway(self, interaction: discord.Interaction, button: discord.ui.Button):
        data = active_giveaways.get(self.msg_id)
        if not data:
            await interaction.response.send_message("⌛ انتهى هذا القيف أواي.", ephemeral=True)
            return
        entries = data["entries"]
        if interaction.user.id in entries:
            entries.remove(interaction.user.id)
            await interaction.response.send_message("❎ تم إلغاء مشاركتك في القيف أواي.", ephemeral=True)
        else:
            entries.add(interaction.user.id)
            await interaction.response.send_message(f"✅ تم تسجيل دخولك في القيف أواي! (المشاركون: {len(entries)})", ephemeral=True)


@bot.command(name="giveaway", aliases=["قيف", "قيف_اواي"])
@commands.has_permissions(manage_guild=True)
async def giveaway_cmd(ctx: commands.Context, duration: str, winners: int, *, prize: str):
    """مثال: !giveaway 10m 1 Nitro Classic"""
    seconds = parse_duration(duration)
    if seconds is None or seconds < 5:
        await ctx.send("⚠️ حدد مدة صحيحة مثل: `30s`، `10m`، `2h`، `1d`.")
        return
    if winners < 1:
        await ctx.send("⚠️ عدد الفائزين يجب أن يكون 1 على الأقل.")
        return

    end_ts = int(time.time() + seconds)
    embed = discord.Embed(
        title="🎁 قيف أواي جديد!",
        description=(
            f"**الجائزة:** {prize}\n"
            f"**عدد الفائزين:** `{winners}`\n"
            f"**ينتهي:** <t:{end_ts}:R>\n"
            f"**بواسطة:** {ctx.author.mention}"
        ),
        color=discord.Color.gold()
    )
    gw_msg = await ctx.send(embed=embed)
    view = GiveawayJoinView(gw_msg.id)
    await gw_msg.edit(view=view)

    active_giveaways[gw_msg.id] = {
        "prize": prize,
        "entries": set(),
        "winners_count": winners,
    }

    await asyncio.sleep(seconds)

    gw_data = active_giveaways.pop(gw_msg.id, None)
    participants = list(gw_data["entries"]) if gw_data else []

    if not participants:
        ended_embed = discord.Embed(
            title="🎁 انتهى القيف أواي",
            description=f"**الجائزة:** {prize}\n❌ لم يشارك أحد في السحب.",
            color=discord.Color.red()
        )
        await gw_msg.edit(embed=ended_embed, view=None)
        return

    chosen_ids = random.sample(participants, min(winners, len(participants)))
    winners_mentions = ", ".join(f"<@{uid}>" for uid in chosen_ids)

    ended_embed = discord.Embed(
        title="🎉 انتهى القيف أواي!",
        description=(
            f"**الجائزة:** {prize}\n"
            f"**الفائزون:** {winners_mentions}"
        ),
        color=discord.Color.green()
    )
    await gw_msg.edit(embed=ended_embed, view=None)
    await ctx.send(f"🎊 مبروك للفائزين: {winners_mentions} في قيف أواي **{prize}**!")


@bot.command(name="help", aliases=["مساعدة", "اوامر"])
async def help_cmd(ctx: commands.Context):
    p = ctx.prefix
    embed = discord.Embed(
        title="📜 قائمة أوامر البوت",
        color=discord.Color.blurple()
    )
    embed.add_field(
        name="🛡️ الأوامر الإدارية",
        value=(
            f"`{p}kick @عضو [سبب]` — طرد عضو\n"
            f"`{p}ban @عضو [سبب]` — حظر عضو\n"
            f"`{p}unban آيدي` — فك حظر\n"
            f"`{p}timeout @عضو 10m [سبب]` — تايم أوت\n"
            f"`{p}untimeout @عضو` — إزالة التايم أوت\n"
            f"`{p}clear 20` — مسح رسائل\n"
            f"`{p}lock / {p}unlock` — قفل / فتح روم\n"
            f"`{p}role @عضو @رتبة` — إعطاء أو سحب رتبة"
        ),
        inline=False
    )
    embed.add_field(
        name="🎁 القيف أواي والتذاكر والمستويات",
        value=(
            f"`{p}giveaway 10m 1 الجائزة` — بدء قيف أواي\n"
            f"`{p}ticketpanel` — إرسال لوحة التذاكر\n"
            f"`{p}rank [@عضو]` — عرض المستوى والخبرة"
        ),
        inline=False
    )
    await ctx.send(embed=embed)


# ==========================================
# 4. لوحة تحكم الويب (Flask Dashboard)
# ==========================================
app = Flask(__name__)
app.secret_key = SECRET_KEY

LOGIN_HTML = """
<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
<meta charset="UTF-8">
<title>لوحة تحكم T31</title>
<style>
  body { font-family: Tahoma, Arial, sans-serif; background: #0f172a; color: #f8fafc; display:flex; justify-content:center; align-items:center; height:100vh; margin:0; }
  .card { background: #1e293b; padding: 36px; border-radius: 16px; text-align:center; max-width:420px; width:90%; box-shadow: 0 10px 30px rgba(0,0,0,0.4); }
  a.btn { display:inline-block; margin-top:20px; background:#5865F2; color:#fff; padding:12px 24px; border-radius:10px; text-decoration:none; font-weight:bold; }
</style>
</head>
<body>
  <div class="card">
    <h2>⚡ لوحة تحكم بوت T31</h2>
    <p>إدارة السيرفر، التذاكر، الفويس، المستويات، والحماية في مكان واحد.</p>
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
<title>اختر السيرفر - T31</title>
<style>
  body { font-family: Tahoma, Arial, sans-serif; background: #0f172a; color: #f8fafc; padding: 30px; }
  .grid { display:grid; grid-template-columns: repeat(auto-fill, minmax(240px, 1fr)); gap:16px; max-width:1000px; margin:auto; }
  .guild { background:#1e293b; padding:20px; border-radius:12px; display:flex; flex-direction:column; justify-content:space-between; }
  .guild a { margin-top:14px; text-align:center; background:#3b82f6; color:#fff; padding:10px; border-radius:8px; text-decoration:none; font-weight:bold; }
</style>
</head>
<body>
  <h2 style="text-align:center;">السيرفرات التي تملك إدارتها</h2>
  <div class="grid">
    {% for g in guilds %}
      <div class="guild">
        <div><strong>{{ g.name }}</strong><br><small>ID: {{ g.id }}</small></div>
        <a href="/guild/{{ g.id }}">إدارة السيرفر</a>
      </div>
    {% endfor %}
  </div>
</body>
</html>
"""

GUILD_EDIT_HTML = """
<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
<meta charset="UTF-8">
<title>إعدادات {{ guild_id }}</title>
<style>
  body { font-family: Tahoma, Arial, sans-serif; background: #0f172a; color: #f8fafc; padding: 24px; }
  form { max-width: 760px; margin: auto; background: #1e293b; padding: 28px; border-radius: 14px; }
  h3 { border-bottom: 1px solid #334155; padding-bottom: 8px; margin-top: 24px; color: #93c5fd; }
  label { display:block; margin-top: 12px; font-size: 14px; }
  input, select, textarea { width: 100%; padding: 10px; margin-top: 6px; border-radius: 8px; border: 1px solid #475569; background: #0f172a; color: #fff; box-sizing: border-box; }
  .row { display:grid; grid-template-columns: 1fr 1fr; gap: 12px; }
  button { margin-top: 24px; width: 100%; padding: 14px; background: #10b981; color: #fff; border: none; border-radius: 10px; font-size: 16px; font-weight: bold; cursor: pointer; }
  .msg { background: #065f46; padding: 12px; border-radius: 8px; margin-bottom: 16px; text-align: center; }
</style>
</head>
<body>
  <form method="POST">
    <a href="/dashboard" style="color:#93c5fd; text-decoration:none;">← العودة للسيرفرات</a>
    <h2>⚙️ إعدادات السيرفر ({{ guild_id }})</h2>
    {% if saved %}<div class="msg">✅ تم حفظ الإعدادات بنجاح في قاعدة البيانات!</div>{% endif %}

    <h3>🔊 الرومات الصوتية والمستويات والتذاكر</h3>
    <div class="row">
      <div><label>آيدي روم إنشاء الفويس (Create VC ID)</label><input name="create_vc_id" value="{{ cfg.create_vc_id }}"></div>
      <div><label>آيدي روم إشعارات المستويات (Level Channel ID)</label><input name="level_channel_id" value="{{ cfg.level_channel_id }}"></div>
    </div>
    <div class="row">
      <div><label>آيدي كاتيجوري التذاكر (Category ID)</label><input name="ticket_category_id" value="{{ cfg.ticket_category_id }}"></div>
      <div><label>آيدي رتبة الدعم للتذاكر (Support Role ID)</label><input name="ticket_support_role_id" value="{{ cfg.ticket_support_role_id }}"></div>
    </div>

    <h3>👋 الترحيب والردود التلقائية</h3>
    <div class="row">
      <div><label>آيدي روم الترحيب (Welcome Channel ID)</label><input name="welcome_channel_id" value="{{ cfg.welcome_channel_id }}"></div>
      <div><label>بادئة الأوامر (Prefix)</label><input name="prefix" value="{{ cfg.prefix }}"></div>
    </div>
    <label>رسالة الترحيب ({user}، {server}، {count})</label>
    <input name="welcome_message" value="{{ cfg.welcome_message }}">

    <label>الردود التلقائية (كل سطر بصيغة: الكلمة = الرد)</label>
    <textarea name="auto_replies_raw" rows="4">{{ auto_replies_text }}</textarea>

    <h3>🛡️ الحماية من التخريب (Anti-Nuke & Anti-Raid)</h3>
    <div class="row">
      <div>
        <label>تفعيل حماية التخريب (Anti-Nuke)</label>
        <select name="anti_nuke_enabled">
          <option value="true" {% if cfg.anti_nuke.enabled %}selected{% endif %}>مفعّل</option>
          <option value="false" {% if not cfg.anti_nuke.enabled %}selected{% endif %}>معطّل</option>
        </select>
      </div>
      <div>
        <label>الإجراء عند رصد التخريب</label>
        <select name="anti_nuke_action">
          <option value="ban" {% if cfg.anti_nuke.action == 'ban' %}selected{% endif %}>حظر فوري (Ban)</option>
          <option value="kick" {% if cfg.anti_nuke.action == 'kick' %}selected{% endif %}>طرد (Kick)</option>
          <option value="strip_roles" {% if cfg.anti_nuke.action == 'strip_roles' %}selected{% endif %}>سحب جميع الرتب</option>
        </select>
      </div>
    </div>
    <div class="row">
      <div><label>حد القنوات خلال 10 ثوانٍ</label><input type="number" name="channel_limit" value="{{ cfg.anti_nuke.channel_limit }}"></div>
      <div><label>حد الرولات والحظر خلال 10 ثوانٍ</label><input type="number" name="role_limit" value="{{ cfg.anti_nuke.role_limit }}"></div>
    </div>
    <div class="row">
      <div>
        <label>تفعيل حماية هجوم الدخول (Anti-Raid)</label>
        <select name="anti_raid_enabled">
          <option value="true" {% if cfg.anti_raid.enabled %}selected{% endif %}>مفعّل</option>
          <option value="false" {% if not cfg.anti_raid.enabled %}selected{% endif %}>معطّل</option>
        </select>
      </div>
      <div><label>حد دخول الأعضاء خلال 10 ثوانٍ</label><input type="number" name="join_limit" value="{{ cfg.anti_raid.join_limit }}"></div>
    </div>

    <button type="submit">💾 حفظ الإعدادات</button>
  </form>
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
    headers = {"Content-Type": "application/x-www-form-urlencoded"}
    res = requests.post("https://discord.com/api/oauth2/token", data=data, headers=headers)
    if res.status_code != 200:
        return f"OAuth2 token error: {res.text}", 400

    token_json = res.json()
    session["discord_token"] = token_json.get("access_token")
    return redirect("/dashboard")


@app.route("/dashboard")
def dashboard():
    access_token = session.get("discord_token")
    if not access_token:
        return redirect("/")

    headers = {"Authorization": f"Bearer {access_token}"}
    res = requests.get("https://discord.com/api/users/@me/guilds", headers=headers)
    if res.status_code != 200:
        session.clear()
        return redirect("/")

    admin_guilds = []
    for g in res.json():
        perms = int(g.get("permissions", 0))
        if (perms & 0x8) == 0x8 or (perms & 0x20) == 0x20:
            admin_guilds.append(g)

    return render_template_string(GUILDS_HTML, guilds=admin_guilds)


@app.route("/guild/<int:guild_id>", methods=["GET", "POST"])
def manage_guild(guild_id: int):
    if "discord_token" not in session:
        return redirect("/")

    saved_flag = False
    if request.method == "POST":
        auto_replies_dict = {}
        raw_lines = request.form.get("auto_replies_raw", "").splitlines()
        for line in raw_lines:
            if "=" in line:
                k, v = line.split("=", 1)
                if k.strip():
                    auto_replies_dict[k.strip()] = v.strip()

        role_limit_val = int(request.form.get("role_limit", 3))
        updated = {
            "prefix": request.form.get("prefix", "!").strip() or "!",
            "create_vc_id": int(request.form.get("create_vc_id") or 0),
            "level_channel_id": int(request.form.get("level_channel_id") or 0),
            "welcome_channel_id": int(request.form.get("welcome_channel_id") or 0),
            "welcome_message": request.form.get("welcome_message", DEFAULT_CONFIG["welcome_message"]),
            "ticket_category_id": int(request.form.get("ticket_category_id") or 0),
            "ticket_support_role_id": int(request.form.get("ticket_support_role_id") or 0),
            "auto_replies": auto_replies_dict,
            "anti_nuke": {
                "enabled": request.form.get("anti_nuke_enabled") == "true",
                "action": request.form.get("anti_nuke_action", "ban"),
                "channel_limit": int(request.form.get("channel_limit") or 3),
                "role_limit": role_limit_val,
                "ban_limit": role_limit_val,
            },
            "anti_raid": {
                "enabled": request.form.get("anti_raid_enabled") == "true",
                "join_limit": int(request.form.get("join_limit") or 6),
            }
        }
        save_guild_config(guild_id, updated)
        saved_flag = True

    cfg = get_guild_config(guild_id)
    auto_replies_text = "\n".join([f"{k} = {v}" for k, v in (cfg.get("auto_replies") or {}).items()])
    return render_template_string(
        GUILD_EDIT_HTML,
        guild_id=guild_id,
        cfg=cfg,
        auto_replies_text=auto_replies_text,
        saved=saved_flag
    )


def run_flask():
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)


if __name__ == "__main__":
    if not TOKEN:
        raise RuntimeError("TOKEN environment variable is missing!")
    flask_thread = threading.Thread(target=run_flask, daemon=True)
    flask_thread.start()
    bot.run(TOKEN)
