import numpy as np
from market_feed import EXCHANGE_BIAS

def ema(arr: np.ndarray, period: int) -> np.ndarray:
    alpha = 2 / (period + 1)
    res = np.zeros_like(arr, dtype=float)
    res[0] = arr[0]
    for i in range(1, len(arr)):
        res[i] = alpha * arr[i] + (1 - alpha) * res[i - 1]
    return res

def calc_t7(highs: np.ndarray, lows: np.ndarray, closes: np.ndarray, period: int = 7) -> np.ndarray:
    t7 = np.zeros_like(closes, dtype=float)
    for i in range(len(closes)):
        st = max(0, i - period + 1)
        mid = (np.max(highs[st:i+1]) + np.min(lows[st:i+1])) / 2.0
        t7[i] = (mid + closes[i]) / 2.0
    return ema(t7, 3)

def calc_adx(highs: np.ndarray, lows: np.ndarray, closes: np.ndarray, p: int = 14):
    up = np.concatenate(([0.0], np.diff(highs)))
    dn = np.concatenate(([0.0], -np.diff(lows)))
    pdm = np.where((up > dn) & (up > 0), up, 0.0)
    mdm = np.where((dn > up) & (dn > 0), dn, 0.0)
    tr = np.maximum(highs - lows, np.maximum(np.abs(highs - np.roll(closes, 1)), np.abs(lows - np.roll(closes, 1))))
    tr[0] = highs[0] - lows[0]
    atr = ema(tr, p) + 1e-12
    pdi = 100 * ema(pdm, p) / atr
    mdi = 100 * ema(mdm, p) / atr
    dx = 100 * np.abs(pdi - mdi) / (pdi + mdi + 1e-12)
    return float(ema(dx, p)[-1]), float(pdi[-1]), float(mdi[-1]), float(atr[-1])

def calc_supertrend(highs: np.ndarray, lows: np.ndarray, closes: np.ndarray, p: int = 10, mult: float = 3.0):
    tr = np.maximum(highs - lows, np.maximum(np.abs(highs - np.roll(closes, 1)), np.abs(lows - np.roll(closes, 1))))
    atr = ema(tr, p)
    hl2 = (highs + lows) / 2.0
    ub, lb = hl2 + mult * atr, hl2 - mult * atr
    trend = 1
    for i in range(1, len(closes)):
        if closes[i] > ub[i - 1]:
            trend = 1
        elif closes[i] < lb[i - 1]:
            trend = -1
    return trend
def analyze_candles(candles: list, asset: str, tf_name: str, payout: int):
    ex = EXCHANGE_BIAS.get(asset, {"bias": 0, "source": "PO LIVE"})
    if len(candles) < 35:
        p = float(candles[-1]["c"]) if candles else 0.0
        return {"asset": asset, "tf": tf_name, "price": round(p, 5), "payout": payout, "signal": "WAIT", "confidence": 40, "hits": "0/16", "exp": "3 мин", "exp_sec": 180, "timing": "Сбор истории...", "why": "Накапливаем свечи для 16 индикаторов", "t7_dir": "FLAT", "t7_line": [], "bank_bias": ex["bias"], "bank_src": ex["source"], "buyers": 50, "sellers": 50, "support": round(p, 5), "resistance": round(p, 5)}

    o = np.array([c["o"] for c in candles[-120:]], dtype=float)
    h = np.array([c["h"] for c in candles[-120:]], dtype=float)
    l = np.array([c["l"] for c in candles[-120:]], dtype=float)
    c = np.array([c["c"] for c in candles[-120:]], dtype=float)
    price = float(c[-1])

    e9, e21, e50, e200 = ema(c, 9), ema(c, 21), ema(c, 50), ema(c, 200)
    t7_arr = calc_t7(h, l, c, 7)
    t7_now = float(t7_arr[-1])
    adx, pdi, mdi, atr = calc_adx(h, l, c, 14)
    st_dir = calc_supertrend(h, l, c, 10, 3.0)

    d = np.diff(c)
    rsi = float(100 - 100 / (1 + (np.mean(np.maximum(d[-14:], 0)) / (np.mean(np.maximum(-d[-14:], 0)) + 1e-12))))
    lo14, hi14 = float(np.min(l[-14:])), float(np.max(h[-14:]))
    stoch = 100.0 * (price - lo14) / (hi14 - lo14 + 1e-12)
    willr = -100.0 * (hi14 - price) / (hi14 - lo14 + 1e-12)
    tp = (h[-20:] + l[-20:] + c[-20:]) / 3.0
    cci = float((tp[-1] - np.mean(tp)) / (0.015 * np.mean(np.abs(tp - np.mean(tp))) + 1e-12))

    bb_mid = float(np.mean(c[-20:]))
    bb_std = float(np.std(c[-20:]))
    bb_up, bb_dn, bb_w = bb_mid + 2 * bb_std, bb_mid - 2 * bb_std, 4 * bb_std
    macd_line = ema(c, 12) - ema(c, 26)
    macd_sig = ema(macd_line, 9)
    macd_hist = float(macd_line[-1] - macd_sig[-1])

    sup = round(float(np.percentile(l[-45:], 10)), 5)
    res = round(float(np.percentile(h[-45:], 90)), 5)
    pivot = (float(h[-2]) + float(l[-2]) + float(c[-2])) / 3.0
    sar_up = price > float(np.min(l[-5:])) and c[-1] > c[-2]
    sar_dn = price < float(np.max(h[-5:])) and c[-1] < c[-2]

    body = abs(c[-1] - o[-1])
    lo_wick = min(o[-1], c[-1]) - l[-1]
    hi_wick = h[-1] - max(o[-1], c[-1])
    bull_pa = (c[-1] > o[-1] and lo_wick > body * 0.9) or (c[-1] > o[-1] and c[-2] < o[-2] and c[-1] > o[-2])
    bear_pa = (c[-1] < o[-1] and hi_wick > body * 0.9) or (c[-1] < o[-1] and c[-2] > o[-2] and c[-1] < o[-2])

    is_flat = adx < 18.0 and bb_w < atr * 1.35
    near_sup = abs(price - sup) <= atr * 0.65 or price <= bb_dn
    near_res = abs(res - price) <= atr * 0.65 or price >= bb_up
    room_up = (res - price) > atr * 0.35 or price > res
    room_dn = (price - sup) > atr * 0.35 or price < sup

    call_pts, put_pts, c_why, p_why = 0, 0, [], []
    if price > t7_now: call_pts += 1; c_why.append("T7 выше цены")
    else: put_pts += 1; p_why.append("T7 ниже цены")
    if e9[-1] > e21[-1]: call_pts += 1
    else: put_pts += 1
    if price > e50[-1]: call_pts += 1; c_why.append("тренд EMA50")
    else: put_pts += 1; p_why.append("тренд EMA50")
    if price > e200[-1]: call_pts += 1
    else: put_pts += 1
    if st_dir == 1: call_pts += 1; c_why.append("SuperTrend вверх")
    else: put_pts += 1; p_why.append("SuperTrend вниз")
    if sar_up: call_pts += 1
    elif sar_dn: put_pts += 1
    if pdi > mdi and adx >= 18: call_pts += 1
    elif mdi > pdi and adx >= 18: put_pts += 1
    if rsi < 34 or (48 < rsi < 68 and c[-1] > c[-2]): call_pts += 1; c_why.append(f"RSI {int(rsi)}")
    elif rsi > 66 or (32 < rsi < 52 and c[-1] < c[-2]): put_pts += 1; p_why.append(f"RSI {int(rsi)}")
    if stoch < 24: call_pts += 1; c_why.append("Stoch перепродан")
    elif stoch > 76: put_pts += 1; p_why.append("Stoch перекуплен")
    if willr < -78: call_pts += 1
    elif willr > -22: put_pts += 1
    if cci < -105: call_pts += 1
    elif cci > 105: put_pts += 1
    if macd_hist > 0 and macd_line[-1] > macd_sig[-1]: call_pts += 1; c_why.append("MACD импульс")
    elif macd_hist < 0 and macd_line[-1] < macd_sig[-1]: put_pts += 1; p_why.append("MACD спад")
    if near_sup: call_pts += 2; c_why.append(f"отбой от S {sup}")
    if near_res: put_pts += 2; p_why.append(f"отбой от R {res}")
    if price > pivot: call_pts += 1
    else: put_pts += 1
    if bull_pa: call_pts += 2; c_why.append("свечной разворот")
    if bear_pa: put_pts += 2; p_why.append("свечной разворот")

    if is_flat and not (near_sup or near_res):
        call_pts, put_pts = min(call_pts, 6), min(put_pts, 6)
    if not room_up:
        call_pts = min(call_pts, 6)
    if not room_dn:
        put_pts = min(put_pts, 6)

    best = max(call_pts, put_pts)
    conf = min(96, max(42, int(42 + best * 4.5)))
    buyers = min(92, max(8, int(round(100 * call_pts / (call_pts + put_pts + 1e-9)))))

    if adx >= 28:
        exp_label, exp_sec = "1 мин", 60
    elif is_flat or near_sup or near_res:
        exp_label, exp_sec = "3 мин", 180
    else:
        exp_label, exp_sec = "2 мин", 120

    if call_pts >= 9 and (call_pts - put_pts) >= 4:
        sig = "CALL"
        timing = "ВХОД ПРЯМО СЕЙЧАС (на закрытии свечи)"
        why = f"{'Боковик (отбой от низа)' if is_flat else 'Импульс тренда'} • " + " • ".join((c_why or ["совпадение индикаторов"])[:4]) + f" • S:{sup} / R:{res}"
    elif put_pts >= 9 and (put_pts - call_pts) >= 4:
        sig = "PUT"
        timing = "ВХОД ПРЯМО СЕЙЧАС (на закрытии свечи)"
        why = f"{'Боковик (отбой от верха)' if is_flat else 'Импульс тренда'} • " + " • ".join((p_why or ["совпадение индикаторов"])[:4]) + f" • S:{sup} / R:{res}"
    else:
        sig = "WAIT"
        timing = f"Ждём подтверждения • Экспирация {exp_label}"
        state_txt = "БОКОВИК (середина канала)" if is_flat else ("Упёрлись в уровень" if (not room_up or not room_dn) else "Набор импульса")
        why = f"{state_txt} • ADX {int(adx)} • S:{sup} / R:{res} ({best}/16)"

    return {
        "asset": asset, "tf": tf_name, "price": round(price, 5), "payout": payout,
        "signal": sig, "confidence": conf, "hits": f"{best}/16",
        "exp": exp_label, "exp_sec": exp_sec, "timing": timing, "why": why,
        "t7_dir": "UP" if price > t7_now else "DN",
        "t7_line": [round(float(v), 5) for v in t7_arr[-45:]],
        "bank_bias": ex["bias"], "bank_src": ex["source"],
        "buyers": buyers, "sellers": 100 - buyers,
        "support": sup, "resistance": res,
    }
