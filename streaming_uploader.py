import asyncio
import os
import logging
import aiohttp
from pyrogram import Client

logger = logging.getLogger(__name__)

class StreamingUploader:
    def __init__(self, client: Client, channel_id: int):
        self.client = client
        self.channel_id = channel_id

    async def upload_file(self, url_or_path, title, progress_callback=None):
        """
        Streams a file from a URL or path to Telegram with progress tracking.
        If a URL is provided, it streams without saving to disk (Koyeb Stealth).
        """
        async def progress(current, total):
            if progress_callback:
                percent = int(current * 100 / total)
                await progress_callback(f"Streaming to Telegram: {percent}%")

        try:
            if url_or_path.startswith("http"):
                # Real stealth: Stream from URL to Telegram
                # Pyrogram's send_document can take a URL, and its servers will fetch it.
                # This is the ultimate stealth as Koyeb never sees the data.
                await self.client.send_document(
                    chat_id=self.channel_id,
                    document=url_or_path,
                    file_name=title,
                    caption=f"🎬 **{title}**\n\nUploaded via Stealth Bridge",
                    progress=progress
                )
                return True
            else:
                # Fallback for local path (if used)
                if not os.path.exists(url_or_path):
                    return False
                await self.client.send_document(
                    chat_id=self.channel_id,
                    document=url_or_path,
                    file_name=title,
                    caption=f"🎬 **{title}**",
                    progress=progress
                )
                return True
        except Exception as e:
            logger.error(f"Streaming upload failed: {e}")
            return False
