import logging
import os
import json
import asyncio
import random
import string
from datetime import timedelta

from telegram import Update
from telegram.ext import (
    ApplicationBuilder, CommandHandler, MessageHandler,
    ContextTypes, filters, ConversationHandler
)

# ===== CONFIG =====
# IMPORTANT: Replace with your actual Bot Token and other details.
BOT_TOKEN = os.getenv("BOT_TOKEN")
STORE_CHANNEL_ID = -1002893816996  # Your channel ID to save files
DATA_FILE = "file_data.json"
USER_DATA_FILE = "users.json"
BANNED_USERS_FILE = "banned_users.json"
USER_FILES_FILE = "user_files.json"
ADMIN_ID = 7251749429 # Your Telegram User ID
BOT_USERNAME = "XFilesStoreBot"  # Your bot's username without the '@'

# ===== LOGGING =====
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# ===== FILE INIT =====
for fpath, default in [
    (DATA_FILE, {}),
    (USER_DATA_FILE, []),
    (BANNED_USERS_FILE, []),
    (USER_FILES_FILE, {})
]:
    if not os.path.exists(fpath):
        with open(fpath, "w", encoding="utf-8") as fp:
            json.dump(default, fp)

# ===== HELPERS =====
def safe_load_json(path, default):
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
            if not isinstance(data, type(default)):
                return default
            return data
    except (json.JSONDecodeError, FileNotFoundError):
        return default

def safe_save_json(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

def generate_code(length: int = 18) -> str:
    chars = string.ascii_letters + string.digits
    return ''.join(random.choices(chars, k=length))

def add_user(user_id: int):
    users = safe_load_json(USER_DATA_FILE, [])
    if user_id not in users:
        users.append(user_id)
        safe_save_json(USER_DATA_FILE, users)

def is_banned(user_id: int) -> bool:
    banned = safe_load_json(BANNED_USERS_FILE, [])
    return user_id in banned

def ban_user(user_id: int) -> bool:
    banned = safe_load_json(BANNED_USERS_FILE, [])
    if user_id not in banned:
        banned.append(user_id)
        safe_save_json(BANNED_USERS_FILE, banned)
        return True
    return False

def unban_user(user_id: int) -> bool:
    banned = safe_load_json(BANNED_USERS_FILE, [])
    if user_id in banned:
        banned.remove(user_id)
        safe_save_json(BANNED_USERS_FILE, banned)
        return True
    return False

def save_file_data(code: str, info: dict):
    data = safe_load_json(DATA_FILE, {})
    data[code] = info
    safe_save_json(DATA_FILE, data)

def get_file_data(code: str):
    data = safe_load_json(DATA_FILE, {})
    return data.get(code)

def delete_file_data(code: str) -> bool:
    data = safe_load_json(DATA_FILE, {})
    if code in data:
        del data[code]
        safe_save_json(DATA_FILE, data)
        return True
    return False

def count_users() -> int:
    return len(safe_load_json(USER_DATA_FILE, []))

def count_banned() -> int:
    return len(safe_load_json(BANNED_USERS_FILE, []))

def count_files() -> int:
    return len(safe_load_json(DATA_FILE, {}))

def add_file_to_user(user_id: int, file_code: str):
    user_files = safe_load_json(USER_FILES_FILE, {})
    files_list = user_files.get(str(user_id), [])
    if file_code not in files_list:
        files_list.append(file_code)
    user_files[str(user_id)] = files_list
    safe_save_json(USER_FILES_FILE, user_files)

def remove_file_from_user(user_id: int, file_code: str):
    user_files = safe_load_json(USER_FILES_FILE, {})
    files_list = user_files.get(str(user_id), [])
    if file_code in files_list:
        files_list.remove(file_code)
    user_files[str(user_id)] = files_list
    safe_save_json(USER_FILES_FILE, user_files)

def get_user_files(user_id: int):
    user_files = safe_load_json(USER_FILES_FILE, {})
    return user_files.get(str(user_id), [])

def human_size(num_bytes: int) -> str:
    if num_bytes is None: return "Unknown"
    units = ["B", "KB", "MB", "GB", "TB"]
    size = float(num_bytes)
    for u in units:
        if size < 1024 or u == "TB":
            return f"{size:.2f} {u}"
        size /= 1024.0
    return f"{size:.2f} TB"

# ===== BOT HANDLERS =====

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if is_banned(user.id):
        await update.message.reply_text("🚫 You are banned from using this bot.")
        return

    if context.args and len(context.args) > 0:
        code = context.args[0]
        await retrieve_and_send_file(update, context, code)
        return

    add_user(user.id)
    await update.message.reply_text(
        "👋 Welcome to the File Storage Bot!\n\n"
        "📤 **To save a single file:** Just send it to me.\n\n"
        "📦 **To create a bundle of multiple files:**\n"
        "1. Send /bundle to start.\n"
        "2. Send all your files.\n"
        "3. Send /finish to get a single link for all of them.\n\n"
        "🔗 Send me any file or bundle link to retrieve your items."
    )

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    help_text = (
        "🤖 **Bot Commands**\n\n"
        "/start - Start the bot\n"
        "/help - Show this help message\n\n"
        "🗂️ **File Management**\n"
        "/myfiles - List all your uploaded files and bundles\n\n"
        "📦 **Bundling**\n"
        "/bundle - Start creating a bundle of multiple files\n"
        "/finish - Finish creating the bundle and get the link\n"
        "/cancel - Cancel the current bundle creation process\n\n"
        "👑 **Admin Commands**\n"
        "/broadcast <message> - Send a message to all users\n"
        "/ban <user_id> - Ban a user\n"
        "/unban <user_id> - Unban a user\n"
        "/listfiles - List all stored file codes\n"
        "/deletefile <file_code> - Delete a file or bundle by code\n"
        "/stats - Show bot statistics"
    )
    await update.message.reply_text(help_text, parse_mode="Markdown")

async def handle_file(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    user_id = user.id
    if is_banned(user_id):
        await update.message.reply_text("🚫 You are banned from using this bot.")
        return
    add_user(user_id)

    message = update.message
    is_bundling = context.user_data.get('is_bundling', False)

    # Extract file info from message
    doc = message.document
    photo = message.photo[-1] if message.photo else None
    video = message.video
    audio = message.audio
    sticker = message.sticker
    animation = message.animation
    voice = message.voice
    
    file_id = file_type = file_name = None

    if doc:
        file_id, file_type, file_name = doc.file_id, "document", doc.file_name
    elif photo:
        file_id, file_type, file_name = photo.file_id, "photo", "photo.jpg"
    elif video:
        file_id, file_type, file_name = video.file_id, "video", video.file_name or "video.mp4"
    elif audio:
        file_id, file_type, file_name = audio.file_id, "audio", audio.file_name or "audio.mp3"
    elif sticker:
        file_id, file_type, file_name = sticker.file_id, "sticker", "sticker.webp"
    elif animation:
        file_id, file_type, file_name = animation.file_id, "animation", animation.file_name or "animation.mp4"
    elif voice:
        file_id, file_type, file_name = voice.file_id, "voice", "voice.ogg"
    else:
        await message.reply_text("❌ Unsupported file type.")
        return

    # Get file size
    try:
        tfile = await context.bot.get_file(file_id)
        total_bytes = tfile.file_size or 0
    except Exception as e:
        logger.warning(f"Could not get file size for file_id {file_id}: {e}")
        total_bytes = 0

    # Save file and generate code
    code = generate_code(18)
    save_file_data(code, {
        "file_id": file_id, "type": file_type, "user_id": user_id,
        "file_name": file_name, "size_bytes": int(total_bytes)
    })
    add_file_to_user(user_id, code)
    
    # Store file in the channel (optional, but good for backup)
    try:
        user_info = f"User: @{user.username} ({user_id})"
        await context.bot.forward_message(
            chat_id=STORE_CHANNEL_ID,
            from_chat_id=message.chat_id,
            message_id=message.message_id
        )
        await context.bot.send_message(STORE_CHANNEL_ID, user_info)
    except Exception as e:
        logger.error(f"Could not forward file to store channel: {e}")

    if is_bundling:
        context.user_data['current_bundle'].append(code)
        count = len(context.user_data['current_bundle'])
        await message.reply_text(f"✅ **{file_name}** added to bundle ({count} files total).")
    else:
        link = f"https://t.me/{BOT_USERNAME}?start={code}"
        size_text = human_size(total_bytes)
        final_text = (
            f"✅ <b>File Uploaded</b>\n"
            f"📁 <b>File Name:</b> {file_name}\n"
            f"🗂️ <b>File Size:</b> {size_text}\n\n"
            f"🔗 <b>Shareable Link:</b>\n<code>{link}</code>"
        )
        await message.reply_text(final_text, parse_mode="HTML", disable_web_page_preview=True)

async def send_telegram_file(update: Update, context: ContextTypes.DEFAULT_TYPE, file_info: dict):
    try:
        ftype = file_info.get("type")
        fid = file_info.get("file_id")
        chat_id = update.effective_chat.id

        if ftype == "document": await context.bot.send_document(chat_id, document=fid)
        elif ftype == "photo": await context.bot.send_photo(chat_id, photo=fid)
        elif ftype == "video": await context.bot.send_video(chat_id, video=fid)
        elif ftype == "audio": await context.bot.send_audio(chat_id, audio=fid)
        elif ftype == "sticker": await context.bot.send_sticker(chat_id, sticker=fid)
        elif ftype == "animation": await context.bot.send_animation(chat_id, animation=fid)
        elif ftype == "voice": await context.bot.send_voice(chat_id, voice=fid)
        else: await update.message.reply_text(f"❌ Unknown file type for file ID: {fid}")
    except Exception as e:
        logger.error(f"Error sending file with info {file_info}: {e}")
        await update.message.reply_text(f"⚠️ Failed to retrieve a file. It might have been deleted or the bot lacks permissions.")

async def retrieve_and_send_file(update: Update, context: ContextTypes.DEFAULT_TYPE, code: str):
    user_id = update.effective_user.id
    if is_banned(user_id):
        await update.message.reply_text("🚫 You are banned from using this bot.")
        return
    add_user(user_id)

    file_info = get_file_data(code)
    if not file_info:
        await update.message.reply_text("❌ File not found or invalid code.")
        return

    if file_info.get("type") == "bundle":
        file_codes = file_info.get("files", [])
        if not file_codes:
            await update.message.reply_text("This bundle is empty.")
            return

        await update.message.reply_text(f"📦 Found a bundle with {len(file_codes)} file(s). Sending them now...")
        await asyncio.sleep(1)

        for individual_code in file_codes:
            individual_file_info = get_file_data(individual_code)
            if individual_file_info:
                await send_telegram_file(update, context, individual_file_info)
                await asyncio.sleep(0.8)
            else:
                await context.bot.send_message(
                    update.effective_chat.id, f"⚠️ Could not find a file with code: `{individual_code}`", parse_mode="Markdown")
    else:
        await send_telegram_file(update, context, file_info)

async def retrieve_by_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    code = (update.message.text or "").strip()
    await retrieve_and_send_file(update, context, code)

# --- BUNDLE COMMANDS ---
async def start_bundle(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data['is_bundling'] = True
    context.user_data['current_bundle'] = []
    await update.message.reply_text(
        "📦 **Bundle Mode Started**\n\n"
        "Send me all the files (photos, videos, documents, etc.) you want to add.\n\n"
        "When you are finished, send the /finish command."
    )

async def finish_bundle(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.user_data.get('is_bundling'):
        await update.message.reply_text("You are not in bundle mode. Send /bundle to start.")
        return

    bundle_files = context.user_data.get('current_bundle', [])
    if not bundle_files:
        await update.message.reply_text("You haven't added any files to the bundle. Send some files first.")
        return

    bundle_code = "B-" + generate_code(17)
    save_file_data(bundle_code, {
        "type": "bundle",
        "files": bundle_files,
        "user_id": update.effective_user.id
    })
    add_file_to_user(update.effective_user.id, bundle_code)

    link = f"https://t.me/{BOT_USERNAME}?start={bundle_code}"
    final_text = (
        f"✅ <b>Bundle Created!</b>\n\n"
        f"🗂️ <b>Files in bundle:</b> {len(bundle_files)}\n\n"
        f"🔗 <b>Shareable Link:</b>\n<code>{link}</code>"
    )
    await update.message.reply_text(final_text, parse_mode="HTML", disable_web_page_preview=True)
    
    # Cleanup state
    del context.user_data['is_bundling']
    del context.user_data['current_bundle']

async def cancel_bundle(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.user_data.get('is_bundling'):
        await update.message.reply_text("You are not in bundle mode.")
        return
        
    # Cleanup state
    del context.user_data['is_bundling']
    if 'current_bundle' in context.user_data:
        del context.user_data['current_bundle']
        
    await update.message.reply_text("❌ Bundle creation cancelled.")

# --- OTHER COMMANDS ---
async def myfiles(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if is_banned(user_id):
        await update.message.reply_text("🚫 You are banned from using this bot.")
        return
    add_user(user_id)

    codes = get_user_files(user_id)
    if not codes:
        await update.message.reply_text("ℹ️ You have no files or bundles saved.")
        return

    data = safe_load_json(DATA_FILE, {})
    lines = []
    for code in codes:
        f = data.get(code)
        if f:
            typ = f.get("type", "unknown")
            link = f"https://t.me/{BOT_USERNAME}?start={code}"
            if typ == "bundle":
                count = len(f.get("files", []))
                lines.append(f"📦 <b>Bundle ({count} files)</b>: <code>{code}</code>\n   🔗 {link}")
            else:
                name = f.get("file_name", "N/A")
                lines.append(f"📄 <b>{name}</b>: <code>{code}</code>\n   🔗 {link}")
        else:
            lines.append(f"❓ <code>{code}</code> - [Deleted or Missing]")

    text = "📁 <b>Your Uploaded Files & Bundles:</b>\n\n" + "\n\n".join(lines)
    await update.message.reply_text(text, parse_mode="HTML", disable_web_page_preview=True)

# --- ADMIN COMMANDS ---
async def admin_only_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
     if update.effective_user.id != ADMIN_ID:
        await update.message.reply_text("❌ You are not authorized to use this command.")
        return True
     return False

async def broadcast(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if await admin_only_command(update, context): return
    if not context.args:
        await update.message.reply_text("⚠️ Usage: /broadcast <message>")
        return

    text = " ".join(context.args)
    msg_to_send = update.message.reply_to_message or text

    await update.message.reply_text("📢 Sending broadcast...")

    users = safe_load_json(USER_DATA_FILE, [])
    count_ok, count_err = 0, 0
    for uid in users:
        try:
            if isinstance(msg_to_send, str):
                 await context.bot.send_message(chat_id=uid, text=msg_to_send)
            else:
                 await msg_to_send.copy(chat_id=uid)
            count_ok += 1
            await asyncio.sleep(0.07)
        except Exception as e:
            count_err +=1
            logger.error(f"Failed to send broadcast to user {uid}: {e}")
            
    await update.message.reply_text(f"✅ Broadcast sent to {count_ok} users.\n❌ Failed for {count_err} users.")

async def ban_user_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if await admin_only_command(update, context): return
    if not context.args:
        await update.message.reply_text("⚠️ Usage: /ban <user_id>")
        return
    try:
        uid = int(context.args[0])
        if ban_user(uid): await update.message.reply_text(f"🚫 User {uid} banned.")
        else: await update.message.reply_text(f"ℹ️ User {uid} is already banned.")
    except (ValueError, IndexError):
        await update.message.reply_text("❌ Invalid user ID.")

async def unban_user_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if await admin_only_command(update, context): return
    if not context.args:
        await update.message.reply_text("⚠️ Usage: /unban <user_id>")
        return
    try:
        uid = int(context.args[0])
        if unban_user(uid): await update.message.reply_text(f"✅ User {uid} unbanned.")
        else: await update.message.reply_text(f"ℹ️ User {uid} was not banned.")
    except (ValueError, IndexError):
        await update.message.reply_text("❌ Invalid user ID.")

async def delete_file_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if await admin_only_command(update, context): return
    if not context.args:
        await update.message.reply_text("⚠️ Usage: /deletefile <file_code>")
        return
    code = context.args[0]
    data = safe_load_json(DATA_FILE, {})
    owner_id = data.get(code, {}).get("user_id")

    if delete_file_data(code):
        if owner_id:
            remove_file_from_user(owner_id, code)
        await update.message.reply_text(f"✅ Item <code>{code}</code> deleted.", parse_mode="HTML")
    else:
        await update.message.reply_text("❌ Item code not found.")

async def stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if await admin_only_command(update, context): return
    await update.message.reply_text(
        f"📊 **Bot Statistics**:\n\n"
        f"👥 Total Users: {count_users()}\n"
        f"🚫 Banned Users: {count_banned()}\n"
        f"📂 Stored Items (Files + Bundles): {count_files()}",
        parse_mode="Markdown"
    )

def main():
    """Start the bot."""
    app = ApplicationBuilder().token(BOT_TOKEN).build()

    # User commands
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("myfiles", myfiles))
    
    # Bundle commands
    app.add_handler(CommandHandler("bundle", start_bundle))
    app.add_handler(CommandHandler("finish", finish_bundle))
    app.add_handler(CommandHandler("cancel", cancel_bundle))

    # Admin commands
    app.add_handler(CommandHandler("broadcast", broadcast))
    app.add_handler(CommandHandler("ban", ban_user_cmd))
    app.add_handler(CommandHandler("unban", unban_user_cmd))
    app.add_handler(CommandHandler("deletefile", delete_file_cmd))
    app.add_handler(CommandHandler("stats", stats))
    
    # Message handlers
    app.add_handler(MessageHandler(
        filters.Document.ALL | filters.PHOTO | filters.VIDEO | filters.AUDIO |
        filters.VOICE | filters.Sticker.ALL | filters.ANIMATION, handle_file
    ))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, retrieve_by_text))

    print("✅ Bot is running...")
    app.run_polling()

if __name__ == "__main__":
    main()
