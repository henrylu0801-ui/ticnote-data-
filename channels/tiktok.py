"""
channels/tiktok.py — TikTok Ads + TikTok Shop API（占位模块）

当前状态: STUB — 接口结构已就绪，凭证申请完成后填入 config.py 即可启用

启用步骤：
  TikTok Ads:
    1. ads.tiktok.com/marketing_api/apps → 创建 Standard Access App
    2. 走 OAuth2 获取 Access Token
    3. 填入 config.TIKTOK_ADS 并设 TIKTOK_ADS_ENABLED = True

  TikTok Shop:
    1. partner.tiktokshop.com → 创建 Partner App
    2. 填入 config.TIKTOK_SHOP 并设 TIKTOK_SHOP_ENABLED = True

API 文档：
  Ads:  https://ads.tiktok.com/marketing_api/
  Shop: https://partner.tiktokshop.com/docv2/page/
"""

import logging
import requests
import config

logger = logging.getLogger(__name__)

ADS_BASE  = "https://business-api.tiktok.com/open_api/v1.3"
SHOP_BASE = "https://open-api.tiktokglobalshop.com"


def fetch_tiktok_ads_data(rows: list[dict]) -> list[dict]:
    """
    拉取 TikTok 广告昨日花费 + CTR，写入 O 列（ad_spend）和 Y 列（ad_ctr）。

    当前返回空列表（STUB）；凭证就绪后取消注释下方实现。
    """
    if not config.TIKTOK_ADS_ENABLED:
        logger.info("[TikTok Ads] TIKTOK_ADS_ENABLED=False，跳过")
        return []

    # ── TODO: 凭证就绪后实现 ──────────────────────────────────────────────
    # token       = config.TIKTOK_ADS["access_token"]
    # adv_id      = config.TIKTOK_ADS["advertiser_id"]
    # date_str    = config.DATE_STR
    #
    # url = f"{ADS_BASE}/report/integrated/get/"
    # params = {
    #     "advertiser_id": adv_id,
    #     "report_type":   "BASIC",
    #     "dimensions":    '["stat_time_day","adgroup_id"]',
    #     "metrics":       '["spend","impressions","clicks","ctr"]',
    #     "start_date":    date_str,
    #     "end_date":      date_str,
    #     "page_size":     100,
    # }
    # resp = requests.get(url, headers={"Access-Token": token}, params=params, timeout=20)
    # data = resp.json()
    # ... 解析 data["data"]["list"] ...
    # ─────────────────────────────────────────────────────────────────────

    logger.info("[TikTok Ads] 模块尚未实现（STUB），返回空")
    return []


def fetch_tiktok_shop_data(rows: list[dict]) -> list[dict]:
    """
    拉取 TikTok Shop 昨日订单量 + GMV，写入 F 列（sales）。

    当前返回空列表（STUB）。
    """
    if not config.TIKTOK_SHOP_ENABLED:
        logger.info("[TikTok Shop] TIKTOK_SHOP_ENABLED=False，跳过")
        return []

    # ── TODO: 凭证就绪后实现 ──────────────────────────────────────────────
    # token   = config.TIKTOK_SHOP["access_token"]
    # shop_id = config.TIKTOK_SHOP["shop_id"]
    # ...
    # ─────────────────────────────────────────────────────────────────────

    logger.info("[TikTok Shop] 模块尚未实现（STUB），返回空")
    return []
