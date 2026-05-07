"""
run_daily.py — 每日数据自动拉取主脚本

用法：
    python run_daily.py              # 正常执行
    python run_daily.py --dry-run    # 只拉数据，不写飞书（测试用）
    python run_daily.py --ping       # 只测试各渠道连通性
    python run_daily.py --date 2026-05-01  # 指定拉取日期

架构：
    1. 飞书表格 → 读取所有数据行（含 ASIN / SKU / 渠道 / 区域）
    2. 按渠道分发到各子模块并发拉取数据
    3. 合并所有更新
    4. 批量写回飞书（仅更新 API 自动填充的列，不覆盖手填列）

定时运行（推荐凌晨 2:00 执行）：
    # crontab -e
    0 2 * * * cd /path/to/this/project && python run_daily.py >> logs/daily.log 2>&1
"""

import argparse
import logging
import sys
import os
from datetime import date

# ── 日志设置 ──────────────────────────────────────────────────────────────────
os.makedirs("logs", exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(f"logs/daily_{date.today().isoformat()}.log",
                            encoding="utf-8"),
    ],
)
logger = logging.getLogger("run_daily")

# ── 导入模块 ──────────────────────────────────────────────────────────────────
import config
from feishu_client import FeishuClient

from channels.shopify     import fetch_shopify_data
from channels.amazon_sc   import fetch_amazon_sc_data
from channels.amazon_ads  import fetch_amazon_ads_data
from channels.tiktok      import fetch_tiktok_ads_data, fetch_tiktok_shop_data
from channels.google_ads  import fetch_google_ads_data, fetch_ga4_data
from channels.meta_ads    import fetch_meta_ads_data


# ─────────────────────────────────────────────────────────────────────────────
# 辅助：合并同一行的多个更新
# ─────────────────────────────────────────────────────────────────────────────

def merge_updates(update_lists: list[list[dict]]) -> list[dict]:
    """
    将多个渠道返回的 update 列表合并成一个列表，
    同一 row_index 的多个更新 dict 合并为一个。
    """
    merged: dict[int, dict] = {}
    for updates in update_lists:
        for upd in updates:
            row_idx = upd.get("row_index")
            if row_idx is None:
                continue
            if row_idx not in merged:
                merged[row_idx] = {"row_index": row_idx}
            # 后来的值覆盖先前的（如有冲突，以最后拉到的为准）
            for k, v in upd.items():
                if k != "row_index" and v not in (None, ""):
                    merged[row_idx][k] = v
    return list(merged.values())


# ─────────────────────────────────────────────────────────────────────────────
# 连通性测试
# ─────────────────────────────────────────────────────────────────────────────

def run_ping():
    """测试各已启用渠道的连通性。"""
    logger.info("=== 连通性测试开始 ===")
    ok_count = err_count = 0

    # 飞书（必检）
    feishu = FeishuClient()
    if feishu.ping():
        ok_count += 1
    else:
        err_count += 1
        logger.error("❌ 飞书：认证或 wiki 节点解析失败，请检查 App Secret / wiki_node_token")

    # Shopify
    if config.SHOPIFY_ENABLED:
        from channels.shopify import ShopifyFetcher
        for store_cfg in config.SHOPIFY_STORES:
            if ShopifyFetcher(store_cfg).ping():
                ok_count += 1
            else:
                err_count += 1

    # Amazon SC（简单验证 token）
    if config.AMAZON_SC_ENABLED:
        try:
            from channels.amazon_sc import SPAPIClient
            client = SPAPIClient()
            client._get_access_token()
            logger.info("[SC] ✅ LWA Token 获取成功")
            ok_count += 1
        except Exception as e:
            logger.error("[SC] ❌ LWA Token 失败: %s", e)
            err_count += 1

    # Amazon Ads
    if config.AMAZON_ADS_ENABLED:
        try:
            from channels.amazon_ads import AmazonAdsClient
            client = AmazonAdsClient()
            client._get_access_token()
            logger.info("[Ads] ✅ LWA Token 获取成功")
            ok_count += 1
        except Exception as e:
            logger.error("[Ads] ❌ LWA Token 失败: %s", e)
            err_count += 1

    disabled = []
    for name, flag in [
        ("TikTok Ads",  config.TIKTOK_ADS_ENABLED),
        ("TikTok Shop", config.TIKTOK_SHOP_ENABLED),
        ("Google Ads",  config.GOOGLE_ADS_ENABLED),
        ("GA4",         config.GA4_ENABLED),
        ("Meta Ads",    config.META_ADS_ENABLED),
        ("Amazon VC",   config.AMAZON_VC_ENABLED),
    ]:
        if not flag:
            disabled.append(name)

    if disabled:
        logger.info("未启用渠道（凭证待申请）: %s", ", ".join(disabled))

    logger.info("=== 连通性测试完成：%d 通过，%d 失败 ===", ok_count, err_count)
    return err_count == 0


# ─────────────────────────────────────────────────────────────────────────────
# 主流程
# ─────────────────────────────────────────────────────────────────────────────

def run_daily(dry_run: bool = False):
    logger.info("=" * 60)
    logger.info("每日数据拉取开始 — 目标日期: %s", config.DATE_STR)
    logger.info("dry_run=%s", dry_run)
    logger.info("=" * 60)

    # ── Step 1: 读取飞书表格 ──────────────────────────────────────────────
    feishu = FeishuClient()
    logger.info("[Step 1] 读取飞书运营表...")
    try:
        rows = feishu.read_all_rows()
    except Exception as e:
        logger.error("❌ 读取飞书表格失败: %s", e)
        logger.error("请检查：App Secret 是否填写、Bot 是否加入 wiki 文档")
        sys.exit(1)

    logger.info("[Step 1] 共读取 %d 条数据行", len(rows))

    if not rows:
        logger.warning("飞书表格为空，无需更新")
        return

    # 统计各渠道行数
    channel_counts: dict[str, int] = {}
    for r in rows:
        ch = r.get("channel", "?")
        channel_counts[ch] = channel_counts.get(ch, 0) + 1
    for ch, cnt in channel_counts.items():
        logger.info("  渠道 %-12s: %d 行", ch, cnt)

    # ── Step 2: 各渠道并行拉取数据 ───────────────────────────────────────
    logger.info("[Step 2] 开始拉取各渠道数据...")
    all_updates = []

    fetchers = [
        ("Shopify",     fetch_shopify_data),
        ("Amazon SC",   fetch_amazon_sc_data),
        ("Amazon Ads",  fetch_amazon_ads_data),
        ("TikTok Ads",  fetch_tiktok_ads_data),
        ("TikTok Shop", fetch_tiktok_shop_data),
        ("Google Ads",  fetch_google_ads_data),
        ("GA4",         fetch_ga4_data),
        ("Meta Ads",    fetch_meta_ads_data),
    ]

    for name, func in fetchers:
        try:
            updates = func(rows)
            if updates:
                logger.info("  %-12s → %d 行有更新", name, len(updates))
                all_updates.append(updates)
            else:
                logger.info("  %-12s → 无更新", name)
        except Exception as e:
            logger.error("  %-12s → 异常（已跳过）: %s", name, e)

    # ── Step 3: 合并更新 ──────────────────────────────────────────────────
    merged = merge_updates(all_updates)
    logger.info("[Step 3] 合并后共 %d 行需要写回", len(merged))

    if not merged:
        logger.info("无有效更新，今日执行完毕")
        return

    # 打印更新摘要
    for upd in merged[:10]:   # 最多显示前 10 行
        cols = {k: v for k, v in upd.items() if k != "row_index"}
        logger.info("  行 %3d → %s", upd["row_index"], cols)
    if len(merged) > 10:
        logger.info("  ... 及另外 %d 行", len(merged) - 10)

    # ── Step 4: 写回飞书 ──────────────────────────────────────────────────
    if dry_run:
        logger.info("[Step 4] dry_run=True，跳过写回飞书")
    else:
        logger.info("[Step 4] 开始写回飞书...")
        try:
            feishu.batch_write(merged)
            logger.info("[Step 4] ✅ 写回成功")
        except Exception as e:
            logger.error("❌ 写回飞书失败: %s", e)
            sys.exit(1)

    logger.info("=" * 60)
    logger.info("每日数据拉取完成 ✅")
    logger.info("=" * 60)


# ─────────────────────────────────────────────────────────────────────────────
# 入口
# ─────────────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="每日运营数据自动拉取脚本")
    parser.add_argument("--dry-run",  action="store_true",
                        help="只拉数据，不写飞书（测试用）")
    parser.add_argument("--ping",     action="store_true",
                        help="测试各渠道连通性后退出")
    parser.add_argument("--date",     type=str, default=None,
                        help="指定拉取日期，格式 YYYY-MM-DD（默认昨天）")
    args = parser.parse_args()

    # 支持自定义日期
    if args.date:
        from datetime import date, timedelta
        import datetime as dt_mod
        target_date = date.fromisoformat(args.date)
        config.YESTERDAY = target_date
        config.DATE_STR  = target_date.strftime("%Y-%m-%d")
        config.DATE_ISO  = target_date.strftime("%Y-%m-%dT00:00:00Z")
        logger.info("使用自定义日期: %s", config.DATE_STR)

    if args.ping:
        success = run_ping()
        sys.exit(0 if success else 1)

    run_daily(dry_run=args.dry_run)


if __name__ == "__main__":
    main()
