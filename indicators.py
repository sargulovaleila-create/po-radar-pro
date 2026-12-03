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
    """Индикатор Т7: сглаженный медианно-импульсный тренд за 7 свечей."""
    t7 = np.zeros_like(closes, dtype=float)
    for i in range(len(closes)):
        start = max(0, i - period + 1)
        mid_hl = (np.max(highs[start:i+1]) + np.min(lows[start:i+1])) / 2.0
        t7[i] = (mid_hl + closes[i]) / 2.0
    return ema(t7, 3)

def rsi(closes: np.ndarray, period: int = 14) -> float:
    if len(closes) < period + 1: return 50.0
    deltas = np.diff(closes)
    gains = np.where(deltas > 0, deltas, 0.0)
    losses = np.where(deltas < 0, -deltas, 0.0)
    return float(100.0 - (100.0 / (1.0 + (np.mean(gains[-period:]) / (np.mean(losses[-period:]) + 1e-12)))))

def stochastic(highs: np.ndarray, lows: np.ndarray, closes: np.ndarray, period: int = 14) -> float:
    if len(closes) < period: return 50.0
    lo, hi = np.min(lows[-period:]), np.max(highs[-period:])
    return float(100.0 * (closes[-1] - lo) / (hi - lo + 1e-12))

def cci(highs: np.ndarray, lows: np.ndarray, closes: np.ndarray, period: int = 20) -> float:
    if len(closes) < period: return 0.0
    tp = (highs[-period:] + lows[-period:] + closes[-period:]) / 3.0
    sma_tp = np.mean(tp)
    return float((tp[-1] - sma_tp) / (0.015 * (np.mean(np.abs(tp - sma_tp)) + 1e-12)))

def bollinger_bands(closes: np.ndarray, period: int = 20, std_mult: float = 2.0):
    if len(closes) < period:
        c = closes[-1]; return c, c, c
    w = closes[-period:]
    mid, std = np.mean(w), np.std(w)
    return float(mid - std_mult * std), float(mid), float(mid + std_mult * std)

def macd_hist(closes: np.ndarray) -> float:
    if len(closes) < 26: return 0.0
    m = ema(closes, 12) - ema(closes, 26)
    return float(m[-1] - ema(m, 9)[-1])

def find_sr_levels(highs: np.ndarray, lows: np.ndarray, window: int = 4):
    supports, resistances = [], []
    for i in range(window, len(lows) - window):
        if lows[i] == np.min(lows[i - window : i + window + 1]): supports.append(float(lows[i]))
        if highs[i] == np.max(highs[i - window : i + window + 1]): resistances.append(float(highs[i]))
    sup = round(max(supports), 5) if supports else round(float(np.min(lows)), 5)
    res = round(min(resistances), 5) if resistances else round(float(np.max(highs)), 5)
    return sup, res

def analyze_candles(candles: list[dict], asset: str, tf_name: str, exp_time: str, payout: int) -> dict:
    opens = np.array([c["open"] for c in candles], dtype=float)
    closes = np.array([c["close"] for c in candles], dtype=float)
    highs = np.array([c["high"] for c in candles], dtype=float)
    lows = np.array([c["low"] for c in candles], dtype=float)

    price = float(closes[-1])
    t7_arr = calc_t7(highs, lows, closes, 7)
    t7_now = float(t7_arr[-1])
    t7_prev = float(t7_arr[-2]) if len(t7_arr) > 1 else t7_now
    t7_up = (price > t7_now) and (t7_now >= t7_prev)
    t7_dn = (price < t7_now) and (t7_now <= t7_prev)

    rsi_val = rsi(closes, 14)
    stoch_val = stochastic(highs, lows, closes, 14)
    cci_val = cci(highs, lows, closes, 20)
    bb_low, _, bb_high = bollinger_bands(closes, 20, 2.0)
    ema9 = float(ema(closes, 9)[-1])
    ema21 = float(ema(closes, 21)[-1])
    ema50 = float(ema(closes, 50)[-1])
    macd_h = macd_hist(closes)
    sup, res = find_sr_levels(highs, lows)

    ex = EXCHANGE_BIAS.get(asset, {"bias": "NEUTRAL", "delta": 0.0, "source": "PO Liquidity"})

    bull = 50.0 + ((50.0 - rsi_val) * 0.35 if (rsi_val < 35 or rsi_val > 65) else (rsi_val - 50.0) * 0.25)
    bull += (8.0 if ema9 > ema21 else -8.0) + (7.0 if macd_h > 0 else -7.0)
    bull += (7.0 if t7_up else (-7.0 if t7_dn else 0.0))
    if ex["bias"] == "BUY": bull += 6.0
    elif ex["bias"] == "SELL": bull -= 6.0
    buyers_pct = int(np.clip(round(bull), 12, 88))

    call_hits, put_hits = 0, 0
    call_notes, put_notes = [], []

    # 1. Индикатор Т7
    if t7_up:
        call_hits += 1
        call_notes.append("Т7 импульс вверх")
    elif t7_dn:
        put_hits += 1
        put_notes.append("Т7 импульс вниз")

    # 2. Уровни S/R и фильтр флэта (ATR vs ширина BB)
    atr = float(np.mean(highs[-14:] - lows[-14:])) if len(highs) >= 14 else float(np.mean(highs - lows))
    bb_width = bb_high - bb_low
    is_flat = (atr <= 0) or (bb_width < atr * 1.15)

    tol = max(atr * 0.45, price * 0.0005)
    near_sup = price <= sup + tol
    near_res = price >= res - tol
    room_up = (res - price) > atr * 0.35 or price > res
    room_dn = (price - sup) > atr * 0.35 or price < sup
    if near_sup:
        call_hits += 2
        call_notes.append(f"отбой от S {sup}")
    if near_res:
        put_hits += 2
        put_notes.append(f"отбой от R {res}")

    # 3. RSI (более строгие зоны экстремумов)
    if rsi_val <= 30:
        call_hits += 1
        call_notes.append(f"RSI перепродан ({rsi_val:.0f})")
    elif rsi_val >= 70:
        put_hits += 1
        put_notes.append(f"RSI перекуплен ({rsi_val:.0f})")

    # 4. Поток бирж
    if ex["bias"] == "BUY":
        call_hits += 1
        call_notes.append(f"поток {ex['source']}")
    elif ex["bias"] == "SELL":
        put_hits += 1
        put_notes.append(f"поток {ex['source']}")

    # 5-11. Фильтры тренда, отката и свечного подтверждения
    if stoch_val <= 20: call_hits += 1
    elif stoch_val >= 80: put_hits += 1

    if cci_val <= -110: call_hits += 1
    elif cci_val >= 110: put_hits += 1

    if price <= bb_low + atr * 0.15:
        call_hits += 1
        call_notes.append("касание нижней BB")
    elif price >= bb_high - atr * 0.15:
        put_hits += 1
        put_notes.append("касание верхней BB")

    trend_up = (ema9 > ema21) and (price > ema50)
    trend_dn = (ema9 < ema21) and (price < ema50)

    if trend_up: call_hits += 1
    elif trend_dn: put_hits += 1

    if price > ema21 and ema21 > ema50: call_hits += 1
    elif price < ema21 and ema21 < ema50: put_hits += 1

    if macd_h > 0:
        call_hits += 1
        call_notes.append("MACD рост")
    elif macd_h < 0:
        put_hits += 1
        put_notes.append("MACD спад")

    body = abs(closes[-1] - opens[-1])
    lower_wick = min(opens[-1], closes[-1]) - lows[-1]
    upper_wick = highs[-1] - max(opens[-1], closes[-1])
    bull_candle = (closes[-1] > opens[-1] and body >= atr * 0.25) or (lower_wick > body * 1.3 and lower_wick >= atr * 0.35)
    bear_candle = (closes[-1] < opens[-1] and body >= atr * 0.25) or (upper_wick > body * 1.3 and upper_wick >= atr * 0.35)

    if bull_candle: call_hits += 1
    if bear_candle: put_hits += 1

    # Динамический подбор экспирации (1-5 мин) под волатильность
    tf_base = {"5s": 60, "10s": 60, "15s": 60, "1m": 180, "3m": 300, "5m": 300, "10m": 600}.get(tf_name, 180)
    if tf_name == "1m":
        exp_sec = 120 if (body > atr * 1.1) else 180
    else:
        exp_sec = tf_base
    exp_label = f"{exp_sec // 60} мин"

    # Защита от контртренда без глубокого экстремума
    deep_oversold = (rsi_val <= 28 and stoch_val <= 18 and price <= bb_low + atr * 0.2)
    deep_overbought = (rsi_val >= 72 and stoch_val >= 82 and price >= bb_high - atr * 0.2)

    if trend_dn and not deep_oversold:
        call_hits = min(call_hits, 6)
    if trend_up and not deep_overbought:
        put_hits = min(put_hits, 6)

    best_hits = max(call_hits, put_hits)
    score_map = {11: 98, 10: 96, 9: 93, 8: 89, 7: 84, 6: 78, 5: 62, 4: 52, 3: 44, 2: 36, 1: 30, 0: 25}
    confidence = score_map.get(best_hits, 45)

    if not room_up:
        call_hits = min(call_hits, 5)
    if not room_dn:
        put_hits = min(put_hits, 5)
    best_hits = max(call_hits, put_hits)
    confidence = score_map.get(min(11, best_hits), 45)
    if is_flat and not (near_sup or near_res):
        signal = "WAIT"
        confidence = min(confidence, 48)
        entry_timing = "БОКОВИК (середина канала) • Ждём границу S/R"
        why = f"Боковик • S:{sup} / R:{res} • Ждём отбой от границы ({best_hits}/11)"
    elif call_hits >= 6 and (call_hits - put_hits) >= 3:
        signal = "CALL"
        entry_timing = f"ВХОД НА ЗАКРЫТИИ СВЕЧИ • На {exp_label}"
        why = ("Боковик (отбой от S) • " if is_flat else "") + " • ".join((call_notes or ["Тренд + откат + свеча"])[:3]) + f" • S:{sup} / R:{res}"
    elif put_hits >= 6 and (put_hits - call_hits) >= 3:
        signal = "PUT"
        entry_timing = f"ВХОД НА ЗАКРЫТИИ СВЕЧИ • На {exp_label}"
        why = ("Боковик (отбой от R) • " if is_flat else "") + " • ".join((put_notes or ["Тренд + откат + свеча"])[:3]) + f" • S:{sup} / R:{res}"
    else:
        signal = "WAIT"
        entry_timing = f"Ждём закрытие свечи • Сделка на {exp_label}"
        why = f"Т7 {'выше' if price > t7_now else 'ниже'} цены • Фильтр качества ({best_hits}/11)"

    return {
        "asset": asset, "tf": tf_name, "price": round(price, 5), "payout": payout,
        "signal": signal, "confidence": confidence, "hits": f"{best_hits}/11",
        "exp": exp_label, "exp_sec": exp_sec, "timing": entry_timing, "why": why,
        "t7_dir": "UP" if t7_up else ("DN" if t7_dn else "FLAT"),
        "t7_line": [round(float(v), 5) for v in t7_arr[-45:]],
        "bank_bias": ex["bias"], "bank_src": ex["source"],
        "buyers": buyers_pct, "sellers": 100 - buyers_pct,
        "support": sup, "resistance": res,
    }
