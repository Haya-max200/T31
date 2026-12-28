import asyncio
import copy
import datetime
import io
import os
import random
import re
import threading
import time
from collections import defaultdict, deque
from urllib.parse import urlencode

import discord
import requests
from discord.ext import commands
from discord.ui import Modal, Select, TextInput, View
from flask import Flask, abort, redirect, render_template_string, request, session
from pymongo import MongoClient, ReturnDocument

# ╔══════════════════════════════════════╗
# ║            1. الإعدادات              ║
# ╚══════════════════════════════════════╝
TOKEN = os.getenv("TOKEN")
MONGO_URI = os.getenv("MONGO_URI")
CLIENT_ID = os.getenv("CLIENT_ID")
CLIENT_SECRET = os.getenv("CLIENT_SECRET")
REDIRECT_URI = os.getenv("REDIRECT_URI", "https://t31.onrender.com/callback")
SECRET_KEY = os.getenv("SECRET_KEY") or os.urandom(32).hex()

# الأقسام: مكان واحد لكل بيانات التذاكر
SECTIONS = {
    "وسيط":  {"title": "وسيط مضمون",  "emoji": "⚖️", "color": 0xF1C40F},
    "تطوير": {"title": "تطوير المابات", "emoji": "📊", "color": 0x3498DB},
    "ألوان": {"title": "ألوان بيوت",    "emoji": "🎨", "color": 0x2ECC71},
    "دعم":   {"title": "الدعم الفني",   "emoji": "🎧", "color": 0xE74C3C},
}

def _color(name, emoji):
    return {"label": name, "value": name, "emoji": emoji}

DEFAULT_CONFIG = {
    "prefix": "!",
    "mod_log_channel_id": 0,
    "vouches_channel_id": 1555521230419922974,
    "level_channel_id": 1578072614964953251,
    "create_vc_id": 1578156269838008360,
    "report_channel_id": 0,
    "panel": {
        "title": "نحن هنا لخدمتك",
        "description": "يرجى اختيار نوع طلبك من القائمة أدناه، ثم أجب على الأسئلة المطلوبة وسيتم إنشاء التذكرة تلقائياً.",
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
        "ماب السرقة": [_color("لون النيون", "💡")],
        "ماب النط": [
            _color("لون البارتي", "🎉"),
            _color("لون الهلاوين", "🎃"),
            _color("لون الرينبو", "🌈"),
            _color("لون الراديو اكتف", "☢️"),
        ],
    },
    "welcome": {
        "enabled": True,
        "channel_id": 0,
        "auto_role_id": 0,
        "message": "أهلاً بك {user} في سيرفر **{server}**! أنت العضو رقم `#{count}`.",
    },
    "custom_aliases": {
        "ban": "حظر,باند", "unban": "فك_حظر", "kick": "طرد",
        "timeout": "تايم,ميوت", "untimeout": "فك_تايم,فك_ميوت",
        "warn": "تحذير,انذار", "warnings": "تحذيرات",
        "clearwarnings": "مسح_تحذيرات", "clear": "مسح",
        "lock": "قفل", "unlock": "فتح", "slowmode": "سلو,بطيء",
        "role": "رتبة,رول", "nick": "اسم,لقب", "say": "قول",
        "embed": "ايمبد", "giveaway": "قيف,قيف_اواي",
        "reroll": "اعادة_سحب", "gend": "انهاء_قيف",
        "rank": "رانك,مستوى", "voice": "فويس",
    },
    "level_roles": {},
    "auto_replies": {},
    "reaction_roles": [],
    "auto_line": {"url": "", "channels": []},
    "automod": {"words": [], "ignored": []},
    "security": {
        "anti_nuke_enabled": True, "anti_nuke_action": "ban",
        "channel_limit": 3, "role_limit": 3, "ban_limit": 3,
        "window_seconds": 10, "anti_raid_enabled": True,
        "join_limit": 6, "anti_link_enabled": False,
        "whitelist_ids": [],
    },
}

# هذي المفاتيح تنستبدل بالكامل عند الحفظ (عشان الحذف يشتغل)
REPLACE_KEYS = {"map_colors", "level_roles", "auto_replies"}

# ╔══════════════════════════════════════╗
# ║          2. قاعدة البيانات           ║
# ╚══════════════════════════════════════╝
db = MongoClient(MONGO_URI)["t31_bot_db"] if MONGO_URI else None
config_cache = {}
memory_levels = {}

def _merge(base, new):
    for key, value in new.items():
        if key == "_id":
            continue
        if key not in REPLACE_KEYS and isinstance(value, dict) and isinstance(base.get(key), dict):
            base[key].update(value)
        else:
            base[key] = value
    return base

def get_config(guild_id: int) -> dict:
    if guild_id not in config_cache:
        saved = db.guild_configs.find_one({"_id": str(guild_id)}) if db is not None else None
        config_cache[guild_id] = _merge(copy.deepcopy(DEFAULT_CONFIG), saved or {})
    return copy.deepcopy(config_cache[guild_id])

def save_config(guild_id: int, data: dict):
    cfg = _merge(get_config(guild_id), data)
    if db is not None:
        db.guild_configs.update_one({"_id": str(guild_id)}, {"$set": cfg}, upsert=True)
    config_cache[guild_id] = cfg

def next_ticket_number(guild_id: int, section: str) -> int:
    if db is None:
        return int(time.time()) % 10000
    doc = db.ticket_counters.find_one_and_update(
        {"_id": f"{guild_id}_{section}"}, {"$inc": {"seq": 1}},
        upsert=True, return_document=ReturnDocument.AFTER,
    )
    return doc["seq"]

def get_level(guild_id: int, user_id: int) -> dict:
    key = f"{guild_id}_{user_id}"
    if db is None:
        return dict(memory_levels.get(key, {"xp": 0, "level": 0}))
    doc = db.user_levels.find_one({"_id": key}) or {}
    return {"xp": doc.get("xp", 0), "level": doc.get("level", 0)}

def save_level(guild_id: int, user_id: int, data: dict):
    key = f"{guild_id}_{user_id}"
    if db is None:
        memory_levels[key] = data
    else:
        db.user_levels.update_one({"_id": key}, {"$set": data}, upsert=True) 
# ╔══════════════════════════════════════╗
# ║           3. نظام التذاكر            ║
# ╚══════════════════════════════════════╝
ticket_trade_parties = {}
trade_confirmations = {}
FULL_ACCESS = discord.PermissionOverwrite(
    view_channel=True, send_messages=True, attach_files=True, embed_links=True
)

def ticket_section(channel) -> str:
    text = f"{getattr(channel, 'topic', '') or ''} {channel.name}"
    return next((key for key in SECTIONS if key in text), "دعم")

def is_ticket(channel) -> bool:
    return (getattr(channel, "topic", "") or "").startswith("ticket:") or channel.name.startswith("تكت-")

def is_ticket_staff(member, channel) -> bool:
    role_id = get_config(member.guild.id)["role_ids"].get(ticket_section(channel), 0)
    return member.guild_permissions.manage_channels or any(r.id == role_id for r in member.roles)

async def make_transcript(channel) -> discord.File:
    lines = []
    async for m in channel.history(limit=1000, oldest_first=True):
        files = " ".join(a.url for a in m.attachments)
        lines.append(f"[{m.created_at:%Y-%m-%d %H:%M}] {m.author}: {m.content} {files}".strip())
    data = io.BytesIO("\n".join(lines).encode("utf-8"))
    return discord.File(data, filename=f"transcript-{channel.id}.txt")

async def close_ticket_channel(channel, closer):
    await send_mod_log(
        channel.guild, "🔒 إغلاق تكت",
        f"**الروم:** `{channel.name}`\n**بواسطة:** {closer.mention}",
        discord.Color.red(), file=await make_transcript(channel),
    )
    await asyncio.sleep(3)
    await channel.delete()

class TicketControlView(View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="استلام التكت", emoji="🛡️", style=discord.ButtonStyle.success, custom_id="claim_ticket")
    async def claim(self, i: discord.Interaction, _):
        if not is_ticket_staff(i.user, i.channel):
            return await i.response.send_message("❌ الاستلام لرتبة القسم فقط.", ephemeral=True)
        embed = i.message.embeds[0]
        if any(f.name == "📌 حالة التذكرة" for f in embed.fields):
            return await i.response.send_message("⚠️ التذكرة مستلمة بالفعل.", ephemeral=True)
        embed.add_field(name="📌 حالة التذكرة", value=f"استلمها {i.user.mention}", inline=False)
        await i.response.edit_message(embed=embed)
        await i.followup.send(embed=discord.Embed(
            description=f"تم استلام التذكره بواسطة {i.user.mention}", color=discord.Color.green()))

    @discord.ui.button(label="قفل التكت", emoji="🔒", style=discord.ButtonStyle.danger, custom_id="close_ticket")
    async def close(self, i: discord.Interaction, _):
        if not is_ticket_staff(i.user, i.channel):
            return await i.response.send_message("❌ الإغلاق لرتبة القسم والإدارة فقط.", ephemeral=True)
        await i.response.send_message("🛑 جاري إغلاق التكت...")
        await close_ticket_channel(i.channel, i.user)

async def open_ticket(i: discord.Interaction, section: str, fields: list, partner=None):
    await i.response.defer(ephemeral=True)
    guild, cfg, info = i.guild, get_config(i.guild.id), SECTIONS[section]
    role = guild.get_role(int(cfg["role_ids"].get(section) or 0))
    category = guild.get_channel(int(cfg["category_ids"].get(section) or 0))

    overwrites = {
        guild.default_role: discord.PermissionOverwrite(view_channel=False),
        guild.me: FULL_ACCESS, i.user: FULL_ACCESS,
    }
    for extra in (role, partner):
        if extra:
            overwrites[extra] = FULL_ACCESS

    channel = await guild.create_text_channel(
        name=f"تكت-{section}-{next_ticket_number(guild.id, section):03d}",
        category=category if isinstance(category, discord.CategoryChannel) else None,
        overwrites=overwrites, topic=f"ticket:{section}:{i.user.id}",
    )

    embed = discord.Embed(title=f"{info['emoji']} تذكرة: {info['title']}", color=info["color"])
    embed.set_author(name=i.user.display_name, icon_url=i.user.display_avatar.url)
    embed.add_field(name="صاحب الطلب", value=i.user.mention, inline=False)
    for name, value in fields:
        embed.add_field(name=name, value=str(value)[:1024], inline=False)

    mentions = " ".join(x.mention for x in (i.user, partner, role) if x)
    await channel.send(f"مرحباً {mentions}", embed=embed, view=TicketControlView())
    if section == "وسيط":
        ticket_trade_parties[channel.id] = [u for u in (i.user, partner) if u]
    await i.followup.send(f"✅ تم فتح تذكرتك: {channel.mention}", ephemeral=True)

class TicketModal(Modal):
    """نموذج موحد لكل الأقسام"""
    def __init__(self, section: str, questions: list, preset: list = None):
        super().__init__(title=SECTIONS[section]["title"])
        self.section, self.preset, self.inputs = section, preset or [], []
        for label, long, required in questions:
            box = TextInput(
                label=label, required=required, max_length=1000,
                style=discord.TextStyle.paragraph if long else discord.TextStyle.short,
            )
            self.inputs.append(box)
            self.add_item(box)

    async def on_submit(self, i: discord.Interaction):
        fields = self.preset + [(b.label, b.value or "لا يوجد") for b in self.inputs]
        partner = None
        if self.section == "وسيط":
            name = self.inputs[2].value.strip().strip("<@!>").lower()
            partner = discord.utils.find(
                lambda m: m.name.lower() == name or str(m.id) == name, i.guild.members)
        await open_ticket(i, self.section, fields, partner)

QUESTIONS = {
    "وسيط": [("وش بتاخذ؟", True, True), ("وش بتعطي؟", True, True),
             ("يوزر الطرف الثاني", False, True), ("التيب أو الهدية (اختياري)", False, False)],
    "تطوير": [("وش تبي أطور؟", True, True), ("بكم تبي تطور؟", False, True),
              ("المقابل", True, True), ("اسم حسابك", False, True)],
    "ألوان": [("وش ضمانك؟", True, True), ("وش مقابلك؟", True, True),
              ("اسمك باللعبة", False, True)],
    "دعم": [("ما هي مشكلتك؟", True, True)],
}

class ColorSelect(Select):
    def __init__(self, map_name: str, guild_id: int):
        self.map_name = map_name
        colors = get_config(guild_id)["map_colors"].get(map_name, [])[:25]
        options = [discord.SelectOption(label=c["label"][:100], emoji=c.get("emoji") or None) for c in colors]
        super().__init__(placeholder="اختر اللون...",
                         options=options or [discord.SelectOption(label="لون افتراضي")])

    async def callback(self, i: discord.Interaction):
        preset = [("نوع الماب", self.map_name), ("اللون المطلوب", self.values[0])]
        await i.response.send_modal(TicketModal("ألوان", QUESTIONS["ألوان"], preset))

class MapSelect(Select):
    def __init__(self):
        super().__init__(placeholder="حدد ماب الألوان...", options=[
            discord.SelectOption(label="ماب السرقة", emoji="🥷"),
            discord.SelectOption(label="ماب النط", emoji="🦘"),
        ])

    async def callback(self, i: discord.Interaction):
        view = View().add_item(ColorSelect(self.values[0], i.guild.id))
        await i.response.send_message("اختر اللون:", view=view, ephemeral=True)

class TicketTypeSelect(Select):
    def __init__(self):
        super().__init__(
            placeholder="اختر نوع التذكرة...", custom_id="main_ticket_type_select",
            options=[discord.SelectOption(label=v["title"], value=k, emoji=v["emoji"])
                     for k, v in SECTIONS.items()])

    async def callback(self, i: discord.Interaction):
        section = self.values[0]
        if section == "ألوان":
            view = View().add_item(MapSelect())
            return await i.response.send_message("حدد الماب:", view=view, ephemeral=True)
        await i.response.send_modal(TicketModal(section, QUESTIONS[section]))

class MainTicketView(View):
    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(TicketTypeSelect())
# ╔══════════════════════════════════════╗
# ║         4. البوت والسجلات            ║
# ╚══════════════════════════════════════╝
DEFAULT_CONFIG.update({"disabled_commands": [], "levels_enabled": True})

intents = discord.Intents.default()
intents.message_content = intents.members = True
bot = commands.Bot(
    command_prefix=lambda _, m: get_config(m.guild.id)["prefix"] if m.guild else "!",
    intents=intents, help_command=None,
)
action_tracker = defaultdict(deque)
join_tracker = defaultdict(deque)
message_tracker = defaultdict(lambda: deque(maxlen=5))
voice_timers = {}

async def send_mod_log(guild, title, description, color=discord.Color.orange(), file=None):
    channel = guild.get_channel(int(get_config(guild.id)["mod_log_channel_id"] or 0))
    if channel:
        embed = discord.Embed(title=title, description=description, color=color,
                              timestamp=discord.utils.utcnow())
        try:
            await channel.send(embed=embed, **({"file": file} if file else {}))
        except discord.HTTPException as e:
            print(f"Mod log failed: {e}")

# ╔══════════════════════════════════════╗
# ║              5. الحماية              ║
# ╚══════════════════════════════════════╝
def is_whitelisted(guild, user_id: int) -> bool:
    wl = get_config(guild.id)["security"]["whitelist_ids"]
    return user_id in (guild.owner_id, bot.user.id) or str(user_id) in map(str, wl)

def over_limit(queue: deque, limit: int, window: int) -> bool:
    now = time.time()
    queue.append(now)
    while now - queue[0] > window:
        queue.popleft()
    return len(queue) >= limit

async def anti_nuke(guild, action, limit_key: str, label: str):
    sec = get_config(guild.id)["security"]
    if not sec["anti_nuke_enabled"]:
        return
    await asyncio.sleep(1)
    try:
        entry = [e async for e in guild.audit_logs(limit=1, action=action)][0]
    except (discord.HTTPException, IndexError):
        return
    actor = entry.user
    if (discord.utils.utcnow() - entry.created_at).total_seconds() > 8 or is_whitelisted(guild, actor.id):
        return
    queue = action_tracker[(guild.id, actor.id, str(action))]
    if not over_limit(queue, int(sec[limit_key]), int(sec["window_seconds"])):
        return
    queue.clear()
    mode, member = sec["anti_nuke_action"], guild.get_member(actor.id)
    try:
        if mode == "kick" and member:
            await member.kick(reason=label)
        elif mode == "strip_roles" and member:
            await member.remove_roles(*[r for r in member.roles if r.is_assignable()], reason=label)
        else:
            await guild.ban(actor, reason=label)
        await send_mod_log(guild, "🛡️ Anti-Nuke", f"<@{actor.id}> | {label} | `{mode}`", discord.Color.red())
    except discord.HTTPException as e:
        print(f"Anti-Nuke failed: {e}")

@bot.listen()
async def on_guild_channel_delete(c):
    await anti_nuke(c.guild, discord.AuditLogAction.channel_delete, "channel_limit", "حذف قنوات جماعي")

@bot.listen()
async def on_guild_channel_create(c):
    await anti_nuke(c.guild, discord.AuditLogAction.channel_create, "channel_limit", "إنشاء قنوات جماعي")

@bot.listen()
async def on_guild_role_delete(r):
    await anti_nuke(r.guild, discord.AuditLogAction.role_delete, "role_limit", "حذف رتب جماعي")

@bot.listen()
async def on_member_ban(guild, _):
    await anti_nuke(guild, discord.AuditLogAction.ban, "ban_limit", "حظر جماعي")

@bot.listen()
async def on_member_join(member):
    cfg = get_config(member.guild.id)
    sec, welcome = cfg["security"], cfg["welcome"]
    if sec["anti_raid_enabled"] and over_limit(
            join_tracker[member.guild.id], int(sec["join_limit"]), int(sec["window_seconds"])):
        return await member.kick(reason="Anti-Raid")
    role = member.guild.get_role(int(welcome["auto_role_id"] or 0))
    if role and role.is_assignable():
        await member.add_roles(role, reason="Auto Role")
    channel = member.guild.get_channel(int(welcome["channel_id"] or 0))
    if welcome["enabled"] and channel:
        text = welcome["message"]
        for key, value in {"user": member.mention, "username": member.name,
                           "server": member.guild.name, "count": member.guild.member_count}.items():
            text = text.replace("{" + key + "}", str(value))
        await channel.send(text)

# ╔══════════════════════════════════════╗
# ║         6. المستويات والرسائل        ║
# ╚══════════════════════════════════════╝
async def add_xp(member, amount: int):
    cfg = get_config(member.guild.id)
    if not cfg["levels_enabled"]:
        return
    data = get_level(member.guild.id, member.id)
    gained, data["xp"] = divmod(data["xp"] + amount, 100)
    data["level"] += gained
    save_level(member.guild.id, member.id, data)
    if not gained:
        return
    channel = member.guild.get_channel(int(cfg["level_channel_id"] or 0))
    if channel:
        await channel.send(f"مبروك {member.mention} لقد وصلت الى المستوى {data['level']} 🎉")
    role = member.guild.get_role(int(cfg["level_roles"].get(str(data["level"]), 0)))
    if role and role.is_assignable():
        await member.add_roles(role, reason="Level reward")

@bot.listen("on_voice_state_update")
async def voice_xp(member, before, after):
    key = (member.guild.id, member.id)
    if member.bot:
        return
    if not before.channel and after.channel:
        voice_timers[key] = time.time()
    elif before.channel and not after.channel and key in voice_timers:
        minutes = int((time.time() - voice_timers.pop(key)) // 60)
        if minutes:
            await add_xp(member, minutes * 5)

async def run_automod(m, cfg) -> bool:
    rules = cfg["automod"]
    if (m.author.guild_permissions.manage_messages or is_whitelisted(m.guild, m.author.id)
            or str(m.channel.id) in rules["ignored"]):
        return False
    text, now = m.content.lower(), time.time()
    history = message_tracker[(m.guild.id, m.author.id)]
    history.append((now, text))
    found = {
        "badwords": any(w in text for w in rules["words"]),
        "invites": bool(re.search(r"discord(\.gg|(app)?\.com/invite)/", text)),
        "links": bool(re.search(r"https?://", text)),
        "repeat": bool(text) and sum(t == text and now - s < 30 for s, t in history) >= 3,
        "spam": sum(now - s < 5 for s, _ in history) >= 5,
        "emojis": len(re.findall(r"<a?:\w+:\d+>|[\U0001F300-\U0001FAFF]", text)) > 8,
        "mentions": len(m.mentions) + len(m.role_mentions) > 4,
        "lines": text.count("\n") > 10,
        "headings": bool(re.search(r"^#{1,3} ", text, re.M)),
    }
    enabled = dict(rules, links=rules.get("links") or cfg["security"]["anti_link_enabled"])
    rule = next((k for k, hit in found.items() if hit and enabled.get(k)), None)
    if not rule:
        return False
    try:
        await m.delete()
        if rule == "invites":
            await m.author.timeout(datetime.timedelta(minutes=10), reason="AutoMod")
    except discord.HTTPException:
        pass
    await send_mod_log(m.guild, "🤖 AutoMod", f"{m.author.mention} | `{rule}` | {m.channel.mention}")
    return True

async def handle_trade(m) -> bool:
    cid, content = m.channel.id, m.content.strip()
    if content == "$تاكيد":
        parties = ticket_trade_parties.get(cid) or [m.author]
        trade_confirmations[cid] = {"members": parties, "confirmed": set()}
        await m.channel.send(
            f"{' '.join(u.mention for u in parties)}\n**تأكيد التريد:** اكتبوا ✅ موافق أو ❌ رفض")
        await m.delete()
        return True
    data = trade_confirmations.get(cid)
    if not data or m.author not in data["members"]:
        return False
    if content in ("موافق", "✅ موافق", "✅ 1"):
        data["confirmed"].add(m.author)
        await m.add_reaction("✅")
        if len(data["confirmed"]) >= len(data["members"]):
            del trade_confirmations[cid]
            await m.channel.send("✅ **تم تأكيد التريد**، يمكن للوسيط إكماله الآن.")
        return True
    if content in ("رفض", "❌ رفض"):
        del trade_confirmations[cid]
        await m.channel.send("❌ تم رفض التريد.")
        return True
    return False

TEAMS = {"1": ("كان معكم الوسيط", "وسيط"), "2": ("كان معكم من فريق الدعم الفني", "دعم"),
         "3": ("كان معكم من فريق الرسامين", "ألوان"), "4": ("كان معكم من فريق التطوير", "تطوير")}

async def send_signature(m, cfg):
    title, section = TEAMS[m.content.strip()]
    async for old in m.channel.history(limit=20):
        if old.author == bot.user and old.embeds and "تم استلام التذكره" in (old.embeds[0].description or ""):
            await old.delete()
    await m.delete()
    await m.channel.send(embed=discord.Embed(
        description=f"{SECTIONS[section]['emoji']} {title}: {m.author.mention}\n\n"
                    f"شكراً لتعاملكم معنا! اكتبوا تقييمكم في <#{cfg['vouches_channel_id']}> ❤️",
        color=SECTIONS[section]["color"]))

@bot.event
async def on_message(m):
    if m.author.bot or not m.guild:
        return
    cfg = get_config(m.guild.id)
    if await run_automod(m, cfg):
        return
    if m.channel.name.startswith("تكت-وسيط") and await handle_trade(m):
        return
    content, prefix = m.content.strip(), cfg["prefix"]
    if content in TEAMS and is_ticket(m.channel) and is_ticket_staff(m.author, m.channel):
        return await send_signature(m, cfg)
    await add_xp(m.author, 5)
    if str(m.channel.id) in cfg["auto_line"]["channels"] and cfg["auto_line"]["url"]:
        await m.channel.send(cfg["auto_line"]["url"])
    if content.startswith(prefix):
        name, _, rest = content[len(prefix):].strip().partition(" ")
        for command, aliases in cfg["custom_aliases"].items():
            if name.lower() in [a.strip().lower() for a in aliases.split(",") if a.strip()]:
                m.content = f"{prefix}{command} {rest}".strip()
                break
        return await bot.process_commands(m)
    for trigger, reply in cfg["auto_replies"].items():
        if trigger.strip().lower() == content.lower():
            return await m.channel.send(reply)

@bot.listen("on_raw_reaction_add")
@bot.listen("on_raw_reaction_remove")
async def reaction_roles(p):
    guild = bot.get_guild(p.guild_id or 0)
    member = guild and guild.get_member(p.user_id)
    if not member or member.bot:
        return
    for item in get_config(guild.id)["reaction_roles"]:
        if item["message"] == str(p.message_id) and item["emoji"] == str(p.emoji):
            role = guild.get_role(int(item["role"]))
            if role and role.is_assignable() and not role.permissions.administrator:
                action = member.add_roles if p.event_type == "REACTION_ADD" else member.remove_roles
                await action(role)
# ╔══════════════════════════════════════╗
# ║           7. الفويس المؤقت           ║
# ╚══════════════════════════════════════╝
active_temp_vcs = {}

class InputModal(Modal):
    """نافذة بخانة واحدة تنفذ أي دالة"""
    def __init__(self, title: str, label: str, action):
        super().__init__(title=title)
        self.action = action
        self.box = TextInput(label=label, max_length=200)
        self.add_item(self.box)

    async def on_submit(self, i: discord.Interaction):
        await self.action(i, self.box.value.strip())

@bot.listen("on_voice_state_update")
async def temp_voice(member, before, after):
    create_id = int(get_config(member.guild.id)["create_vc_id"] or 0)
    if after.channel and after.channel.id == create_id:
        channel = await member.guild.create_voice_channel(
            f"روم {member.display_name}", category=after.channel.category)
        await channel.set_permissions(member, connect=True, view_channel=True)
        active_temp_vcs[channel.id] = member.id
        await member.move_to(channel)
    old = before.channel
    if old and old.id in active_temp_vcs and not old.members:
        del active_temp_vcs[old.id]
        await old.delete()

async def owned_vc(i: discord.Interaction):
    vc = i.user.voice and i.user.voice.channel
    if vc and vc.id in active_temp_vcs and (
            active_temp_vcs[vc.id] == i.user.id or i.user.guild_permissions.manage_channels):
        return vc
    await i.response.send_message("❌ لازم تكون داخل رومك الخاص.", ephemeral=True)

class MemberPick(discord.ui.UserSelect):
    def __init__(self, action: str, vc):
        super().__init__(placeholder="اختر العضو...")
        self.action, self.vc = action, vc

    async def callback(self, i: discord.Interaction):
        vc, member = await owned_vc(i), self.values[0]
        if not vc:
            return
        if vc != self.vc or not isinstance(member, discord.Member) or member == i.user:
            return await i.response.send_message("❌ اختيار غير صالح.", ephemeral=True)
        inside = member.voice and member.voice.channel == vc
        if self.action in ("ban", "kick") and member.guild_permissions.manage_channels:
            return await i.response.send_message("❌ ما تقدر على الإدارة.", ephemeral=True)
        if self.action == "ban":
            await vc.set_permissions(member, connect=False)
            if inside:
                await member.move_to(None)
        elif self.action == "unban":
            await vc.set_permissions(member, overwrite=None)
        elif not inside:
            return await i.response.send_message("❌ العضو مو في رومك.", ephemeral=True)
        elif self.action == "kick":
            await member.move_to(None)
        else:
            active_temp_vcs[vc.id] = member.id
        await i.response.send_message("✅ تم.", ephemeral=True)

class VoiceButton(discord.ui.Button):
    def __init__(self, key: str, label: str, emoji: str, row: int):
        super().__init__(label=label, emoji=emoji, row=row, custom_id=f"v_{key}")
        self.key = key

    async def callback(self, i: discord.Interaction):
        vc = await owned_vc(i)
        if not vc:
            return
        everyone = i.guild.default_role
        toggles = {"lock": {"connect": False}, "unlock": {"connect": True},
                   "hide": {"view_channel": False}, "show": {"view_channel": True}}
        if self.key in toggles:
            overwrite = vc.overwrites_for(everyone)
            overwrite.update(**toggles[self.key])
            await vc.set_permissions(everyone, overwrite=overwrite)
            return await i.response.send_message("✅ تم.", ephemeral=True)
        if self.key in ("ban", "unban", "kick", "transfer"):
            view = View().add_item(MemberPick(self.key, vc))
            return await i.response.send_message("اختر العضو:", view=view, ephemeral=True)

        async def apply(x, value):
            if self.key == "rename":
                await vc.edit(name=value[:100])
            elif value.isdigit() and int(value) <= 99:
                await vc.edit(user_limit=int(value))
            else:
                return await x.response.send_message("❌ رقم من 0 إلى 99.", ephemeral=True)
            await x.response.send_message("✅ تم.", ephemeral=True)

        await i.response.send_modal(InputModal(self.label, "القيمة الجديدة", apply))

class VoiceControlView(View):
    def __init__(self):
        super().__init__(timeout=None)
        buttons = [
            ("lock", "قفل", "🔒"), ("unlock", "فتح", "🔓"), ("hide", "إخفاء", "🙈"), ("show", "إظهار", "👁️"),
            ("ban", "حظر", "🔴"), ("unban", "فك الحظر", "✅"), ("kick", "طرد", "👢"), ("transfer", "نقل الملكية", "👑"),
            ("rename", "تغيير الاسم", "✏️"), ("limit", "حد الأعضاء", "🔢"),
        ]
        for n, (key, label, emoji) in enumerate(buttons):
            self.add_item(VoiceButton(key, label, emoji, n // 4))

# ╔══════════════════════════════════════╗
# ║             8. البلاغات               ║
# ╚══════════════════════════════════════╝
DEFAULT_CONFIG.update({"report_cooldown": 5, "report_anonymous": False})
report_times = {}

class ReportView(View):
    def __init__(self):
        super().__init__(timeout=None)

    async def interaction_check(self, i):
        if i.user.guild_permissions.moderate_members:
            return True
        await i.response.send_message("❌ للمشرفين فقط.", ephemeral=True)
        return False

    async def finish(self, i, status):
        embed = i.message.embeds[0]
        embed.add_field(name="الحالة", value=f"{status}\nبواسطة {i.user.mention}", inline=False)
        await i.response.edit_message(embed=embed, view=None)

    @discord.ui.button(label="قبول", style=discord.ButtonStyle.success, custom_id="rp_ok")
    async def accept(self, i, _):
        await self.finish(i, "✅ مقبول")

    @discord.ui.button(label="رفض", style=discord.ButtonStyle.danger, custom_id="rp_no")
    async def reject(self, i, _):
        async def done(x, reason):
            await self.finish(x, f"❌ مرفوض: {reason}")
        await i.response.send_modal(InputModal("رفض البلاغ", "سبب الرفض", done))

    @discord.ui.button(label="تجاهل", custom_id="rp_skip")
    async def ignore(self, i, _):
        await self.finish(i, "➖ متجاهل")

@bot.tree.command(name="report", description="الإبلاغ عن عضو")
@discord.app_commands.guild_only()
async def report_cmd(i: discord.Interaction, member: discord.Member, reason: str):
    cfg = get_config(i.guild.id)
    channel = i.guild.get_channel(int(cfg["report_channel_id"] or 0))
    if not channel:
        return await i.response.send_message("⚠️ البلاغات غير مفعلة.", ephemeral=True)
    key = (i.guild.id, i.user.id)
    if time.time() - report_times.get(key, 0) < cfg["report_cooldown"] * 60:
        return await i.response.send_message("⏳ انتظر قبل بلاغ جديد.", ephemeral=True)
    report_times[key] = time.time()
    reporter = "مخفي" if cfg["report_anonymous"] else i.user.mention
    await channel.send(view=ReportView(), embed=discord.Embed(
        title="🚨 بلاغ جديد", color=discord.Color.red(),
        description=f"**المبلّغ:** {reporter}\n**على:** {member.mention}\n**السبب:** {reason[:1500]}"))
    await i.response.send_message("✅ وصل بلاغك.", ephemeral=True)
# ╔══════════════════════════════════════╗
# ║           9. أوامر الإشراف            ║
# ╚══════════════════════════════════════╝
def can_moderate(ctx, target) -> bool:
    owner = ctx.guild.owner_id
    return (target.id not in (ctx.author.id, owner)
            and (ctx.author.id == owner or target.top_role < ctx.author.top_role)
            and target.top_role < ctx.guild.me.top_role)

def can_give(ctx, role) -> bool:
    return role.is_assignable() and (ctx.author.id == ctx.guild.owner_id or role < ctx.author.top_role)

def parse_duration(text: str) -> int:
    match = re.fullmatch(r"(\d+)([smhd])", text.strip().lower())
    return int(match[1]) * {"s": 1, "m": 60, "h": 3600, "d": 86400}[match[2]] if match else 0

async def done(ctx, text: str):
    await ctx.send(f"✅ {text}")
    await send_mod_log(ctx.guild, f"🛠️ {ctx.command.name}", f"{ctx.author.mention}: {text}")

def mod_command(name: str, perm: str):
    def wrap(func):
        return bot.command(name=name)(commands.has_permissions(**{perm: True})(commands.guild_only()(func)))
    return wrap

async def check_target(ctx, member):
    if not can_moderate(ctx, member):
        raise commands.BadArgument("rank")

@mod_command("ban", "ban_members")
async def ban_cmd(ctx, member: discord.Member, *, reason="بدون سبب"):
    await check_target(ctx, member)
    await member.ban(reason=reason)
    await done(ctx, f"تم حظر {member.mention} | {reason}")

@mod_command("unban", "ban_members")
async def unban_cmd(ctx, user_id: int):
    await ctx.guild.unban(discord.Object(id=user_id))
    await done(ctx, f"تم فك الحظر عن `{user_id}`")

@mod_command("kick", "kick_members")
async def kick_cmd(ctx, member: discord.Member, *, reason="بدون سبب"):
    await check_target(ctx, member)
    await member.kick(reason=reason)
    await done(ctx, f"تم طرد {member.mention} | {reason}")

@mod_command("timeout", "moderate_members")
async def timeout_cmd(ctx, member: discord.Member, duration: str, *, reason="بدون سبب"):
    await check_target(ctx, member)
    seconds = parse_duration(duration)
    if not 0 < seconds <= 28 * 86400:
        return await ctx.send("⚠️ مدة صحيحة مثل `10m` أو `2h`.")
    await member.timeout(datetime.timedelta(seconds=seconds), reason=reason)
    await done(ctx, f"تايم أوت {member.mention} لمدة {duration}")

@mod_command("untimeout", "moderate_members")
async def untimeout_cmd(ctx, member: discord.Member):
    await member.timeout(None)
    await done(ctx, f"تم فك التايم عن {member.mention}")

def add_warning(guild_id, member_id, mod, reason):
    if db is not None:
        db.user_warnings.update_one({"_id": f"{guild_id}_{member_id}"}, {"$push": {"list": {
            "reason": reason, "mod": str(mod), "time": int(time.time())}}}, upsert=True)

@mod_command("warn", "manage_messages")
async def warn_cmd(ctx, member: discord.Member, *, reason="غير محدد"):
    add_warning(ctx.guild.id, member.id, ctx.author, reason)
    await done(ctx, f"تم تحذير {member.mention}: {reason}")

@mod_command("warnings", "manage_messages")
async def warnings_cmd(ctx, member: discord.Member):
    doc = db.user_warnings.find_one({"_id": f"{ctx.guild.id}_{member.id}"}) if db is not None else None
    lines = [f"`{n}` {w['reason']} — {w['mod']}" for n, w in enumerate((doc or {}).get("list", []), 1)]
    await ctx.send(embed=discord.Embed(title=f"تحذيرات {member.display_name}",
                                       description="\n".join(lines[-15:]) or "لا توجد"))

@mod_command("clearwarnings", "administrator")
async def clearwarnings_cmd(ctx, member: discord.Member):
    if db is not None:
        db.user_warnings.delete_one({"_id": f"{ctx.guild.id}_{member.id}"})
    await done(ctx, f"تم مسح تحذيرات {member.mention}")

@mod_command("clear", "manage_messages")
async def clear_cmd(ctx, amount: int):
    deleted = await ctx.channel.purge(limit=max(1, min(amount, 100)) + 1)
    await ctx.send(f"🧹 انمسحت {len(deleted) - 1} رسالة", delete_after=3)

async def set_send(channel, value):
    everyone = channel.guild.default_role
    overwrite = channel.overwrites_for(everyone)
    overwrite.send_messages = value
    await channel.set_permissions(everyone, overwrite=overwrite)

@mod_command("lock", "manage_channels")
async def lock_cmd(ctx, channel: discord.TextChannel = None):
    await set_send(channel or ctx.channel, False)
    await done(ctx, "تم القفل 🔒")

@mod_command("unlock", "manage_channels")
async def unlock_cmd(ctx, channel: discord.TextChannel = None):
    await set_send(channel or ctx.channel, None)
    await done(ctx, "تم الفتح 🔓")

@mod_command("slowmode", "manage_channels")
async def slowmode_cmd(ctx, seconds: int):
    await ctx.channel.edit(slowmode_delay=max(0, min(seconds, 21600)))
    await done(ctx, f"الوضع البطيء: {seconds} ثانية")

@mod_command("role", "manage_roles")
async def role_cmd(ctx, member: discord.Member, *, role: discord.Role):
    if not can_give(ctx, role):
        return await ctx.send("❌ الرتبة أعلى منك أو من البوت.")
    await (member.remove_roles if role in member.roles else member.add_roles)(role)
    await done(ctx, f"تم تحديث رتبة {role.name} لـ {member.mention}")

@mod_command("rar", "administrator")
async def rar_cmd(ctx, member: discord.Member):
    await check_target(ctx, member)
    await member.remove_roles(*[r for r in member.roles if r.is_assignable()])
    await done(ctx, f"تم سحب رتب {member.mention}")

@mod_command("nick", "manage_nicknames")
async def nick_cmd(ctx, member: discord.Member, *, nickname=None):
    await check_target(ctx, member)
    await member.edit(nick=nickname)
    await done(ctx, f"تم تحديث اسم {member.mention}")

@mod_command("vkick", "move_members")
async def vkick_cmd(ctx, member: discord.Member):
    await check_target(ctx, member)
    await member.move_to(None)
    await done(ctx, f"تم طرد {member.mention} من الفويس")

@mod_command("move", "move_members")
async def move_cmd(ctx, member: discord.Member, *, channel: discord.VoiceChannel):
    await member.move_to(channel)
    await done(ctx, f"تم نقل {member.mention} إلى {channel.name}")

@mod_command("moveme", "move_members")
async def moveme_cmd(ctx, *, channel: discord.VoiceChannel):
    await ctx.author.move_to(channel)

@mod_command("vmute", "mute_members")
async def vmute_cmd(ctx, member: discord.Member):
    await check_target(ctx, member)
    await member.edit(mute=True)
    await done(ctx, f"إسكات صوتي لـ {member.mention}")

@mod_command("vunmute", "mute_members")
async def vunmute_cmd(ctx, member: discord.Member):
    await member.edit(mute=False)
    await done(ctx, f"فك الإسكات الصوتي عن {member.mention}")

async def punishment_role(guild, name: str, **perms):
    role = discord.utils.get(guild.roles, name=name)
    if not role:
        role = await guild.create_role(name=name)
        for channel in guild.channels:
            await channel.set_permissions(role, **perms)
    return role

@mod_command("mute", "manage_roles")
async def mute_cmd(ctx, member: discord.Member):
    await check_target(ctx, member)
    await member.add_roles(await punishment_role(ctx.guild, "Muted", send_messages=False))
    await done(ctx, f"إسكات كتابي لـ {member.mention}")

@mod_command("unmute", "manage_roles")
async def unmute_cmd(ctx, member: discord.Member):
    role = discord.utils.get(ctx.guild.roles, name="Muted")
    if role:
        await member.remove_roles(role)
    await done(ctx, f"فك الإسكات عن {member.mention}")

@mod_command("prison", "manage_roles")
async def prison_cmd(ctx, member: discord.Member):
    await check_target(ctx, member)
    await member.add_roles(await punishment_role(ctx.guild, "Prison", view_channel=False))
    await done(ctx, f"تم سجن {member.mention}")

@mod_command("unprison", "manage_roles")
async def unprison_cmd(ctx, member: discord.Member):
    role = discord.utils.get(ctx.guild.roles, name="Prison")
    if role:
        await member.remove_roles(role)
    await done(ctx, f"تم فك سجن {member.mention}")

@mod_command("say", "manage_messages")
async def say_cmd(ctx, *, text: str):
    await ctx.message.delete()
    await ctx.send(text, allowed_mentions=discord.AllowedMentions(everyone=False, roles=False))

@mod_command("embed", "manage_messages")
async def embed_cmd(ctx, *, text: str):
    await ctx.message.delete()
    await ctx.send(embed=discord.Embed(description=text, color=discord.Color.blurple()))

@bot.command(name="rank")
@commands.guild_only()
async def rank_cmd(ctx, member: discord.Member = None):
    member = member or ctx.author
    data = get_level(ctx.guild.id, member.id)
    await ctx.send(f"📊 **{member.display_name}** — المستوى `{data['level']}` | XP `{data['xp']}/100`")

@mod_command("voice", "administrator")
async def voice_cmd(ctx):
    await ctx.send(view=VoiceControlView(), embed=discord.Embed(
        title="رومات صوتية مؤقتة", color=discord.Color.dark_purple(),
        description="ادخل روم الإنشاء ثم تحكم برومك من الأزرار."))

# ╔══════════════════════════════════════╗
# ║            10. القيف أواي            ║
# ╚══════════════════════════════════════╝
giveaways = {}

def save_giveaway(gw):
    giveaways[gw["_id"]] = gw
    if db is not None:
        db.giveaways.replace_one({"_id": gw["_id"]}, gw, upsert=True)

class GiveawayView(View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="دخول السحب", emoji="🎉", style=discord.ButtonStyle.success, custom_id="t31_gw_join")
    async def join(self, i, _):
        gw = giveaways.get(i.message.id)
        if not gw or gw["ended"]:
            return await i.response.send_message("⌛ انتهى السحب.", ephemeral=True)
        if gw["role"] and not any(r.id == gw["role"] for r in i.user.roles):
            return await i.response.send_message(f"❌ يتطلب رتبة <@&{gw['role']}>", ephemeral=True)
        left = i.user.id in gw["entries"]
        (gw["entries"].remove if left else gw["entries"].append)(i.user.id)
        save_giveaway(gw)
        await i.response.send_message("❎ ألغيت مشاركتك." if left else "✅ تم تسجيلك.", ephemeral=True)

async def start_giveaway(channel, seconds, winners, prize, role_id=0):
    end = int(time.time()) + seconds
    text = f"**الجائزة:** {prize}\n**الفائزين:** {winners}\n**ينتهي:** <t:{end}:R>"
    if role_id:
        text += f"\n**الرتبة المطلوبة:** <@&{role_id}>"
    msg = await channel.send(view=GiveawayView(), embed=discord.Embed(
        title="🎁 قيف أواي", description=text, color=discord.Color.gold()))
    save_giveaway({"_id": msg.id, "channel": channel.id, "end": end, "winners": winners,
                   "prize": prize, "role": role_id, "entries": [], "ended": False})

async def finish_giveaway(gw, reroll=False):
    channel = bot.get_channel(gw["channel"])
    gw["ended"] = True
    save_giveaway(gw)
    if not channel:
        return
    count = 1 if reroll else min(gw["winners"], len(gw["entries"]))
    chosen = random.sample(gw["entries"], count) if gw["entries"] else []
    names = " ".join(f"<@{u}>" for u in chosen) or "لا يوجد مشاركين"
    await channel.send(f"🎊 **{gw['prize']}** | الفائز: {names}")

@mod_command("giveaway", "manage_guild")
async def giveaway_cmd(ctx, duration: str, winners: int, *, prize: str):
    seconds = parse_duration(duration)
    if seconds < 5 or winners < 1:
        return await ctx.send("⚠️ مثال: `!giveaway 10m 1 نيترو`")
    match = re.match(r"<@&(\d+)>\s+(.+)", prize)
    await start_giveaway(ctx.channel, seconds, winners,
                         match[2] if match else prize, int(match[1]) if match else 0)

@mod_command("gend", "manage_guild")
async def gend_cmd(ctx, message_id: int):
    gw = giveaways.get(message_id)
    if gw and not gw["ended"]:
        await finish_giveaway(gw)

@mod_command("reroll", "manage_guild")
async def reroll_cmd(ctx, message_id: int):
    if message_id in giveaways:
        await finish_giveaway(giveaways[message_id], reroll=True)
# ╔══════════════════════════════════════╗
# ║            11. أوامر السلاش          ║
# ╚══════════════════════════════════════╝
from typing import Literal
ac = discord.app_commands

def slash(name, desc, perm=None):
    def wrap(func):
        if perm:
            func = ac.default_permissions(**{perm: True})(ac.checks.has_permissions(**{perm: True})(func))
        return bot.tree.command(name=name, description=desc)(ac.guild_only()(func))
    return wrap

async def say(i, text, private=False):
    await i.response.send_message(text, ephemeral=private)

async def blocked(i, member) -> bool:
    top = i.user.id == i.guild.owner_id
    if (member.id in (i.user.id, i.guild.owner_id) or member.top_role >= i.guild.me.top_role
            or (not top and member.top_role >= i.user.top_role)):
        await say(i, "❌ ما تقدر على هذا العضو.", True)
        return True
    return False

async def staff_ticket(i) -> bool:
    if is_ticket(i.channel) and is_ticket_staff(i.user, i.channel):
        return True
    await say(i, "❌ الأمر لفريق التذاكر داخل التكت فقط.", True)
    return False

# ---------- التذاكر ----------
@slash("ticket", "إنشاء بنل التكتات", "administrator")
async def s_ticket(i: discord.Interaction, image_url: str = None):
    panel = get_config(i.guild.id)["panel"]
    try:
        color = int(panel["color"].lstrip("#"), 16)
    except ValueError:
        color = 0x6A0DAD
    embed = discord.Embed(title=panel["title"], description=panel["description"], color=color)
    if image_url:
        embed.set_image(url=image_url)
    await i.channel.send(embed=embed, view=MainTicketView())
    await say(i, "✅ تم إنشاء البنل.", True)

@slash("add", "إضافة عضو للتكت")
async def s_add(i: discord.Interaction, member: discord.Member):
    if await staff_ticket(i):
        await i.channel.set_permissions(member, overwrite=FULL_ACCESS)
        await say(i, f"✅ تمت إضافة {member.mention}")

@slash("remove", "إزالة عضو من التكت")
async def s_remove(i: discord.Interaction, member: discord.Member):
    if await staff_ticket(i):
        await i.channel.set_permissions(member, overwrite=None)
        await say(i, f"🚫 تمت إزالة {member.mention}")

@slash("rename", "تغيير اسم التكت")
async def s_rename(i: discord.Interaction, new_name: str):
    if await staff_ticket(i):
        await i.channel.edit(name=new_name[:100])
        await say(i, "✏️ تم تغيير الاسم.")

@slash("close", "إغلاق التكت")
async def s_close(i: discord.Interaction):
    if await staff_ticket(i):
        await say(i, "🛑 جاري الإغلاق...")
        await close_ticket_channel(i.channel, i.user)

# ---------- الإدارة ----------
@slash("lock", "قفل الروم", "manage_channels")
async def s_lock(i: discord.Interaction):
    await set_send(i.channel, False)
    await say(i, "🔒 تم القفل.")

@slash("unlock", "فتح الروم", "manage_channels")
async def s_unlock(i: discord.Interaction):
    await set_send(i.channel, None)
    await say(i, "🔓 تم الفتح.")

@slash("warn", "تحذير عضو", "manage_messages")
async def s_warn(i: discord.Interaction, member: discord.Member, reason: str = "غير محدد"):
    add_warning(i.guild.id, member.id, i.user, reason)
    await say(i, f"⚠️ تم تحذير {member.mention}: {reason}")

@slash("prison", "سجن عضو", "manage_roles")
async def s_prison(i: discord.Interaction, member: discord.Member):
    if not await blocked(i, member):
        await i.response.defer()
        await member.add_roles(await punishment_role(i.guild, "Prison", view_channel=False))
        await i.followup.send(f"🔒 تم سجن {member.mention}")

@slash("unprison", "فك السجن", "manage_roles")
async def s_unprison(i: discord.Interaction, member: discord.Member):
    role = discord.utils.get(i.guild.roles, name="Prison")
    if role:
        await member.remove_roles(role)
    await say(i, f"🔓 تم فك سجن {member.mention}")

@slash("ban", "حظر عضو", "ban_members")
async def s_ban(i: discord.Interaction, member: discord.Member, reason: str = "بدون سبب"):
    if not await blocked(i, member):
        await member.ban(reason=reason)
        await say(i, f"🔨 تم حظر {member.mention}")

@slash("kick", "طرد عضو", "kick_members")
async def s_kick(i: discord.Interaction, member: discord.Member, reason: str = "بدون سبب"):
    if not await blocked(i, member):
        await member.kick(reason=reason)
        await say(i, f"👢 تم طرد {member.mention}")

@slash("timeout", "تايم أوت (0 لفكه)", "moderate_members")
async def s_timeout(i: discord.Interaction, member: discord.Member, minutes: ac.Range[int, 0, 40320]):
    if not await blocked(i, member):
        await member.timeout(datetime.timedelta(minutes=minutes) if minutes else None)
        await say(i, f"⏳ تم تحديث التايم لـ {member.mention}")

@slash("clear", "مسح رسائل", "manage_messages")
async def s_clear(i: discord.Interaction, amount: ac.Range[int, 1, 100]):
    await i.response.defer(ephemeral=True)
    deleted = await i.channel.purge(limit=amount)
    await i.followup.send(f"🧹 انمسحت {len(deleted)} رسالة")

# ---------- القيف أواي ----------
@slash("giveaway", "بدء قيف أواي (المدة: 10m, 2h, 1d)", "manage_guild")
async def s_giveaway(i: discord.Interaction, duration: str, winners: ac.Range[int, 1, 20],
                     prize: str, role: discord.Role = None):
    seconds = parse_duration(duration)
    if seconds < 5:
        return await say(i, "⚠️ مدة غير صحيحة.", True)
    await say(i, "✅ بدأ السحب.", True)
    await start_giveaway(i.channel, seconds, winners, prize, role.id if role else 0)

# ---------- إضافات ----------
@slash("userinfo", "معلومات عضو")
async def s_user(i: discord.Interaction, member: discord.Member = None):
    m = member or i.user
    e = discord.Embed(title=m.display_name, color=m.color,
                      description=f"انضم: <t:{int(m.joined_at.timestamp())}:R>\nالحساب: <t:{int(m.created_at.timestamp())}:R>")
    e.set_thumbnail(url=m.display_avatar.url)
    await i.response.send_message(embed=e)

@slash("server", "معلومات السيرفر")
async def s_server(i: discord.Interaction):
    g = i.guild
    await say(i, f"**{g.name}**\nالأعضاء: {g.member_count} | الرومات: {len(g.channels)} | الرتب: {len(g.roles)}")

@slash("poll", "تصويت سريع")
async def s_poll(i: discord.Interaction, question: str):
    await say(i, f"📊 {discord.utils.escape_mentions(question)}")
    msg = await i.original_response()
    for emoji in ("👍", "👎"):
        await msg.add_reaction(emoji)

# ╔══════════════════════════════════════╗
# ║              12. الألعاب              ║
# ╚══════════════════════════════════════╝
class XOButton(discord.ui.Button):
    def __init__(self, n):
        super().__init__(label="‎-", row=n // 3)
        self.n = n

    async def callback(self, i):
        v = self.view
        if i.user != v.players[v.turn]:
            return await say(i, "❌ مو دورك.", True)
        mark = "XO"[v.turn]
        v.board[self.n], self.label, self.disabled = mark, mark, True
        lines = ((0,1,2), (3,4,5), (6,7,8), (0,3,6), (1,4,7), (2,5,8), (0,4,8), (2,4,6))
        won = any(all(v.board[x] == mark for x in line) for line in lines)
        if won or all(v.board):
            v.stop()
            for child in v.children:
                child.disabled = True
            text = f"🏆 فاز {i.user.mention}" if won else "🤝 تعادل"
        else:
            v.turn = 1 - v.turn
            text = f"دور {v.players[v.turn].mention}"
        await i.response.edit_message(content=text, view=v)

@slash("xo", "لعبة إكس أو")
async def s_xo(i: discord.Interaction, opponent: discord.Member):
    if opponent.bot or opponent == i.user:
        return await say(i, "❌ اختر لاعب ثاني.", True)
    view = View(timeout=300)
    view.players, view.turn, view.board = [i.user, opponent], 0, [None] * 9
    for n in range(9):
        view.add_item(XOButton(n))
    await i.response.send_message(f"دور {i.user.mention} ضد {opponent.mention}", view=view)

@slash("roulette", "روليت: آخر واحد يفوز")
async def s_roulette(i: discord.Interaction):
    players = {i.user.mention}
    button = discord.ui.Button(label="دخول", emoji="🎯")

    async def join(x):
        players.add(x.user.mention)
        await say(x, "✅ دخلت.", True)

    button.callback = join
    view = View().add_item(button)
    await i.response.send_message("🎯 الروليت تبدأ بعد 20 ثانية", view=view)
    await asyncio.sleep(20)
    view.stop()
    await i.edit_original_response(view=None)
    alive = list(players)
    if len(alive) < 2:
        return await i.followup.send("ما دخل أحد غيرك.")
    while len(alive) > 1:
        out = alive.pop(random.randrange(len(alive)))
        await i.channel.send(f"💥 طلع {out}")
        await asyncio.sleep(2)
    await i.channel.send(f"🏆 الفائز {alive[0]}")

@slash("rps", "حجر ورقة مقص")
async def s_rps(i: discord.Interaction, choice: Literal["حجر", "ورقة", "مقص"]):
    items = ["حجر", "ورقة", "مقص"]
    mine = random.choice(items)
    result = ["🤝 تعادل", "🏆 فزت", "😅 خسرت"][(items.index(choice) - items.index(mine)) % 3]
    await say(i, f"أنا اخترت **{mine}** — {result}")

@slash("hide", "الغميضة: دور علي في 3 محاولات")
async def s_hide(i: discord.Interaction):
    spot, tries = random.randrange(9), [3]
    view = View(timeout=60)
    for n in range(9):
        button = discord.ui.Button(emoji="📦", row=n // 3)

        async def pick(x, n=n, b=button):
            if x.user != i.user:
                return await say(x, "❌ مو لعبتك.", True)
            tries[0] -= 1
            b.disabled = True
            text = "🏆 لقيتني!" if n == spot else f"باقي {tries[0]} محاولات"
            if n == spot or not tries[0]:
                view.stop()
                for child in view.children:
                    child.disabled = True
                if n != spot:
                    text = f"😎 ما لقيتني، كنت في الصندوق {spot + 1}"
            await x.response.edit_message(content=text, view=view)

        button.callback = pick
        view.add_item(button)
    await i.response.send_message("وين أنا مخبى؟", view=view)

@slash("dice", "رمي النرد")
async def s_dice(i: discord.Interaction):
    await say(i, f"🎲 طلع لك {random.randint(1, 6)}")

# ╔══════════════════════════════════════╗
# ║       13. التعطيل والأخطاء والتشغيل   ║
# ╚══════════════════════════════════════╝
@bot.check
async def prefix_enabled(ctx):
    return not ctx.guild or ctx.command.name not in get_config(ctx.guild.id)["disabled_commands"]

async def slash_enabled(i):
    if i.guild and i.command and i.command.name in get_config(i.guild.id)["disabled_commands"]:
        await say(i, "⛔ الأمر معطل.", True)
        return False
    return True

bot.tree.interaction_check = slash_enabled

@bot.tree.error
async def slash_error(i, error):
    if isinstance(error, ac.MissingPermissions):
        text = "❌ ما عندك صلاحية."
    elif isinstance(error, ac.CheckFailure):
        return
    else:
        print(f"Slash error: {error}")
        text = "⚠️ صار خطأ، تأكد من صلاحيات البوت."
    send = i.followup.send if i.response.is_done() else i.response.send_message
    await send(text, ephemeral=True)

@bot.event
async def on_command_error(ctx, error):
    error = getattr(error, "original", error)
    if isinstance(error, (commands.CommandNotFound, commands.CheckFailure)):
        if isinstance(error, commands.MissingPermissions):
            await ctx.send("❌ ما عندك صلاحية.")
    elif isinstance(error, commands.UserInputError):
        await ctx.send("⚠️ تأكد من كتابة الأمر، أو إن العضو مو أعلى منك.")
    else:
        print(f"Command error: {error}")

async def giveaway_loop():
    while True:
        for gw in list(giveaways.values()):
            if not gw["ended"] and gw["end"] <= time.time():
                try:
                    await finish_giveaway(gw)
                except discord.HTTPException as e:
                    print(e)
        await asyncio.sleep(5)

@bot.event
async def setup_hook():
    if db is not None:
        for gw in db.giveaways.find():
            giveaways[gw["_id"]] = gw
    for view in (MainTicketView(), TicketControlView(), VoiceControlView(), ReportView(), GiveawayView()):
        bot.add_view(view)
    bot.loop.create_task(giveaway_loop())
    await bot.tree.sync()

@bot.event
async def on_ready():
    print(f"Logged in as {bot.user} - Ready!")
# ╔══════════════════════════════════════╗
# ║       14. نصوص التكت من الداشبورد    ║
# ╚══════════════════════════════════════╝
from functools import reduce

DEFAULT_CONFIG["ticket_text"] = {
    k: {"title": v["title"], "emoji": v["emoji"], "questions": [q[0] for q in QUESTIONS[k]]}
    for k, v in SECTIONS.items()}

def load_ticket_text(guild_id):
    for key, data in get_config(guild_id)["ticket_text"].items():
        SECTIONS[key].update(title=data["title"][:45] or key, emoji=data["emoji"] or "🎫")
        old, new = QUESTIONS[key], data["questions"][:5]
        if new and (key != "وسيط" or len(new) >= 3):
            QUESTIONS[key] = [(q[:45], old[n][1] if n < len(old) else True,
                               old[n][2] if n < len(old) else False) for n, q in enumerate(new)]

async def panel_check(self, i):
    load_ticket_text(i.guild.id)
    return True

MainTicketView.interaction_check = panel_check

async def tree_check(i):
    if i.guild:
        load_ticket_text(i.guild.id)
    return await slash_enabled(i)

bot.tree.interaction_check = tree_check

# ╔══════════════════════════════════════╗
# ║             15. الداشبورد            ║
# ╚══════════════════════════════════════╝
app = Flask(__name__)
app.secret_key = SECRET_KEY
app.config.update(SESSION_COOKIE_SAMESITE="Lax", SESSION_COOKIE_SECURE=True)

def tabs():
    rules = {"badwords": "الكلمات السيئة", "invites": "روابط السيرفرات", "links": "الروابط",
             "repeat": "التكرار", "spam": "السبام", "emojis": "كثرة الإيموجي",
             "mentions": "كثرة المنشن", "lines": "كثرة الأسطر", "headings": "العناوين"}
    ticket = [("panel.title", "عنوان البنل", "text"), ("panel.description", "وصف البنل", "text"),
              ("panel.color", "لون البنل (Hex)", "text")]
    for k in SECTIONS:
        ticket += [(f"ticket_text.{k}.title", f"اسم قسم {k}", "text"),
                   (f"ticket_text.{k}.emoji", f"إيموجي {k}", "text"),
                   (f"ticket_text.{k}.questions", f"أسئلة {k} (سؤال بكل سطر)", "lines"),
                   (f"role_ids.{k}", f"رتبة {k}", "role"),
                   (f"category_ids.{k}", f"كاتيجوري {k}", "category")]
    return {
        "التذاكر": ticket + [(f"map_colors.{m}", f"ألوان {m} (اسم | إيموجي)", "colors")
                             for m in DEFAULT_CONFIG["map_colors"]],
        "عام": [("prefix", "البادئة", "text"), ("mod_log_channel_id", "روم السجل", "channel"),
                ("vouches_channel_id", "روم التقييمات", "channel"),
                ("create_vc_id", "روم إنشاء الفويس", "voice"),
                ("disabled_commands", "الأوامر والألعاب المعطلة", "commands")]
               + [(f"custom_aliases.{c}", f"اختصارات {c}", "text") for c in DEFAULT_CONFIG["custom_aliases"]],
        "الترحيب والمستويات": [
            ("welcome.enabled", "تفعيل الترحيب", "bool"), ("welcome.channel_id", "روم الترحيب", "channel"),
            ("welcome.auto_role_id", "الرتبة التلقائية", "role"), ("welcome.message", "رسالة الترحيب", "text"),
            ("levels_enabled", "تفعيل المستويات", "bool"), ("level_channel_id", "روم المستويات", "channel"),
            ("level_roles", "رتب المستويات (المستوى = آيدي الرتبة)", "rolemap")],
        "الحماية": [(f"automod.{k}", n, "bool") for k, n in rules.items()] + [
            ("automod.words", "الكلمات الممنوعة", "lines"), ("automod.ignored", "رومات مستثناة", "channels"),
            ("security.anti_nuke_enabled", "Anti-Nuke", "bool"),
            ("security.anti_nuke_action", "الإجراء", "action"),
            ("security.channel_limit", "حد الرومات", "num"), ("security.role_limit", "حد الرتب", "num"),
            ("security.ban_limit", "حد الحظر", "num"), ("security.window_seconds", "خلال كم ثانية", "num"),
            ("security.anti_raid_enabled", "Anti-Raid", "bool"), ("security.join_limit", "حد الدخول", "num"),
            ("security.anti_link_enabled", "منع الروابط", "bool"),
            ("security.whitelist_ids", "القائمة البيضاء (آيدي بكل سطر)", "lines")],
        "أدوات": [
            ("report_channel_id", "روم البلاغات", "channel"), ("report_cooldown", "انتظار البلاغ (دقائق)", "num"),
            ("report_anonymous", "إخفاء المبلّغ", "bool"), ("auto_line.url", "رابط صورة الخط", "text"),
            ("auto_line.channels", "رومات الخط التلقائي", "channels"),
            ("auto_replies", "الردود التلقائية (الكلمة = الرد)", "pairs")],
    }

def to_text(value, kind):
    if kind == "lines":
        return "\n".join(map(str, value or []))
    if kind in ("pairs", "rolemap"):
        return "\n".join(f"{k} = {v}" for k, v in (value or {}).items())
    if kind == "colors":
        return "\n".join(f"{c['label']} | {c.get('emoji') or ''}" for c in value or [])
    return value

def parse(form, path, kind):
    raw = form.get(path, "").strip()
    lines = [x.strip() for x in raw.splitlines() if x.strip()]
    if kind == "bool":
        return path in form
    if kind in ("channels", "commands"):
        return form.getlist(path)
    if kind in ("num", "channel", "role", "category", "voice"):
        return int(raw) if raw.isdigit() else 0
    if kind == "lines":
        return lines
    if kind in ("pairs", "rolemap"):
        pairs = {k.strip(): v.strip() for k, v in (x.split("=", 1) for x in lines if "=" in x)}
        return {k: int(v) for k, v in pairs.items() if v.isdigit()} if kind == "rolemap" else pairs
    if kind == "colors":
        parts = [x.split("|") + [""] for x in lines]
        return [_color(p[0].strip(), p[1].strip()) for p in parts]
    return raw

STYLE = """<meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1"><style>
*{box-sizing:border-box}body{margin:0 auto;max-width:760px;padding:16px 16px 100px;background:#0d0a17;color:#eee;font-family:system-ui}
h1{color:#c9a6ff}a,.b{display:block;padding:12px;margin:6px 0;border:0;border-radius:12px;background:#6A0DAD;color:#fff;text-decoration:none;text-align:center;font-size:15px;width:100%}
nav{display:flex;gap:6px;overflow-x:auto;position:sticky;top:0;background:#0d0a17;padding:8px 0}nav button{white-space:nowrap;width:auto}
.c{background:#181328;border:1px solid #2c2347;border-radius:14px;padding:12px;margin:10px 0}
input,select,textarea{width:100%;margin-top:6px;padding:10px;border-radius:9px;border:1px solid #3a2f5c;background:#0d0a17;color:#fff;font-size:15px}
input[type=checkbox]{width:22px;height:22px;accent-color:#9b4dff;float:left;margin:0}
.save{position:fixed;bottom:10px;left:16px;right:16px;width:auto;background:#159a63}</style>"""

PAGE = STYLE + """<html lang="ar" dir="rtl"><a href="/dashboard">السيرفرات</a><h1>{{name}}</h1>
{% if msg %}<div class="c">{{msg}}</div>{% endif %}<nav>
{% for t in data %}<button type="button" class="b" onclick="show({{loop.index0}})">{{t}}</button>{% endfor %}</nav>
<form method="post"><input type="hidden" name="csrf" value="{{csrf}}">
<button class="b save" name="action" value="save">💾 حفظ التعديلات</button>
{% for t, fields in data.items() %}<section>
{% for path, label, kind, value in fields %}<div class="c"><label>{{label}}
{% if kind == 'bool' %}<input type="checkbox" name="{{path}}" {{'checked' if value}}>
{% elif kind in opts %}<select name="{{path}}" {{'multiple' if kind in ('channels','commands')}}>
{% if kind not in ('channels','commands','action') %}<option value="0">بدون</option>{% endif %}
{% for v, n in opts[kind] %}<option value="{{v}}" {{'selected' if (v in value if kind in ('channels','commands') else v == value|string)}}>{{n}}</option>{% endfor %}</select>
{% elif kind in ('lines','pairs','rolemap','colors') %}<textarea name="{{path}}" rows="4">{{value}}</textarea>
{% else %}<input name="{{path}}" value="{{value}}">{% endif %}</label></div>{% endfor %}
{% if loop.last %}<div class="c"><h3>رياكشن رولز</h3>
{% for r in rr %}<button class="b" name="action" value="del:{{loop.index0}}">حذف {{r.emoji}} - {{r.message}}</button>{% endfor %}
الروم (يستخدم أيضاً لإرسال البنل والقيف)<select name="ch">{% for v, n in opts.channel %}<option value="{{v}}">{{n}}</option>{% endfor %}</select>
<input name="mid" placeholder="آيدي الرسالة"><input name="emoji" placeholder="الإيموجي">
<select name="role">{% for v, n in opts.role %}<option value="{{v}}">{{n}}</option>{% endfor %}</select>
<button class="b" name="action" value="rr">إضافة رياكشن رول</button></div>
<div class="c"><h3>إرسال وقيف أواي</h3><button class="b" name="action" value="panel">إرسال بنل التكت</button>
<button class="b" name="action" value="voice">إرسال بنل الفويس</button>
<input name="dur" placeholder="المدة 10m"><input name="win" placeholder="عدد الفائزين"><input name="prize" placeholder="الجائزة">
<button class="b" name="action" value="gw">بدء القيف أواي</button>
{% for g in gws %}<button class="b" name="action" value="end:{{g._id}}">إنهاء: {{g.prize}}</button>{% endfor %}</div>{% endif %}
</section>{% endfor %}</form>
<script>const s=document.querySelectorAll('section');
function show(n){s.forEach((x,i)=>x.hidden=i!=n);sessionStorage.tab=n}show(+sessionStorage.tab||0)</script>"""

def my_guilds():
    token = session.get("token")
    if not token:
        return []
    res = requests.get("https://discord.com/api/users/@me/guilds",
                       headers={"Authorization": f"Bearer {token}"}, timeout=10)
    if res.status_code != 200:
        return []
    return [g for g in map(lambda x: bot.get_guild(int(x["id"])) if int(x["permissions"]) & 0x28 else None,
                           res.json()) if g]

@app.route("/")
def home():
    if "token" in session:
        return redirect("/dashboard")
    return STYLE + '<h1 dir="rtl">⚡ لوحة تحكم T31</h1><a href="/login">دخول عبر Discord</a>'

@app.route("/login")
def login():
    session["state"] = os.urandom(16).hex()
    return redirect("https://discord.com/oauth2/authorize?" + urlencode({
        "client_id": CLIENT_ID, "redirect_uri": REDIRECT_URI, "response_type": "code",
        "scope": "identify guilds", "state": session["state"]}))

@app.route("/callback")
def callback():
    if request.args.get("state") != session.pop("state", None):
        abort(400)
    res = requests.post("https://discord.com/api/oauth2/token", timeout=10, data={
        "client_id": CLIENT_ID, "client_secret": CLIENT_SECRET, "grant_type": "authorization_code",
        "code": request.args.get("code"), "redirect_uri": REDIRECT_URI})
    if res.status_code != 200:
        return "فشل تسجيل الدخول", 400
    session.update(token=res.json()["access_token"], csrf=os.urandom(16).hex())
    return redirect("/dashboard")

@app.route("/dashboard")
def dashboard():
    guilds = my_guilds()
    if not guilds:
        session.clear()
        return redirect("/")
    return render_template_string(
        STYLE + '<h1 dir="rtl">اختر السيرفر</h1>{% for g in guilds %}<a href="/guild/{{g.id}}">{{g.name}}</a>{% endfor %}',
        guilds=guilds)

async def dashboard_action(guild, action, form):
    load_ticket_text(guild.id)
    cfg = get_config(guild.id)
    channel = guild.get_channel(int(form.get("ch") or 0))
    if action == "rr":
        msg = await channel.fetch_message(int(form["mid"]))
        await msg.add_reaction(form["emoji"].strip())
        save_config(guild.id, {"reaction_roles": cfg["reaction_roles"] + [
            {"message": str(msg.id), "emoji": form["emoji"].strip(), "role": form["role"]}]})
    elif action.startswith("del:"):
        cfg["reaction_roles"].pop(int(action[4:]))
        save_config(guild.id, {"reaction_roles": cfg["reaction_roles"]})
    elif action == "panel":
        p = cfg["panel"]
        color = int(p["color"].lstrip("#") or "6A0DAD", 16)
        await channel.send(view=MainTicketView(), embed=discord.Embed(
            title=p["title"], description=p["description"], color=color))
    elif action == "voice":
        await channel.send("🎙️ تحكم برومك الصوتي:", view=VoiceControlView())
    elif action == "gw":
        seconds = parse_duration(form["dur"])
        if seconds < 5:
            raise ValueError("مدة غير صحيحة")
        await start_giveaway(channel, seconds, max(1, int(form["win"] or 1)), form["prize"])
    elif action.startswith("end:"):
        gw = giveaways.get(int(action[4:]))
        if gw and gw["channel"] in [c.id for c in guild.channels]:
            await finish_giveaway(gw)

@app.route("/guild/<int:guild_id>", methods=["GET", "POST"])
def manage(guild_id):
    guild = discord.utils.get(my_guilds(), id=guild_id)
    if not guild:
        abort(403)
    msg = None
    if request.method == "POST":
        if request.form.get("csrf") != session.get("csrf"):
            abort(400)
        data = {}
        for fields in tabs().values():
            for path, _, kind in fields:
                *parents, last = path.split(".")
                reduce(lambda d, k: d.setdefault(k, {}), parents, data)[last] = parse(request.form, path, kind)
        data["prefix"] = data["prefix"] or "!"
        save_config(guild_id, data)
        try:
            asyncio.run_coroutine_threadsafe(
                dashboard_action(guild, request.form.get("action", "save"), request.form), bot.loop).result(15)
            msg = "✅ تم"
        except Exception as e:
            msg = f"⚠️ {e}"

    cfg = get_config(guild_id)
    view = {t: [(p, l, k, to_text(reduce(lambda d, x: d.get(x, ""), p.split("."), cfg), k))
                for p, l, k in f] for t, f in tabs().items()}
    pick = lambda items, mark="": [(str(x.id), mark + x.name) for x in items]
    names = sorted({c.name for c in bot.commands} | {c.name for c in bot.tree.get_commands()})
    opts = {"channel": pick(guild.text_channels, "#"), "channels": pick(guild.text_channels, "#"),
            "voice": pick(guild.voice_channels), "category": pick(guild.categories),
            "role": pick([r for r in guild.roles if not r.is_default() and not r.permissions.administrator]),
            "commands": [(n, n) for n in names],
            "action": [("ban", "حظر"), ("kick", "طرد"), ("strip_roles", "سحب الرتب")]}
    ids = {c.id for c in guild.channels}
    return render_template_string(
        PAGE, name=guild.name, data=view, opts=opts, msg=msg, csrf=session["csrf"],
        rr=cfg["reaction_roles"],
        gws=[g for g in giveaways.values() if not g["ended"] and g["channel"] in ids])
# ╔══════════════════════════════════════╗
# ║          إدارة أقسام التذاكر          ║
# ╚══════════════════════════════════════╝
REPLACE_KEYS.add("sections")
panel_guild = 0

FIELDS = [  # (المفتاح، العنوان، النوع)
    ("enabled", "القسم مفعّل", "bool"), ("title", "اسم القسم", "text"), ("emoji", "الإيموجي", "text"),
    ("desc", "وصف القسم في القائمة", "text"), ("roles", "رتب القسم (تشوف وتستلم)", "roles"),
    ("category", "كاتيجوري التكتات المفتوحة", "cat"), ("closed", "كاتيجوري المقفلة (بدون = حذف)", "cat"),
    ("questions", "الأسئلة: سؤال بكل سطر، حد 5", "area"), ("welcome", "رسالة داخل التكت", "area"),
    ("name", "اسم الروم {section} {num} {user}", "text"), ("color", "لون الإيمبد Hex", "text"),
    ("limit", "حد التكتات المفتوحة للعضو (0 = بلا حد)", "num"),
    ("auto", "قفل تلقائي بعد خمول (ساعات، 0 = معطل)", "num"),
    ("transcript", "روم حفظ المحادثات", "chan"), ("dm", "إرسال المحادثة لصاحب التكت", "bool"),
    ("ping", "منشن الرتب عند الفتح", "bool"), ("lock", "بعد الاستلام يكتب المستلم فقط", "bool"),
    ("partner", "يضيف طرف ثاني (يوزره في الإجابات)", "bool"),
]

def new_section(**data):
    base = {k: False if t == "bool" else 0 if t == "num" else [] if t == "roles" else "" for k, _, t in FIELDS}
    base.update(enabled=True, ping=True, emoji="🎫", name="تكت-{section}-{num}",
                color="#6A0DAD", questions="اشرح طلبك")
    base.update(data)
    return base

def get_sections(gid):
    cfg = get_config(gid)
    if cfg.get("sections"):
        return cfg["sections"]
    return {k: new_section(
        title=v["title"], emoji=v["emoji"], color=f"#{v['color']:06X}",
        roles=[str(cfg["role_ids"].get(k, 0))], category=str(cfg["category_ids"].get(k, 0)),
        questions="\n".join(cfg["ticket_text"][k]["questions"]), partner=k == "وسيط")
        for k, v in SECTIONS.items()}

def section_of(channel):
    parts = (getattr(channel, "topic", "") or "").split(":")
    key = parts[1] if len(parts) > 2 else ticket_section(channel)
    return key, get_sections(channel.guild.id).get(key) or new_section(title=key)

def hex_color(text):
    try:
        return int(text.lstrip("#"), 16) & 0xFFFFFF
    except ValueError:
        return 0x6A0DAD

def is_ticket_staff(member, channel):
    roles = section_of(channel)[1]["roles"]
    return member.guild_permissions.manage_channels or any(str(r.id) in roles for r in member.roles)

class TicketModal(Modal):
    def __init__(self, gid, key, preset=None):
        sec = get_sections(gid)[key]
        super().__init__(title=sec["title"][:45] or "تذكرة")
        self.key, self.preset = key, preset or []
        for q in [x for x in sec["questions"].splitlines() if x.strip()][:5]:
            box = TextInput(label=q[:45], max_length=1000, style=discord.TextStyle.paragraph,
                            required="اختياري" not in q)
            self.add_item(box)

    async def on_submit(self, i):
        await open_ticket(i, self.key, self.preset + [(b.label, b.value or "لا يوجد") for b in self.children])

async def open_ticket(i, key, fields):
    await i.response.defer(ephemeral=True)
    guild, sec = i.guild, get_sections(i.guild.id)[key]
    mine = [c for c in guild.text_channels if (c.topic or "") == f"ticket:{key}:{i.user.id}"]
    if sec["limit"] and len(mine) >= sec["limit"]:
        return await i.followup.send(f"⚠️ عندك تكت مفتوح: {mine[0].mention}", ephemeral=True)
    roles = [r for r in (guild.get_role(int(x)) for x in sec["roles"]) if r]
    partner = None
    if sec["partner"]:
        names = [str(v).strip().strip("<@!>").lower() for _, v in fields]
        partner = discord.utils.find(lambda m: m.name.lower() in names or str(m.id) in names, guild.members)
    overwrites = {guild.default_role: discord.PermissionOverwrite(view_channel=False)}
    for who in [guild.me, i.user, partner, *roles]:
        if who:
            overwrites[who] = FULL_ACCESS
    number = next_ticket_number(guild.id, key)
    name = sec["name"].replace("{section}", sec["title"] if key.startswith("s") else key)
    name = name.replace("{num}", f"{number:03d}").replace("{user}", i.user.name)
    category = guild.get_channel(int(sec["category"] or 0))
    channel = await guild.create_text_channel(
        name[:100], category=category, overwrites=overwrites, topic=f"ticket:{key}:{i.user.id}")
    embed = discord.Embed(title=f"{sec['emoji']} {sec['title']}", description=sec["welcome"] or None,
                          color=hex_color(sec["color"]))
    embed.add_field(name="صاحب الطلب", value=i.user.mention, inline=False)
    for label, value in fields:
        embed.add_field(name=label, value=str(value)[:700], inline=False)
    pings = [i.user, partner] + (roles if sec["ping"] else [])
    await channel.send(" ".join(x.mention for x in pings if x), embed=embed, view=TicketControlView())
    if partner:
        ticket_trade_parties[channel.id] = [i.user, partner]
    await i.followup.send(f"✅ تم فتح تذكرتك: {channel.mention}", ephemeral=True)

class TicketControlView(View):
    def __init__(self):
        super().__init__(timeout=None)

    async def interaction_check(self, i):
        if is_ticket_staff(i.user, i.channel):
            return True
        await i.response.send_message("❌ لرتبة القسم فقط.", ephemeral=True)
        return False

    @discord.ui.button(label="استلام التكت", emoji="🛡️", style=discord.ButtonStyle.success, custom_id="claim_ticket")
    async def claim(self, i, _):
        embed = i.message.embeds[0]
        if any(f.name == "📌 المستلم" for f in embed.fields):
            return await i.response.send_message("⚠️ مستلمة بالفعل.", ephemeral=True)
        embed.add_field(name="📌 المستلم", value=i.user.mention, inline=False)
        await i.response.edit_message(embed=embed)
        sec = section_of(i.channel)[1]
        if sec["lock"]:
            await i.channel.set_permissions(i.user, overwrite=FULL_ACCESS)
            for rid in sec["roles"]:
                role = i.guild.get_role(int(rid))
                if role:
                    await i.channel.set_permissions(role, view_channel=True, send_messages=False)
        await i.followup.send(f"تم استلام التذكره بواسطة {i.user.mention}")

    @discord.ui.button(label="قفل التكت", emoji="🔒", style=discord.ButtonStyle.danger, custom_id="close_ticket")
    async def close(self, i, _):
        confirm = discord.ui.Button(label="تأكيد القفل", style=discord.ButtonStyle.danger)

        async def yes(x):
            await x.response.edit_message(content="🛑 جاري القفل...", view=None)
            await close_ticket_channel(x.channel, x.user)

        confirm.callback = yes
        await i.response.send_message("متأكد؟", view=View().add_item(confirm), ephemeral=True)

class DeleteView(View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="حذف نهائي", emoji="🗑️", style=discord.ButtonStyle.danger, custom_id="t_delete")
    async def delete(self, i, _):
        if is_ticket_staff(i.user, i.channel):
            await i.channel.delete()

async def close_ticket_channel(channel, closer):
    key, sec = section_of(channel)
    data = (await make_transcript(channel)).fp.getvalue()
    copy_file = lambda: discord.File(io.BytesIO(data), filename=f"{channel.name}.txt")
    info = f"🔒 **{channel.name}** قفله {closer.mention}"
    owner_id = (channel.topic or "").split(":")[-1]
    owner = channel.guild.get_member(int(owner_id)) if owner_id.isdigit() else None
    await send_mod_log(channel.guild, "🔒 إغلاق تكت", info, file=copy_file())
    log = channel.guild.get_channel(int(sec["transcript"] or 0))
    if log:
        await log.send(info, file=copy_file())
    if sec["dm"] and owner:
        try:
            await owner.send("نسخة من تذكرتك:", file=copy_file())
        except discord.HTTPException:
            pass
    closed = channel.guild.get_channel(int(sec["closed"] or 0))
    if not closed:
        return await channel.delete()
    for target in list(channel.overwrites):
        if isinstance(target, discord.Member) and target != channel.guild.me:
            await channel.set_permissions(target, overwrite=None)
    await channel.edit(category=closed, topic=f"closed:{key}:{owner_id}")
    await channel.send(info, view=DeleteView())

class TicketTypeSelect(Select):
    def __init__(self, gid):
        items = get_sections(gid).items() if gid else []
        options = [discord.SelectOption(label=s["title"][:100], value=k, emoji=s["emoji"] or None,
                                        description=s["desc"][:100] or None)
                   for k, s in items if s["enabled"]][:25]
        super().__init__(placeholder="اختر نوع التذكرة...", custom_id="main_ticket_type_select",
                         options=options or [discord.SelectOption(label="-")])

    async def callback(self, i):
        key = self.values[0]
        if not get_sections(i.guild.id).get(key, {}).get("enabled"):
            return await i.response.send_message("⚠️ القسم غير متاح.", ephemeral=True)
        if key == "ألوان":
            return await i.response.send_message("حدد الماب:", view=View().add_item(MapSelect()), ephemeral=True)
        await i.response.send_modal(TicketModal(i.guild.id, key))

class MainTicketView(View):
    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(TicketTypeSelect(panel_guild))

async def color_pick(self, i):
    preset = [("الماب", self.map_name), ("اللون", self.values[0])]
    await i.response.send_modal(TicketModal(i.guild.id, "ألوان", preset))

ColorSelect.callback = color_pick

def load_ticket_text(gid):
    global panel_guild
    panel_guild = gid

old_tabs = tabs

def tabs():
    result = old_tabs()
    result["التذاكر"] = [f for f in result["التذاكر"] if f[0].startswith(("panel.", "map_colors."))]
    return result

async def auto_close():
    while True:
        for guild in bot.guilds:
            for c in list(guild.text_channels):
                if (c.topic or "").startswith("ticket:"):
                    hours = section_of(c)[1]["auto"]
                    last = discord.utils.snowflake_time(c.last_message_id or c.id)
                    if hours and (discord.utils.utcnow() - last).total_seconds() > hours * 3600:
                        try:
                            await close_ticket_channel(c, guild.me)
                        except discord.HTTPException as e:
                            print(e)
        await asyncio.sleep(600)

auto_task = None

@bot.listen("on_ready")
async def tickets_ready():
    global auto_task
    bot.add_view(DeleteView())
    if not auto_task:
        auto_task = bot.loop.create_task(auto_close())

TICKETS_PAGE = STYLE + """<html lang="ar" dir="rtl"><a href="/guild/{{gid}}">رجوع</a><h1>أقسام التذاكر</h1>
{% if msg %}<div class="c">{{msg}}</div>{% endif %}
{% for key, s in sections.items() %}<details class="c"><summary>{{s.emoji}} {{s.title}}</summary>
<form method="post"><input type="hidden" name="csrf" value="{{csrf}}"><input type="hidden" name="key" value="{{key}}">
{% for f, label, t in fields %}<div class="c"><label>{{label}}
{% if t == 'bool' %}<input type="checkbox" name="{{f}}" {{'checked' if s[f]}}>
{% elif t in ('roles','cat','chan') %}<select name="{{f}}" {{'multiple' if t == 'roles'}}>
{% if t != 'roles' %}<option value="">بدون</option>{% endif %}
{% for v, n in opts[t] %}<option value="{{v}}" {{'selected' if (v in s[f] if t == 'roles' else v == s[f])}}>{{n}}</option>{% endfor %}</select>
{% elif t == 'area' %}<textarea name="{{f}}" rows="4">{{s[f]}}</textarea>
{% else %}<input name="{{f}}" value="{{s[f]}}">{% endif %}</label></div>{% endfor %}
<input name="count" placeholder="تعيين العداد (اختياري)">
<button class="b" name="do" value="save">حفظ القسم</button>
<button class="b" name="do" value="clone">نسخ القسم</button>
<button class="b" name="do" value="delete">حذف القسم</button></form></details>{% endfor %}
<form method="post"><input type="hidden" name="csrf" value="{{csrf}}">
<button class="b" name="do" value="add">➕ قسم جديد</button></form>"""

@app.route("/guild/<int:guild_id>/tickets", methods=["GET", "POST"])
def tickets_page(guild_id):
    guild = discord.utils.get(my_guilds(), id=guild_id)
    if not guild:
        abort(403)
    sections, msg, f = get_sections(guild_id), None, request.form
    if request.method == "POST":
        if f.get("csrf") != session.get("csrf"):
            abort(400)
        do, key = f.get("do"), f.get("key", "")
        new_key = f"s{int(time.time())}"
        if do == "add":
            sections[new_key] = new_section(title="قسم جديد")
        elif key in sections and do == "delete":
            del sections[key]
        elif key in sections and do == "clone":
            sections[new_key] = dict(sections[key], title=sections[key]["title"] + " (نسخة)")
        elif key in sections:
            for name, _, t in FIELDS:
                raw = f.get(name, "").strip()
                sections[key][name] = (name in f if t == "bool" else f.getlist(name) if t == "roles"
                                       else int(raw) if t == "num" and raw.isdigit()
                                       else 0 if t == "num" else raw)
            if f.get("count", "").isdigit() and db is not None:
                db.ticket_counters.update_one({"_id": f"{guild_id}_{key}"},
                                              {"$set": {"seq": int(f["count"])}}, upsert=True)
        save_config(guild_id, {"sections": sections})
        sections, msg = get_sections(guild_id), "✅ تم. أعد إرسال بنل التكت من الصفحة الرئيسية."
    pick = lambda items: [(str(x.id), x.name) for x in items]
    opts = {"roles": pick(r for r in guild.roles if not r.is_default()),
            "cat": pick(guild.categories), "chan": pick(guild.text_channels)}
    return render_template_string(TICKETS_PAGE, gid=guild_id, sections=sections, fields=FIELDS,
                                  opts=opts, msg=msg, csrf=session["csrf"])

PAGE = PAGE.replace("<h1>{{name}}</h1>",
                    '<h1>{{name}}</h1><a href="{{request.path}}/tickets">🎫 إدارة أقسام التذاكر</a>')
# ╔══════════════════════════════════════╗
# ║          شكل التذاكر الفخم           ║
# ╚══════════════════════════════════════╝
BLUE, GREEN, RED = 0x5865F2, 0x57F287, 0xED4245
CLAIMED = "📌 المستلم"

def box(text, color=BLUE, title=None):
    return discord.Embed(title=title, description=text, color=color)

def one_line(value, limit=600):
    return " ".join(str(value).split())[:limit]

async def open_ticket(i, key, fields):
    await i.response.defer(ephemeral=True)
    guild, sec = i.guild, get_sections(i.guild.id)[key]
    mine = [c for c in guild.text_channels if (c.topic or "") == f"ticket:{key}:{i.user.id}"]
    if sec["limit"] and len(mine) >= sec["limit"]:
        return await i.followup.send(embed=box(f"⚠️ عندك تكت مفتوح: {mine[0].mention}", RED), ephemeral=True)
    roles = [r for r in (guild.get_role(int(x)) for x in sec["roles"]) if r]
    partner = None
    if sec["partner"]:
        names = [str(v).strip().strip("<@!>").lower() for _, v in fields]
        partner = discord.utils.find(lambda m: m.name.lower() in names or str(m.id) in names, guild.members)
    overwrites = {guild.default_role: discord.PermissionOverwrite(view_channel=False)}
    for who in [guild.me, i.user, partner, *roles]:
        if who:
            overwrites[who] = FULL_ACCESS
    number = next_ticket_number(guild.id, key)
    name = sec["name"].replace("{section}", sec["title"] if key.startswith("s") else key)
    name = name.replace("{num}", f"{number:03d}").replace("{user}", i.user.name)
    channel = await guild.create_text_channel(
        name[:100], category=guild.get_channel(int(sec["category"] or 0)),
        overwrites=overwrites, topic=f"ticket:{key}:{i.user.id}")

    details = "\n".join(
        f"✍️ __{label.removeprefix('وش ').rstrip('؟')}: {one_line(value)}__" for label, value in fields)
    if sec["welcome"]:
        text = sec["welcome"].replace("{user}", i.user.mention).replace("{num}", str(number))
    elif key == "وسيط":
        text = (f"__أهلاً بك {i.user.mention} في تذكرتك رقم #{number}__\n"
                f"الطرف الثاني: {partner.mention if partner else 'لم يتم العثور عليه'}")
    else:
        text = (f"👥 __- عزيزي العضو : {i.user.mention} .__\n\n"
                f"🧑‍💼 __- مرحباً بك في تذكرة {sec['title']}، نرجو منك التحلي بالصبر والإنتظار "
                "حتى يتم إستلام تذكرتك، وبينما تنتظر قم بكتابة مُبتغاك .__\n\n"
                "( مع تمنياتنا لكم بالتوفيق )")
    embed = box(f"{text}\n\n**{sec['emoji']} تفاصيل الطلب:**\n{details}"[:4096], hex_color(sec["color"]))
    embed.set_thumbnail(url=i.user.display_avatar.url)
    if guild.icon:
        embed.set_footer(text=guild.name, icon_url=guild.icon.url)

    head = " ".join(r.mention for r in roles) if sec["ping"] else ""
    people = " ".join(u.mention for u in (i.user, partner) if u)
    await channel.send(f"{head} - {people}" if head else people, embed=embed, view=TicketControlView())
    await i.followup.send(embed=box(f"✅ تم فتح تذكرتك: {channel.mention}", GREEN), ephemeral=True)

class TicketControlView(View):
    def __init__(self):
        super().__init__(timeout=None)

    async def interaction_check(self, i):
        if is_ticket_staff(i.user, i.channel):
            return True
        await i.response.send_message(embed=box("❌ هذا الزر لرتبة القسم فقط.", RED), ephemeral=True)
        return False

    @discord.ui.button(label="إستلام التذكرة", style=discord.ButtonStyle.primary, custom_id="claim_ticket")
    async def claim(self, i, _):
        embed = i.message.embeds[0]
        if any(f.name == CLAIMED for f in embed.fields):
            return await i.response.send_message(embed=box("⚠️ التذكرة مستلمة بالفعل.", RED), ephemeral=True)
        embed.add_field(name=CLAIMED, value=i.user.mention, inline=False)
        await i.response.edit_message(embed=embed)
        sec = section_of(i.channel)[1]
        if sec["lock"]:
            await i.channel.set_permissions(i.user, overwrite=FULL_ACCESS)
            for rid in sec["roles"]:
                role = i.guild.get_role(int(rid))
                if role:
                    await i.channel.set_permissions(role, view_channel=True, send_messages=False)
        await i.followup.send(embed=box(
            "👥 __- عزيزي العضو .__\n\n"
            f"🧑‍💼 __- تم إستلام تذكرتك من قبل أحد أفراد طاقم الإدارة : {i.user.mention} .__\n\n"
            "( وشكراً لك لإنتظارك )", GREEN))

    @discord.ui.button(label="ترك التذكرة", style=discord.ButtonStyle.secondary, custom_id="leave_ticket")
    async def leave(self, i, _):
        embed = i.message.embeds[0]
        index = next((n for n, f in enumerate(embed.fields) if f.name == CLAIMED), None)
        if index is None or embed.fields[index].value != i.user.mention:
            return await i.response.send_message(embed=box("⚠️ أنت مو مستلم هذي التذكرة.", RED), ephemeral=True)
        embed.remove_field(index)
        await i.response.edit_message(embed=embed)
        sec = section_of(i.channel)[1]
        if sec["lock"]:
            for rid in sec["roles"]:
                role = i.guild.get_role(int(rid))
                if role:
                    await i.channel.set_permissions(role, overwrite=FULL_ACCESS)
        await i.followup.send(embed=box(f"↩️ ترك {i.user.mention} التذكرة، وهي متاحة للإستلام.", RED))

    @discord.ui.button(label="قفل التذكرة", style=discord.ButtonStyle.danger, custom_id="close_ticket")
    async def close(self, i, _):
        confirm = discord.ui.Button(label="تأكيد القفل", style=discord.ButtonStyle.danger)

        async def yes(x):
            await x.response.edit_message(embed=box("🛑 جاري قفل التذكرة...", RED), view=None)
            await close_ticket_channel(x.channel, x.user)

        confirm.callback = yes
        await i.response.send_message(embed=box("هل أنت متأكد من قفل التذكرة؟", RED),
                                      view=View().add_item(confirm), ephemeral=True)

# ---------- تأكيد التريد ----------
async def handle_trade(m) -> bool:
    cid, content = m.channel.id, m.content.strip()
    if content.startswith("$تاكيد") and is_ticket_staff(m.author, m.channel):
        parties = list(m.mentions)
        if not parties:
            async for first in m.channel.history(limit=1, oldest_first=True):
                parties = list(first.mentions)
        if len(parties) < 2:
            await m.channel.send(embed=box("⚠️ اكتب: `$تاكيد @الطرف1 @الطرف2`", RED))
            return True
        trade_confirmations[cid] = {"members": parties, "confirmed": set()}
        await m.channel.send(" ".join(u.mention for u in parties), embed=box(
            "**يرجى من الطرفين كتابة:**\n\n**✅ موافق**\n\nأو\n\n**❌ رفض**\n\nداخل التذكرة.\n\n"
            "> لن يتم احتساب الرسائل إلا من طرفي التريد.", 0xF1C40F, "تأكيد التريد"))
        await m.delete()
        return True
    data = trade_confirmations.get(cid)
    if not data or m.author not in data["members"]:
        return False
    if content in ("موافق", "✅ موافق", "✅"):
        data["confirmed"].add(m.author)
        await m.add_reaction("✅")
        if len(data["confirmed"]) >= len(data["members"]):
            del trade_confirmations[cid]
            await m.channel.send(embed=box(
                "✅ وافق الطرفان على التريد.\n\nيمكن للوسيط الآن إكمال التريد.", GREEN, "تم تأكيد التريد"))
        return True
    if content in ("رفض", "❌ رفض", "❌"):
        del trade_confirmations[cid]
        await m.channel.send(embed=box("❌ تم رفض التريد من أحد الطرفين.", RED, "تم رفض التريد"))
        return True
    return False

# ---------- باقي ردود البوت داخل إيمبد ----------
async def done(ctx, text):
    await ctx.send(embed=box(f"✅ {text}", GREEN))
    await send_mod_log(ctx.guild, f"🛠️ {ctx.command.name}", f"{ctx.author.mention}: {text}")

async def say(i, text, private=False):
    await i.response.send_message(embed=box(text), ephemeral=private)
    # ---------- خانة وصف البنل متعددة الأسطر ----------
previous_tabs = tabs

def tabs():
    result = previous_tabs()
    result["التذاكر"] = [(p, l, "area" if p == "panel.description" else k)
                         for p, l, k in result["التذاكر"]]
    return result

PAGE = PAGE.replace("'pairs','rolemap','colors')", "'pairs','rolemap','colors','area')")
# ---------- تايم أوت للمخرب المتكرر والعناوين ----------
base_automod = run_automod
strikes = defaultdict(deque)

async def punish(m, duration, reason):
    try:
        await m.author.timeout(duration, reason=reason)
    except discord.HTTPException as e:
        print(f"Timeout failed: {e}")

async def run_automod(m, cfg):
    exempt = (m.author.guild_permissions.manage_messages or is_whitelisted(m.guild, m.author.id)
              or str(m.channel.id) in cfg["automod"]["ignored"])
    if not exempt and re.match(r"\s*#{1,3}\s", m.content):
        try:
            await m.delete()
        except discord.HTTPException as e:
            print(f"Delete failed: {e}")
        await punish(m, datetime.timedelta(minutes=5), "تكبير الكلام")
        await send_mod_log(m.guild, "🔠 تكبير الكلام", f"{m.author.mention} | {m.channel.mention}")
        return True
    hit = await base_automod(m, cfg)
    if hit and over_limit(strikes[(m.guild.id, m.author.id)], 3, 60):
        await punish(m, datetime.timedelta(days=7), "تكرار المخالفات")
    return hit
# ╔══════════════════════════════════════╗
# ║     نافذة التكت + الأزرار + التوب     ║
# ╚══════════════════════════════════════╝
class TicketModal(Modal):
    def __init__(self, gid, key, preset=None):
        sec = get_sections(gid)[key]
        super().__init__(title=sec["title"][:45] or "تذكرة")
        self.key, self.preset, self.inputs, self.partner = key, preset or [], [], None
        questions = [q.strip() for q in sec["questions"].splitlines() if q.strip()]
        if sec["partner"]:
            questions = [q for q in questions if "الطرف" not in q][:4]
            self.partner = discord.ui.UserSelect(placeholder="اختر العضو...", required=True)
        for q in questions[:5]:
            field = TextInput(style=discord.TextStyle.short, max_length=500,
                              required="اختياري" not in q)
            self.inputs.append((q[:45], field))
            self.add_item(discord.ui.Label(text=q[:45], component=field))
        if self.partner:
            self.add_item(discord.ui.Label(
                text="اختر الطرف الثاني", description="ابحث باليوزر واختر العضو",
                component=self.partner))

    async def on_submit(self, i):
        fields = self.preset + [(q, f.value or "لا يوجد") for q, f in self.inputs]
        if self.partner:
            member = self.partner.values[0]
            if member.bot or member.id == i.user.id:
                return await i.response.send_message(
                    embed=box("⚠️ اختر طرف ثاني غيرك ومو بوت.", RED), ephemeral=True)
            fields.append(("الطرف الثاني", member.mention))
        await open_ticket(i, self.key, fields)

# ---------- أزرار التكت ----------
reminded = {}
OldControls = TicketControlView

class TicketControlView(OldControls):
    def __init__(self):
        super().__init__()
        items = {c.custom_id: c for c in self.children}
        self.clear_items()
        green, grey, red = (discord.ButtonStyle.success, discord.ButtonStyle.secondary,
                            discord.ButtonStyle.danger)
        layout = [
            ("claim_ticket", "استلام", "🎫", green, 0, None),
            ("leave_ticket", "ترك التذكرة", "↩️", grey, 0, None),
            ("t_add", "إضافة", "👤", grey, 0, self.add_member),
            ("t_remind", "تذكير", "📣", grey, 0, self.remind),
            ("t_rename", "إعادة تسمية", "✍️", grey, 0, self.rename),
            ("close_ticket", "حذف التذكرة", "🗑️", red, 1, self.delete_ticket),
        ]
        for cid, label, emoji, style, row, action in layout:
            button = items.get(cid) or discord.ui.Button(custom_id=cid)
            button.label, button.emoji, button.style, button.row = label, emoji, style, row
            if action:
                button.callback = action
            self.add_item(button)

    async def add_member(self, i):
        pick = discord.ui.UserSelect(placeholder="اختر العضو...")

        async def chosen(x):
            member = pick.values[0]
            await x.channel.set_permissions(member, overwrite=FULL_ACCESS)
            await x.response.edit_message(embed=box(f"✅ تمت الإضافة.", GREEN), view=None)
            await x.channel.send(member.mention, embed=box(f"👤 تمت إضافة {member.mention} للتذكرة.", GREEN))

        pick.callback = chosen
        await i.response.send_message(view=View().add_item(pick), ephemeral=True)

    async def remind(self, i):
        if time.time() - reminded.get(i.channel.id, 0) < 300:
            return await i.response.send_message(embed=box("⏳ التذكير كل 5 دقايق.", RED), ephemeral=True)
        reminded[i.channel.id] = time.time()
        owner = (i.channel.topic or "").split(":")[-1]
        await i.response.send_message(f"<@{owner}>", embed=box("📣 عندك تذكرة بانتظار ردك."))

    async def rename(self, i):
        async def apply(x, value):
            await x.response.defer(ephemeral=True)
            await x.channel.edit(name=value[:100])
            await x.followup.send(embed=box("✅ تم تغيير الاسم.", GREEN), ephemeral=True)

        await i.response.send_modal(InputModal("إعادة تسمية", "الاسم الجديد", apply))

    async def delete_ticket(self, i):
        confirm = discord.ui.Button(label="تأكيد الحذف", style=discord.ButtonStyle.danger)

        async def yes(x):
            await x.response.edit_message(embed=box("🛑 جاري حذف التذكرة...", RED), view=None)
            keeps = section_of(x.channel)[1]["closed"]
            await close_ticket_channel(x.channel, x.user)
            if keeps:
                await x.channel.delete()

        confirm.callback = yes
        await i.response.send_message(embed=box("متأكد من حذف التذكرة؟", RED),
                                      view=View().add_item(confirm), ephemeral=True)

# ---------- لوحة التوب ----------
DEFAULT_CONFIG["top_channel_id"] = 1587096487907692614
memory_activity, voice_since = {}, {}

def bump(member, field, amount):
    key = f"{member.guild.id}_{member.id}"
    if db is not None:
        db.activity.update_one({"_id": key}, {"$inc": {field: amount},
                               "$set": {"guild": member.guild.id, "user": member.id}}, upsert=True)
    else:
        row = memory_activity.setdefault(key, {"guild": member.guild.id, "user": member.id})
        row[field] = row.get(field, 0) + amount

def duration_text(seconds):
    minutes = int(seconds) // 60
    d, h, m = minutes // 1440, minutes // 60 % 24, minutes % 60
    return "&".join(x for x in (f"{d}d" if d else "", f"{h}h" if h else "", f"{m}m") if x)

def ranking(scores, me, label, show):
    order = sorted((u for u in scores if scores[u] > 0), key=scores.get, reverse=True)
    lines = [f"🔶 | #{n} <@{u}> - {label}: **{show(scores[u])}**" for n, u in enumerate(order[:5], 1)]
    if me in order[5:]:
        lines.append(f"🔷 | **#{order.index(me) + 1}** <@{me}> - {label}: **{show(scores[me])}**")
    return "\n".join(lines) or "لا توجد بيانات بعد"

@bot.listen("on_message")
async def top_listener(m):
    if m.author.bot or not m.guild:
        return
    if m.content.strip() != "توب" or m.channel.id != int(get_config(m.guild.id)["top_channel_id"] or 0):
        return bump(m.author, "messages", 1)
    rows = (list(db.activity.find({"guild": m.guild.id})) if db is not None
            else [r for r in memory_activity.values() if r["guild"] == m.guild.id])
    texts = {r["user"]: r.get("messages", 0) for r in rows}
    voice = {r["user"]: r.get("voice", 0) for r in rows}
    for (gid, uid), start in voice_since.items():
        if gid == m.guild.id:
            voice[uid] = voice.get(uid, 0) + time.time() - start
    await m.channel.send(embed=box(
        f"**💬 أفضل نقاط الكتابة**\n{ranking(texts, m.author.id, 'الرسائل', lambda v: f'{v:,}')}\n\n"
        f"**🎙️ أفضل نقاط الصوت**\n{ranking(voice, m.author.id, 'الزمن', duration_text)}"))

@bot.listen("on_voice_state_update")
async def top_voice(member, before, after):
    key = (member.guild.id, member.id)
    if member.bot:
        return
    if after.channel and key not in voice_since:
        voice_since[key] = time.time()
    elif not after.channel and key in voice_since:
        bump(member, "voice", int(time.time() - voice_since.pop(key)))

@bot.listen("on_ready")
async def top_ready():
    for guild in bot.guilds:
        for channel in guild.voice_channels:
            for member in channel.members:
                if not member.bot:
                    voice_since.setdefault((guild.id, member.id), time.time())

tabs_before_top = tabs

def tabs():
    result = tabs_before_top()
    result["أدوات"].append(("top_channel_id", "روم التوب", "channel"))
    return result
# ===== نهاية الإضافة =====
# ╔══════════════════════════════════════╗
# ║              16. التشغيل             ║
# ╚══════════════════════════════════════╝
if __name__ == "__main__":
    if not TOKEN:
        raise RuntimeError("TOKEN environment variable is missing!")
    port = int(os.environ.get("PORT", 10000))
    threading.Thread(target=lambda: app.run(host="0.0.0.0", port=port), daemon=True).start()
    bot.run(TOKEN)
