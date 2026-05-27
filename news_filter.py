"""
SMC Trading Bot - News Filter (No API Required)
Filters out high-impact news events using time-based logic.
No external API needed - works entirely offline.
"""
from datetime import datetime, timedelta
from typing import Dict, Optional

from config.settings import HIGH_IMPACT_EVENTS, NEWS_BLACKOUT_MINUTES


class NewsFilter:
    """
    Filters trading signals based on known high-impact news schedules.
    Uses time-based logic - no API calls needed.
    """

    def __init__(self):
        # Known high-impact event schedules (UTC times)
        # These are approximate and should be verified against actual calendars
        self.known_events = {
            # NFP - First Friday of every month, 12:30 UTC
            "NFP": self._is_nfp_time,
            # FOMC - Typically Wednesday, 18:00 UTC (8 meetings/year)
            "FOMC": self._is_fomc_time,
            # CPI - Typically monthly, 12:30 UTC
            "CPI": self._is_cpi_time,
        }

    def is_high_impact_time(self, symbol: str = "", check_time: Optional[datetime] = None) -> bool:
        """
        Check if current time is within blackout period of high-impact news.

        Args:
            symbol: The trading symbol (for currency-specific filtering)
            check_time: Time to check (default: now UTC)

        Returns:
            True if trading should be paused
        """
        if check_time is None:
            check_time = datetime.utcnow()

        # Check all known event types
        for event_name, check_func in self.known_events.items():
            if check_func(check_time):
                return True

        # Check for major central bank speeches (approximate)
        if self._is_central_bank_time(check_time):
            return True

        return False

    def _is_nfp_time(self, dt: datetime) -> bool:
        """Check if near Non-Farm Payrolls release."""
        # NFP: First Friday of month, 12:30 UTC
        if dt.weekday() != 4:  # Friday
            return False

        # Is it first Friday?
        if dt.day > 7:
            return False

        # Blackout: 12:00 - 13:30 UTC (30 min before, 60 min after)
        return 12 <= dt.hour < 14 or (dt.hour == 11 and dt.minute >= 30)

    def _is_fomc_time(self, dt: datetime) -> bool:
        """Check if near FOMC announcement."""
        # FOMC: 8 times/year, typically Wednesday, 18:00 UTC
        # Simplified: Every other Wednesday, 17:30-19:00 UTC
        if dt.weekday() != 2:  # Wednesday
            return False

        # Check if it's an FOMC week (simplified: every 6 weeks)
        # In reality, FOMC schedule is published in advance
        week_num = dt.isocalendar()[1]
        if week_num % 6 != 0:  # Rough approximation
            return False

        # Blackout: 17:30 - 19:30 UTC
        return (dt.hour == 17 and dt.minute >= 30) or dt.hour == 18 or (dt.hour == 19 and dt.minute <= 30)

    def _is_cpi_time(self, dt: datetime) -> bool:
        """Check if near CPI release."""
        # CPI: Monthly, typically mid-month Tuesday or Wednesday, 12:30 UTC
        # Simplified: 13th-15th of month
        if dt.day < 13 or dt.day > 15:
            return False

        if dt.weekday() not in [1, 2]:  # Tuesday or Wednesday
            return False

        # Blackout: 12:00 - 14:00 UTC
        return 12 <= dt.hour < 14

    def _is_central_bank_time(self, dt: datetime) -> bool:
        """Check if near major central bank events."""
        # ECB: Thursday, 12:15 UTC (press conference 12:45)
        # BOE: Thursday, 11:00 UTC
        # BOJ: Varies, typically early morning UTC

        # Simplified blackout for all central banks
        # Thursday mornings 10:00-14:00 UTC
        if dt.weekday() == 3 and 10 <= dt.hour < 14:  # Thursday
            return True

        return False

    def get_next_event_warning(self) -> Optional[str]:
        """Get warning about upcoming high-impact event."""
        now = datetime.utcnow()

        # Check if NFP is coming up (first Friday)
        if now.weekday() == 3 and now.day <= 7:  # Thursday before first Friday
            return "NFP tomorrow - expect volatility"

        if now.weekday() == 4 and now.day <= 7 and now.hour < 12:
            return "NFP today at 12:30 UTC - blackout active"

        return None


# Singleton
_filter = None

def get_news_filter():
    global _filter
    if _filter is None:
        _filter = NewsFilter()
    return _filter
