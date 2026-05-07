"""
channels/amazon_sc.py — Amazon Selling Partner API（SP-API）数据拉取

拉取内容：
  - 昨日订单销量（Orders API）
  - FBA 库存（FBA Inventory API）
  - Sessions / 转化率（报告：GET_SALES_AND_TRAFFIC_REPORT）
  - 关键词主排名（报告：GET_BRAND_ANALYTICS_SEARCH_TERMS_REPORT）

启用步骤：
  1. Seller Central → Apps & Services → Develop Apps → 创建 Private App
  2. 获得 LWA Client ID / Client Secret
  3. 走 OAuth 换取 Refresh Token（参见 config.py 注释）
  4. 将凭证填入 config.py 的 AMAZON_SC 字段
  5. 设置 AMAZON_SC_ENABLED = True

SP-API 文档：https://developer-docs.amazon.com/sp-api/
"""

import logging
import time
from typing import Optional
import requests

import config

logger = logging.getLogger(__name__)

LWA_TOKEN_URL = "https://api.amazon.com/auth/o2/token"


class SPAPIClient:
    """亚马逊 SP-API 客户端（LWA 认证 + REST 请求）"""

    def __init__(self):
        cfg = config.AMAZON_SC
        self.client_id     = cfg["lwa_client_id"]
        self.client_secret = cfg["lwa_client_secret"]
        self.refresh_token = cfg["refresh_token"]
        self.marketplaces  = cfg["marketplaces"]
        self.endpoints     = cfg["endpoints"]

        self._access_token: Optional[str] = None
        self._token_expires_at: float = 0.0

    # ── LWA 认证 ──────────────────────────────────────────────────────────────

    def _get_access_token(self) -> str:
        """获取（或刷新）LWA Access Token，有效期约 1 小时。"""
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
            raise RuntimeError(f"[SC] LWA Token 获取失败: {resp.text}")

        data = resp.json()
        self._access_token     = data["access_token"]
        self._token_expires_at = now + data.get("expires_in", 3600)
        logger.info("[SC] LWA Access Token 刷新成功")
        return self._access_token

    def _headers(self, region: str) -> dict:
        return {
            "x-amz-access-token": self._get_access_token(),
            "Content-Type":       "application/json",
        }

    def _endpoint(self, region: str) -> str:
        return self.endpoints.get(region, "https://sellingpartnerapi-eu.amazon.com")

    def _marketplace_id(self, region: str) -> str:
        return self.marketplaces.get(region, "")

    # ── 订单（昨日销量） ────────────────────────────────────────────────────

    def fetch_yesterday_orders(self, region: str) -> dict[str, int]:
        """
        拉取昨日在该 Marketplace 的所有订单，按 ASIN 汇总销量。

        返回: { "B0XXXXXXXX": 5, ... }

        注意：
          - SP-API Orders 不直接提供 ASIN；需通过 OrderItems 接口再查
          - 小量 ASIN 时可接受；量大时改用报告接口效率更高
          - 使用 CreatedAfter / CreatedBefore 过滤
        """
        endpoint = self._endpoint(region)
        mkt_id   = self._marketplace_id(region)
        date_str = config.DATE_STR

        params = {
            "MarketplaceIds":  mkt_id,
            "CreatedAfter":    f"{date_str}T00:00:00Z",
            "CreatedBefore":   f"{date_str}T23:59:59Z",
            "OrderStatuses":   "Unshipped,PartiallyShipped,Shipped",
            "MaxResultsPerPage": 100,
        }

        sales_by_asin: dict[str, int] = {}
        next_token = None

        while True:
            if next_token:
                params_page = {"NextToken": next_token, "MarketplaceIds": mkt_id}
            else:
                params_page = params

            url = f"{endpoint}/orders/v0/orders"
            resp = requests.get(url, headers=self._headers(region),
                                params=params_page, timeout=20)

            if resp.status_code == 429:
                logger.warning("[SC][%s] Orders API 限流，等待 5s", region)
                time.sleep(5)
                continue

            resp.raise_for_status()
            data = resp.json()

            orders = data.get("payload", {}).get("Orders", [])
            for order in orders:
                order_id = order.get("AmazonOrderId")
                if not order_id:
                    continue
                # 查订单明细以获得 ASIN
                items = self._fetch_order_items(endpoint, region, order_id)
                for item in items:
                    asin = item.get("ASIN", "")
                    qty  = int(item.get("QuantityOrdered", 0))
                    if asin:
                        sales_by_asin[asin] = sales_by_asin.get(asin, 0) + qty

            next_token = data.get("payload", {}).get("NextToken")
            if not next_token:
                break
            time.sleep(0.5)   # 遵守 SP-API 速率限制

        logger.info("[SC][%s] 昨日订单: %d 个 ASIN", region, len(sales_by_asin))
        return sales_by_asin

    def _fetch_order_items(self, endpoint: str, region: str,
                           order_id: str) -> list[dict]:
        url = f"{endpoint}/orders/v0/orders/{order_id}/orderItems"
        resp = requests.get(url, headers=self._headers(region), timeout=15)
        if resp.status_code == 429:
            time.sleep(2)
            resp = requests.get(url, headers=self._headers(region), timeout=15)
        if resp.status_code != 200:
            logger.warning("[SC][%s] 订单明细获取失败 (%s): %s",
                           region, order_id, resp.text[:200])
            return []
        return resp.json().get("payload", {}).get("OrderItems", [])

    # ── FBA 库存 ─────────────────────────────────────────────────────────────

    def fetch_fba_inventory(self, region: str) -> dict[str, int]:
        """
        拉取 FBA 库存汇总，按 ASIN 返回 fulfillableQuantity。

        返回: { "B0XXXXXXXX": 120, ... }
        """
        endpoint = self._endpoint(region)
        mkt_id   = self._marketplace_id(region)

        url    = f"{endpoint}/fba/inventory/v1/summaries"
        params = {
            "details":         True,
            "granularityType": "Marketplace",
            "granularityId":   mkt_id,
            "marketplaceIds":  mkt_id,
        }

        inventory_by_asin: dict[str, int] = {}
        next_token = None

        while True:
            if next_token:
                params["nextToken"] = next_token

            resp = requests.get(url, headers=self._headers(region),
                                params=params, timeout=20)
            if resp.status_code == 429:
                time.sleep(5)
                continue
            resp.raise_for_status()
            payload = resp.json().get("payload", {})

            for summary in payload.get("inventorySummaries", []):
                asin = summary.get("asin", "")
                qty  = (summary.get("inventoryDetails", {})
                               .get("fulfillableQuantity", 0))
                if asin:
                    inventory_by_asin[asin] = inventory_by_asin.get(asin, 0) + int(qty)

            next_token = payload.get("pagination", {}).get("nextToken")
            if not next_token:
                break
            time.sleep(0.5)

        logger.info("[SC][%s] FBA 库存: %d 个 ASIN", region, len(inventory_by_asin))
        return inventory_by_asin

    # ── Sessions / 转化率（报告） ─────────────────────────────────────────────

    def fetch_traffic_report(self, region: str) -> dict[str, dict]:
        """
        拉取昨日 Sessions / 转化率，走报告接口（异步）。

        返回:
            { "B0XXXXXXXX": {"sessions": 123, "cvr": 0.045}, ... }

        报告类型: GET_SALES_AND_TRAFFIC_REPORT（日粒度，需 Brand Analytics 权限）
        流程: 提交报告 → 轮询状态 → 下载 → 解析
        """
        endpoint = self._endpoint(region)
        mkt_id   = self._marketplace_id(region)

        report_id = self._create_report(
            endpoint, region,
            report_type="GET_SALES_AND_TRAFFIC_REPORT",
            marketplace_id=mkt_id,
            data_start=config.DATE_STR,
            data_end=config.DATE_STR,
        )
        if not report_id:
            return {}

        doc_url = self._poll_report(endpoint, region, report_id)
        if not doc_url:
            return {}

        content = self._download_report(doc_url)
        return self._parse_traffic_report(content)

    def _create_report(self, endpoint: str, region: str,
                       report_type: str, marketplace_id: str,
                       data_start: str, data_end: str) -> Optional[str]:
        url  = f"{endpoint}/reports/2021-06-30/reports"
        body = {
            "reportType":    report_type,
            "dataStartTime": f"{data_start}T00:00:00Z",
            "dataEndTime":   f"{data_end}T23:59:59Z",
            "marketplaceIds": [marketplace_id],
        }
        resp = requests.post(url, headers=self._headers(region),
                             json=body, timeout=15)
        if resp.status_code not in (200, 202):
            logger.error("[SC][%s] 报告提交失败 (%s): %s",
                         region, report_type, resp.text[:300])
            return None
        report_id = resp.json().get("reportId")
        logger.info("[SC][%s] 报告已提交: %s (%s)", region, report_type, report_id)
        return report_id

    def _poll_report(self, endpoint: str, region: str,
                     report_id: str, max_wait: int = 300) -> Optional[str]:
        """轮询报告状态，最多等待 max_wait 秒，返回下载 URL。"""
        url  = f"{endpoint}/reports/2021-06-30/reports/{report_id}"
        waited = 0
        while waited < max_wait:
            resp = requests.get(url, headers=self._headers(region), timeout=15)
            resp.raise_for_status()
            data = resp.json()

            status = data.get("processingStatus")
            if status == "DONE":
                doc_id = data.get("reportDocumentId")
                return self._get_report_document_url(endpoint, region, doc_id)
            elif status in ("CANCELLED", "FATAL"):
                logger.error("[SC] 报告失败 (status=%s): %s", status, data)
                return None
            else:
                logger.debug("[SC] 报告处理中 (%s)，等待 15s...", status)
                time.sleep(15)
                waited += 15

        logger.warning("[SC] 报告 %s 超时（%ds）", report_id, max_wait)
        return None

    def _get_report_document_url(self, endpoint: str, region: str,
                                 doc_id: str) -> Optional[str]:
        url  = f"{endpoint}/reports/2021-06-30/documents/{doc_id}"
        resp = requests.get(url, headers=self._headers(region), timeout=15)
        resp.raise_for_status()
        return resp.json().get("url")

    def _download_report(self, url: str) -> str:
        resp = requests.get(url, timeout=60)
        resp.raise_for_status()
        return resp.text

    def _parse_traffic_report(self, content: str) -> dict[str, dict]:
        """
        解析 GET_SALES_AND_TRAFFIC_REPORT（TSV 格式）。
        返回: { asin: { "sessions": int, "cvr": float } }
        """
        import csv, io
        result: dict[str, dict] = {}
        reader = csv.DictReader(io.StringIO(content), delimiter="\t")
        for row in reader:
            asin     = row.get("(Child) ASIN", "").strip()
            sessions = int(row.get("Sessions", 0) or 0)
            units    = int(row.get("Units Ordered", 0) or 0)
            cvr      = round(units / sessions, 4) if sessions > 0 else 0.0
            if asin:
                result[asin] = {"sessions": sessions, "cvr": cvr}
        return result


# ─────────────────────────────────────────────────────────────────────────────
# 对外接口
# ─────────────────────────────────────────────────────────────────────────────

def fetch_amazon_sc_data(rows: list[dict]) -> list[dict]:
    """
    针对 channel 为 SC / OW 的行，填入：
      - sales:     昨日销量（按 ASIN）
      - inventory: FBA 库存
      - sessions:  昨日 Sessions
      - cvr:       转化率（保留4位小数）

    返回 list[dict]，每项格式：
        { "row_index": 5, "sales": "12", "inventory": "88", ... }
    """
    if not config.AMAZON_SC_ENABLED:
        logger.info("[SC] AMAZON_SC_ENABLED=False，跳过")
        return []

    sc_channels  = {"SC", "OW"}
    target_rows  = [r for r in rows if r.get("channel") in sc_channels]
    if not target_rows:
        logger.info("[SC] 表格中无 SC/OW 渠道行，跳过")
        return []

    client = SPAPIClient()

    # 按区域分组，每个区域只调一次 API
    by_region: dict[str, list[dict]] = {}
    for row in target_rows:
        region = row.get("region", "UK").upper()
        by_region.setdefault(region, []).append(row)

    updates: list[dict] = []

    for region, region_rows in by_region.items():
        try:
            sales_map     = client.fetch_yesterday_orders(region)
            inventory_map = client.fetch_fba_inventory(region)
            traffic_map   = client.fetch_traffic_report(region)
        except Exception as e:
            logger.error("[SC][%s] 数据拉取异常: %s", region, e)
            continue

        for row in region_rows:
            asin = row.get("asin", "")
            upd  = {"row_index": row["row_index"]}

            if asin in sales_map:
                upd["sales"] = str(sales_map[asin])
            if asin in inventory_map:
                upd["inventory"] = str(inventory_map[asin])
            if asin in traffic_map:
                upd["sessions"] = str(traffic_map[asin]["sessions"])
                upd["cvr"]      = str(traffic_map[asin]["cvr"])

            if len(upd) > 1:
                updates.append(upd)

    logger.info("[SC] 共生成 %d 行更新", len(updates))
    return updates
