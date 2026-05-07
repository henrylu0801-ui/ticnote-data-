"""
config.py — 所有渠道的 API 凭证 + 飞书配置

优先级：环境变量 > .env 文件 > 代码里的默认值

本地运行：
    cp .env.example .env
    # 编辑 .env 填入真实值
    python run_daily.py

CodeBanana / 服务器部署：
    在平台的「环境变量」设置里填入各 KEY，
    代码会自动读取，无需 .env 文件。
"""

import os
from datetime import date, timedelta

# ── 加载 .env 文件（本地开发用，生产环境直接用环境变量）───────────────
try:
    from dotenv import load_dotenv
    load_dotenv()          # 读取当前目录的 .env 文件
except ImportError:
    pass                   # 没有 python-dotenv 也没关系，直接用环境变量

def _env(key: str, default: str = "") -> str:
    return os.environ.get(key, default)

def _bool(key: str, default: bool = False) -> bool:
    v = os.environ.get(key, str(default)).lower()
    return v in ("true", "1", "yes")

# ─────────────────────────────────────────────
# 日期（自动计算昨天）
# ─────────────────────────────────────────────
TODAY     = date.today()
YESTERDAY = TODAY - timedelta(days=1)
DATE_STR  = YESTERDAY.strftime("%Y-%m-%d")
DATE_ISO  = YESTERDAY.strftime("%Y-%m-%dT00:00:00Z")

# ─────────────────────────────────────────────
# 飞书（Feishu / Lark）
# ─────────────────────────────────────────────
FEISHU = {
    "app_id":          _env("FEISHU_APP_ID",          "cli_a968b431c4f9dbca"),
    "app_secret":      _env("FEISHU_APP_SECRET",      ""),    # ⚠️ 必填
    "wiki_node_token": _env("FEISHU_WIKI_NODE_TOKEN",  "Tiz0wx48ti29UAkEs1Nc28eRnDg"),
    "sheet_id":        _env("FEISHU_SHEET_ID",         "BInQjd"),
    "data_start_row":  2,
    "max_rows":        500,
    "total_cols":      25,
}

# ─────────────────────────────────────────────
# Shopify
# ─────────────────────────────────────────────
SHOPIFY_ENABLED = _bool("SHOPIFY_ENABLED", False)

SHOPIFY_STORES = [
    {
        "name":         "Mobvoi Shopify",
        "store_url":    _env("SHOPIFY_STORE_URL",    "https://YOUR_STORE.myshopify.com"),
        "access_token": _env("SHOPIFY_ACCESS_TOKEN", "shpat_XXXXXXXX"),
        "location_ids": [],
    },
]

# ─────────────────────────────────────────────
# Amazon SC — SP-API
# ─────────────────────────────────────────────
AMAZON_SC_ENABLED = _bool("AMAZON_SC_ENABLED", False)

AMAZON_SC = {
    "lwa_client_id":     _env("AMAZON_SC_CLIENT_ID"),
    "lwa_client_secret": _env("AMAZON_SC_CLIENT_SECRET"),
    "refresh_token":     _env("AMAZON_SC_REFRESH_TOKEN"),
    "marketplaces": {
        "UK": "A1F83G8C2ARO7P",
        "DE": "A1PA6795UKMFR9",
        "FR": "A13V1IB3VIYZZH",
        "IT": "APJ6JRA9NG5V4",
        "ES": "A1RKKUPIHCS9HS",
        "CA": "A2EUQ1WTGCTBG2",
        "US": "ATVPDKIKX0DER",
        "JP": "A1VC38T7YXB528",
        "AU": "A39IBJ37TRP1C6",
    },
    "endpoints": {
        "UK": "https://sellingpartnerapi-eu.amazon.com",
        "DE": "https://sellingpartnerapi-eu.amazon.com",
        "FR": "https://sellingpartnerapi-eu.amazon.com",
        "IT": "https://sellingpartnerapi-eu.amazon.com",
        "ES": "https://sellingpartnerapi-eu.amazon.com",
        "CA": "https://sellingpartnerapi-na.amazon.com",
        "US": "https://sellingpartnerapi-na.amazon.com",
        "JP": "https://sellingpartnerapi-fe.amazon.com",
        "AU": "https://sellingpartnerapi-fe.amazon.com",
    },
}

# ─────────────────────────────────────────────
# Amazon VC
# ─────────────────────────────────────────────
AMAZON_VC_ENABLED = _bool("AMAZON_VC_ENABLED", False)

AMAZON_VC = {
    "lwa_client_id":     _env("AMAZON_VC_CLIENT_ID"),
    "lwa_client_secret": _env("AMAZON_VC_CLIENT_SECRET"),
    "refresh_token":     _env("AMAZON_VC_REFRESH_TOKEN"),
    "endpoint":          "https://sellingpartnerapi-eu.amazon.com",
    "marketplace_id":    "A1F83G8C2ARO7P",
}

# ─────────────────────────────────────────────
# Amazon Ads API
# ─────────────────────────────────────────────
AMAZON_ADS_ENABLED = _bool("AMAZON_ADS_ENABLED", False)

AMAZON_ADS = {
    "client_id":     _env("AMAZON_ADS_CLIENT_ID"),
    "client_secret": _env("AMAZON_ADS_CLIENT_SECRET"),
    "refresh_token": _env("AMAZON_ADS_REFRESH_TOKEN"),
    "profiles": {
        # 凭证就绪后在 .env 里加 AMAZON_ADS_PROFILE_UK=XXXXXXXXXX 等
        "UK": int(_env("AMAZON_ADS_PROFILE_UK", "0") or 0),
        "DE": int(_env("AMAZON_ADS_PROFILE_DE", "0") or 0),
        "US": int(_env("AMAZON_ADS_PROFILE_US", "0") or 0),
    },
}

# ─────────────────────────────────────────────
# TikTok Ads
# ─────────────────────────────────────────────
TIKTOK_ADS_ENABLED = _bool("TIKTOK_ADS_ENABLED", False)

TIKTOK_ADS = {
    "access_token":  _env("TIKTOK_ADS_ACCESS_TOKEN"),
    "advertiser_id": _env("TIKTOK_ADS_ADVERTISER_ID"),
}

# ─────────────────────────────────────────────
# TikTok Shop
# ─────────────────────────────────────────────
TIKTOK_SHOP_ENABLED = _bool("TIKTOK_SHOP_ENABLED", False)

TIKTOK_SHOP = {
    "access_token": _env("TIKTOK_SHOP_ACCESS_TOKEN"),
    "shop_id":      _env("TIKTOK_SHOP_ID"),
}

# ─────────────────────────────────────────────
# Google Ads
# ─────────────────────────────────────────────
GOOGLE_ADS_ENABLED = _bool("GOOGLE_ADS_ENABLED", False)

GOOGLE_ADS = {
    "developer_token":   _env("GOOGLE_ADS_DEVELOPER_TOKEN"),
    "client_id":         _env("GOOGLE_ADS_CLIENT_ID"),
    "client_secret":     _env("GOOGLE_ADS_CLIENT_SECRET"),
    "refresh_token":     _env("GOOGLE_ADS_REFRESH_TOKEN"),
    "login_customer_id": _env("GOOGLE_ADS_LOGIN_CUSTOMER_ID"),
    "customer_ids":      [x for x in _env("GOOGLE_ADS_CUSTOMER_IDS", "").split(",") if x],
}

# ─────────────────────────────────────────────
# GA4
# ─────────────────────────────────────────────
GA4_ENABLED = _bool("GA4_ENABLED", False)

GA4 = {
    "service_account_json": _env("GA4_SERVICE_ACCOUNT_JSON", "service_account.json"),
    "property_id":          _env("GA4_PROPERTY_ID"),
}

# ─────────────────────────────────────────────
# Meta Ads
# ─────────────────────────────────────────────
META_ADS_ENABLED = _bool("META_ADS_ENABLED", False)

META_ADS = {
    "access_token":  _env("META_ADS_ACCESS_TOKEN"),
    "ad_account_id": _env("META_ADS_ACCOUNT_ID"),
}

# ─────────────────────────────────────────────
# 飞书表格列映射
# ─────────────────────────────────────────────
COL = {
    "operator":       "A",
    "region":         "B",
    "channel":        "C",
    "asin":           "D",
    "sku":            "E",
    "sales":          "F",
    "inventory":      "G",
    "overseas_inv":   "H",
    "total_inv":      "I",
    "currency":       "J",
    "price":          "K",
    "po_price":       "L",
    "discount":       "M",
    "net_price":      "N",
    "ad_spend":       "O",
    "anomaly":        "P",
    "deal_type":      "Q",
    "deal_dates":     "R",
    "in_transit_qty": "S",
    "in_transit_eta": "T",
    "ad_status":      "U",
    "kw_rank":        "V",
    "sessions":       "W",
    "cvr":            "X",
    "ad_ctr":         "Y",
}

CHANNEL_MAP = {
    "SC":      "amazon_sc",
    "VC":      "amazon_vc",
    "OW":      "amazon_sc",
    "Shopify": "shopify",
    "TikTok":  "tiktok",
}
