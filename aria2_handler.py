import asyncio
import os
import re
import logging

logger = logging.getLogger(__name__)

class Aria2Handler:
    def __init__(self, download_dir="downloads"):
        self.download_dir = os.path.abspath(download_dir)
        if not os.path.exists(self.download_dir):
            os.makedirs(self.download_dir)

    async def download_magnet(self, magnet_link, status_callback=None):
        """Downloads a magnet link using aria2c."""
        # We use a unique directory for each download to avoid confusion
        import uuid
        job_id = str(uuid.uuid4())[:8]
        job_dir = os.path.join(self.download_dir, job_id)
        os.makedirs(job_dir, exist_ok=True)

        cmd = [
            "aria2c",
            "--dir", job_dir,
            "--seed-time=0",
            "--summary-interval=1",
            "--follow-torrent=mem",
            "--bt-stop-timeout=300",
            magnet_link
        ]
        
        process = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE
        )
        
        # Regex to match aria2 progress: [#hash 1.2MiB/4.5MiB(26%) CN:1 DL:1.2MiB ETA:2s]
        progress_re = re.compile(r"\((\d+)%\)")
        
        last_percent = -1
        while True:
            line = await process.stdout.readline()
            if not line:
                break
            
            output = line.decode().strip()
            match = progress_re.search(output)
            if match and status_callback:
                percent = int(match.group(1))
                if percent != last_percent:
                    await status_callback(f"Downloading: {percent}%")
                    last_percent = percent
        
        await process.wait()
        
        # Find the downloaded file(s)
        files = []
        for root, _, filenames in os.walk(job_dir):
            for filename in filenames:
                if not filename.endswith(".aria2"):
                    files.append(os.path.join(root, filename))
        
        if files:
            # If multiple files, return the largest one (usually the video)
            files.sort(key=lambda x: os.path.getsize(x), reverse=True)
            return files[0]
        return None

    def cleanup(self, path=None):
        """Removes downloaded files."""
        if path and os.path.exists(path):
            if os.path.isfile(path):
                os.remove(path)
                # Also try to remove the directory if empty
                try:
                    os.rmdir(os.path.dirname(path))
                except:
                    pass
            elif os.path.isdir(path):
                import shutil
                shutil.rmtree(path)
        else:
            # Clean all
            import shutil
            if os.path.exists(self.download_dir):
                shutil.rmtree(self.download_dir)
                os.makedirs(self.download_dir)
