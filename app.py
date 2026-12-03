import zlib
import urllib.request, urllib.parse, time
import asyncio, json, os, random, struct, time, zlib
from http import HTTPStatus
import websockets
from assets import ASSETS, ALL_ASSETS, TIMEFRAMES
from indicators import analyze_candles
from market_feed import binance_ws_worker, interbank_fx_worker, SPOT_PRICES

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SSID_FILE = os.path.join(BASE_DIR, "ssid.txt")
HTML_FILE = os.path.join(BASE_DIR, "index.html")

SAVED_SSID = os.environ.get("PO_SSID", "").strip()
if not SAVED_SSID and os.path.exists(SSID_FILE):
    SAVED_SSID = open(SSID_FILE).read().strip()

STATE = {
    "ssid": SAVED_SSID, "connected": False, "mode": "Подключение...",
    "ticks": {}, "payouts": {}, "po_exact": set(),
    "balance": 100.0, "risk_pct": 2.0, "stop_loss_pct": 10.0,
}

BASE_PRICES = {"EURUSD_otc": 1.0845, "GBPUSD_otc": 1.2672, "USDJPY_otc": 154.32, "XAUUSD_otc": 2645.5, "USCrude_otc": 69.4, "#AAPL_otc": 228.1, "#TSLA_otc": 342.8, "BTCUSD_otc": 94200.0}

LIVE_ASSETS = {k: [] for k in ASSETS.keys()}
for a in ALL_ASSETS:
    base = BASE_PRICES.get(a, 1.15000)
    now = time.time()
    STATE["ticks"][a] = [(now - (2500 - i) * 15, base) for i in range(2500)]

def build_candles(ticks, tf_sec, limit=75):
    buckets = {}
    for ts, price in ticks:
        b = int(ts // tf_sec) * tf_sec
        if b not in buckets: buckets[b] = {"open": price, "high": price, "low": price, "close": price}
        else:
            c = buckets[b]; c["high"] = max(c["high"], price); c["low"] = min(c["low"], price); c["close"] = price
    res = [buckets[k] for k in sorted(buckets.keys())[-limit:]]
    for i in range(1, len(res)):
        res[i]["open"] = res[i-1]["close"]
        res[i]["high"] = max(res[i]["high"], res[i]["open"], res[i]["close"])
        res[i]["low"] = min(res[i]["low"], res[i]["open"], res[i]["close"])
    return res

async def po_worker():
    real_urls = [
        "wss://api-eu.po.market/socket.io/?EIO=4&transport=websocket",
        "wss://api-l.po.market/socket.io/?EIO=4&transport=websocket",
        "wss://api-sc.po.market/socket.io/?EIO=4&transport=websocket",
        "wss://api-c.po.market/socket.io/?EIO=4&transport=websocket",
        "wss://api-fin.po.market/socket.io/?EIO=4&transport=websocket",
        "wss://api-fr.po.market/socket.io/?EIO=4&transport=websocket",
        "wss://api-asia.po.market/socket.io/?EIO=4&transport=websocket",
        "wss://api-us-north.po.market/socket.io/?EIO=4&transport=websocket",
    ]
    demo_urls = [
        "wss://demo-api-eu.po.market/socket.io/?EIO=4&transport=websocket",
    ]
    idx = 0
    while True:
        ssid = STATE["ssid"].strip().strip("'")
        if ssid.startswith(""") and ssid.endswith(""") and not ssid.startswith("42"):
            ssid = ssid[1:-1]
        if ssid:
            try:
                open(SSID_FILE, "w").write(ssid)
            except Exception:
                pass
            if ssid.startswith("42"):
                auth_msg = ssid
                try:
                    payload = json.loads(ssid[2:])[1]
                    is_demo = int(payload.get("isDemo", 0)) == 1
                except Exception:
                    STATE["status_msg"] = "Ошибка: неверный формат 42[auth]"
                    await asyncio.sleep(5)
                    continue
            else:
                is_demo = True
                auth_msg = f'42["auth",{{"session":{json.dumps(ssid)},"isDemo":1,"uid":0,"platform":2}}]'
            urls = demo_urls if is_demo else real_urls
            url = urls[idx % len(urls)]; idx += 1
            host = url.split("//")[1].split("/")[0].split(".")[0]
            try:
                proxy_url = os.environ.get("PROXY_URL", "").strip()
                headers = {
                    "Origin": "https://pocketoption.com",
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
                    "Accept-Language": "ru-RU,ru;q=0.9,en-US;q=0.8,en;q=0.7"
                }
                kw = {"additional_headers": headers, "ping_interval": None, "open_timeout": 15}
                if proxy_url:
                    kw["proxy"] = proxy_url
                async with websockets.connect(url, **kw) as ws:
                    await ws.recv()
                    await ws.send("40")
                    r40 = await asyncio.wait_for(ws.recv(), timeout=30)
                    await asyncio.sleep(0.2)
                    await ws.send(auth_msg)
                    await asyncio.sleep(0.2)
                    await ws.send('42["ps"]')
                    last_pkt = "wait"
                    subscribed = False
                    while STATE["ssid"].strip() == ssid:
                        try:
                            raw = await asyncio.wait_for(ws.recv(), timeout=30)
                        except asyncio.TimeoutError:
                            await ws.send('42["ps"]')
                            raw = await asyncio.wait_for(ws.recv(), timeout=30)
                        if isinstance(raw, bytes):
                            if raw[:1] not in (b"[", b"4", b"0", b"2", b"3"):
                                try:
                                    raw = zlib.decompress(raw)
                                except Exception:
                                    pass
                            raw = raw.decode("utf-8", errors="ignore")
                        last_pkt = str(raw)[:20]
                        if raw == "2":
                            await ws.send("3")
                            continue
                        json_part = None
                        if raw.startswith("42"):
                            json_part = raw[2:]
                        elif raw.startswith("451-"):
                            json_part = raw[4:]
                        elif raw.startswith("["):
                            json_part = raw
                        if not json_part:
                            continue
                        try:
                            pl = json.loads(json_part)
                        except Exception:
                            continue
                        if not subscribed and (
                            (isinstance(pl, list) and len(pl) >= 1 and pl[0] == "successauth")
                            or (isinstance(pl, list) and len(pl) > 0 and isinstance(pl[0], dict) and "id" in pl[0])
                        ):
                            subscribed = True
                            STATE["connected"] = True
                            STATE["status_msg"] = "PO LIVE"; STATE["po_ws"] = ws; STATE["cur_sym"] = ""
                            await ws.send('42["changeSymbol",{"asset":"EURUSD_otc","period":60}]')
                            for a in ALL_ASSETS:
                                await ws.send(f'42["subscribeSymbol","{a}"]')
                                await asyncio.sleep(0.05)
                        elif isinstance(pl, list) and ((len(pl) >= 2 and pl[0] == "updateAssets" and isinstance(pl[1], list)) or (len(pl) > 5 and isinstance(pl[0], list) and len(pl[0]) >= 6)):
                            _alist = pl[1] if pl[0] == "updateAssets" else pl
                            cat_map = {"currency": "Валюты (Биржа)", "stock": "Акции", "commodity": "Сырье и Металлы", "cryptocurrency": "Криптовалюты"}
                            new_live = {k: [] for k in ASSETS.keys()}
                            for item in _alist:
                                if not isinstance(item, list) or len(item) < 6: continue
                                try:
                                    sym, ctype, pay = str(item[1]), str(item[3]), int(item[5] or 0)
                                except Exception:
                                    continue
                                is_open = 1 if (len(item) <= 14 or item[14] in (1, True, "1")) else 0
                                if not is_open or pay <= 0: continue
                                STATE["payouts"][sym] = pay
                                if sym not in STATE["ticks"]:
                                    _b = BASE_PRICES.get(sym, 1.0)
                                    _t = time.time()
                                    STATE["ticks"][sym] = [(_t - (2500 - i) * 15, _b) for i in range(2500)]
                                    asyncio.create_task(ws.send(f'42["subscribeSymbol","{sym}"]'))
                                cname = "Валюты (OTC)" if (ctype == "currency" and "_otc" in sym) else cat_map.get(ctype, "Акции")
                                if sym not in new_live[cname]: new_live[cname].append(sym)
                            if any(new_live.values()):
                                LIVE_ASSETS.clear()
                                for k in new_live:
                                    new_live[k].sort(key=lambda x: (-STATE["payouts"].get(x, 0), x))
                                LIVE_ASSETS.update(new_live)
                        elif isinstance(pl, list) and len(pl) >= 2 and pl[0] == "updateStream" and isinstance(pl[1], list):
                            for item in _alist:
                                if isinstance(item, list) and len(item) >= 3:
                                    sym, ts, val = item[0], float(item[1]), float(item[2])
                                    if sym in STATE["ticks"]:
                                        if sym not in STATE["po_exact"]:
                                            old = STATE["ticks"][sym][-1][1]
                                            r = val / (old or val)
                                            STATE["ticks"][sym] = [(t, p * r) for t, p in STATE["ticks"][sym]]
                                            STATE["po_exact"].add(sym)
                                        STATE["ticks"][sym] = (STATE["ticks"][sym] + [(ts, val)])[-2000:]
                        elif isinstance(pl, list) and len(pl) > 0 and isinstance(pl[0], list) and len(pl[0]) >= 3 and isinstance(pl[0][0], str):
                            for item in pl:
                                if isinstance(item, list) and len(item) >= 3:
                                    sym, ts, val = item[0], float(item[1]), float(item[2])
                                    if sym in STATE["ticks"]:
                                        if sym not in STATE["po_exact"]:
                                            old = STATE["ticks"][sym][-1][1]
                                            r = val / (old or val)
                                            STATE["ticks"][sym] = [(t, p * r) for t, p in STATE["ticks"][sym]]
                                            STATE["po_exact"].add(sym)
                                        STATE["ticks"][sym] = (STATE["ticks"][sym] + [(ts, val)])[-2000:]
            except Exception as e:
                STATE["connected"] = False; STATE["status_msg"] = f"PO ({host}): {(str(e) or type(e).__name__)[:14]} [{last_pkt}]"; STATE["po_exact"].clear()
        else:
            STATE["connected"] = False; STATE["status_msg"] = "Ожидание SSID (нажмите шестеренку)"
        await asyncio.sleep(0.4)


LOG_FILE = os.path.join(BASE_DIR, "signal_history.json")
try:
    SIGNAL_LOG = json.load(open(LOG_FILE, encoding="utf-8")) if os.path.exists(LOG_FILE) else []
except Exception:
    SIGNAL_LOG = []
LAST_LOGGED, LIVE_SEEN = {}, {}

def send_tg_alert(text):
    t, c = os.environ.get("TG_BOT_TOKEN", "").strip(), os.environ.get("TG_CHAT_ID", "").strip()
    if not t or not c: return
    try:
        data = urllib.parse.urlencode({"chat_id": c, "text": text, "parse_mode": "HTML"}).encode()
        urllib.request.urlopen(urllib.request.Request(f"https://telegram.org{t}/sendMessage", data=data), timeout=5)
    except Exception: pass

def process_signals_and_log(all_res, user_tf, sec_per_bar):
    now, exp_sec = time.time(), max(60, min(600, sec_per_bar * 3))
    for it in SIGNAL_LOG:
        if it["status"] == "OPEN" and now >= it["close_ts"]:
            ticks = STATE["ticks"].get(it["asset"], [])
            if ticks:
                cp = ticks[-1][1]; it["close_price"] = cp
                it["status"] = "WIN" if (cp > it["entry_price"] if it["dir"] == "CALL" else cp < it["entry_price"]) else "LOSS"
    for r in all_res:
        if r.get("signal") in ("CALL", "PUT") and r.get("confidence", 0) >= 75:
            key = f"{r['asset']}_{user_tf}"
            exp_sec = int(r.get("exp_sec", 180))
            if now - LAST_LOGGED.get(key, 0) >= exp_sec:
                LAST_LOGGED[key] = now
                SIGNAL_LOG.insert(0, {"time": time.strftime("%H:%M:%S", time.gmtime(now + 21600)), "asset": r["asset"] + (" [OTC]" if "_otc" in r["asset"] else " [БИРЖА]"), "dir": r["signal"], "conf": r["confidence"], "entry_price": r["price"], "exp": r.get("exp", "3 мин"), "close_price": None, "close_ts": now + exp_sec, "status": "OPEN"})
                del SIGNAL_LOG[40:]
                msg = f"<b>PO RADAR PRO</b>\nПара: <b>{r['asset']}</b> ({user_tf})\nСигнал: <b>{r['signal']}</b> ({r['confidence']}%)\nВремя сделки: <b>{r.get('exp', '3 мин')}</b>\nВход: <b>на закрытии свечи</b> (<code>{r['price']}</code>)"
                asyncio.get_event_loop().run_in_executor(None, send_tg_alert, msg)
    try:
        json.dump(SIGNAL_LOG[:40], open(LOG_FILE, "w", encoding="utf-8"), ensure_ascii=False)
    except Exception:
        pass
    closed = [x for x in SIGNAL_LOG if x["status"] in ("WIN", "LOSS")]
    wins = len([x for x in closed if x["status"] == "WIN"])
    return {"items": SIGNAL_LOG[:25], "wins": wins, "total": len(closed), "winrate": round((wins / len(closed)) * 100, 1) if closed else 0.0}

async def ws_handler(websocket):
    user_tf, selected_asset, auto_scan, min_payout = "1m", "EURUSD_otc", False, 70
    async def reader():
        nonlocal user_tf, selected_asset, auto_scan, min_payout
        try:
            async for msg in websocket:
                cmd = json.loads(msg)
                if "tf" in cmd and cmd["tf"] in TIMEFRAMES: user_tf = cmd["tf"]
                if "asset" in cmd and cmd["asset"] in STATE["ticks"]: selected_asset = cmd["asset"]; auto_scan = False
                if "auto_scan" in cmd: auto_scan = bool(cmd["auto_scan"])
                if "min_payout" in cmd: min_payout = int(cmd["min_payout"])
                if "ssid" in cmd and cmd["ssid"].strip(): STATE["ssid"] = cmd["ssid"].strip()
                if "balance" in cmd: STATE["balance"] = max(1.0, float(cmd["balance"]))
                if "risk_pct" in cmd: STATE["risk_pct"] = max(0.5, min(50.0, float(cmd["risk_pct"])))
                if "stop_loss_pct" in cmd: STATE["stop_loss_pct"] = max(1.0, min(100.0, float(cmd["stop_loss_pct"])))
        except Exception: pass
    rt = asyncio.create_task(reader())
    try:
        while True:
            info = TIMEFRAMES[user_tf]; menu_data = {}; all_res = []
            src_assets = LIVE_ASSETS if any(LIVE_ASSETS.values()) else ASSETS
            for cat_name, cat_assets in src_assets.items():
                clist = []
                for a in cat_assets:
                    if any(LIVE_ASSETS.values()) and a not in STATE["payouts"]:
                        continue
                    c = build_candles(STATE["ticks"][a], info["sec"], 60)
                    if len(c) >= 10:
                        res = analyze_candles(c, a, user_tf, info["exp"], STATE["payouts"].get(a, 80))
                        res["_c"] = c[-45:]
                        all_res.append(res)
                        clist.append({"asset": a, "payout": res["payout"], "signal": res["signal"], "confidence": res["confidence"]})
                menu_data[cat_name] = clist
            strong = [r for r in all_res if r["signal"] != "WAIT"]
            if auto_scan and (not strong or strong[0]["confidence"] < 78):
                for _mtf in ("15s", "1m", "3m", "5m"):
                    if _mtf == user_tf or _mtf not in TIMEFRAMES: continue
                    _minf = TIMEFRAMES[_mtf]
                    for _a in list(STATE["ticks"].keys()):
                        if any(LIVE_ASSETS.values()) and _a not in STATE["payouts"]: continue
                        _mc = build_candles(STATE["ticks"][_a], _minf["sec"], 60)
                        if len(_mc) >= 10:
                            _mr = analyze_candles(_a, _mc, _mtf, _minf["exp"], STATE["payouts"].get(_a, 80))
                            if _mr["signal"] != "WAIT" and _mr["confidence"] >= 78:
                                user_tf = _mtf; selected_asset = _a; auto_scan = False; break
                    if not auto_scan: break
            if strong:
                strong.sort(key=lambda x: x["confidence"], reverse=True)
                if auto_scan and strong[0]["confidence"] >= 78: selected_asset = strong[0]["asset"]; auto_scan = False
            act = next((r for r in all_res if r["asset"] == selected_asset), all_res[0])
            if STATE.get("po_ws") and STATE.get("cur_sym") != act["asset"]:
                STATE["cur_sym"] = act["asset"]
                try:
                    await STATE["po_ws"].send(f'42["changeSymbol",{{"asset":"{act["asset"]}","period":60}}]')
                    await STATE["po_ws"].send(f'42["subscribeSymbol","{act["asset"]}"]')
                except Exception:
                    pass
            candles = act.pop("_c", [])
            top_signals = [{"asset": x["asset"], "signal": x["signal"], "confidence": x["confidence"], "exp": x.get("exp", "3 мин")} for x in sorted([r for r in all_res if r.get("payout", 0) >= min_payout], key=lambda x: (1 if x.get("signal") != "WAIT" else 0, x.get("confidence", 0)), reverse=True)[:3]]
            journal_data = process_signals_and_log(all_res, user_tf, info["sec"])
            for r in all_res: r.pop("_c", None)
            bal, rp, slp = STATE["balance"], STATE["risk_pct"], STATE["stop_loss_pct"]
            await websocket.send(json.dumps({"connected": STATE["connected"], "status_msg": STATE["status_msg"], "auto_scan": auto_scan, "selected": selected_asset, "candles": candles, "analysis": act, "menu": menu_data, "top_signals": top_signals, "journal": journal_data, "rm": {"balance": round(bal, 2), "risk_pct": rp, "stake": round(bal * rp / 100, 2), "stop_loss_pct": slp, "max_loss": round(bal * slp / 100, 2)}}))
            await asyncio.sleep(0.1); continue
    except Exception: pass
    finally: rt.cancel()

PNG_ICON = b"\x89PNG\r\n\x1a\n" + struct.pack("!I", 13) + b"IHDR" + struct.pack("!IIBBBBB", 192, 192, 8, 2, 0, 0, 0) + struct.pack("!I", zlib.crc32(b"IHDR" + struct.pack("!IIBBBBB", 192, 192, 8, 2, 0, 0, 0)) & 0xffffffff) + struct.pack("!I", len(zlib.compress(b"".join(b"\x00" + b"\x1d\x4e\xd8" * 192 for _ in range(192))))) + b"IDAT" + zlib.compress(b"".join(b"\x00" + b"\x1d\x4e\xd8" * 192 for _ in range(192))) + struct.pack("!I", zlib.crc32(b"IDAT" + zlib.compress(b"".join(b"\x00" + b"\x1d\x4e\xd8" * 192 for _ in range(192)))) & 0xffffffff) + struct.pack("!I", 0) + b"IEND" + struct.pack("!I", zlib.crc32(b"IEND") & 0xffffffff)

async def process_request(conn, req):
    if req.path == "/ws": return None
    if req.path == "/sw.js": return conn.respond(HTTPStatus.OK, "self.addEventListener('fetch', e => {});")
    if req.path == "/icon.png": return websockets.Response(HTTPStatus.OK, "OK", websockets.Headers([("Content-Type","image/png")]), PNG_ICON)
    if req.path == "/manifest.json":
        m = json.dumps({"name":"PO RADAR PRO","short_name":"PO RADAR","start_url":"/","scope":"/","display":"standalone","background_color":"#0b0f19","theme_color":"#0b0f19","icons":[{"src":"/icon.png","sizes":"192x192","type":"image/png"}]})
        return websockets.Response(HTTPStatus.OK, "OK", websockets.Headers([("Content-Type","application/json")]), m.encode())
    return websockets.Response(HTTPStatus.OK, "OK", websockets.Headers([("Content-Type","text/html; charset=utf-8"),("Cache-Control","no-store, no-cache, must-revalidate")]), open(HTML_FILE, encoding="utf-8").read().encode("utf-8"))

async def main():
    port = int(os.environ.get("PORT", 8000))
    print(f"PO RADAR PRO (Turbo) запущен на порту {port}")
    asyncio.create_task(po_worker())
    asyncio.create_task(binance_ws_worker())
    asyncio.create_task(interbank_fx_worker())
    async with websockets.serve(ws_handler, "0.0.0.0", port, process_request=process_request):
        await asyncio.Future()

if __name__ == "__main__": asyncio.run(main())
