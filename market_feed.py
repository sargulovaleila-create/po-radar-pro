import asyncio, json, urllib.request, websockets

EXCHANGE_BIAS, SPOT_PRICES = {}, {}
BINANCE_STREAMS = {"btcusdt": "BTCUSD_otc", "ethusdt": "ETHUSD_otc", "ltcusdt": "LTCUSD_otc", "solusdt": "SOLUSD_otc", "xrpusdt": "XRPUSD_otc", "bnbusdt": "BNBUSD_otc"}
KEY_FX = {"EURUSD": "EURUSD=X", "EURUSD_otc": "EURUSD=X", "GBPUSD": "GBPUSD=X", "GBPUSD_otc": "GBPUSD=X", "USDJPY": "JPY=X", "USDJPY_otc": "JPY=X", "XAUUSD": "GC=F", "XAUUSD_otc": "GC=F", "USCrude_otc": "CL=F", "#AAPL_otc": "AAPL", "#TSLA_otc": "TSLA"}

def _fetch(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=3) as r:
        return json.loads(r.read().decode())

async def binance_ws_worker():
    url = "wss://://binance.com" + "/".join(f"{s}@ticker" for s in BINANCE_STREAMS)
    while True:
        try:
            async with websockets.connect(url, ping_interval=20) as ws:
                async for raw in ws:
                    d = json.loads(raw).get("data", {})
                    s = d.get("s", "").lower()
                    if s in BINANCE_STREAMS:
                        a = BINANCE_STREAMS[s]
                        p, chg = float(d["c"]), float(d["P"])
                        SPOT_PRICES[a] = p
                        EXCHANGE_BIAS[a] = {"bias": "BUY" if chg > 0.25 else ("SELL" if chg < -0.25 else "NEUTRAL"), "delta": round(chg, 2), "source": "Binance Live"}
        except Exception:
            await asyncio.sleep(3)

async def interbank_fx_worker():
    tickers = list(set(KEY_FX.values()))
    while True:
        for t in tickers:
            try:
                res = await asyncio.to_thread(_fetch, f"https://yahoo.com{t}?interval=5m&range=1h")
                m = res["chart"]["result"][0]["meta"]
                cur, prev = float(m["regularMarketPrice"]), float(m["chartPreviousClose"])
                chg = ((cur - prev) / (prev + 1e-9)) * 100
                b = "BUY" if chg > 0.08 else ("SELL" if chg < -0.08 else "NEUTRAL")
                src = "Interbank FX" if "=X" in t else ("COMEX" if "=F" in t else "NASDAQ")
                for a, yt in KEY_FX.items():
                    if yt == t:
                        SPOT_PRICES[a] = cur
                        EXCHANGE_BIAS[a] = {"bias": b, "delta": round(chg, 2), "source": src}
            except Exception:
                pass
            await asyncio.sleep(0.5)
        await asyncio.sleep(15)
