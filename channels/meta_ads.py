"""
channels/meta_ads.py — Meta Marketing API（Facebook / Instagram）数据拉取（占位模块）

当前状态: STUB — 结构完整，凭证就绪后填入 config.py 即可启用

启用步骤：
  1. developers.facebook.com → Create App → Business
  2. 添加 Marketing API 产品
  3. Business Settings → System Users → 创建系统用户，生成长期 Access Token
     权限: ads_read, ads_management, business_management
  4. 填入 config.META_ADS 并设 META_ADS_ENABLED = True

文档：https://developers.facebook.com/docs/marketing-api
"""

import logging
import requests
import config

logger = logging.getLogger(__name__)

GRAPH_BASE = "https://graph.facebook.com/v19.0"


def fetch_meta_ads_data(rows: list[dict]) -> list[dict]:
    """
    拉取 Meta 广告昨日花费 + CTR，写入 O 列（ad_spend）和 Y 列（ad_ctr）。

    当前返回空列表（STUB）；凭证就绪后取消注释下方实现。
    """
    if not config.META_ADS_ENABLED:
        logger.info("[Meta Ads] META_ADS_ENABLED=False，跳过")
        return []

    # ── TODO: 凭证就绪后实现 ──────────────────────────────────────────────
    # token      = config.META_ADS["access_token"]
    # account_id = config.META_ADS["ad_account_id"]   # "act_XXXXXXXXXX"
    # date_str   = config.DATE_STR
    #
    # url = f"{GRAPH_BASE}/{account_id}/insights"
    # params = {
    #     "fields":     "spend,impressions,clicks,ctr,actions",
    #     "time_range": f'{{"since":"{date_str}","until":"{date_str}"}}',
    #     "level":      "campaign",
    #     "access_token": token,
    #     "limit":      100,
    # }
    # resp = requests.get(url, params=params, timeout=20)
    # data = resp.json()
    #
    # total_spend = 0.0
    # total_clicks = 0
    # total_impressions = 0
    # for campaign in data.get("data", []):
    #     total_spend       += float(campaign.get("spend", 0))
    #     total_clicks      += int(campaign.get("clicks", 0))
    #     total_impressions += int(campaign.get("impressions", 0))
    #
    # ctr = total_clicks / total_impressions if total_impressions > 0 else 0.0
    # ... 写入对应飞书行 ...
    # ─────────────────────────────────────────────────────────────────────

    logger.info("[Meta Ads] 模块尚未实现（STUB），返回空")
    return []
