# Gems Mine Bot

A Telegram bot that fetches token price data from DexScreener API and posts milestone updates to a Telegram channel.  
(Current version uses `fetch_token_info.py` as main script.)

## Features
- Fetch token price from DexScreener API.
- Post milestone messages to a target Telegram channel.
- Save reached milestones in `milestones.json`.
- Secure configuration using `.env` file for sensitive info.

## Requirements
- Python 3.12 or newer
- A Telegram bot token (from @BotFather)
- Your Telegram channel/chat ID

## Installation
1. Clone or download this repository.
2. Create a `.env` file in the root folder with:
