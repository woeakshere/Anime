import os
import asyncio
import logging
from pyrogram import Client, filters
from pyrogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from pyrogram.errors import FloodWait
from scraper import NyaaScraper
from mega_handler import MegaHandler
from streaming_uploader import StreamingUploader
from dotenv import load_dotenv
from fastapi import FastAPI
import uvicorn

# Configure Logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

load_dotenv()

# Configuration
API_ID = os.getenv("API_ID")
API_HASH = os.getenv("API_HASH")
BOT_TOKEN = os.getenv("BOT_TOKEN")
MEGA_EMAIL = os.getenv("MEGA_EMAIL")
MEGA_PASSWORD = os.getenv("MEGA_PASSWORD")
CHANNELS_ID_STR = os.getenv("CHANNELS_ID", "0")

if CHANNELS_ID_STR.startswith("-100"):
    CHANNELS_ID = int(CHANNELS_ID_STR)
else:
    CHANNELS_ID = int(f"-100{CHANNELS_ID_STR}") if CHANNELS_ID_STR != "0" else 0

ADMINS_ID = [int(x) for x in os.getenv("ADMINS_ID", "").split(",") if x.strip()]
PORT = int(os.getenv("PORT", 8000))
DNS_PRIMARY = os.getenv("DNS_PRIMARY", "1.1.1.1")

# Initialize Components
# Using a unique session name to prevent conflict with other instances
# Using a highly unique session name to ensure no other instance is interfering
app = Client("unique_anime_stealth_v2_8245953719", api_id=API_ID, api_hash=API_HASH, bot_token=BOT_TOKEN)
scraper = NyaaScraper(dns_server=DNS_PRIMARY)
mega = MegaHandler(MEGA_EMAIL, MEGA_PASSWORD)
uploader = StreamingUploader(app, CHANNELS_ID)

# Health check for Koyeb
server = FastAPI()

@server.get("/")
def health_check():
    return {"status": "running"}

# Helper for FloodWait
async def safe_edit(message, text, reply_markup=None):
    try:
        return await message.edit_text(text, reply_markup=reply_markup)
    except FloodWait as e:
        await asyncio.sleep(e.value)
        return await message.edit_text(text, reply_markup=reply_markup)
    except Exception as e:
        logger.error(f"Edit error: {e}")

# Security Filter
async def admin_filter(_, __, message):
    # Log incoming message for debugging
    user_id = message.from_user.id if message.from_user else "Unknown"
    logger.info(f"Incoming message from {user_id} in chat {message.chat.id}")
    
    # Allow if it's from an authorized user
    if message.from_user and message.from_user.id in ADMINS_ID:
        return True
    # Allow if it's a post from your authorized channel
    if message.chat and message.chat.id == CHANNELS_ID:
        return True
    return False

@app.on_message(filters.command("start"))
async def start_cmd(client, message):
    if not await admin_filter(client, None, message):
        return
    logger.info(f"Start command received in chat {message.chat.id}")
    await message.reply_text("🛡️ **Admin Authorized**\nUse /dl <anime name> to search.")

@app.on_message(filters.command("dl"))
async def search_cmd(client, message):
    if not await admin_filter(client, None, message):
        return
    logger.info(f"DL command received in chat {message.chat.id}")
    if len(message.command) < 2:
        await message.reply_text("Usage: /dl <anime name>")
        return
    
    query = " ".join(message.command[1:])
    status_msg = await client.send_message(chat_id=message.chat.id, text=f"🔍 Searching for '{query}'...")
    
    results = scraper.search(query)
    if not results:
        await safe_edit(status_msg, "❌ No results found.")
        return
    
    buttons = []
    for i, res in enumerate(results):
        display_title = (res['title'][:40] + '...') if len(res['title']) > 40 else res['title']
        buttons.append([InlineKeyboardButton(f"{display_title} ({res['size']})", callback_data=f"dl_{i}")])
    
    if not hasattr(app, 'search_cache'):
        app.search_cache = {}
    
    # Cache by both user and chat to be safe
    if message.from_user:
        app.search_cache[message.from_user.id] = results
    app.search_cache[message.chat.id] = results
    
    await safe_edit(status_msg, "✅ Select a title:", reply_markup=InlineKeyboardMarkup(buttons))

@app.on_callback_query(filters.regex(r"^dl_(\d+)$"))
async def handle_download(client, callback_query):
    # Security check for callback queries
    if callback_query.from_user.id not in ADMINS_ID:
        await callback_query.answer("Unauthorized.", show_alert=True)
        return

    index = int(callback_query.matches[0].group(1))
    user_id = callback_query.from_user.id
    
    # Check cache for the user or the chat
    cache_key = user_id
    if not hasattr(app, 'search_cache') or cache_key not in app.search_cache:
        # If not in user cache, try checking if it's in chat cache (for channel button clicks)
        cache_key = callback_query.message.chat.id
        
    if not hasattr(app, 'search_cache') or cache_key not in app.search_cache:
        await callback_query.answer("Session expired.", show_alert=True)
        return
    
    selected = app.search_cache[cache_key][index]
    await safe_edit(callback_query.message, f"🚀 **Processing**: {selected['title']}\nStealth Remote Transfer initiated...")
    
    asyncio.create_task(process_transfer(client, callback_query.message, selected))

async def process_transfer(client, status_msg, anime_info):
    file_handle = None
    try:
        await safe_edit(status_msg, f"⏳ **Phase 1**: Initiating MEGA Remote Upload...")
        
        transfer_id = mega.start_remote_upload(anime_info['magnet'])
        
        async def update_status(text):
            await safe_edit(status_msg, f"⏳ **Phase 1**: {text}\nTitle: {anime_info['title']}")

        file_handle = await mega.monitor_transfer(transfer_id, update_status)
        
        await safe_edit(status_msg, f"🔗 **Phase 2**: Generating Stream Link from MEGA...")
        stream_url = mega.get_public_link(file_handle)
        
        await safe_edit(status_msg, f"📤 **Phase 3**: Streaming to Telegram Channel...")
        
        async def upload_progress(text):
            await safe_edit(status_msg, f"📤 **Phase 3**: {text}")

        success = await uploader.upload_file(stream_url, anime_info['title'], upload_progress)
        
        if success:
            await safe_edit(status_msg, f"✅ **Finished!**\n\nTitle: {anime_info['title']}\nSize: {anime_info['size']}\n\nStealth transfer complete. Check your channel!")
        else:
            raise Exception("Telegram streaming failed.")
            
    except Exception as e:
        logger.error(f"Process error: {e}")
        await safe_edit(status_msg, f"❌ Error: {str(e)}")
    finally:
        if file_handle:
            mega.delete_file(file_handle)

async def main():
    await app.start()
    logger.info("Bot started in Stealth Mode.")
    config = uvicorn.Config(server, host="0.0.0.0", port=PORT)
    server_task = uvicorn.Server(config)
    await server_task.serve()

if __name__ == "__main__":
    asyncio.run(main())
