# XiaoEr AI Reel Studio on Windows (no Docker)

## First time
1. If the old Docker version is running, stop it: `docker compose -p tufu-reel-studio stop`
2. Copy your old `data` folder and `.env` file (if you have them) into this folder. Keep a second copy of `data` as a backup.
3. Double-click `Install.cmd` (needs internet). For Khmer scripts run `Install.cmd -Khmer`.
4. Restart the Ollama app once, then double-click `Start.cmd`. It opens http://localhost:8091

## Every day
`Start.cmd` starts it, `Stop.cmd` stops it. Telegram bot: `Start.cmd -Telegram`
It does not start by itself when Windows starts.

## Changes from the Docker version
- Ollama runs as the Windows app. Models downloaded inside Docker are not reused.
- The render worker runs inside the web process.
- Image generation, VoxCPM2 and the voice cleaner services are off.
- The browser asks you to sign in again, and unsent drafts and theme choice reset.
- If an old file from your Docker data does not open, it may have a stored `/data/...` path. Keep the Docker copy until you have checked.
- Other guides in this folder still describe the Docker setup in places. This file is the one to follow.
