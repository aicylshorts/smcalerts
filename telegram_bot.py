"""
SMC Trading Bot - Telegram Bot (v20 compatible)
Sends trading alerts and daily summaries via Telegram.
Uses python-telegram-bot v20+ async API.
"""
import asyncio
from telegram import Bot
from telegram.constants import ParseMode
from datetime import datetime
from typing import List, Dict
import traceback

from config.settings import (
    TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, SCORE_THRESHOLDS
)


class TelegramNotifier:
    """
    Sends clean, brief trading alerts to Telegram.
    Compatible with python-telegram-bot v20+ (async).
    """

    def __init__(self):
        self.bot = None
        self.chat_id = TELEGRAM_CHAT_ID
        self._init_bot()

    def _init_bot(self):
        """Initialize bot if token is available."""
        if TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID:
            try:
                self.bot = Bot(token=TELEGRAM_BOT_TOKEN)
                print("[TELEGRAM] Bot initialized successfully")
            except Exception as e:
                print(f"[TELEGRAM] Failed to initialize bot: {e}")
                self.bot = None
        else:
            print("[TELEGRAM] Missing token or chat ID - alerts disabled")
            self.bot = None

    def send_alert(self, setup) -> bool:
        """Send a trading alert (sync wrapper for async)."""
        if not self.bot:
            print("[TELEGRAM] Bot not initialized, alert not sent")
            return False

        try:
            message = self._format_alert(setup)
            # Run async code in sync context
            asyncio.run(self._send_message(message))
            print(f"[TELEGRAM] Alert sent for {setup.symbol}")
            return True

        except Exception as e:
            print(f"[TELEGRAM] Failed to send alert: {e}")
            traceback.print_exc()
            return False

    async def _send_message(self, message: str):
        """Async helper to send message."""
        async with self.bot:
            await self.bot.send_message(
                chat_id=self.chat_id,
                text=message,
                parse_mode=ParseMode.HTML,
                disable_web_page_preview=True
            )

    def _format_alert(self, setup) -> str:
        """Format alert message - brief and professional."""
        direction = "BUY" if setup.direction == "bullish" else "SELL"
        grade_label = "A+" if setup.grade == "A+" else "A"

        entry_low = min(setup.entry_zone)
        entry_high = max(setup.entry_zone)

        lines = [
            f"<b>SIGNAL: {direction} {setup.symbol}</b>",
            f"Grade: {grade_label} | Score: {setup.score}/100",
            f"Timeframe: {setup.timeframe}",
            f"",
            f"<b>ENTRY ZONE:</b> {entry_low:.5f} - {entry_high:.5f}",
            f"<b>STOP LOSS:</b> {setup.stop_loss:.5f}",
            f"",
        ]

        if setup.take_profits:
            lines.append("<b>TAKE PROFITS:</b>")
            for tp in setup.take_profits:
                prob_pct = int(tp['probability'] * 100)
                size_pct = int(tp['position_size'] * 100)
                lines.append(
                    f"  TP{tp['level'][-1]}: {tp['price']:.5f} "
                    f"(R:R {tp['ratio']:.1f}x, Prob: {prob_pct}%, Size: {size_pct}%)"
                )

        lines.extend([
            f"",
            f"<b>CONFLUENCE:</b>",
            f"  Structure: {setup.structure_shift}",
            f"  Order Blocks: {len(setup.order_blocks)}",
            f"  FVGs: {len(setup.fvgs)}",
            f"  Kill Zone: {'YES' if setup.is_kill_zone else 'NO'}",
            f"  R:R: {setup.risk_reward:.2f}x",
            f"",
            f"<b>SETUP TYPE:</b> {setup.structure_shift} + Liquidity Sweep",
        ])

        if setup.liquidity_sweep:
            lines.append(
                f"  Swept: {setup.liquidity_sweep.swept_level}"
            )

        lines.append(f"")
        lines.append(f"Time: {setup.timestamp.strftime('%Y-%m-%d %H:%M UTC')}")
        lines.append(f"---")

        return "\n".join(lines)

    def send_daily_summary(self, signals: List) -> bool:
        """Send daily summary (sync wrapper)."""
        if not self.bot:
            return False

        try:
            message = self._format_summary(signals)
            asyncio.run(self._send_message(message))
            print("[TELEGRAM] Daily summary sent")
            return True

        except Exception as e:
            print(f"[TELEGRAM] Failed to send summary: {e}")
            return False

    def _format_summary(self, signals: List) -> str:
        """Format daily summary message."""
        today = datetime.utcnow().strftime("%Y-%m-%d")

        total = len(signals)
        a_plus = sum(1 for s in signals if s.grade == "A+")
        a_grade = sum(1 for s in signals if s.grade == "A")

        buy_signals = sum(1 for s in signals if s.direction == "bullish")
        sell_signals = sum(1 for s in signals if s.direction == "bearish")

        lines = [
            f"<b>DAILY SUMMARY: {today}</b>",
            f"",
            f"<b>OVERVIEW:</b>",
            f"  Total Signals: {total}",
            f"  A+ Setups: {a_plus}",
            f"  A Setups: {a_grade}",
            f"  BUY Signals: {buy_signals}",
            f"  SELL Signals: {sell_signals}",
            f"",
        ]

        if signals:
            lines.append("<b>SIGNALS BY SYMBOL:</b>")

            by_symbol = {}
            for sig in signals:
                if sig.symbol not in by_symbol:
                    by_symbol[sig.symbol] = []
                by_symbol[sig.symbol].append(sig)

            for symbol, sigs in sorted(by_symbol.items()):
                best = max(sigs, key=lambda x: x.score)
                lines.append(
                    f"  {symbol}: {len(sigs)} signals, "
                    f"best grade {best.grade} ({best.score}pts)"
                )
        else:
            lines.append("No A/A+ signals generated today.")
            lines.append("Market conditions did not meet SMC criteria.")

        lines.extend([
            f"",
            f"---",
            f"Next scan: Continuous (every 5 min)",
            f"News filter: Active",
        ])

        return "\n".join(lines)

    def send_startup_message(self) -> bool:
        """Send startup confirmation message."""
        if not self.bot:
            return False

        try:
            message = (
                "<b>SMC Trading Bot Online</b>\n"
                "\n"
                "Monitoring:\n"
                "  - 12 Forex pairs (USD quoted)\n"
                "  - 10 Crypto pairs (USD display)\n"
                "  - 4 Indices (US100, US30, SP500, R2000)\n"
                "\n"
                "Filters:\n"
                "  - High-impact news blackout\n"
                "  - Kill zone time windows\n"
                "  - A/A+ grade minimum (70+ score)\n"
                "\n"
                "Alerts: Real-time via Telegram\n"
                "Summary: Daily at midnight UTC\n"
                "---"
            )

            asyncio.run(self._send_message(message))
            return True

        except Exception as e:
            print(f"[TELEGRAM] Startup message failed: {e}")
            return False


# Singleton
_notifier = None

def get_notifier():
    global _notifier
    if _notifier is None:
        _notifier = TelegramNotifier()
    return _notifier
