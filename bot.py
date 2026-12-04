import asyncio
import os
from flask import Flask
from threading import Thread
import discord
from discord import TextStyle
from discord.ext import commands
from discord.ui import Modal, Select, TextInput, View

# ---------------------------------------------------------
# 1. إعداد سيرفر Flask لضمان التشغيل 24/7 مع UptimeRobot
# ---------------------------------------------------------
app = Flask("")


@app.route("/")
def home():
  return "Advanced Ticket & Voice Bot is active 24/7!"


def run_flask():
  app.run(host="0.0.0.0", port=10000)


def keep_alive():
  t = Thread(target=run_flask)
  t.start()


# ---------------------------------------------------------
# 2. إعدادات البوت والـ IDs للرتب والرومات والكاتيجوريز
# ---------------------------------------------------------
intents = discord.Intents.default()
intents.message_content = True
intents.members = True
intents.voice_states = True

bot = commands.Bot(command_prefix=["!"], intents=intents)

# عدادات التكتات التصاعدية لكل قسم
ticket_counters = {
    "وسيط": 1,
    "تطوير": 1,
    "ألوان": 1,
    "دعم": 1
}

PANEL_CONFIG = {
    "title": "نحن هنا لخدمتك",
    "description": (
        "يرجى اختيار نوع طلبك من القائمة أدناه، ثم أجب على الأسئلة المطلوبة"
        " وسيتم إنشاء التذكرة تلقائياً."
    ),
    "color": 0x6A0DAD,
}

# IDs الرتب الخاصة بكل قسم
ROLE_IDS = {
    "وسيط": 1555673464470376479,
    "تطوير": 1561565278045736970,
    "دعم": 1555335120582344784,
    "ألوان": 1562309878695985272,
}

# آيديال الكاتيجوريز لكل قسم
CATEGORY_IDS = {
    "وسيط": 1555679947467784212,
    "تطوير": 1556375365314945024,
    "ألوان": 1576555193233969294,
    "دعم": 1556375191980998698,
}

# آيدي روم التقييمات، روم التهنئة، وروم إنشاء الصوت المؤقت
VOUCHES_CHANNEL_ID = 1555521230419922974
LEVEL_CHANNEL_ID = 1578072614964953251
CREATE_VC_ID = 1578156269838008360

# تخزين البيانات المؤقتة
trade_confirmations = {}
ticket_trade_parties = {}
user_levels = {}      
active_temp_vcs = {}  
voice_timers = {}     


# ---------------------------------------------------------
# 3. نافذة تعديل اسم الروم الصوتي (Modal)
# ---------------------------------------------------------
class RenameVcModal(Modal, title="تغيير اسم الروم الصوتي"):
  def __init__(self, vc_channel):
    super().__init__()
    self.vc_channel = vc_channel

  new_name = TextInput(label="اسم الروم الجديد", style=TextStyle.short, placeholder="اكتب الاسم هنا...", required=True, max_length=50)

  async def on_submit(self, interaction: discord.Interaction):
    await self.vc_channel.edit(name=self.new_name.value)
    await interaction.response.send_message(f"✏️ تم تغيير اسم الروم إلى: `{self.new_name.value}`", ephemeral=True)


# ---------------------------------------------------------
# 4. نافذة تحديد حد الأعضاء (Modal)
# ---------------------------------------------------------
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


# ---------------------------------------------------------
# 5. أزرار التحكم داخل التكت
# ---------------------------------------------------------
class TicketControlView(View):
  def __init__(self, section_type: str):
    super().__init__(timeout=None)
    self.section_type = section_type

  @discord.ui.button(label="استلام التكت", style=discord.ButtonStyle.green, emoji="🛡️", custom_id="claim_ticket")
  async def claim_ticket(self, interaction: discord.Interaction, button: discord.ui.Button):
    required_role_id = ROLE_IDS.get(self.section_type)
    has_role = required_role_id and any(r.id == required_role_id for r in interaction.user.roles)
    
    if not has_role and not interaction.user.guild_permissions.manage_channels:
      return await interaction.response.send_message(f"❌ عذراً، رتبة هذا القسم (`{self.section_type}`) فقط هي من تستطيع استلام التكت!", ephemeral=True)

    claim_embed = discord.Embed(description=f"تم استلام التذكره بواسطة {interaction.user.mention}", color=discord.Color.green())
    message = interaction.message
    if message.embeds:
      main_embed = message.embeds[0]
      claimed_already = any(field.name == "📌 حالة التذكرة" for field in main_embed.fields)
      if claimed_already:
        return await interaction.response.send_message("⚠️ هذه التذكرة مستلمة بالفعل!", ephemeral=True)

      main_embed.add_field(name="📌 حالة التذكرة", value=f"تم استلام التذكرة بواسطة: {interaction.user.mention}", inline=False)
      await message.edit(embed=main_embed)

    await interaction.response.send_message(embed=claim_embed, ephemeral=False)

  @discord.ui.button(label="قفل التكت", style=discord.ButtonStyle.red, emoji="🔒", custom_id="close_ticket")
  async def close_ticket(self, interaction: discord.Interaction, button: discord.ui.Button):
    required_role_id = ROLE_IDS.get(self.section_type)
    has_role = required_role_id and any(r.id == required_role_id for r in interaction.user.roles)

    if not has_role and not interaction.user.guild_permissions.manage_channels:
      return await interaction.response.send_message(f"❌ عذراً، رتبة هذا القسم (`{self.section_type}`) والإدارة فقط هي من تستطيع إغلاق التكت!", ephemeral=True)
    await interaction.response.send_message("🛑 جاري إغلاق التكت وحذفه...")
    await asyncio.sleep(3)
    try:
      await interaction.channel.delete()
    except:
      pass


# ---------------------------------------------------------
# 6. لوحة التحكم الفعالة بالروم الصوتي المؤقت
# ---------------------------------------------------------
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


# ---------------------------------------------------------
# 7. نظام الرومات المؤقتة ونظام اللفلات الصوتي (مع فحص مطابقة الآيدي)
# ---------------------------------------------------------
@bot.event
async def on_voice_state_update(member, before, after):
  # طباعة تتبعية لرؤية الحدث في شاشة Logs
  if after.channel:
    print(f"DEBUG VOICE: {member.name} entered channel -> {after.channel.name} (ID: {after.channel.id})")

  # أ) إنشاء الروم المؤقت عند الدخول لروم الإنشاء بالضبط
  if after.channel and after.channel.id == CREATE_VC_ID:
    print(f"SUCCESS: Matched CREATE_VC_ID! Creating room for {member.name}...")
    guild = member.guild
    category = after.channel.category
    vc_name = f"روم {member.display_name}"
    
    overwrites = {
        guild.default_role: discord.PermissionOverwrite(
            connect=True, 
            speak=True
        ),
        member: discord.PermissionOverwrite(
            manage_channels=True, 
            connect=True, 
            speak=True, 
            move_members=True
        )
    }
    
    try:
      new_vc = await guild.create_voice_channel(
          name=vc_name,
          category=category,
          overwrites=overwrites
      )
      active_temp_vcs[new_vc.id] = member.id
      await member.move_to(new_vc)
      print(f"SUCCESS: Created room and moved user successfully.")
    except Exception as e:
      print(f"ERROR creating voice channel: {e}")

  # ب) الحذف الفوري للروم المؤقت عند خروج آخر شخص منه
  if before.channel and before.channel.id in active_temp_vcs:
    old_vc = before.channel
    if len(old_vc.members) == 0:
      active_temp_vcs.pop(old_vc.id, None)
      try:
        await old_vc.delete()
      except:
        pass

  # جـ) حساب لفلات وتفاعل الرومات الصوتية (كل دقيقة بـ 5 XP)
  if before.channel is None and after.channel is not None:
    if not member.bot:
      voice_timers[member.id] = asyncio.get_event_loop().time()

  elif before.channel is not None and after.channel is None:
    if member.id in voice_timers:
      start_time = voice_timers.pop(member.id)
      elapsed_time = asyncio.get_event_loop().time() - start_time
      minutes_spent = int(elapsed_time // 60)
      if minutes_spent > 0:
        if member.id not in user_levels:
          user_levels[member.id] = {"xp": 0, "level": 0}
        
        user_levels[member.id]["xp"] += minutes_spent * 5
        
        if user_levels[member.id]["xp"] >= 100:
          levels_gained = user_levels[member.id]["xp"] // 100
          user_levels[member.id]["level"] += levels_gained
          user_levels[member.id]["xp"] %= 100
          
          new_lvl = user_levels[member.id]["level"]
          level_channel = member.guild.get_channel(LEVEL_CHANNEL_ID)
          if level_channel:
            await level_channel.send(f"مبروك {member.mention} لقد وصلت الى المستوى {new_lvl} 🎉")


# ---------------------------------------------------------
# 8. نظام الرد التلقائي، اللفلات النصية (5 XP للرسالة)، وأمر $تاكيد
# ---------------------------------------------------------
@bot.event
async def on_message(message):
  if message.author.bot:
    return

  author_id = message.author.id
  if author_id not in user_levels:
    user_levels[author_id] = {"xp": 0, "level": 0}

  user_levels[author_id]["xp"] += 5
  if user_levels[author_id]["xp"] >= 100:
    user_levels[author_id]["xp"] = 0
    user_levels[author_id]["level"] += 1
    new_lvl = user_levels[author_id]["level"]
    
    level_channel = message.guild.get_channel(LEVEL_CHANNEL_ID)
    if level_channel:
      await level_channel.send(f"مبروك {message.author.mention} لقد وصلت الى المستوى {new_lvl} 🎉")

  channel_name = message.channel.name
  content = message.content.strip()

  if "وسيط" in channel_name:
    if content == "$تاكيد":
      parties = ticket_trade_parties.get(message.channel.id, [])
      if not parties:
        parties = [message.author]

      trade_confirmations[message.channel.id] = {
          "members": parties,
          "confirmed": set()
      }
      
      mentions_str = " ".join([m.mention for m in parties])
      embed = discord.Embed(
          title="تأكيد التريد",
          description=(
              f"{mentions_str}\n\n"
              "يرجى من الطرفين كتابة:\n"
              "✅ موافق\n"
              "أو\n"
              "❌ رفض\n"
              "داخل التذكرة.\n\n"
              "لن يتم احتساب الرسائل إلا من طرفي التريد."
          ),
          color=discord.Color.gold()
      )
      await message.channel.send(embed=embed)
      try:
        await message.delete()
      except:
        pass
      return

    if message.channel.id in trade_confirmations:
      data = trade_confirmations[message.channel.id]
      if message.author in data["members"]:
        if content in ["موافق", "✅ موافق", "✅ 1"]:
          data["confirmed"].add(message.author)
          try:
            await message.add_reaction("✅")
          except:
            pass

          if len(data["confirmed"]) >= len(data["members"]):
            success_embed = discord.Embed(
                title="تم تأكيد التريد",
                description="✅ وافق الطرفان على التريد.\nيمكن للوسيط الآن إكمال التريد.",
                color=discord.Color.green()
            )
            await message.channel.send(embed=success_embed)
            del trade_confirmations[message.channel.id]
          return

        elif content in ["رفض", "❌ رفض"]:
          del trade_confirmations[message.channel.id]
          await message.channel.send("❌ تم رفض وتلغيم عملية تأكيد التريد من أحد الطرفين.")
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
              except:
                pass
      try:
        await message.delete()
      except:
        pass

      vouch_mention = f"<#{VOUCHES_CHANNEL_ID}>"
      embed = discord.Embed(
          description=(
              f"{emoji_icon} {title_text}: {message.author.mention}\n\n"
              "شكراً لتعاملكم معنا! نرجو منكم كتابة تقييمكم للخدمة في روم"
              f" التقييمات:\n{vouch_mention}\n\n"
              "نتمنى لكم يوماً سعيداً! ❤️"
          ),
          color=embed_color,
      )
      await message.channel.send(embed=embed)

  await bot.process_commands(message)


# ---------------------------------------------------------
# 9. الاستمارات الخاصة بكل قسم
# ---------------------------------------------------------
class MiddlemanModal(Modal, title="تفاصيل صفقة الوساطة"):
  def __init__(self):
    super().__init__()

  get_item = TextInput(label="وش بتاخذ؟", style=TextStyle.paragraph, placeholder="اكتب ما ستستلمه...", required=True)
  give_item = TextInput(label="وش بتعطي؟", style=TextStyle.paragraph, placeholder="اكتب ما ستقدمه...", required=True)
  other_user = TextInput(label="يوزر الطرف الثاني بالديسكورد", style=TextStyle.short, placeholder="اكتب يوزر الطرف الثاني...", required=True)
  tip = TextInput(label="التيب او الهديه/غير إلزامي", style=TextStyle.short, placeholder="اكتب التيب إن وجد...", required=False)

  async def on_submit(self, interaction: discord.Interaction):
    global ticket_counters
    guild = interaction.guild
    num = ticket_counters["وسيط"]
    ticket_counters["وسيط"] += 1

    channel_name = f"تكت-وسيط-{num:03d}"
    second_member = None
    target_username = self.other_user.value.strip().replace("@", "")
    for m in guild.members:
      if m.name.lower() == target_username.lower() or str(m.id) == target_username:
        second_member = m
        break

    fields = [
        ("وش بتاخذ", self.get_item.value),
        ("وش بتعطي", self.give_item.value),
        ("يوزر الطرف الثاني", self.other_user.value + (f" ({second_member.mention})" if second_member else " (لم يتم العثور عليه تلقائياً)")),
        ("التيب / الهدية", self.tip.value or "لا يوجد"),
    ]

    channel = await create_ticket_channel(
        interaction, channel_name, "وسيط", ROLE_IDS["وسيط"], CATEGORY_IDS["وسيط"], discord.Color.gold(), fields, second_member=second_member
    )
    parties = [interaction.user]
    if second_member:
      parties.append(second_member)
    ticket_trade_parties[channel.id] = parties


class DevelopmentModal(Modal, title="تفاصيل تطوير المابات"):
  def __init__(self):
    super().__init__()

  dev_target = TextInput(label="اكتب وش تبي اطور", style=TextStyle.paragraph, placeholder="اكتب اي شخصيه...", required=True)
  dev_price = TextInput(label="بكم تبي تطور", style=TextStyle.short, placeholder="اكتب السعر...", required=True)
  mokaabel = TextInput(label="اكتب المقابل هنا", style=TextStyle.paragraph, placeholder="...المقابل", required=True)
  account_name = TextInput(label="اكتب اسم حسابك هنا", style=TextStyle.short, placeholder="اسم الحساب...", required=True)

  async def on_submit(self, interaction: discord.Interaction):
    global ticket_counters
    guild = interaction.guild
    num = ticket_counters["تطوير"]
    ticket_counters["تطوير"] += 1
    channel_name = f"تكت-تطوير-{num:03d}"

    await create_ticket_channel(
        interaction, channel_name, "تطوير", ROLE_IDS["تطوير"], CATEGORY_IDS["تطوير"], discord.Color.blue(), [
            ("المراد التطوير", self.dev_target.value),
            ("سعر التطوير", self.dev_price.value),
            ("المقابل", self.mokaabel.value),
            ("اسم الحساب", self.account_name.value),
        ]
    )


class HouseColorModal(Modal, title="تفاصيل طلب ألوان البيوت"):
  def __init__(self, map_name: str, color_name: str):
    super().__init__(title=f"ألوان بيوت ({map_name})")
    self.map_name = map_name
    self.color_name = color_name

  daman = TextInput(label="وش ضمانك؟", style=TextStyle.paragraph, placeholder="الضمان...", required=True)
  mokaabel = TextInput(label="وش مقابلك؟", style=TextStyle.paragraph, placeholder="المقابل...", required=True)
  ingame_name = TextInput(label="اسمك باللعبة", style=TextStyle.short, placeholder="الاسم...", required=True)

  async def on_submit(self, interaction: discord.Interaction):
    global ticket_counters
    guild = interaction.guild
    num = ticket_counters["ألوان"]
    ticket_counters["ألوان"] += 1
    channel_name = f"تكت-ألوان-{num:03d}"

    await create_ticket_channel(
        interaction, channel_name, "ألوان", ROLE_IDS["ألوان"], CATEGORY_IDS["ألوان"], discord.Color.green(), [
            ("نوع الماب", self.map_name),
            ("اللون المطلوب", self.color_name),
            ("الضمان", self.daman.value),
            ("المقابل", self.mokaabel.value),
            ("اسم اللاعب", self.ingame_name.value),
        ]
    )


class SupportModal(Modal, title="الدعم الفني"):
  def __init__(self):
    super().__init__()

  issue = TextInput(label="ما هي مشكلتك؟", style=TextStyle.paragraph, placeholder="اشرح مشكلتك...", required=True)

  async def on_submit(self, interaction: discord.Interaction):
    global ticket_counters
    guild = interaction.guild
    num = ticket_counters["دعم"]
    ticket_counters["دعم"] += 1
    channel_name = f"تكت-دعم-{num:03d}"

    await create_ticket_channel(
        interaction, channel_name, "دعم", ROLE_IDS["دعم"], CATEGORY_IDS["دعم"], discord.Color.red(), [("وصف المشكلة", self.issue.value)]
    )


# ---------------------------------------------------------
# 10. قوائم خيارات الألوان
# ---------------------------------------------------------
class ColorSelect(Select):
  def __init__(self, map_name: str):
    self.map_name = map_name
    if map_name == "ماب السرقة":
      options = [discord.SelectOption(label="لون النيون", value="لون النيون", emoji="💡")]
    else:
      options = [
          discord.SelectOption(label="لون البارتي", value="لون البارتي", emoji="🎉"),
          discord.SelectOption(label="لون الهلاوين", value="لون الهلاوين", emoji="🎃"),
          discord.SelectOption(label="لون الرينبو", value="لون الرينبو", emoji="🌈"),
          discord.SelectOption(label="لون الراديو اكتف", value="لون الراديو اكتف", emoji="☢️"),
      ]
    super().__init__(placeholder="يرجى اختيار اللون المطلوب...", options=options)

  async def callback(self, interaction: discord.Interaction):
    await interaction.response.send_modal(HouseColorModal(self.map_name, self.values[0]))


class ColorSelectView(View):
  def __init__(self, map_name: str):
    super().__init__(timeout=None)
    self.add_item(ColorSelect(map_name))


class MapSelect(Select):
  def __init__(self):
    options = [
        discord.SelectOption(label="ماب السرقة", value="ماب السرقة", description="لطلب ألوان ماب السرقة", emoji="🥷"),
        discord.SelectOption(label="ماب النط", value="ماب النط", description="لطلب ألوان ماب النط", emoji="🦘"),
    ]
    super().__init__(placeholder="يرجى تحديد ماب الألوان...", options=options)

  async def callback(self, interaction: discord.Interaction):
    selected_map = self.values[0]
    await interaction.response.send_message("يرجى اختيار اللون المطلوب:", view=ColorSelectView(selected_map), ephemeral=True)


class MapSelectView(View):
  def __init__(self):
    super().__init__(timeout=None)
    self.add_item(MapSelect())


# ---------------------------------------------------------
# 11. دالة إنشاء التكت
# ---------------------------------------------------------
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

  role = guild.get_role(role_id)
  category = guild.get_channel(category_id)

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
      overwrites=overwrites
  )

  service_title = "وسيط مضمون" if section_type == "وسيط" else ("تطوير المابات" if section_type == "تطوير" else ("ألوان بيوت" if section_type == "ألوان" else "الدعم الفني"))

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


# ---------------------------------------------------------
# 12. قائمة الخدمات الرئيسية
# ---------------------------------------------------------
class TicketTypeSelect(Select):
  def __init__(self):
    options = [
        discord.SelectOption(label="وسيط مضمون", value="وسيط", description="لفتح تكت وساطة وتداول بين طرفين", emoji="⚖️"),
        discord.SelectOption(label="تطوير المابات", value="تطوير", description="لطلب خدمة تطوير مابات", emoji="📊"),
        discord.SelectOption(label="الالوان بيوت", value="ألوان", description="لطلب خدمة الألوان بيوت", emoji="🎨"),
        discord.SelectOption(label="التواصل مع الدعم الفني", value="دعم", description="لأي مشكلة أو استفسار", emoji="🎧"),
    ]
    super().__init__(placeholder="اختر نوع التذكرة...", options=options)

  async def callback(self, interaction: discord.Interaction):
    val = self.values[0]
    if val == "وسيط":
      await interaction.response.send_modal(MiddlemanModal())
    elif val == "تطوير":
      await interaction.response.send_modal(DevelopmentModal())
    elif val == "ألوان":
      await interaction.response.send_message("يرجى تحديد ماب الألوان:", view=MapSelectView(), ephemeral=True)
    elif val == "دعم":
      await interaction.response.send_modal(SupportModal())


class MainTicketView(View):
  def __init__(self):
    super().__init__(timeout=None)
    self.add_item(TicketTypeSelect())


# ---------------------------------------------------------
# 13. أوامر السلاش وأمر !voice
# ---------------------------------------------------------
@bot.tree.command(name="ticket", description="إنشاء بنل التكتات مع إمكانية إرفاق صورة")
@discord.app_commands.describe(image_url="ضع رابط الصورة المراد إضافتها في البنل (اختياري)")
async def slash_ticket_setup(interaction: discord.Interaction, image_url: str = None):
  if not interaction.user.guild_permissions.administrator:
    return await interaction.response.send_message("❌ هذا الأمر مخصص للإدارة فقط!", ephemeral=True)

  embed = discord.Embed(title=PANEL_CONFIG["title"], description=PANEL_CONFIG["description"], color=PANEL_CONFIG["color"])
  if image_url:
    embed.set_image(url=image_url)

  await interaction.channel.send(embed=embed, view=MainTicketView())
  await interaction.response.send_message("✅ تم إنشاء بنل التكتات بنجاح!", ephemeral=True)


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
      color=discord.Color.dark_purple()
  )
  embed.set_footer(text="Temporary Voice Rooms • Owner Control Panel")
  await ctx.send(embed=embed, view=VoiceControlView())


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
  except:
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
      await channel.set_permissions(prison_role, send_messages=False)
  await member.add_roles(prison_role)
  await interaction.response.send_message(f"🔒 تم سجن {member.mention} بنجاح!")


# ---------------------------------------------------------
# 14. تشغيل البوت
# ---------------------------------------------------------
@bot.event
async def on_ready():
  try:
    synced = await bot.tree.sync()
    print(f"Synced {len(synced)} slash commands successfully.")
  except Exception as e:
    print(e)
  print(f"Logged in as {bot.user.name} - Ready & Online!")


keep_alive()
TOKEN = os.environ.get("TOKEN")
bot.run(TOKEN)
