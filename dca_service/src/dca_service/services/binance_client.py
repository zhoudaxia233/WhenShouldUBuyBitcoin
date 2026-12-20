import time
import hmac
import uuid
import hashlib
import httpx
from typing import Dict, Any, Optional
from dca_service.core.logging import logger


class OrderStatusUnknownError(Exception):
    """An order may have been executed, but its outcome could not be confirmed."""

    def __init__(self, message: str, order_id: Optional[int] = None, client_order_id: Optional[str] = None):
        super().__init__(message)
        self.order_id = order_id
        self.client_order_id = client_order_id


# Auto-Invest purchases of windows that have ended never change: read each once
# per process. Keyed by (API key, window number).
_convert_closed: Dict[tuple, list] = {}
_auto_invest_closed: Dict[tuple, list] = {}

AUTO_INVEST_START_MS = 1640995200000  # 2022-01-01, before Binance launched Auto-Invest
AUTO_INVEST_WINDOW_MS = 180 * 86400000  # The history endpoint refuses longer spans
STABLECOINS = {"USDC", "USDT", "FDUSD"}


class BinanceClient:
    BASE_URL = "https://api.binance.com"

    def __init__(self, api_key: str, api_secret: str):
        self.api_key = api_key
        self.api_secret = api_secret
        self.client = httpx.AsyncClient(base_url=self.BASE_URL, timeout=10.0)

    async def close(self):
        await self.client.aclose()

    def _get_signature(self, params: Dict[str, Any]) -> str:
        query_string = "&".join([f"{k}={v}" for k, v in params.items()])
        return hmac.new(
            self.api_secret.encode("utf-8"),
            query_string.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()

    async def _request(
        self,
        method: str,
        endpoint: str,
        params: Optional[Dict[str, Any]] = None,
        signed: bool = False,
    ) -> Dict[str, Any]:
        if params is None:
            params = {}

        if signed:
            params["timestamp"] = int(time.time() * 1000)
            params["signature"] = self._get_signature(params)

        headers = {"X-MBX-APIKEY": self.api_key}

        try:
            response = await self.client.request(
                method, endpoint, params=params, headers=headers
            )
            response.raise_for_status()
            return response.json()
        except httpx.HTTPStatusError as e:
            # Try to parse Binance error message
            try:
                error_data = e.response.json()
                msg = error_data.get("msg", str(e))
                code = error_data.get("code", "Unknown")
                raise ValueError(f"Binance API Error {code}: {msg}")
            except Exception:
                raise ValueError(f"HTTP Error: {e}")
        except httpx.RequestError as e:
            raise ValueError(f"Network Error: {e}")

    async def test_connection(self) -> bool:
        """
        Tests connection and permissions by calling a lightweight signed endpoint.
        Using /api/v3/account to verify API key validity and permissions.
        """
        try:
            # /api/v3/account requires signed access, good for verifying keys
            await self._request("GET", "/api/v3/account", signed=True)
            logger.info("Binance connection test succeeded")
            return True
        except Exception as e:
            logger.warning(f"Binance connection test failed: {e}")
            raise e

    async def get_spot_balances(self, assets: list[str]) -> Dict[str, float]:
        """
        Fetches spot balances for specified assets.
        Returns a dict: { "BTC": 0.1, "USDC": 100.0 }
        """
        try:
            data = await self._request("GET", "/api/v3/account", signed=True)
            balances = {}

            # Parse balances
            # data['balances'] is a list of {'asset': 'BTC', 'free': '0.00000000', 'locked': '0.00000000'}
            for item in data.get("balances", []):
                asset = item["asset"]
                if asset in assets:
                    free = float(item.get("free", 0))
                    locked = float(item.get("locked", 0))
                    balances[asset] = free + locked

            # Ensure all requested assets are present (default to 0.0)
            for asset in assets:
                if asset not in balances:
                    balances[asset] = 0.0

            holdings_str = ", ".join([f"{k}={v}" for k, v in balances.items()])
            logger.info(f"Fetched Binance holdings: {holdings_str}")
            return balances
        except Exception as e:
            logger.error(f"Failed to fetch Binance holdings: {e}")
            raise e

    async def create_market_buy_order(
        self, symbol: str, quantity_usd: float, client_order_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Places a market buy order for the specified amount in USD (quote asset).
        
        Args:
            symbol: Trading pair (e.g., "BTCUSDC")
            quantity_usd: Amount of quote asset to spend
            client_order_id: Our own order ID, used to look the order up if the response is lost
            
        Returns:
            Binance API response dict
        """
        try:
            # Basic validation
            if quantity_usd <= 0:
                raise ValueError("Order amount must be positive")
            
            # Binance requires string for decimal precision
            # Round to 2 decimals for USDC/USDT to be safe, though quoteOrderQty handles precision well
            qty_str = f"{quantity_usd:.2f}"
            
            params = {
                "symbol": symbol,
                "side": "BUY",
                "type": "MARKET",
                "quoteOrderQty": qty_str
            }
            if client_order_id:
                params["newClientOrderId"] = client_order_id
            
            logger.info(f"Placing LIVE MARKET BUY order: {symbol} for {qty_str} USD")
            
            response = await self._request("POST", "/api/v3/order", params=params, signed=True)
            
            logger.info(
                f"Order placed successfully! "
                f"ID: {response.get('orderId')}, "
                f"Status: {response.get('status')}, "
                f"Executed: {response.get('cummulativeQuoteQty')} {symbol[-4:]}"
            )
            return response
            
        except Exception as e:
            logger.error(f"Failed to place market buy order: {e}")
            raise e

    async def execute_market_order_with_confirmation(
        self,
        symbol: str,
        quote_quantity: float,
        max_wait_seconds: int = 10,
        poll_interval: float = 1.0,
        client_order_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Execute market order and wait for trade confirmation.
        
        This method:
        1. Places a market buy order
        2. Polls for actual trade fills (retries with configurable timeout)
        3. Returns aggregated confirmed trade data
        
        Args:
            symbol: Trading pair (e.g., "BTCUSDC")
            quote_quantity: Amount in quote currency to spend
            max_wait_seconds: Maximum time to wait for trade confirmation
            poll_interval: Seconds between polling attempts
            client_order_id: Our own order ID; generated when not given
            
        Returns:
            Dictionary containing:
                - order_id: Binance order ID
                - trades: List of confirmed trades
                - total_btc: Total BTC purchased
                - avg_price: Average execution price
                - total_fee: Total fee amount
                - fee_asset: Fee currency
                
        Raises:
            OrderStatusUnknownError: If the order may have executed but could not be confirmed
            ValueError: On API errors or invalid parameters
        """
        import asyncio
        
        # Step 1: Place the market order
        client_order_id = client_order_id or f"dca-{uuid.uuid4().hex[:24]}"
        logger.info(f"🚀 Executing market order: {symbol} for ${quote_quantity:.2f} ({client_order_id})")
        try:
            order_response = await self.create_market_buy_order(
                symbol, quote_quantity, client_order_id=client_order_id
            )
        except Exception as place_error:
            # The order may have reached Binance even though we got an error back
            order_response = await self._find_order_after_failed_placement(
                symbol, client_order_id, place_error
            )
        order_id = order_response.get("orderId")
        
        if not order_id:
            raise ValueError("Failed to retrieve order ID from order response")
        
        # Step 2: Poll for trade confirmation
        max_attempts = int(max_wait_seconds / poll_interval)
        logger.info(f"⏳ Waiting for trade confirmation (max {max_wait_seconds}s)...")
        
        for attempt in range(1, max_attempts + 1):
            logger.debug(f"   Polling attempt {attempt}/{max_attempts}...")
            
            try:
                # Query trades for this specific order ID
                params = {
                    "symbol": symbol,
                    "orderId": order_id
                }
                trades = await self._request("GET", "/api/v3/myTrades", params=params, signed=True)
                
                if trades:
                    logger.info(f"✅ Trades confirmed! Found {len(trades)} fill(s)")
                    break
                else:
                    logger.debug(f"   No fills yet (attempt {attempt}/{max_attempts})")
                    
            except Exception as e:
                logger.warning(f"   Error querying trades: {e}")
            
            # Wait before next attempt (except on last attempt)
            if attempt < max_attempts:
                await asyncio.sleep(poll_interval)
        else:
            # Exhausted all attempts without finding trades
            raise OrderStatusUnknownError(
                f"Failed to retrieve trades for order {order_id} after {max_wait_seconds}s. "
                f"Order may still be processing on Binance.",
                order_id=order_id,
                client_order_id=client_order_id,
            )
        
        # Step 3: Aggregate trade data
        total_btc = 0.0
        total_quote = 0.0
        total_fee = 0.0
        fee_asset = ""
        
        for trade in trades:
            qty = float(trade.get("qty", 0))
            quote_qty = float(trade.get("quoteQty", 0))
            commission = float(trade.get("commission", 0))
            commission_asset = trade.get("commissionAsset", "")
            
            total_btc += qty
            total_quote += quote_qty
            total_fee += commission
            fee_asset = commission_asset  # Use the last one (usually all the same)
        
        avg_price = total_quote / total_btc if total_btc > 0 else 0.0
        
        logger.info(
            f"📊 Order execution summary: "
            f"{total_btc:.8f} BTC @ ${avg_price:,.2f} avg "
            f"(Fee: {total_fee:.8f} {fee_asset})"
        )
        
        return {
            "order_id": order_id,
            "trades": trades,
            "total_btc": total_btc,
            "avg_price": avg_price,
            "total_fee": total_fee,
            "fee_asset": fee_asset,
            "quote_spent": total_quote
        }

    async def _find_order_after_failed_placement(
        self, symbol: str, client_order_id: str, place_error: Exception
    ) -> Dict[str, Any]:
        """
        Look up an order whose placement returned an error.

        Returns the order if Binance has it, re-raises the placement error if
        Binance confirms the order does not exist, and raises
        OrderStatusUnknownError if neither can be confirmed.
        """
        try:
            order = await self._request(
                "GET",
                "/api/v3/order",
                params={"symbol": symbol, "origClientOrderId": client_order_id},
                signed=True,
            )
        except Exception as lookup_error:
            if "-2013" in str(lookup_error):  # Order does not exist
                raise place_error
            raise OrderStatusUnknownError(
                f"Order placement failed ({place_error}) and its status could not be verified",
                client_order_id=client_order_id,
            ) from lookup_error

        logger.warning(
            f"Order placement returned an error, but Binance has order {order.get('orderId')} "
            f"({client_order_id}, status {order.get('status')})"
        )
        return order

    async def get_current_price(self, symbol: str) -> float:
        """
        Fetch current market price for a trading pair.
        
        Args:
            symbol: Trading pair (e.g., "BTCUSDC")
            
        Returns:
            Current price as float
        """
        try:
            response = await self._request("GET", "/api/v3/ticker/price", params={"symbol": symbol})
            price = float(response["price"])
            logger.debug(f"Current {symbol} price: {price}")
            return price
        except Exception as e:
            logger.error(f"Failed to fetch current price for {symbol}: {e}")
            raise e

    # Spot pairs BTC has been bought on, and the currency each quote is counted in
    BTC_BUY_PAIRS = (("BTCUSDC", "USD"), ("BTCFDUSD", "USD"), ("BTCUSDT", "USD"), ("BTCEUR", "EUR"))
    CARD_PAGE_SIZE = 500

    async def get_btc_buys(self) -> list:
        """
        Every BTC buy: spot trades on BTC_BUY_PAIRS, card purchases ("Buy Crypto")
        and Auto-Invest plans.

        Returns [{"kind", "ref", "time", "day", "btc", "quote_amount", "currency",
        "fee_amount", "fee_asset"}]; ref is unique per buy. A trade costs qty x price
        (the last 1000 trades of each pair, the API's limit); a card purchase costs the
        whole amount paid, its fee included; an Auto-Invest purchase what it spent plus its fee.
        """
        self.card_funding = []
        buys = await self._auto_invest_btc_buys()
        for symbol, currency in self.BTC_BUY_PAIRS:
            trades = await self._request("GET", "/api/v3/myTrades", params={"symbol": symbol, "limit": 1000}, signed=True)
            for t in trades:
                if t.get("isBuyer"):
                    qty = float(t["qty"])
                    buys.append({**self._when(t["time"]), "kind": symbol, "ref": f"{symbol}:{t.get('id')}",
                                 "btc": qty, "quote_amount": qty * float(t["price"]), "currency": currency,
                                 "fee_amount": float(t.get("commission") or 0), "fee_asset": t.get("commissionAsset")})
        page = 1
        while True:
            response = await self._request("GET", "/sapi/v1/fiat/payments", params={
                "transactionType": 0, "beginTime": 1483228800000,  # 2017-01-01, before Binance opened
                "page": page, "rows": self.CARD_PAGE_SIZE,
            }, signed=True)
            rows = response.get("data") or []
            for r in rows:
                if (r.get("cryptoCurrency") == "USDC" and r.get("status") == "Completed"
                        and r.get("fiatCurrency") == "EUR"):
                    self.card_funding.append((self._when(r["createTime"])["time"],
                                              float(r["obtainAmount"]), float(r["sourceAmount"])))
                if r.get("cryptoCurrency") == "BTC" and r.get("status") == "Completed":
                    buys.append({**self._when(r["createTime"]), "kind": "CARD", "ref": f"CARD:{r.get('orderNo')}",
                                 "btc": float(r["obtainAmount"]), "quote_amount": float(r["sourceAmount"]),
                                 "currency": r["fiatCurrency"],
                                 "fee_amount": float(r.get("totalFee") or 0), "fee_asset": r["fiatCurrency"]})
            if len(rows) < self.CARD_PAGE_SIZE:
                return buys
            page += 1

    async def euro_funding(self, first_buy):
        """EUR spent for USDC, net of known spot commission. Negative lots consume USDC."""
        lots = list(getattr(self, "card_funding", []))
        for symbol in ("EURUSDC", "USDCEUR"):
            try:
                rows = await self.get_all_btc_trades(symbol)
            except ValueError:
                continue  # Pair unavailable or access restricted
            for row in rows:
                base, quote = float(row["qty"]), float(row["quoteQty"])
                eur, usdc = (base, quote) if symbol == "EURUSDC" else (quote, base)
                buying_usdc = bool(row["isBuyer"]) == (symbol == "USDCEUR")
                if not buying_usdc:
                    usdc = -usdc
                fee = float(row.get("commission") or 0)
                if row.get("commissionAsset") == "USDC":
                    usdc -= fee
                elif row.get("commissionAsset") == "EUR":
                    eur += fee
                lots.append((self._when(row["time"])["time"], usdc, eur))
        # Convert accepts up to 30 days. Include a funding window before
        # the first BTC buy and reuse completed windows across refreshes.
        window = 30 * 86400000
        now = int(time.time() * 1000)
        start = (int(first_buy.timestamp() * 1000) // window - 1) * window
        while start <= now:
            end = min(now, start + window - 1)
            key = (self.api_key, start)
            if key in _convert_closed:
                lots.extend(_convert_closed[key])
            else:
                try:
                    found = await self._conversion_window(start, end)
                except ValueError:
                    break
                lots.extend(found)
                if end < now:
                    _convert_closed[key] = found
            start += window
        return lots

    async def _conversion_window(self, start, end):
        response = await self._request("GET", "/sapi/v1/convert/tradeFlow", params={
            "startTime": start, "endTime": end, "limit": 1000,
        }, signed=True)
        if response.get("moreData") and start < end:
            mid = (start + end) // 2
            return await self._conversion_window(start, mid) + await self._conversion_window(mid + 1, end)
        lots = []
        for row in response["list"]:
            if row["orderStatus"] != "SUCCESS":
                continue
            moment = self._when(row["createTime"])["time"]
            if row["fromAsset"] == "EUR" and row["toAsset"] == "USDC":
                lots.append((moment, float(row["toAmount"]), float(row["fromAmount"])))
            elif row["fromAsset"] == "USDC":
                lots.append((moment, -float(row["fromAmount"]), 0))
        return lots

    async def _auto_invest_btc_buys(self) -> list:
        now = int(time.time() * 1000)
        buys = []
        window = 0
        while AUTO_INVEST_START_MS + window * AUTO_INVEST_WINDOW_MS <= now:
            start = AUTO_INVEST_START_MS + window * AUTO_INVEST_WINDOW_MS
            end = start + AUTO_INVEST_WINDOW_MS - 1
            key = (self.api_key, window)
            if key in _auto_invest_closed:
                buys.extend(_auto_invest_closed[key])
            else:
                found = await self._auto_invest_window(start, min(end, now))
                if end < now:
                    _auto_invest_closed[key] = found
                buys.extend(found)
            window += 1
        return buys

    async def _auto_invest_window(self, start: int, end: int) -> list:
        buys, page = [], 1
        while True:
            response = await self._request("GET", "/sapi/v1/lending/auto-invest/history/list", params={
                "startTime": start, "endTime": end, "size": 100, "current": page,
            }, signed=True)
            rows = response.get("list") or []
            for r in rows:
                if r.get("targetAsset") != "BTC" or r.get("transactionStatus") != "SUCCESS":
                    continue
                source = r["sourceAsset"]
                spent = float(r["sourceAssetAmount"])
                fee = float(r.get("transactionFee") or 0)
                if r.get("transactionFeeUnit") == source:
                    spent += fee
                buys.append({**self._when(r["transactionDateTime"]), "kind": "AUTO_INVEST",
                             "source_asset": source, "ref": f"AUTO_INVEST:{r.get('id')}",
                             "btc": float(r["targetAssetAmount"]), "quote_amount": spent,
                             "currency": "USD" if source in STABLECOINS else source,
                             "fee_amount": fee, "fee_asset": r.get("transactionFeeUnit")})
            if len(rows) < 100:
                return buys
            page += 1

    @staticmethod
    def _when(ms: int) -> dict:
        from datetime import datetime, timezone
        moment = datetime.fromtimestamp(ms / 1000, tz=timezone.utc)
        return {"time": moment, "day": moment.date()}

    async def calculate_avg_buy_price(self, symbol: str) -> float:
        """
        Calculate estimated average buy price (cost basis) from trade history.

        See calculate_buy_cost_basis for limitations.

        Returns:
            Average buy price as float, or 0.0 if no buy trades found
        """
        return (await self.calculate_buy_cost_basis(symbol))["avg_price"]

    async def calculate_buy_cost_basis(self, symbol: str) -> Dict[str, float]:
        """
        Sum buy trades from trade history into a cost basis.

        IMPORTANT LIMITATIONS:
        - Only considers last 1000 trades (Binance API limit)
        - Does NOT account for deposits/withdrawals
        - Does NOT account for transfers between accounts
        - This is an ESTIMATION for portfolio tracking, not tax/accounting

        Args:
            symbol: Trading pair (e.g., "BTCUSDC")

        Returns:
            {"avg_price", "total_btc", "total_cost"}; all 0.0 if no buy trades found
        """
        try:
            # Fetch recent trades (max 1000 per API limitations)
            params = {
                "symbol": symbol,
                "limit": 1000  # Maximum allowed by Binance
            }
            response = await self._request("GET", "/api/v3/myTrades", params=params, signed=True)
            
            total_cost = 0.0
            total_quantity = 0.0
            buy_count = 0
            
            for trade in response:
                # Only consider buy trades
                if trade.get("isBuyer", False):
                    qty = float(trade.get("qty", 0))
                    price = float(trade.get("price", 0))
                    
                    # Add to totals
                    total_quantity += qty
                    total_cost += (qty * price)
                    buy_count += 1
            
            if total_quantity > 0:
                avg_price = total_cost / total_quantity
                logger.info(
                    f"Calculated avg buy price for {symbol}: ${avg_price:.2f} "
                    f"(based on {buy_count} buy trades, {total_quantity:.8f} BTC)"
                )
            else:
                logger.warning(f"No buy trades found for {symbol}")
                avg_price = 0.0
            return {"avg_price": avg_price, "total_btc": total_quantity, "total_cost": total_cost}
                
        except Exception as e:
            logger.error(f"Failed to calculate average buy price for {symbol}: {e}")
            raise e

    async def get_all_btc_trades(self, symbol: str = "BTCUSDC", limit: int = 1000):
        """
        Fetch all BTC trades from Binance (last 1000 max).
        
        Args:
            symbol: Trading pair (default: "BTCUSDC")
            limit: Number of trades to fetch (max 1000 per Binance limit)
            
        Returns:
            List of trade dictionaries from Binance
        """
        try:
            params = {"symbol": symbol, "limit": limit}
            trades = await self._request("GET", "/api/v3/myTrades", params=params, signed=True)
            logger.info(f"Fetched {len(trades)} trades for {symbol}")
            return trades
        except Exception as e:
            logger.error(f"Failed to fetch trades for {symbol}: {e}")
            raise e
