"""
channels/shopify.py — Shopify Admin REST API 数据拉取

拉取内容：
  - 昨日订单销量（按 SKU / ASIN 汇总）
  - 当前库存水位（按 location_id）
  - 简单流量（Shopify Analytics reports，需 read_analytics scope）

启用步骤：
  1. config.py 中设置 SHOPIFY_ENABLED = True
  2. 填入每个店铺的 store_url 和 access_token (shpat_XXXX)
  3. 可选：用 GET /admin/api/2024-01/locations.json 查出 location_ids 填入 config

Shopify API 文档：https://shopify.dev/docs/api/admin-rest
"""

import logging
from datetime import date, timedelta, timezone
from typing import Optional

import requests

import config

logger = logging.getLogger(__name__)

API_VERSION = "2024-01"


class ShopifyFetcher:
    def __init__(self, store_cfg: dict):
        """
        store_cfg 对应 config.SHOPIFY_STORES 中的一项：
            {
                "name":         "Mobvoi Shopify",
                "store_url":    "https://xxx.myshopify.com",
                "access_token": "shpat_XXXX",
                "location_ids": [12345678],
            }
        """
        self.name         = store_cfg["name"]
        self.base_url     = store_cfg["store_url"].rstrip("/")
        self.token        = store_cfg["access_token"]
        self.location_ids = store_cfg.get("location_ids", [])
        self._session     = requests.Session()
        self._session.headers.update({
            "X-Shopify-Access-Token": self.token,
            "Content-Type": "application/json",
        })

    def _get(self, path: str, params: dict = None) -> dict:
        url = f"{self.base_url}/admin/api/{API_VERSION}/{path}"
        resp = self._session.get(url, params=params, timeout=20)
        resp.raise_for_status()
        return resp.json()

    # ── 订单（昨日销量） ────────────────────────────────────────────────────

    def fetch_yesterday_orders(self, date_str: str = None) -> dict[str, int]:
        """
        拉取指定日期（默认昨天）的全部订单，按 SKU 汇总销量。

        返回: { "SKU-001": 5, "SKU-002": 3, ... }

        说明：
          - 使用 created_at_min / created_at_max 过滤当天（UTC 0:00 ~ 次日 0:00）
          - status=any 包含所有状态；若只要完成订单可改为 status=paid
          - Shopify 单次最多返回 250 条；超过时使用 Link header 翻页
        """
        target = date_str or config.DATE_STR
        d = date.fromisoformat(target)
        d_next = d + timedelta(days=1)
        min_dt = f"{d.isoformat()}T00:00:00+00:00"
        max_dt = f"{d_next.isoformat()}T00:00:00+00:00"

        sales_by_sku: dict[str, int] = {}
        params = {
            "status":            "any",
            "created_at_min":    min_dt,
            "created_at_max":    max_dt,
            "limit":             250,
            "fields":            "id,line_items",
        }
        page_url = None  # 翻页时替换

        while True:
            if page_url:
                resp = self._session.get(page_url, timeout=20)
                resp.raise_for_status()
                data = resp.json()
            else:
                data = self._get("orders.json", params)

            for order in data.get("orders", []):
                for item in order.get("line_items", []):
                    sku = (item.get("sku") or "").strip()
                    qty = int(item.get("quantity") or 0)
                    if sku:
                        sales_by_sku[sku] = sales_by_sku.get(sku, 0) + qty

            # 翻页：检查 Link header
            link_header = resp.headers.get("Link", "") if page_url else ""
            if 'rel="next"' in link_header:
                # 解析下一页 URL: <https://...>; rel="next"
                for part in link_header.split(","):
                    if 'rel="next"' in part:
                        page_url = part.strip().split(";")[0].strip("<> ")
                        break
            else:
                break

        logger.info(
            "[Shopify][%s] %s 昨日订单: %d 个 SKU，合计 %d 件",
            self.name, target, len(sales_by_sku), sum(sales_by_sku.values())
        )
        return sales_by_sku

    # ── 库存 ────────────────────────────────────────────────────────────────

    def fetch_inventory(self) -> dict[str, int]:
        """
        拉取当前库存水位，按 SKU 汇总（跨所有 location）。

        返回: { "SKU-001": 120, "SKU-002": 80, ... }

        步骤：
          1. 获取所有 variant（含 inventory_item_id）
          2. 根据 inventory_item_id 查 inventory_levels
        """
        # 拿所有 product variants
        variants_by_inv_id: dict[str, str] = {}  # inv_item_id → sku
        params = {"limit": 250, "fields": "id,variants"}

        page_url = None
        while True:
            if page_url:
                resp = self._session.get(page_url, timeout=20)
                resp.raise_for_status()
                data = resp.json()
            else:
                data = self._get("products.json", params)

            for product in data.get("products", []):
                for variant in product.get("variants", []):
                    sku    = (variant.get("sku") or "").strip()
                    inv_id = str(variant.get("inventory_item_id") or "")
                    if sku and inv_id:
                        variants_by_inv_id[inv_id] = sku

            link_header = resp.headers.get("Link", "") if page_url else ""
            if 'rel="next"' in link_header:
                for part in link_header.split(","):
                    if 'rel="next"' in part:
                        page_url = part.strip().split(";")[0].strip("<> ")
                        break
            else:
                break

        if not variants_by_inv_id:
            logger.warning("[Shopify][%s] 未找到任何 variant", self.name)
            return {}

        # 查库存水位（每次最多 50 个 inventory_item_ids）
        inventory_by_sku: dict[str, int] = {}
        ids = list(variants_by_inv_id.keys())
        CHUNK = 50

        for i in range(0, len(ids), CHUNK):
            chunk_ids = ids[i:i + CHUNK]
            params_inv = {
                "inventory_item_ids": ",".join(chunk_ids),
                "limit": 250,
            }
            if self.location_ids:
                params_inv["location_ids"] = ",".join(str(x) for x in self.location_ids)

            data_inv = self._get("inventory_levels.json", params_inv)
            for level in data_inv.get("inventory_levels", []):
                inv_id   = str(level.get("inventory_item_id"))
                qty      = int(level.get("available") or 0)
                sku      = variants_by_inv_id.get(inv_id, "")
                if sku:
                    inventory_by_sku[sku] = inventory_by_sku.get(sku, 0) + qty

        logger.info(
            "[Shopify][%s] 库存: %d 个 SKU 汇总完成",
            self.name, len(inventory_by_sku)
        )
        return inventory_by_sku

    # ── 验证连通性 ────────────────────────────────────────────────────────────

    def ping(self) -> bool:
        """调用 /shop.json 测试认证是否正常。"""
        try:
            data = self._get("shop.json")
            shop_name = data.get("shop", {}).get("name", "?")
            logger.info("[Shopify][%s] ✅ 连通正常，店铺名：%s", self.name, shop_name)
            return True
        except Exception as e:
            logger.error("[Shopify][%s] ❌ 连通失败: %s", self.name, e)
            return False


# ─────────────────────────────────────────────────────────────────────────────
# 对外接口：供 run_daily.py 调用
# ─────────────────────────────────────────────────────────────────────────────

def fetch_shopify_data(rows: list[dict]) -> list[dict]:
    """
    针对 rows 中 channel == "Shopify" 的行，填入：
      - sales:     昨日销量（按 SKU）
      - inventory: 当前 Shopify 库存（按 SKU）

    返回 list[dict]，每项格式：
        { "row_index": 5, "sales": "12", "inventory": "88" }
    """
    if not config.SHOPIFY_ENABLED:
        logger.info("[Shopify] SHOPIFY_ENABLED=False，跳过")
        return []

    shopify_rows = [r for r in rows if r.get("channel") == "Shopify"]
    if not shopify_rows:
        logger.info("[Shopify] 表格中无 Shopify 渠道行，跳过")
        return []

    updates: list[dict] = []

    for store_cfg in config.SHOPIFY_STORES:
        fetcher = ShopifyFetcher(store_cfg)
        if not fetcher.ping():
            logger.warning("[Shopify][%s] 跳过（连通失败）", store_cfg["name"])
            continue

        try:
            sales_map     = fetcher.fetch_yesterday_orders()
            inventory_map = fetcher.fetch_inventory()
        except Exception as e:
            logger.error("[Shopify][%s] 数据拉取异常: %s", store_cfg["name"], e)
            continue

        for row in shopify_rows:
            sku = row.get("sku", "")
            upd = {"row_index": row["row_index"]}

            if sku in sales_map:
                upd["sales"] = str(sales_map[sku])
            if sku in inventory_map:
                upd["inventory"] = str(inventory_map[sku])

            if len(upd) > 1:   # 有实际更新才加入列表
                updates.append(upd)

    logger.info("[Shopify] 共生成 %d 行更新", len(updates))
    return updates
