# SMC Trading Bot

**24/7 Smart Money Concepts Trading Signal Bot**

Scans 26 markets for A/A+ grade SMC setups. All prices quoted in USD. Real-time data.

---

## Data Sources (All Real-Time, All USD)

| Market | Source | Quote | Quality |
|--------|--------|-------|---------|
| Forex | OANDA Practice API | USD | Real-time, institutional |
| Indices | OANDA CFDs | USD | Real-time, no delay |
| Crypto | Coinbase Exchange API | USD | Real-time, exchange-direct |

**No USDT. No delayed data. Everything is USD-quoted and real-time.**

---

## Setup

### Step 1: Telegram Bot
1. Search **@BotFather** → `/newbot`
2. Copy **token**
3. Search **@userinfobot** → Copy **Chat ID**

### Step 2: OANDA Practice Account
1. **oanda.com/demo-account** → Free signup
2. Account Management → Manage API Access
3. Copy **API Token** and **Account ID**

### Step 3: GitHub + Render
1. Create repo `smc-trading-bot`, upload files
2. Render.com → New Web Service → Connect repo
3. Build: `pip install -r requirements.txt`
4. Start: `python app.py`
5. Add env vars: `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `OANDA_API_TOKEN`, `OANDA_ACCOUNT_ID`

---

## Monitored Markets (All USD)

**Forex (12):** EURUSD, GBPUSD, USDJPY, USDCHF, AUDUSD, NZDUSD, USDCAD, EURGBP, EURJPY, GBPJPY, XAUUSD, XAGUSD

**Crypto (10):** BTCUSD, ETHUSD, SOLUSD, XRPUSD, ADAUSD, DOTUSD, LINKUSD, AVAXUSD, MATICUSD, UNIUSD

**Indices (4):** US100, US30, SP500, R2000

---

## Disclaimer

Educational purposes only. Trading carries risk. Max 1% per trade.
