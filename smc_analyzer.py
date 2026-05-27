"""
SMC Trading Bot - SMC Analyzer
Detects Smart Money Concepts patterns:
- Market Structure (BOS, CHoCH, MSS)
- Liquidity Sweeps (BSL, SSL)
- Order Blocks (Bullish, Bearish, Breaker)
- Fair Value Gaps (FVG)
- Displacement candles
- Premium/Discount zones
"""
import pandas as pd
import numpy as np
from dataclasses import dataclass, field
from typing import List, Optional, Dict, Tuple
from datetime import datetime

from config.settings import (
    DISPLACEMENT_ATR_MULT, SWING_MIN_CANDLES, FVG_MIN_GAP_RATIO,
    SCORE_WEIGHTS, SCORE_THRESHOLDS, TP_SETTINGS, KILL_ZONES
)


@dataclass
class SwingPoint:
    """Represents a swing high or low."""
    index: int
    timestamp: datetime
    price: float
    type: str  # "high" or "low"


@dataclass
class OrderBlock:
    """Represents an order block zone."""
    index: int
    timestamp: datetime
    open_price: float
    high: float
    low: float
    close: float
    type: str  # "bullish" or "bearish"
    is_breaker: bool = False
    is_mitigation: bool = False
    invalidated: bool = False


@dataclass
class FairValueGap:
    """Represents a Fair Value Gap."""
    start_index: int
    end_index: int
    start_timestamp: datetime
    end_timestamp: datetime
    top: float
    bottom: float
    type: str  # "bullish" or "bearish"
    filled: bool = False
    inverted: bool = False


@dataclass
class LiquiditySweep:
    """Represents a liquidity sweep event."""
    index: int
    timestamp: datetime
    price: float
    level: float
    type: str  # "buy_side" or "sell_side"
    swept_level: str  # Description of what was swept


@dataclass
class SMCSetup:
    """Complete SMC trade setup with all confluence factors."""
    symbol: str
    timeframe: str
    direction: str  # "buy" or "sell"
    timestamp: datetime

    # Core components
    liquidity_sweep: Optional[LiquiditySweep] = None
    structure_shift: Optional[str] = None  # "CHoCH" or "MSS"
    displacement_candle: Optional[int] = None
    order_blocks: List[OrderBlock] = field(default_factory=list)
    fvgs: List[FairValueGap] = field(default_factory=list)

    # Analysis
    entry_zone: Tuple[float, float] = field(default_factory=lambda: (0.0, 0.0))
    stop_loss: float = 0.0
    take_profits: List[Dict] = field(default_factory=list)
    score: int = 0
    grade: str = ""  # "A" or "A+"

    # Context
    htf_bias: str = ""
    is_kill_zone: bool = False
    risk_reward: float = 0.0
    confluence_count: int = 0


class SMCAnalyzer:
    """
    Analyzes price data to detect SMC patterns.
    Implements the full SMC framework from the master archive.
    """

    def __init__(self):
        self.swings: List[SwingPoint] = []
        self.order_blocks: List[OrderBlock] = []
        self.fvgs: List[FairValueGap] = []
        self.sweeps: List[LiquiditySweep] = []

    def analyze(self, df: pd.DataFrame, symbol: str, timeframe: str) -> Optional[SMCSetup]:
        """
        Main analysis pipeline. Returns a setup if all conditions are met.

        Args:
            df: DataFrame with OHLC data
            symbol: Symbol being analyzed
            timeframe: Timeframe string (e.g., "1h", "4h")

        Returns:
            SMCSetup if valid setup found, None otherwise
        """
        if df is None or len(df) < 20:
            return None

        # Reset state
        self.swings = []
        self.order_blocks = []
        self.fvgs = []
        self.sweeps = []

        # Step 1: Calculate ATR for displacement detection
        df = self._calculate_atr(df)

        # Step 2: Find swing points (3-candle rule)
        self._find_swings(df)

        # Step 3: Detect market structure
        structure = self._detect_structure(df)

        # Step 4: Detect liquidity sweeps
        self._detect_liquidity_sweeps(df)

        # Step 5: Detect order blocks
        self._detect_order_blocks(df)

        # Step 6: Detect fair value gaps
        self._detect_fvgs(df)

        # Step 7: Check for breaker blocks
        self._detect_breaker_blocks(df)

        # Step 8: Build setup if confluence exists
        setup = self._build_setup(df, symbol, timeframe, structure)

        return setup

    def _calculate_atr(self, df: pd.DataFrame, period: int = 14) -> pd.DataFrame:
        """Calculate Average True Range for displacement detection."""
        high_low = df['high'] - df['low']
        high_close = np.abs(df['high'] - df['close'].shift())
        low_close = np.abs(df['low'] - df['close'].shift())

        tr = pd.concat([high_low, high_close, low_close], axis=1).max(axis=1)
        df['atr'] = tr.rolling(window=period, min_periods=1).mean()
        df['atr'] = df['atr'].fillna(high_low)

        return df

    def _find_swings(self, df: pd.DataFrame):
        """Find valid swing highs and lows using 3-candle rule."""
        n = SWING_MIN_CANDLES  # 3

        for i in range(n, len(df) - n):
            # Swing High: middle candle high > both adjacent
            if (df['high'].iloc[i] > df['high'].iloc[i-1] and 
                df['high'].iloc[i] > df['high'].iloc[i+1] and
                df['high'].iloc[i] > df['high'].iloc[i-2] and
                df['high'].iloc[i] > df['high'].iloc[i+2]):
                self.swings.append(SwingPoint(
                    index=i,
                    timestamp=df['timestamp'].iloc[i],
                    price=df['high'].iloc[i],
                    type="high"
                ))

            # Swing Low: middle candle low < both adjacent
            if (df['low'].iloc[i] < df['low'].iloc[i-1] and 
                df['low'].iloc[i] < df['low'].iloc[i+1] and
                df['low'].iloc[i] < df['low'].iloc[i-2] and
                df['low'].iloc[i] < df['low'].iloc[i+2]):
                self.swings.append(SwingPoint(
                    index=i,
                    timestamp=df['timestamp'].iloc[i],
                    price=df['low'].iloc[i],
                    type="low"
                ))

        # Sort by index
        self.swings.sort(key=lambda x: x.index)

    def _detect_structure(self, df: pd.DataFrame) -> Dict:
        """
        Detect market structure: BOS, CHoCH, MSS.
        Returns dict with structure info.
        """
        if len(self.swings) < 4:
            return {"type": "none", "direction": "neutral"}

        # Get recent swings
        recent_swings = self.swings[-6:]  # Last 6 swings

        highs = [s for s in recent_swings if s.type == "high"]
        lows = [s for s in recent_swings if s.type == "low"]

        if len(highs) < 2 or len(lows) < 2:
            return {"type": "none", "direction": "neutral"}

        # Check for BOS (Break of Structure) - continuation
        last_high = highs[-1]
        prev_high = highs[-2]
        last_low = lows[-1]
        prev_low = lows[-2]

        structure_type = "none"
        direction = "neutral"

        # Bullish BOS: new high > previous high
        if last_high.price > prev_high.price:
            structure_type = "BOS"
            direction = "bullish"

        # Bearish BOS: new low < previous low
        elif last_low.price < prev_low.price:
            structure_type = "BOS"
            direction = "bearish"

        # Check for CHoCH (Change of Character)
        # Bullish to Bearish: price breaks below last swing low
        if len(df) > 3:
            recent_close = df['close'].iloc[-1]
            if recent_close < last_low.price and direction == "bullish":
                structure_type = "CHoCH"
                direction = "bearish"
            elif recent_close > last_high.price and direction == "bearish":
                structure_type = "CHoCH"
                direction = "bullish"

        # Check for MSS (Market Structure Shift) - CHoCH + Displacement
        if structure_type == "CHoCH":
            # Check last 3 candles for displacement
            for i in range(-3, 0):
                if self._is_displacement(df, i):
                    structure_type = "MSS"
                    break

        return {
            "type": structure_type,
            "direction": direction,
            "last_high": last_high,
            "last_low": last_low,
            "prev_high": prev_high,
            "prev_low": prev_low,
        }

    def _is_displacement(self, df: pd.DataFrame, idx: int) -> bool:
        """Check if a candle shows displacement (large body vs ATR)."""
        if idx >= 0 or abs(idx) > len(df):
            return False

        candle = df.iloc[idx]
        body_size = abs(candle['close'] - candle['open'])
        atr = candle['atr']

        if pd.isna(atr) or atr == 0:
            return False

        # Body > ATR * multiplier AND small wicks
        wick_size = (candle['high'] - candle['low']) - body_size
        wick_ratio = wick_size / (candle['high'] - candle['low']) if (candle['high'] - candle['low']) > 0 else 0

        return body_size > (atr * DISPLACEMENT_ATR_MULT) and wick_ratio < 0.3

    def _detect_liquidity_sweeps(self, df: pd.DataFrame):
        """Detect liquidity sweeps of swing highs/lows."""
        if len(self.swings) < 2 or len(df) < 5:
            return

        # Get recent price action (last 5 candles)
        recent = df.iloc[-5:]

        # Check for buy-side liquidity sweep (above swing highs)
        for swing in self.swings[-5:]:
            if swing.type == "high":
                # Check if recent candles swept above then rejected
                for i in range(len(recent)):
                    if (recent['high'].iloc[i] > swing.price and 
                        recent['close'].iloc[i] < swing.price):
                        self.sweeps.append(LiquiditySweep(
                            index=len(df) - 5 + i,
                            timestamp=recent['timestamp'].iloc[i],
                            price=recent['high'].iloc[i],
                            level=swing.price,
                            type="buy_side",
                            swept_level=f"Swing High @ {swing.price:.5f}"
                        ))

        # Check for sell-side liquidity sweep (below swing lows)
        for swing in self.swings[-5:]:
            if swing.type == "low":
                for i in range(len(recent)):
                    if (recent['low'].iloc[i] < swing.price and 
                        recent['close'].iloc[i] > swing.price):
                        self.sweeps.append(LiquiditySweep(
                            index=len(df) - 5 + i,
                            timestamp=recent['timestamp'].iloc[i],
                            price=recent['low'].iloc[i],
                            level=swing.price,
                            type="sell_side",
                            swept_level=f"Swing Low @ {swing.price:.5f}"
                        ))

    def _detect_order_blocks(self, df: pd.DataFrame):
        """Detect order blocks from displacement candles."""
        if len(df) < 10:
            return

        # Look for displacement candles and mark preceding candle as OB
        for i in range(5, len(df) - 1):
            if self._is_displacement(df, i):
                # The candle BEFORE displacement is the OB
                ob_idx = i - 1
                if ob_idx < 0:
                    continue

                ob_candle = df.iloc[ob_idx]

                # Determine OB type based on displacement direction
                if df['close'].iloc[i] > df['open'].iloc[i]:
                    # Bullish displacement -> Bearish OB
                    ob_type = "bullish"  # OB that causes bullish move
                else:
                    ob_type = "bearish"

                self.order_blocks.append(OrderBlock(
                    index=ob_idx,
                    timestamp=ob_candle['timestamp'],
                    open_price=ob_candle['open'],
                    high=ob_candle['high'],
                    low=ob_candle['low'],
                    close=ob_candle['close'],
                    type=ob_type
                ))

    def _detect_fvgs(self, df: pd.DataFrame):
        """Detect Fair Value Gaps (3-candle pattern)."""
        if len(df) < 5:
            return

        for i in range(2, len(df) - 1):
            c1 = df.iloc[i-2]  # First candle
            c2 = df.iloc[i-1]  # Middle (impulse) candle
            c3 = df.iloc[i]    # Third candle

            # Bullish FVG: Bearish -> Bullish Impulse -> Bullish
            if c2['close'] > c2['open'] and c2['close'] > c1['close']:
                gap_bottom = c1['high']
                gap_top = c3['low']

                if gap_top > gap_bottom:
                    gap_size = gap_top - gap_bottom
                    price_level = (c1['close'] + c3['close']) / 2

                    if gap_size / price_level > FVG_MIN_GAP_RATIO:
                        self.fvgs.append(FairValueGap(
                            start_index=i-2,
                            end_index=i,
                            start_timestamp=c1['timestamp'],
                            end_timestamp=c3['timestamp'],
                            top=gap_top,
                            bottom=gap_bottom,
                            type="bullish"
                        ))

            # Bearish FVG: Bullish -> Bearish Impulse -> Bearish
            if c2['close'] < c2['open'] and c2['close'] < c1['close']:
                gap_bottom = c3['high']
                gap_top = c1['low']

                if gap_top > gap_bottom:
                    gap_size = gap_top - gap_bottom
                    price_level = (c1['close'] + c3['close']) / 2

                    if gap_size / price_level > FVG_MIN_GAP_RATIO:
                        self.fvgs.append(FairValueGap(
                            start_index=i-2,
                            end_index=i,
                            start_timestamp=c1['timestamp'],
                            end_timestamp=c3['timestamp'],
                            top=gap_top,
                            bottom=gap_bottom,
                            type="bearish"
                        ))

    def _detect_breaker_blocks(self, df: pd.DataFrame):
        """Detect breaker blocks (failed OBs that flip)."""
        for ob in self.order_blocks:
            if ob.invalidated:
                continue

            # Check if price broke through the OB after a sweep
            recent_price = df['close'].iloc[-1]

            if ob.type == "bullish":
                # Bullish OB broken below after sweep = Bearish breaker
                if recent_price < ob.low:
                    # Check if there was a sweep before the break
                    if any(s.type == "sell_side" and s.index > ob.index for s in self.sweeps):
                        ob.is_breaker = True
                        ob.type = "bearish"  # Flipped
            else:
                # Bearish OB broken above after sweep = Bullish breaker
                if recent_price > ob.high:
                    if any(s.type == "buy_side" and s.index > ob.index for s in self.sweeps):
                        ob.is_breaker = True
                        ob.type = "bullish"  # Flipped

    def _build_setup(self, df: pd.DataFrame, symbol: str, timeframe: str, 
                     structure: Dict) -> Optional[SMCSetup]:
        """Build complete setup if all SMC criteria align."""

        if structure["type"] == "none":
            return None

        direction = structure["direction"]

        # Need at least one liquidity sweep
        if not self.sweeps:
            return None

        # Check for confluence: OB + FVG alignment
        relevant_obs = [ob for ob in self.order_blocks if ob.type == direction]
        relevant_fvgs = [fvg for fvg in self.fvgs if fvg.type == direction]

        if not relevant_obs and not relevant_fvgs:
            return None

        # Find entry zone (confluence of OB and FVG if possible)
        entry_zone = self._calculate_entry_zone(df, direction, relevant_obs, relevant_fvgs)

        if entry_zone is None:
            return None

        # Calculate stop loss
        stop_loss = self._calculate_stop_loss(df, direction, entry_zone, relevant_obs)

        # Calculate take profits (probability-based)
        take_profits = self._calculate_take_profits(df, direction, entry_zone, structure)

        # Calculate risk:reward
        entry_price = (entry_zone[0] + entry_zone[1]) / 2
        risk = abs(entry_price - stop_loss)
        if risk == 0:
            return None

        reward = take_profits[0]['price'] if take_profits else entry_price
        risk_reward = abs(reward - entry_price) / risk

        # Score the setup
        score, grade = self._score_setup(structure, relevant_obs, relevant_fvgs, 
                                         risk_reward, direction)

        # Only return A and A+ setups
        if score < SCORE_THRESHOLDS["A"]:
            return None

        # Check kill zone
        is_kill_zone = self._is_kill_zone(df['timestamp'].iloc[-1])

        setup = SMCSetup(
            symbol=symbol,
            timeframe=timeframe,
            direction=direction,
            timestamp=df['timestamp'].iloc[-1],
            liquidity_sweep=self.sweeps[-1] if self.sweeps else None,
            structure_shift=structure["type"],
            order_blocks=relevant_obs[-3:] if relevant_obs else [],
            fvgs=relevant_fvgs[-3:] if relevant_fvgs else [],
            entry_zone=entry_zone,
            stop_loss=stop_loss,
            take_profits=take_profits,
            score=score,
            grade=grade,
            htf_bias=direction,
            is_kill_zone=is_kill_zone,
            risk_reward=risk_reward,
            confluence_count=len(relevant_obs) + len(relevant_fvgs)
        )

        return setup

    def _calculate_entry_zone(self, df, direction, obs, fvgs) -> Optional[Tuple[float, float]]:
        """Calculate optimal entry zone from OB and FVG confluence."""
        if not obs and not fvgs:
            return None

        zones = []

        # Add OB zones
        for ob in obs[-2:]:  # Last 2 relevant OBs
            if direction == "bullish":
                zones.append((ob.low, ob.high))
            else:
                zones.append((ob.low, ob.high))

        # Add FVG zones (50% fill level)
        for fvg in fvgs[-2:]:
            mid = (fvg.top + fvg.bottom) / 2
            zones.append((fvg.bottom, fvg.top))

        if not zones:
            return None

        # Find overlapping zone or use best zone
        # Simple approach: use the most recent zone
        return zones[-1]

    def _calculate_stop_loss(self, df, direction, entry_zone, obs) -> float:
        """Calculate logical stop loss beyond structure."""
        if direction == "bullish":
            # Stop below the OB low or recent swing low
            if obs:
                return min(ob.low for ob in obs[-2:]) * 0.9995
            return entry_zone[0] * 0.998
        else:
            if obs:
                return max(ob.high for ob in obs[-2:]) * 1.0005
            return entry_zone[1] * 1.002

    def _calculate_take_profits(self, df, direction, entry_zone, structure) -> List[Dict]:
        """Calculate probability-based take profit levels."""
        entry = (entry_zone[0] + entry_zone[1]) / 2
        stop = self._calculate_stop_loss(df, direction, entry_zone, [])
        risk = abs(entry - stop)

        if risk == 0:
            return []

        # Get TP settings based on score (we'll use A+ defaults, adjusted later)
        tp_config = TP_SETTINGS["A_PLUS"]

        tps = []
        for key, config in tp_config.items():
            if direction == "bullish":
                tp_price = entry + (risk * config["ratio"])
            else:
                tp_price = entry - (risk * config["ratio"])

            tps.append({
                "level": key,
                "price": tp_price,
                "ratio": config["ratio"],
                "probability": config["prob"],
                "position_size": config["size"],
            })

        return tps

    def _score_setup(self, structure, obs, fvgs, risk_reward, direction) -> Tuple[int, str]:
        """
        Score the setup 0-100 based on confluence factors.
        A = 70-79, A+ = 80-100
        """
        score = 0

        # Structure alignment (25 pts)
        if structure["type"] == "MSS":
            score += 25
        elif structure["type"] == "CHoCH":
            score += 18
        elif structure["type"] == "BOS":
            score += 12

        # Liquidity sweep quality (20 pts)
        if self.sweeps:
            last_sweep = self.sweeps[-1]
            # Clean sweep = wick beyond, body back within
            score += 20
        else:
            score += 5

        # Displacement strength (20 pts)
        # Already factored into structure detection
        if structure["type"] == "MSS":
            score += 20
        else:
            score += 10

        # Confluence count (15 pts)
        confluence = len(obs) + len(fvgs)
        if confluence >= 3:
            score += 15
        elif confluence == 2:
            score += 10
        elif confluence == 1:
            score += 5

        # Time window (10 pts)
        if self._is_kill_zone(datetime.now()):
            score += 10
        else:
            score += 3

        # Risk:Reward (10 pts)
        if risk_reward >= 3.0:
            score += 10
        elif risk_reward >= 2.0:
            score += 7
        elif risk_reward >= 1.5:
            score += 4
        else:
            score += 1

        # Cap at 100
        score = min(100, score)

        # Grade
        if score >= SCORE_THRESHOLDS["A_PLUS"]:
            grade = "A+"
        elif score >= SCORE_THRESHOLDS["A"]:
            grade = "A"
        else:
            grade = "B"

        return score, grade

    def _is_kill_zone(self, timestamp: datetime) -> bool:
        """Check if current time is within a kill zone."""
        if timestamp is None:
            return False

        # Convert to EST (UTC-5, or UTC-4 during DST)
        # Simple approximation: subtract 4 or 5 hours
        hour = timestamp.hour

        # London: 3-5 AM EST = 7-9 UTC (approx)
        # NY AM: 8-11 AM EST = 12-15 UTC
        # NY PM: 2-3 PM EST = 18-19 UTC

        if (7 <= hour <= 9) or (12 <= hour <= 15) or (18 <= hour <= 19):
            return True
        return False


# Singleton
_analyzer = None

def get_analyzer():
    global _analyzer
    if _analyzer is None:
        _analyzer = SMCAnalyzer()
    return _analyzer
