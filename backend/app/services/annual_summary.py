"""年度总结领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。

报告按 编制中 → 已提交 → 已审核 → 已发布 顺序流转，跳级动作会被拒绝。
「发布报告」在同一个事务里写入发布状态和可引用回执：公众宣教只能引用
这份已审稿的回执，被审阅范围（发现、报告编号、摘要）固化在回执快照里，
审阅后另行登记的发现不会混进已审内容。历史已发布但没有回执的报告沿用
原报道路径，只标记为历史发布，不产生可引用凭据。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService, ActionRejected
from app.store import store


class AnnualSummaryService(BaseModuleService):
    MODULE = "annual_summary"
    ENTITY = "总结报告"
    OPERATION_TERM = "提交报告"
    ACTION_HOLD = None
    LIST_FIELDS = ["报告编号", "报告年份", "覆盖物种", "主要发现", "数据总量", "保护建议", "编制人", "报告状态", "备注说明"]
    REQUIRED_FIELDS = ["报告年份", "覆盖物种", "主要发现"]
    STATUS_ORDER = ["编制中", "已提交", "已审核", "已发布"]
    ACTION_RULES = {"提交报告": "已提交", "审核通过": "已审核", "发布报告": "已发布"}
    NEGATIVE_ACTIONS = []
    TRANSITION_RULES = {
        "编制中": ["提交报告"],
        "已提交": ["审核通过"],
        "已审核": ["发布报告"],
        "已发布": [],
    }
    SNAPSHOT_FIELDS = ["报告编号", "报告年份", "覆盖物种", "主要发现", "数据总量", "保护建议", "编制人"]
    RECEIPT_TARGET = ("annual_review_receipt", "年度审阅发布回执", "AR")

    def list_entries(self, *args, **kwargs):
        items, total = super().list_entries(*args, **kwargs)
        return [self._with_publication(row) for row in items], total

    def get_entry(self, entry_id: int) -> dict[str, Any] | None:
        entry = store.find(self.MODULE, entry_id)
        return self._with_publication(entry) if entry else None

    def _receipts(self, report_id: int) -> list[dict[str, Any]]:
        return [
            receipt
            for receipt in store.rows("annual_review_receipt")
            if receipt.get("来源报告ID") == report_id
        ]

    def _with_publication(self, entry: dict[str, Any]) -> dict[str, Any]:
        """给报告补上发布状态与回执关系，读者可直接核对三者是否一致。"""
        report = dict(entry)
        receipts = self._receipts(report["id"])
        receipt = next(
            (item for item in receipts if item.get("状态") != "已作废"), None
        )
        stored_state = report.get("发布状态")
        report["发布状态"] = "未发布"
        report["发布回执号"] = None
        report["报告审阅号"] = None
        report["可引用"] = False
        report["历史发布"] = False
        if receipt:
            report["发布状态"] = "已发布"
            report["发布回执号"] = receipt["回执号"]
            report["报告审阅号"] = receipt.get("报告审阅号") or receipt.get("来源报告编号")
            report["发布时间"] = receipt.get("发布时间")
            report["可引用"] = True
            report["审阅范围"] = dict(receipt.get("报告快照") or {})
            report["引用次数"] = receipt.get("引用次数", 0)
            return report
        if report.get("status") == self.STATUS_ORDER[-1]:
            if stored_state == "已发布":
                # 中断留下的半成品：发布状态已写入、可引用凭据缺失。
                # 保留待补发标记，公众可见性仍为否，发布人可重新执行发布补齐回执。
                report["发布状态"] = "待补发回执"
                report["可引用"] = False
                return report
            # 历史页面：已发布但从未生成新回执，仍按原报告查阅。
            report["发布状态"] = "历史发布"
            report["历史发布"] = True
        return report

    def _run_action(self, entry_id: int, action: str):
        entry = store.find(self.MODULE, entry_id)
        if (
            entry is not None
            and action == "发布报告"
            and entry.get("status") == self.STATUS_ORDER[-1]
        ):
            if self._receipts(entry_id):
                return None, f"{self.ENTITY}已发布且回执已生成，不能重复发布"
            if entry.get("发布状态") != "已发布":
                return None, f"{self.ENTITY}为历史发布页面，没有待补发的审阅回执"
            code = self._attach_receipt(entry)
            return entry, f"{self.ENTITY}已补发审阅发布回执 {code}"
        return super()._run_action(entry_id, action)

    def _create_entry(self, values: dict[str, Any]):
        if not str(values.get("报告编号") or "").strip():
            year = str(values.get("报告年份") or "").strip()
            values = dict(values)
            values["报告编号"] = f"AR-{year}-{_next_sequence(store.rows(self.MODULE)):03d}" if year else ""
        return super()._create_entry(values)

    def _attach_receipt(self, entry: dict[str, Any]) -> str | None:
        if not str(entry.get("报告编号") or "").strip():
            raise ActionRejected("报告缺少报告编号，无法生成可引用回执")
        return super()._attach_receipt(entry)

    def domain_snapshot(self) -> dict[str, Any]:
        snapshot = super().domain_snapshot()
        rows = store.rows(self.MODULE)
        receipts = store.rows("annual_review_receipt")
        snapshot["published_with_receipt"] = sum(
            1 for row in rows
            if row.get("status") == self.STATUS_ORDER[-1] and self._receipts(row["id"])
        )
        snapshot["published_legacy"] = sum(
            1 for row in rows
            if row.get("status") == self.STATUS_ORDER[-1] and not self._receipts(row["id"])
        )
        snapshot["receipt_count"] = len(receipts)
        snapshot["citations"] = sum(int(item.get("引用次数") or 0) for item in receipts)
        return snapshot


def _next_sequence(rows: list[dict[str, Any]]) -> int:
    return max((int(row.get("id", 0)) for row in rows), default=0) + 1
