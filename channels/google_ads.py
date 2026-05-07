"""
channels/google_ads.py — Google Ads + GA4 数据拉取（占位模块）

当前状态: STUB — 结构完整，凭证就绪后填入 config.py 即可启用

启用步骤：
  Google Ads:
    1. Google Cloud Console → 启用 Google Ads API
    2. 创建 OAuth2 凭证（Desktop App 类型）
    3. 申请 Developer Token（Google Ads Manager Account → API Center）
    4. 走 OAuth2 换取 refresh_token
    5. 填入 config.GOOGLE_ADS 并设 GOOGLE_ADS_ENABLED = True

  GA4:
    1. Google Cloud Console → 启用 Google Analytics Data API
    2. 创建服务账号，下载 JSON
    3. GA4 → Property Settings → 服务账号添加为 Viewer
    4. 填入 config.GA4 并设 GA4_ENABLED = True

文档：
  Ads: https://developers.google.com/google-ads/api
  GA4: https://developers.google.com/analytics/devguides/reporting/data/v1
"""

import logging
import config

logger = logging.getLogger(__name__)


def fetch_google_ads_data(rows: list[dict]) -> list[dict]:
    """
    拉取 Google Ads 昨日花费 + CTR，写入 O 列（ad_spend）和 Y 列（ad_ctr）。

    当前返回空列表（STUB）；凭证就绪后取消注释下方实现。
    """
    if not config.GOOGLE_ADS_ENABLED:
        logger.info("[Google Ads] GOOGLE_ADS_ENABLED=False，跳过")
        return []

    # ── TODO: 凭证就绪后实现 ──────────────────────────────────────────────
    # from google.ads.googleads.client import GoogleAdsClient
    #
    # gacc = GoogleAdsClient.load_from_dict({
    #     "developer_token":   config.GOOGLE_ADS["developer_token"],
    #     "client_id":         config.GOOGLE_ADS["client_id"],
    #     "client_secret":     config.GOOGLE_ADS["client_secret"],
    #     "refresh_token":     config.GOOGLE_ADS["refresh_token"],
    #     "login_customer_id": config.GOOGLE_ADS["login_customer_id"],
    #     "use_proto_plus":    True,
    # })
    #
    # ga_service = gacc.get_service("GoogleAdsService")
    # date_str = config.DATE_STR
    # query = f"""
    #     SELECT
    #       campaign.name,
    #       metrics.cost_micros,
    #       metrics.clicks,
    #       metrics.impressions,
    #       metrics.ctr
    #     FROM campaign
    #     WHERE segments.date = '{date_str}'
    # """
    # for customer_id in config.GOOGLE_ADS["customer_ids"]:
    #     stream = ga_service.search_stream(customer_id=customer_id, query=query)
    #     for batch in stream:
    #         for row in batch.results:
    #             spend = row.metrics.cost_micros / 1_000_000
    #             ctr   = row.metrics.ctr
    #             ...
    # ─────────────────────────────────────────────────────────────────────

    logger.info("[Google Ads] 模块尚未实现（STUB），返回空")
    return []


def fetch_ga4_data(rows: list[dict]) -> list[dict]:
    """
    拉取 GA4 昨日 Sessions + 购买转化，写入 W 列（sessions）和 X 列（cvr）。

    当前返回空列表（STUB）。
    """
    if not config.GA4_ENABLED:
        logger.info("[GA4] GA4_ENABLED=False，跳过")
        return []

    # ── TODO: 凭证就绪后实现 ──────────────────────────────────────────────
    # from google.analytics.data_v1beta import BetaAnalyticsDataClient
    # from google.analytics.data_v1beta.types import RunReportRequest, DateRange, Dimension, Metric
    # from google.oauth2 import service_account
    #
    # creds = service_account.Credentials.from_service_account_file(
    #     config.GA4["service_account_json"],
    #     scopes=["https://www.googleapis.com/auth/analytics.readonly"]
    # )
    # client = BetaAnalyticsDataClient(credentials=creds)
    # request = RunReportRequest(
    #     property=f"properties/{config.GA4['property_id']}",
    #     date_ranges=[DateRange(start_date=config.DATE_STR, end_date=config.DATE_STR)],
    #     dimensions=[Dimension(name="itemId")],
    #     metrics=[
    #         Metric(name="sessions"),
    #         Metric(name="ecommercePurchases"),
    #     ],
    # )
    # response = client.run_report(request)
    # ─────────────────────────────────────────────────────────────────────

    logger.info("[GA4] 模块尚未实现（STUB），返回空")
    return []
