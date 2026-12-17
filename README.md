# Drax Telegram AI Bot

Drax is a Russian-language Telegram assistant powered by Google Gemini.

## Features

- AI chat with per-user SQLite context
- Step-by-step coding and study help
- Voice, photo, and video-note analysis
- One-time Telegram registration
- Admin notification after registration
- `/account`, `/start`, `/help`, `/new`, `/code`, and `/ideas` commands

## Requirements

- Python 3.10+
- Telegram bot token from BotFather
- Google Gemini API key

## Setup

1. Create a virtual environment:

   python -m venv venv

2. Install dependencies:

   venv\Scripts\pip install -r requirements.txt

3. Create `.env` from `.env.example` and fill in real values.

4. Start the bot:

   venv\Scripts\python root.py

## Commands

- `/start` - welcome and registration
- `/help` - show available capabilities
- `/new` - clear chat history
- `/account` - show registered account data
- `/code` - write or review code
- `/ideas` - generate ideas or text structure

## Security

Never commit `.env`, database files, bot tokens, API keys, or personal registration
data. The `.gitignore` excludes local secrets and runtime data.
