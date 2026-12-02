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

    # 2. Уровни S/R
    tol = price * 0.0007
    if price <= sup + tol:
        call_hits += 1
        call_notes.append(f"отбой от S {sup}")
    if price >= res - tol:
        put_hits += 1
        put_notes.append(f"отбой от R {res}")

    # 3. RSI
    if rsi_val <= 32:
        call_hits += 1
        call_notes.append(f"RSI перепродан ({rsi_val:.0f})")
    elif rsi_val >= 68:
        put_hits += 1
        put_notes.append(f"RSI перекуплен ({rsi_val:.0f})")

    # 4. Поток бирж
    if ex["bias"] == "BUY":
        call_hits += 1
        call_notes.append(f"поток {ex['source']} ↑")
    elif ex["bias"] == "SELL":
        put_hits += 1
        put_notes.append(f"поток {ex['source']} ↓")

    # 5-11. Остальные скрытые индикаторы
    if stoch_val <= 22: call_hits += 1
    elif stoch_val >= 78: put_hits += 1

    if cci_val <= -100: call_hits += 1
    elif cci_val >= 100: put_hits += 1

    if price <= bb_low * 1.0002:
        call_hits += 1
        call_notes.append("прокол нижней BB")
    elif price >= bb_high * 0.9998:
        put_hits += 1
        put_notes.append("прокол верхней BB")

    if ema9 > ema21: call_hits += 1
    elif ema9 < ema21: put_hits += 1

    if price > ema50: call_hits += 1
    elif price < ema50: put_hits += 1

    if macd_h > 0:
        call_hits += 1
        call_notes.append("MACD рост")
    elif macd_h < 0:
        put_hits += 1
        put_notes.append("MACD спад")

    body = abs(closes[-1] - opens[-1])
    if (min(opens[-1], closes[-1]) - lows[-1]) > body * 1.1 or closes[-1] > opens[-1]: call_hits += 1
    if (highs[-1] - max(opens[-1], closes[-1])) > body * 1.1 or closes[-1] < opens[-1]: put_hits += 1

    best_hits = max(call_hits, put_hits)
    score_map = {11: 98, 10: 97, 9: 95, 8: 92, 7: 88, 6: 82, 5: 74, 4: 64, 3: 54, 2: 44, 1: 35, 0: 28}
    confidence = score_map.get(best_hits, 50)

    if call_hits >= 6 and call_hits > put_hits:
        signal = "CALL"
        entry_timing = "ВХОД СЕЙЧАС (на закрытии свечи)"
        why = " • ".join((call_notes or ["Совпадение тренда и Т7"])[:3])
    elif put_hits >= 6 and put_hits > call_hits:
        signal = "PUT"
        entry_timing = "ВХОД СЕЙЧАС (на закрытии свечи)"
        why = " • ".join((put_notes or ["Совпадение тренда и Т7"])[:3])
    else:
        signal = "WAIT"
        entry_timing = "Ждем подтверждения импульса"
        why = f"Т7 {'выше' if price > t7_now else 'ниже'} цены • Набор объема ({best_hits}/11)"

    return {
        "asset": asset,
        "tf": tf_name,
        "price": round(price, 5),
        "payout": payout,
        "signal": signal,
        "confidence": confidence,
        "hits": f"{best_hits}/11",
        "exp": exp_time,
        "timing": entry_timing,
        "why": why,
        "t7_dir": "UP" if t7_up else ("DN" if t7_dn else "FLAT"),
        "t7_line": [round(float(v), 5) for v in t7_arr[-45:]],
        "bank_bias": ex["bias"],
        "bank_src": ex["source"],
        "buyers": buyers_pct,
        "sellers": 100 - buyers_pct,
        "support": sup,
        "resistance": res,
    }
