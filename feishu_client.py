"""
feishu_client.py — 飞书 Open API 客户端

功能：
  1. 自动获取 / 刷新 tenant_access_token
  2. 从 wiki 节点解析出 spreadsheet_token
  3. 读取表格全部数据行
  4. 批量写回指定列（按行号精确更新，不覆盖手填列）

飞书 API 文档：https://open.feishu.cn/document/
"""

import requests
import logging
import time
from typing import Any

import config

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────────────────────
# 内部工具
# ─────────────────────────────────────────────────────────────────────────────

def _col_letter_to_index(letter: str) -> int:
    """'A' → 0, 'B' → 1 … 'Z' → 25（0-based）"""
    return ord(letter.upper()) - ord('A')


def _index_to_col_letter(idx: int) -> str:
    """0 → 'A', 25 → 'Z'"""
    return chr(ord('A') + idx)


# ─────────────────────────────────────────────────────────────────────────────
# FeishuClient
# ─────────────────────────────────────────────────────────────────────────────

class FeishuClient:
    BASE = "https://open.feishu.cn/open-apis"

    def __init__(self):
        self._token: str | None = None
        self._token_expires_at: float = 0.0
        self._spreadsheet_token: str | None = None

    # ── 认证 ──────────────────────────────────────────────────────────────────

    def _get_tenant_token(self) -> str:
        """获取（或缓存）tenant_access_token，有效期约 2 小时。"""
        now = time.time()
        if self._token and now < self._token_expires_at - 60:
            return self._token

        url = f"{self.BASE}/auth/v3/tenant_access_token/internal"
        resp = requests.post(url, json={
            "app_id":     config.FEISHU["app_id"],
            "app_secret": config.FEISHU["app_secret"],
        }, timeout=10)
        data = resp.json()
        if data.get("code") != 0:
            raise RuntimeError(f"[飞书] 认证失败: {data}")

        self._token = data["tenant_access_token"]
        self._token_expires_at = now + data.get("expire", 7200)
        logger.info("[飞书] tenant_access_token 获取成功，有效期 %s 秒", data.get("expire"))
        return self._token

    def _headers(self) -> dict:
        return {
            "Authorization": f"Bearer {self._get_tenant_token()}",
            "Content-Type":  "application/json; charset=utf-8",
        }

    # ── Wiki → Spreadsheet Token ──────────────────────────────────────────────

    def get_spreadsheet_token(self) -> str:
        """从 wiki 节点获取 spreadsheet_token（只需查一次，结果缓存）。"""
        if self._spreadsheet_token:
            return self._spreadsheet_token

        node_token = config.FEISHU["wiki_node_token"]
        url = f"{self.BASE}/wiki/v2/nodes/{node_token}"
        resp = requests.get(url, headers=self._headers(), timeout=10)
        data = resp.json()

        if data.get("code") != 0:
            raise RuntimeError(
                f"[飞书] 获取 wiki 节点失败 (code={data.get('code')}): {data.get('msg')}\n"
                "请检查：\n"
                "  1. wiki_node_token 是否正确（从 URL 中复制）\n"
                "  2. Bot 是否已被加入该 wiki 页面（飞书文档 → 分享 → 邀请 Bot）"
            )

        node_data = data.get("data", {}).get("node", {})
        obj_type  = node_data.get("obj_type")
        obj_token = node_data.get("obj_token")

        if obj_type != "sheet":
            raise RuntimeError(
                f"[飞书] wiki 节点类型为 '{obj_type}'，期望 'sheet'。\n"
                "请确认链接指向的是「飞书表格」而非其他文档类型。"
            )

        self._spreadsheet_token = obj_token
        logger.info("[飞书] spreadsheet_token = %s", obj_token)
        return obj_token

    # ── 读取 ──────────────────────────────────────────────────────────────────

    def read_all_rows(self) -> list[dict]:
        """
        读取运营表所有数据行（从第 data_start_row 行到 max_rows 行）。

        返回 list[dict]，每个 dict 包含：
          row_index  : 1-based 行号（用于写回时精确定位）
          operator   : A 列
          region     : B 列
          channel    : C 列
          asin       : D 列
          sku        : E 列
          …（其余列按 config.COL 映射）
        """
        sheet_token = self.get_spreadsheet_token()
        sheet_id    = config.FEISHU["sheet_id"]
        start_row   = config.FEISHU["data_start_row"]
        max_rows    = config.FEISHU["max_rows"]
        total_cols  = config.FEISHU["total_cols"]
        end_col     = _index_to_col_letter(total_cols - 1)

        range_str = f"{sheet_id}!A{start_row}:{end_col}{start_row + max_rows - 1}"
        url = f"{self.BASE}/sheets/v2/spreadsheets/{sheet_token}/values/{range_str}"

        resp = requests.get(url, headers=self._headers(), timeout=15)
        data = resp.json()

        if data.get("code") != 0:
            raise RuntimeError(f"[飞书] 读取表格失败: {data}")

        raw_rows: list[list] = data["data"]["valueRange"].get("values", [])

        # 构建反向映射：列名 → 0-based index
        col_index = {key: _col_letter_to_index(letter)
                     for key, letter in config.COL.items()}

        result = []
        for i, row in enumerate(raw_rows):
            # 跳过空行（A 列为空视为空行）
            if not row or not str(row[0]).strip():
                continue

            def cell(col_key: str, default: Any = "") -> str:
                idx = col_index.get(col_key, -1)
                if idx < 0 or idx >= len(row):
                    return default
                return str(row[idx]).strip() if row[idx] is not None else default

            result.append({
                "row_index": start_row + i,   # 1-based 飞书行号
                "operator":  cell("operator"),
                "region":    cell("region"),
                "channel":   cell("channel"),
                "asin":      cell("asin"),
                "sku":       cell("sku"),
                # 以下是待 API 填写的列（供参考，可为空）
                "sales":     cell("sales"),
                "inventory": cell("inventory"),
                "ad_spend":  cell("ad_spend"),
                "kw_rank":   cell("kw_rank"),
                "sessions":  cell("sessions"),
                "cvr":       cell("cvr"),
                "ad_ctr":    cell("ad_ctr"),
            })

        logger.info("[飞书] 读取到 %d 条数据行", len(result))
        return result

    # ── 写回 ──────────────────────────────────────────────────────────────────

    def batch_write(self, updates: list[dict]) -> None:
        """
        批量写回飞书表格。

        参数 updates: list of dict，每个 dict 格式：
            {
                "row_index": 5,          # 1-based 行号
                "sales":     "123",      # 列 key → 新值（只写有 key 的列）
                "inventory": "456",
                ...
            }

        说明：
          - 仅更新 dict 中出现的列，不覆盖其他列
          - 使用 values_batch_update（v2）写入
        """
        if not updates:
            logger.info("[飞书] 无需更新，跳过写回")
            return

        sheet_token = self.get_spreadsheet_token()
        sheet_id    = config.FEISHU["sheet_id"]

        # 把每个 (row, col) → value 组织成飞书 API 格式
        # 飞书 v2 batch update 支持 valueRanges 列表，每个元素是一个单元格区域
        # 为精确控制，每个单元格独立写（小批量时性能可接受）
        # 生产环境可进一步合并同列的连续行以减少请求数
        value_ranges = []
        writable_cols = {
            "sales", "inventory", "ad_spend", "kw_rank",
            "sessions", "cvr", "ad_ctr"
        }

        for upd in updates:
            row = upd.get("row_index")
            if not row:
                continue
            for key, value in upd.items():
                if key == "row_index" or key not in writable_cols:
                    continue
                if value is None or value == "":
                    continue
                col_letter = config.COL.get(key)
                if not col_letter:
                    continue
                range_str = f"{sheet_id}!{col_letter}{row}:{col_letter}{row}"
                value_ranges.append({
                    "range":  range_str,
                    "values": [[str(value)]],
                })

        if not value_ranges:
            logger.info("[飞书] 所有更新值均为空，跳过写回")
            return

        # 飞书单次请求最多 100 个 valueRange，超过则分批
        BATCH_SIZE = 100
        total_written = 0
        for i in range(0, len(value_ranges), BATCH_SIZE):
            batch = value_ranges[i:i + BATCH_SIZE]
            url = (
                f"{self.BASE}/sheets/v2/spreadsheets/{sheet_token}/values_batch_update"
            )
            body = {"valueRanges": batch}
            resp = requests.post(url, headers=self._headers(), json=body, timeout=15)
            data = resp.json()

            if data.get("code") != 0:
                raise RuntimeError(
                    f"[飞书] 写回失败 (batch {i//BATCH_SIZE + 1}): {data}"
                )
            total_written += len(batch)

        logger.info("[飞书] 写回完成，共更新 %d 个单元格", total_written)

    # ── 测试连通性 ────────────────────────────────────────────────────────────

    def ping(self) -> bool:
        """快速测试飞书连通性：认证 + 解析 wiki token。"""
        try:
            self._get_tenant_token()
            logger.info("[飞书] ✅ 认证成功")
            token = self.get_spreadsheet_token()
            logger.info("[飞书] ✅ spreadsheet_token = %s", token)
            return True
        except Exception as e:
            logger.error("[飞书] ❌ 连通性测试失败: %s", e)
            return False
