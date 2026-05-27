"""
SMC Trading Bot - Data Fetcher (Real-Time, USD-Quoted)
Fetches OHLC data from free APIs:
- OANDA: Real-time Forex + Indices CFDs (practice account, FREE)
- Coinbase: Real-time Crypto/USD pairs (free, no API key)
- Binance: Fallback crypto data
- yfinance: Ultimate fallback
"""
import requests
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import time
import os

from config.settings import (
    FOREX_PAIRS, CRYPTO_PAIRS, INDICES, TIMEFRAMES
)


class DataFetcher:
    """Fetches real-time USD-quoted market data."""

    def __init__(self):
        self.session = requests.Session()
        self.binance_base = "https://api.binance.com/api/v3"
        self.coinbase_base = "https://api.exchange.coinbase.com"

        # OANDA Configuration
        self.oanda_enabled = False
        self.oanda_token = os.getenv("OANDA_API_TOKEN", "")
        self.oanda_account_id = os.getenv("OANDA_ACCOUNT_ID", "")
        self.oanda_domain = "api-fxpractice.oanda.com"

        if self.oanda_token and self.oanda_account_id:
            self.oanda_enabled = True
            print("[OANDA] Real-time forex + indices enabled")
        else:
            print("[OANDA] Not configured - using Yahoo Finance fallback (DELAYED)")

        self._cache = {}
        self._cache_time = {}
        self.cache_ttl = 30

        # OANDA index CFD mappings (real-time)
        self.oanda_indices = {
            "^NDX": "NAS100_USD",
            "^DJI": "US30_USD",
            "^GSPC": "SPX500_USD",
            "^RUT": "US2000_USD",
        }

        # Coinbase product IDs for USD pairs (real-time, no delay)
        self.coinbase_products = {
            "BTC-USD": "BTC-USD",
            "ETH-USD": "ETH-USD",
            "SOL-USD": "SOL-USD",
            "XRP-USD": "XRP-USD",
            "ADA-USD": "ADA-USD",
            "DOT-USD": "DOT-USD",
            "LINK-USD": "LINK-USD",
            "AVAX-USD": "AVAX-USD",
            "MATIC-USD": "MATIC-USD",
            "UNI-USD": "UNI-USD",
        }

    def _get_cache_key(self, symbol, timeframe):
        return f"{symbol}_{timeframe}"

    def _get_cached(self, symbol, timeframe):
        key = self._get_cache_key(symbol, timeframe)
        if key in self._cache:
            if time.time() - self._cache_time.get(key, 0) < self.cache_ttl:
                return self._cache[key]
        return None

    def _set_cached(self, symbol, timeframe, data):
        key = self._get_cache_key(symbol, timeframe)
        self._cache[key] = data
        self._cache_time[key] = time.time()

    def fetch_oanda_candles(self, instrument, granularity="H1", count=100):
        """Fetch real-time data from OANDA (Forex + Indices)."""
        if not self.oanda_enabled:
            return None

        cached = self._get_cached(instrument, granularity)
        if cached is not None:
            return cached

        try:
            url = f"https://{self.oanda_domain}/v3/instruments/{instrument}/candles"
            headers = {
                "Authorization": f"Bearer {self.oanda_token}",
                "Content-Type": "application/json"
            }
            params = {
                "granularity": granularity,
                "count": min(count, 500),
                "price": "M"
            }

            response = self.session.get(url, headers=headers, params=params, timeout=10)

            if response.status_code == 200:
                data = response.json()
                candles = data.get("candles", [])

                if not candles:
                    return None

                df_data = []
                for candle in candles:
                    if candle.get("complete", False):
                        df_data.append({
                            "timestamp": pd.to_datetime(candle["time"]),
                            "open": float(candle["mid"]["o"]),
                            "high": float(candle["mid"]["h"]),
                            "low": float(candle["mid"]["l"]),
                            "close": float(candle["mid"]["c"]),
                            "volume": int(candle.get("volume", 0))
                        })

                df = pd.DataFrame(df_data)
                self._set_cached(instrument, granularity, df)
                return df
            else:
                print(f"[OANDA] Error {response.status_code}: {response.text[:100]}")
                return None

        except Exception as e:
            print(f"[OANDA] Fetch failed for {instrument}: {e}")
            return None

    def fetch_coinbase_candles(self, product_id, granularity=3600, limit=100):
        """
        Fetch real-time crypto/USD data from Coinbase Exchange API.
        Completely free, no API key needed, real-time USD prices.

        Args:
            product_id: e.g., "BTC-USD", "ETH-USD"
            granularity: Candle size in seconds (60, 300, 900, 3600, 21600, 86400)
            limit: Number of candles (max 300)
        """
        cached = self._get_cached(product_id, str(granularity))
        if cached is not None:
            return cached

        try:
            url = f"{self.coinbase_base}/products/{product_id}/candles"
            params = {
                "granularity": granularity,
                "limit": min(limit, 300)
            }

            response = self.session.get(url, params=params, timeout=10)
            response.raise_for_status()
            data = response.json()

            if not data:
                return None

            # Coinbase candle format: [timestamp, low, high, open, close, volume]
            df_data = []
            for candle in data:
                df_data.append({
                    "timestamp": pd.to_datetime(candle[0], unit='s', utc=True),
                    "low": float(candle[1]),
                    "high": float(candle[2]),
                    "open": float(candle[3]),
                    "close": float(candle[4]),
                    "volume": float(candle[5])
                })

            df = pd.DataFrame(df_data)
            df = df.sort_values('timestamp').reset_index(drop=True)

            self._set_cached(product_id, str(granularity), df)
            return df

        except Exception as e:
            print(f"[COINBASE] Fetch failed for {product_id}: {e}")
            return None

    def fetch_binance(self, symbol, interval="1h", limit=100):
        """Fetch crypto data from Binance (USDT pairs - fallback only)."""
        cached = self._get_cached(symbol, interval)
        if cached is not None:
            return cached

        try:
            url = f"{self.binance_base}/klines"
            params = {"symbol": symbol, "interval": interval, "limit": limit}

            response = self.session.get(url, params=params, timeout=10)
            response.raise_for_status()
            data = response.json()

            if not data:
                return None

            df = pd.DataFrame(data, columns=[
                'timestamp', 'open', 'high', 'low', 'close', 'volume',
                'close_time', 'quote_volume', 'trades', 'taker_buy_base',
                'taker_buy_quote', 'ignore'
            ])

            df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms', utc=True)
            for col in ['open', 'high', 'low', 'close', 'volume']:
                df[col] = df[col].astype(float)

            df = df[['timestamp', 'open', 'high', 'low', 'close', 'volume']]

            self._set_cached(symbol, interval, df)
            return df

        except Exception as e:
            print(f"[BINANCE] Fetch failed for {symbol}: {e}")
            return None

    def fetch_yfinance(self, symbol, interval="1h", period="5d"):
        """Fetch data from Yahoo Finance (DELAYED fallback)."""
        import yfinance as yf

        cached = self._get_cached(symbol, interval)
        if cached is not None:
            return cached

        try:
            ticker = yf.Ticker(symbol)
            df = ticker.history(period=period, interval=interval)

            if df.empty:
                return None

            df = df.reset_index()
            if 'Datetime' in df.columns:
                df = df.rename(columns={'Datetime': 'timestamp'})
            elif 'Date' in df.columns:
                df = df.rename(columns={'Date': 'timestamp'})

            df = df.rename(columns={
                'Open': 'open', 'High': 'high', 'Low': 'low',
                'Close': 'close', 'Volume': 'volume'
            })

            df = df[['timestamp', 'open', 'high', 'low', 'close', 'volume']]
            df['timestamp'] = pd.to_datetime(df['timestamp'])

            self._set_cached(symbol, interval, df)
            return df

        except Exception as e:
            print(f"[YFINANCE] Fetch failed for {symbol}: {e}")
            return None

    def fetch_all(self, symbol, timeframe_key="1h"):
        """
        Unified fetch - REAL-TIME USD-quoted data:
        - Forex: OANDA (real-time, USD)
        - Indices: OANDA CFDs (real-time, USD)
        - Crypto: Coinbase (real-time, USD pairs)
        - Fallback: Binance (USDT) or yfinance
        """
        tf_config = TIMEFRAMES.get(timeframe_key, TIMEFRAMES["1h"])

        # CRYPTO - Use Coinbase USD pairs (primary)
        if symbol in CRYPTO_PAIRS:
            # Convert BTCUSDT -> BTC-USD for Coinbase
            coinbase_id = symbol.replace("USDT", "-USD")

            # Map granularity
            granularity_map = {"15m": 900, "1h": 3600, "4h": 21600}
            granularity = granularity_map.get(tf_config["yfinance"], 3600)

            # Try Coinbase first (USD pairs)
            df = self.fetch_coinbase_candles(coinbase_id, granularity, 100)
            if df is not None:
                return df

            # Fallback to Binance (USDT pairs)
            print(f"[CRYPTO] Coinbase failed for {coinbase_id}, trying Binance {symbol}")
            return self.fetch_binance(symbol, interval=tf_config["binance"], limit=100)

        # FOREX - OANDA (real-time)
        elif symbol in FOREX_PAIRS and self.oanda_enabled:
            oanda_symbol = self._to_oanda_format(symbol)
            oanda_granularity = self._to_oanda_granularity(tf_config["yfinance"])
            df = self.fetch_oanda_candles(oanda_symbol, oanda_granularity, 100)
            if df is not None:
                return df
            return self.fetch_yfinance(symbol, interval=tf_config["yfinance"], period="5d")

        # INDICES - OANDA CFDs (real-time)
        elif symbol in INDICES and self.oanda_enabled:
            oanda_index = self.oanda_indices.get(symbol)
            if oanda_index:
                oanda_granularity = self._to_oanda_granularity(tf_config["yfinance"])
                df = self.fetch_oanda_candles(oanda_index, oanda_granularity, 100)
                if df is not None:
                    return df
            return self.fetch_yfinance(symbol, interval=tf_config["yfinance"], period="5d")

        # Fallback
        else:
            return self.fetch_yfinance(symbol, interval=tf_config["yfinance"], period="5d")

    def _to_oanda_format(self, symbol):
        """Convert symbol to OANDA format."""
        symbol = symbol.replace("=X", "").replace("-USD", "")
        if len(symbol) == 6:
            return f"{symbol[:3]}_{symbol[3:]}"
        return symbol

    def _to_oanda_granularity(self, tf):
        """Convert timeframe to OANDA granularity."""
        mapping = {"15m": "M15", "1h": "H1", "4h": "H4", "1d": "D"}
        return mapping.get(tf, "H1")

    def fetch_multi_timeframe(self, symbol):
        """Fetch all configured timeframes for a symbol."""
        result = {}
        for tf_key in TIMEFRAMES.keys():
            df = self.fetch_all(symbol, tf_key)
            if df is None or len(df) < 20:
                return None
            result[tf_key] = df
        return result

    def get_current_price(self, symbol):
        """Get current USD price (real-time if available)."""
        if symbol in CRYPTO_PAIRS:
            coinbase_id = symbol.replace("USDT", "-USD")
            try:
                url = f"{self.coinbase_base}/products/{coinbase_id}/ticker"
                response = self.session.get(url, timeout=5)
                if response.status_code == 200:
                    data = response.json()
                    return float(data.get("price", 0))
            except:
                pass
            # Fallback to data fetch
            df = self.fetch_all(symbol, "1h")
            if df is not None and not df.empty:
                return float(df['close'].iloc[-1])
            return None

        if self.oanda_enabled:
            if symbol in FOREX_PAIRS:
                oanda_symbol = self._to_oanda_format(symbol)
                url = f"https://{self.oanda_domain}/v3/accounts/{self.oanda_account_id}/pricing"
                headers = {"Authorization": f"Bearer {self.oanda_token}"}
                try:
                    response = self.session.get(url, headers=headers, params={"instruments": oanda_symbol}, timeout=5)
                    if response.status_code == 200:
                        data = response.json()
                        prices = data.get("prices", [])
                        if prices:
                            return (float(prices[0]["bid"]) + float(prices[0]["ask"])) / 2
                except:
                    pass
            elif symbol in INDICES:
                oanda_index = self.oanda_indices.get(symbol)
                if oanda_index:
                    url = f"https://{self.oanda_domain}/v3/accounts/{self.oanda_account_id}/pricing"
                    headers = {"Authorization": f"Bearer {self.oanda_token}"}
                    try:
                        response = self.session.get(url, headers=headers, params={"instruments": oanda_index}, timeout=5)
                        if response.status_code == 200:
                            data = response.json()
                            prices = data.get("prices", [])
                            if prices:
                                return (float(prices[0]["bid"]) + float(prices[0]["ask"])) / 2
                    except:
                        pass

        df = self.fetch_all(symbol, "1h")
        if df is not None and not df.empty:
            return float(df['close'].iloc[-1])
        return None


# Singleton
_fetcher = None

def get_fetcher():
    global _fetcher
    if _fetcher is None:
        _fetcher = DataFetcher()
    return _fetcher
