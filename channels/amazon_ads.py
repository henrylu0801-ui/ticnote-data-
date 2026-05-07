"""
channels/amazon_ads.py — Amazon Advertising API（Ads API）数据拉取

拉取内容：
  - SP / SB / SD 广告花费、CTR（按 ASIN 汇总）
  - 写入飞书: O 列（ad_spend）、Y 列（ad_ctr）

启用步骤：
  1. 访问 https://advertising.amazon.com/API/docs → 注册 App
  2. 填入 config.py 的 AMAZON_ADS 字段
  3. 设置 AMAZON_ADS_ENABLED = True

Ads API 文档：https://advertising.amazon.com/API/docs
"""

import logging
import time
from typing import Optional

import requests

import config

logger = logging.getLogger(__name__)

LWA_TOKEN_URL = "https://api.amazon.com/auth/o2/token"
ADS_API_BASE  = "https://advertising.amazon.com"


class AmazonAdsClient:
    """Amazon Ads API 客户端"""

    def __init__(self):
        cfg = config.AMAZON_ADS
        self.client_id     = cfg["client_id"]
        self.client_secret = cfg["client_secret"]
        self.refresh_token = cfg["refresh_token"]
        self.profiles      = cfg["profiles"]

        self._access_token: Optional[str] = None
        self._token_expires_at: float = 0.0

    def _get_access_token(self) -> str:
        now = time.time()
        if self._access_token and now < self._token_expires_at - 60:
            return self._access_token

        resp = requests.post(LWA_TOKEN_URL, data={
            "grant_type":    "refresh_token",
            "refresh_token": self.refresh_token,
            "client_id":     self.client_id,
            "client_secret": self.client_secret,
        }, timeout=10)

        if resp.status_code != 200:
            raise RuntimeError(f"[Ads] LWA Token 获取失败: {resp.text}")

        data = resp.json()
        self._access_token     = data["access_token"]
        self._token_expires_at = now + data.get("expires_in", 3600)
        return self._access_token

    def _headers(self, profile_id: int) -> dict:
        return {
            "Authorization":            f"Bearer {self._get_access_token()}",
            "Amazon-Advertising-API-ClientId": self.client_id,
            "Amazon-Advertising-API-Scope":    str(profile_id),
            "Content-Type":             "application/json",
        }

    # ── 报告请求（SP 广告） ────────────────────────────────────────────────

    def fetch_sp_report(self, region: str) -> dict[str, dict]:
        """
        拉取 SP 广告昨日数据（按 ASIN 汇总花费 + CTR）。

        返回:
            { "B0XXXXXXXX": {"spend": 12.5, "ctr": 0.0045}, ... }

        流程（v3 报告接口）：
          POST /reporting/reports → 轮询 → 下载 → 解析
        """
        profile_id = self.profiles.get(region)
        if not profile_id:
            logger.warning("[Ads][%s] 未配置 profile_id，跳过", region)
            return {}

        date_str = config.DATE_STR
        body = {
            "name":       f"SP-Daily-{date_str}-{region}",
            "startDate":  date_str,
            "endDate":    date_str,
            "configuration": {
                "adProduct":      "SPONSORED_PRODUCTS",
                "groupBy":        ["asin"],
                "columns":        ["asin", "spend", "clicks", "impressions", "ctr"],
                "reportTypeId":   "spAdvertisedProduct",
                "timeUnit":       "SUMMARY",
                "format":         "GZIP_JSON",
            },
        }

        url  = f"{ADS_API_BASE}/reporting/reports"
        resp = requests.post(url, headers=self._headers(profile_id),
                             json=body, timeout=15)

        if resp.status_code not in (200, 202):
            logger.error("[Ads][%s] 报告提交失败: %s", region, resp.text[:300])
            return {}

        report_id = resp.json().get("reportId")
        logger.info("[Ads][%s] SP 报告已提交: %s", region, report_id)

        doc_url = self._poll_ads_report(profile_id, report_id)
        if not doc_url:
            return {}

        content = self._download_ads_report(doc_url)
        return self._parse_ads_report(content)

    def _poll_ads_report(self, profile_id: int, report_id: str,
                         max_wait: int = 300) -> Optional[str]:
        url    = f"{ADS_API_BASE}/reporting/reports/{report_id}"
        waited = 0
        while waited < max_wait:
            resp = requests.get(url, headers=self._headers(profile_id), timeout=15)
            resp.raise_for_status()
            data   = resp.json()
            status = data.get("status")

            if status == "COMPLETED":
                return data.get("url")
            elif status in ("FAILED",):
                logger.error("[Ads] 报告失败: %s", data)
                return None
            else:
                logger.debug("[Ads] 报告处理中 (%s)，等待 15s...", status)
                time.sleep(15)
                waited += 15

        logger.warning("[Ads] 报告 %s 超时", report_id)
        return None

    def _download_ads_report(self, url: str) -> list[dict]:
        import gzip, json
        resp = requests.get(url, timeout=60)
        resp.raise_for_status()
        # 解压 GZIP JSON
        try:
            content = gzip.decompress(resp.content)
            return json.loads(content)
        except Exception:
            # 部分情况直接返回 JSON（未压缩）
            return resp.json()

    def _parse_ads_report(self, rows: list[dict]) -> dict[str, dict]:
        """
        解析广告报告，按 ASIN 汇总 spend / ctr。
        """
        result: dict[str, dict] = {}
        for row in rows:
            asin        = (row.get("asin") or "").strip()
            spend       = float(row.get("spend")       or 0)
            clicks      = int(row.get("clicks")        or 0)
            impressions = int(row.get("impressions")   or 0)
            ctr         = clicks / impressions if impressions > 0 else 0.0

            if not asin:
                continue
            if asin not in result:
                result[asin] = {"spend": 0.0, "clicks": 0, "impressions": 0}
            result[asin]["spend"]       += spend
            result[asin]["clicks"]      += clicks
            result[asin]["impressions"] += impressions

        # 重新计算汇总后的 CTR
        for asin, v in result.items():
            imp = v["impressions"]
            v["ctr"] = round(v["clicks"] / imp, 6) if imp > 0 else 0.0

        return result


# ─────────────────────────────────────────────────────────────────────────────
# 对外接口
# ─────────────────────────────────────────────────────────────────────────────

def fetch_amazon_ads_data(rows: list[dict]) -> list[dict]:
    """
    针对 channel 为 SC / OW / VC 的行，填入：
      - ad_spend: 昨日广告花费（保留2位小数）
      - ad_ctr:   广告 CTR（保留6位小数）

    返回 list[dict]，每项格式：
        { "row_index": 5, "ad_spend": "12.50", "ad_ctr": "0.004500" }
    """
    if not config.AMAZON_ADS_ENABLED:
        logger.info("[Ads] AMAZON_ADS_ENABLED=False，跳过")
        return []

    amz_channels = {"SC", "OW", "VC"}
    target_rows  = [r for r in rows if r.get("channel") in amz_channels]
    if not target_rows:
        return []

    client = AmazonAdsClient()

    # 按区域分组
    by_region: dict[str, list[dict]] = {}
    for row in target_rows:
        region = row.get("region", "UK").upper()
        by_region.setdefault(region, []).append(row)

    updates: list[dict] = []

    for region, region_rows in by_region.items():
        try:
            ads_map = client.fetch_sp_report(region)
        except Exception as e:
            logger.error("[Ads][%s] 数据拉取异常: %s", region, e)
            continue

        for row in region_rows:
            asin = row.get("asin", "")
            if asin not in ads_map:
                continue
            upd = {
                "row_index": row["row_index"],
                "ad_spend":  f"{ads_map[asin]['spend']:.2f}",
                "ad_ctr":    f"{ads_map[asin]['ctr']:.6f}",
            }
            updates.append(upd)

    logger.info("[Ads] 共生成 %d 行更新", len(updates))
    return updates
