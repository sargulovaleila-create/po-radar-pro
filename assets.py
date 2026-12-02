ASSETS = {
    "Валюты (OTC)": [
        "EURUSD_otc", "GBPUSD_otc", "USDJPY_otc", "AUDUSD_otc",
        "USDCAD_otc", "USDCHF_otc", "NZDUSD_otc", "EURJPY_otc",
        "GBPJPY_otc", "EURGBP_otc", "AUDCAD_otc", "CADJPY_otc",
        "AUDCHF_otc", "AUDJPY_otc", "AUDNZD_otc", "CADCHF_otc",
        "CHFJPY_otc", "EURAUD_otc", "EURCAD_otc", "EURCHF_otc",
        "EURNZD_otc", "GBPAUD_otc", "GBPCAD_otc", "GBPCHF_otc",
        "GBPNZD_otc", "NZDCAD_otc", "NZDCHF_otc", "NZDJPY_otc"
    ],
    "Валюты (Биржа)": [
        "EURUSD", "GBPUSD", "USDJPY", "AUDUSD",
        "USDCAD", "USDCHF", "EURJPY", "GBPJPY"
    ],
    "Сырье и Металлы": [
        "XAUUSD_otc", "XAUUSD", "XAGUSD_otc", "XAGUSD",
        "USCrude_otc", "UKBrent_otc", "NatGas_otc"
    ],
    "Акции": [
        "#AAPL_otc", "#TSLA_otc", "#AMZN_otc", "#GOOGL_otc",
        "#MSFT_otc", "#META_otc", "#NVDA_otc", "#NFLX_otc",
        "#BA_otc", "#INTC_otc", "#AMD_otc", "#BABA_otc",
        "#CSCO_otc", "#DIS_otc", "#IBM_otc", "#JNJ_otc",
        "#JPM_otc", "#KO_otc", "#MA_otc", "#MCD_otc",
        "#NKE_otc", "#ORCL_otc", "#PFE_otc", "#PLTR_otc",
        "#PYPL_otc", "#SBUX_otc", "#V_otc", "#WMT_otc",
        "#XOM_otc", "#AAPL", "#TSLA", "#AMZN", "#GOOGL", "#MSFT"
    ],
    "Криптовалюты": [
        "BTCUSD_otc", "ETHUSD_otc", "LTCUSD_otc", "SOLUSD_otc"
    ]
}

ALL_ASSETS = [item for group in ASSETS.values() for item in group]

TIMEFRAMES = {
    "5s":  {"sec": 5,   "exp": "15-30 сек", "candles": 60},
    "10s": {"sec": 10,  "exp": "30-60 сек", "candles": 60},
    "15s": {"sec": 15,  "exp": "45-60 сек", "candles": 60},
    "1m":  {"sec": 60,  "exp": "2-4 мин",   "candles": 70},
    "3m":  {"sec": 180, "exp": "6-12 мин",  "candles": 70},
    "5m":  {"sec": 300, "exp": "10-20 мин", "candles": 80},
    "10m": {"sec": 600, "exp": "20-40 мин", "candles": 80},
}
