"""
SMC Trading Bot - Alert Manager
Manages alert cooldowns, deduplication, and spam protection.
Ensures no duplicate alerts and respects rate limits.
"""
import time
from datetime import datetime, timedelta
from typing import Dict, Set
from collections import defaultdict

from config.settings import MAX_ALERTS_PER_HOUR, ALERT_COOLDOWN_MINUTES


class AlertManager:
    """
    Prevents alert spam by tracking:
    - Per-symbol cooldown periods
    - Hourly alert counts
    - Duplicate detection
    """

    def __init__(self):
        # Track last alert time per symbol
        self.last_alert_time: Dict[str, float] = {}

        # Track alert count per symbol per hour
        self.hourly_counts: Dict[str, int] = defaultdict(int)
        self.hourly_reset: Dict[str, datetime] = {}

        # Track sent setup signatures to prevent exact duplicates
        self.sent_signatures: Set[str] = set()
        self.signature_expiry: Dict[str, float] = {}

    def can_alert(self, symbol: str, setup_signature: str) -> bool:
        """
        Check if an alert should be sent for this symbol/setup.

        Args:
            symbol: Trading symbol
            setup_signature: Unique signature of the setup

        Returns:
            True if alert should be sent
        """
        now = time.time()
        now_dt = datetime.utcnow()

        # 1. Check exact duplicate (same setup signature)
        if setup_signature in self.sent_signatures:
            return False

        # 2. Check cooldown period
        last_time = self.last_alert_time.get(symbol, 0)
        cooldown_seconds = ALERT_COOLDOWN_MINUTES * 60

        if (now - last_time) < cooldown_seconds:
            return False

        # 3. Check hourly rate limit
        hour_key = f"{symbol}_{now_dt.hour}"

        # Reset hourly count if hour changed
        if hour_key not in self.hourly_reset:
            self.hourly_counts[hour_key] = 0
            self.hourly_reset[hour_key] = now_dt

        if self.hourly_counts[hour_key] >= MAX_ALERTS_PER_HOUR:
            return False

        return True

    def record_alert(self, symbol: str, setup_signature: str):
        """Record that an alert was sent."""
        now = time.time()
        now_dt = datetime.utcnow()
        hour_key = f"{symbol}_{now_dt.hour}"

        self.last_alert_time[symbol] = now
        self.sent_signatures.add(setup_signature)
        self.signature_expiry[setup_signature] = now + 3600  # 1 hour expiry

        if hour_key not in self.hourly_counts:
            self.hourly_counts[hour_key] = 0
        self.hourly_counts[hour_key] += 1

        # Cleanup old signatures
        self._cleanup_old_signatures(now)

    def _cleanup_old_signatures(self, now: float):
        """Remove expired signatures to prevent memory bloat."""
        expired = [
            sig for sig, expiry in self.signature_expiry.items()
            if expiry < now
        ]
        for sig in expired:
            self.sent_signatures.discard(sig)
            del self.signature_expiry[sig]

    def get_stats(self) -> Dict:
        """Get current alert manager statistics."""
        now_dt = datetime.utcnow()
        hour_key = f"GLOBAL_{now_dt.hour}"

        total_alerts = sum(
            count for key, count in self.hourly_counts.items()
            if key.endswith(f"_{now_dt.hour}")
        )

        return {
            "active_cooldowns": len(self.last_alert_time),
            "signatures_tracked": len(self.sent_signatures),
            "alerts_this_hour": total_alerts,
        }


# Singleton
_manager = None

def get_alert_manager():
    global _manager
    if _manager is None:
        _manager = AlertManager()
    return _manager
