"""
SMC Trading Bot - Main Orchestrator
24/7 trading signal detection system.
"""
import asyncio
import signal
import sys
from datetime import datetime, timedelta
from typing import List
import time

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from config.settings import (
    ALL_SYMBOLS, TIMEFRAMES, SCAN_INTERVAL,
    DAILY_SUMMARY_TIME, SCORE_THRESHOLDS
)
from src.data_fetcher import get_fetcher
from src.smc_analyzer import get_analyzer
from src.news_filter import get_news_filter
from src.telegram_bot import get_notifier
from src.alert_manager import get_alert_manager


class SMCTradingBot:
    """Main trading bot orchestrator."""

    def __init__(self):
        self.fetcher = get_fetcher()
        self.analyzer = get_analyzer()
        self.news_filter = get_news_filter()
        self.notifier = get_notifier()
        self.alert_manager = get_alert_manager()

        self.scheduler = AsyncIOScheduler()
        self.running = False

        self.today_signals: List = []
        self.last_summary_date = datetime.utcnow().date()

        self.scans_completed = 0
        self.signals_found = 0

    async def start(self):
        """Start the bot and all scheduled tasks."""
        print("=" * 60)
        print("SMC TRADING BOT STARTING")
        print("=" * 60)
        print("Time: " + datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S UTC'))
        print("Symbols: " + str(len(ALL_SYMBOLS)))
        print("Timeframes: " + str(list(TIMEFRAMES.keys())))
        print("Min Grade: A (" + str(SCORE_THRESHOLDS['A']) + "+ score)")
        print("-" * 60)

        # Send startup message to Telegram
        await self.notifier.send_startup_message()

        # Schedule market scan every 5 minutes
        self.scheduler.add_job(
            self.scan_markets,
            'interval',
            seconds=SCAN_INTERVAL,
            id='market_scan',
            replace_existing=True
        )

        # Schedule daily summary at midnight UTC
        hour, minute = DAILY_SUMMARY_TIME.split(':')
        self.scheduler.add_job(
            self.send_daily_summary,
            CronTrigger(hour=int(hour), minute=int(minute)),
            id='daily_summary',
            replace_existing=True
        )

        # Start scheduler
        self.scheduler.start()
        self.running = True

        print("[BOT] Scheduler started")
        print("[BOT] Scan interval: Every 5 minutes")
        print("[BOT] Daily summary: " + DAILY_SUMMARY_TIME + " UTC")
        print("-" * 60)

        # Run initial scan immediately
        await self.scan_markets()

        # Keep running
        try:
            while self.running:
                await asyncio.sleep(1)
        except asyncio.CancelledError:
            pass
        finally:
            await self.stop()

    async def stop(self):
        """Gracefully stop the bot."""
        print("[BOT] Shutting down...")
        self.running = False
        self.scheduler.shutdown()
        print("[BOT] Scheduler stopped")
        print("[BOT] Goodbye")

    async def scan_markets(self):
        """Main market scanning loop."""
        scan_start = time.time()
        self.scans_completed += 1

        print("")
        print("[SCAN #" + str(self.scans_completed) + "] " + datetime.utcnow().strftime('%H:%M:%S UTC'))
        print("-" * 40)

        # Check if news blackout is active (global check)
        if self.news_filter.is_high_impact_time():
            print("[SCAN] NEWS BLACKOUT ACTIVE - Skipping alerts")
            blackout = True
        else:
            blackout = False

        new_signals = []

        for symbol in ALL_SYMBOLS:
            try:
                # Fetch multi-timeframe data
                mtf_data = self.fetcher.fetch_multi_timeframe(symbol)

                if mtf_data is None:
                    continue

                # Analyze each timeframe
                for tf_key, df in mtf_data.items():
                    if df is None or len(df) < 20:
                        continue

                    # Run SMC analysis
                    setup = self.analyzer.analyze(df, symbol, tf_key)

                    if setup is None:
                        continue

                    # Check if meets minimum grade
                    if setup.score < SCORE_THRESHOLDS["A"]:
                        continue

                    # Generate unique signature for deduplication
                    sig = symbol + "_" + tf_key + "_" + setup.direction + "_" + str(setup.score) + "_" + setup.timestamp.strftime('%H%M')

                    # Check alert manager
                    if not self.alert_manager.can_alert(symbol, sig):
                        continue

                    # Check symbol-specific news blackout
                    if not blackout and self.news_filter.is_high_impact_time(symbol):
                        print("[SCAN] News blackout for " + symbol + " - alert suppressed")
                        continue

                    # Valid signal - record and alert
                    self.alert_manager.record_alert(symbol, sig)
                    self.signals_found += 1
                    new_signals.append(setup)

                    if not blackout:
                        await self.notifier.send_alert(setup)
                        print("[ALERT] " + setup.grade + " " + setup.direction.upper() + " " + symbol + " @ " + str(setup.score) + "pts")
                    else:
                        print("[FOUND] " + setup.grade + " " + setup.direction.upper() + " " + symbol + " @ " + str(setup.score) + "pts (blackout - no alert)")

                    # Small delay to avoid rate limits
                    await asyncio.sleep(0.5)

            except Exception as e:
                print("[ERROR] Failed to scan " + symbol + ": " + str(e))
                continue

        # Add to daily tracking
        self.today_signals.extend(new_signals)

        # Reset daily signals at midnight
        current_date = datetime.utcnow().date()
        if current_date != self.last_summary_date:
            self.today_signals = []
            self.last_summary_date = current_date

        scan_duration = time.time() - scan_start
        print("[SCAN] Complete in " + str(round(scan_duration, 1)) + "s | Signals: " + str(len(new_signals)) + " | Total today: " + str(len(self.today_signals)))

    async def send_daily_summary(self):
        """Send daily summary of all signals."""
        print("")
        print("[DAILY SUMMARY] Generating...")

        await self.notifier.send_daily_summary(self.today_signals)

        # Reset for next day
        self.today_signals = []
        self.last_summary_date = datetime.utcnow().date()

        print("[DAILY SUMMARY] Sent and reset")


# Signal handlers for graceful shutdown
def setup_signal_handlers(bot: SMCTradingBot):
    """Setup handlers for SIGINT and SIGTERM."""
    def handle_signal(sig, frame):
        print("[SIGNAL] Received signal " + str(sig))
        asyncio.create_task(bot.stop())
        sys.exit(0)

    signal.signal(signal.SIGINT, handle_signal)
    signal.signal(signal.SIGTERM, handle_signal)


async def main():
    """Main entry point."""
    bot = SMCTradingBot()
    setup_signal_handlers(bot)
    await bot.start()


if __name__ == "__main__":
    asyncio.run(main())
