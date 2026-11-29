"""公众宣教领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。

「发布资料」必须挂上一份有效的年度审阅发布回执。引用提交先在服务内持久化，
出版物在事务提交后才对公众可见；同一次引用重复提交按幂等处理，
中断后恢复也不会把仍待回执的内容推到公众页面。
"""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from app.services.base import BaseModuleService, ActionRejected
from app.store import store

RECEIPT_MODULE = "annual_review_receipt"
PENDING = "引用中"
CITED = "已引用"


class PublicEducationService(BaseModuleService):
    MODULE = "public_education"
    ENTITY = "宣教资料"
    OPERATION_TERM = "发布资料"
    ACTION_HOLD = None
    LIST_FIELDS = ["资料名称", "宣教主题", "目标受众", "资料形式", "发布日期", "制作人", "使用次数", "年度报告回执号", "报告编号", "报告年份", "引用凭据号", "引用状态", "备注说明"]
    REQUIRED_FIELDS = ["资料名称", "宣教主题", "目标受众"]
    STATUS_ORDER = ["制作中", "已发布", "已下架", "待更新"]
    ACTION_RULES = {"发布资料": "已发布", "下架资料": "已下架", "更新内容": "待更新"}
    NEGATIVE_ACTIONS = []

    def list_entries(self, *args, **kwargs):
        items, total = super().list_entries(*args, **kwargs)
        return [self._with_citation(row) for row in items], total

    def get_entry(self, entry_id: int) -> dict[str, Any] | None:
        entry = store.find(self.MODULE, entry_id)
        return self._with_citation(entry) if entry else None

    def _with_citation(self, entry: dict[str, Any]) -> dict[str, Any]:
        """补齐引用状态，让编辑在资料工作台直接核对回执与引用是否一致。"""
        material = dict(entry)
        receipt = _receipt_by_code(material.get("年度报告回执号"))
        code = material.get("引用凭据号")
        if receipt is None:
            material["引用状态"] = "未关联"
            material["引用次数"] = 0
            material["引用凭据号"] = None
            # 保留资料自行核对并登记的报告编号/年份，编辑可在工作台继续核对。
            material["报告编号"] = material.get("报告编号") or None
            material["报告年份"] = material.get("报告年份") or None
            return material
        material["报告编号"] = receipt.get("来源报告编号")
        material["报告审阅号"] = receipt.get("报告审阅号") or receipt.get("来源报告编号")
        material["报告年份"] = receipt.get("报告年份")
        material["引用状态"] = (
            CITED if material.get("status") == "已发布" and code in (receipt.get("引用提交") or []) else PENDING
        )
        material["引用次数"] = receipt.get("引用次数", 0)
        material["回执报告已发布"] = receipt.get("来源报告ID") in (
            row["id"] for row in store.rows("annual_summary") if row.get("status") == "已发布"
        )
        return material

    def create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        with store.edit(self.MODULE, RECEIPT_MODULE):
            return self._create_entry(values)

    def _create_entry(self, values: dict[str, Any]):
        receipt_code = str(values.get("年度报告回执号") or "").strip()
        used_receipt = next(
            (row for row in store.rows(self.MODULE) if row.get("年度报告回执号") == receipt_code),
            None,
        )
        if not str(values.get("资料名称") or "").strip():
            receipt = _receipt_by_code(receipt_code) if receipt_code else None
            if receipt:
                values = dict(values)
                values["资料名称"] = f"{receipt.get('报告年份') or ''}{receipt.get('覆盖物种') or ''}年度审阅宣教资料"
        entry, missing = super()._create_entry(values)
        if entry is not None:
            entry["年度报告回执号"] = receipt_code or None
            entry["引用状态"] = self._citation_status(entry)
            receipt = _receipt_by_code(receipt_code)
            if receipt:
                entry["报告编号"] = entry.get("报告编号") or receipt.get("来源报告编号")
                entry["报告年份"] = entry.get("报告年份") or receipt.get("报告年份")
                entry["覆盖物种"] = entry.get("覆盖物种") or receipt.get("覆盖物种")
            if used_receipt:
                # 已有资料沿用同一份引用凭据，引用还挂在同一回执上。
                entry["引用凭据号"] = used_receipt.get("引用凭据号")
        return entry, missing

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        try:
            with store.edit(self.MODULE, RECEIPT_MODULE):
                return self._run_action(entry_id, action)
        except ActionRejected as rejected:
            return None, rejected.message

    def _run_action(self, entry_id: int, action: str):
        entry = store.find(self.MODULE, entry_id)
        if entry is not None and action in ("发布资料", "更新内容", "下架资料"):
            self._sync_bound_receipt(entry)
        if action != "发布资料" or action not in self.ACTION_RULES:
            return super()._run_action(entry_id, action)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        if entry.get("status") == "已发布":
            receipt = _receipt_by_code(entry.get("年度报告回执号"))
            if entry.get("引用状态") != CITED:
                if receipt is None:
                    raise ActionRejected("资料已标记发布，但引用的年度审阅发布回执不存在，无法核对")
                self._confirm_citation(entry, receipt, entry.get("引用凭据号") or self._issue_citation(entry))
                return entry, f"宣教资料已发布，引用回执 {receipt['回执号']} 已生效"
            return entry, f"宣教资料已发布，引用回执 {entry.get('年度报告回执号')} 保持有效"
        receipt_code = str(entry.get("年度报告回执号") or "").strip()
        if not receipt_code:
            raise ActionRejected("发布资料需要年度审阅发布回执号；请先由编制人完成年度报告的审核与发布")
        receipt = _receipt_by_code(receipt_code)
        if receipt is None:
            raise ActionRejected(f"年度审阅发布回执 {receipt_code} 不存在或已作废，不能引用")
        self._require_published_receipt(receipt_code, receipt)
        report = self._receipt_report(receipt)
        if not str(entry.get("报告编号") or "").strip():
            entry["报告编号"] = report.get("报告编号")
        if entry.get("报告编号") != report.get("报告编号"):
            raise ActionRejected(
                f"资料填写的年度报告编号 {entry.get('报告编号')} 与回执对应的 {report.get('报告编号')} 不一致")
        entry["资料来源"] = entry.get("资料来源") or receipt.get("报告快照")
        entry["报告快照"] = dict(receipt.get("报告快照") or {})
        pending_code = entry.get("引用凭据号") or self._issue_citation(entry)
        entry["引用凭据号"] = pending_code
        entry["引用状态"] = PENDING
        self._confirm_citation(entry, receipt, pending_code)
        return entry, f"宣教资料已发布，引用回执 {receipt['回执号']} 已生效"

    def _sync_bound_receipt(self, entry: dict[str, Any]) -> None:
        """编辑在资料工作台核对年度与报告编号后补齐/更正引用关系。

        只读、不产生引用；发布资料时才落引用凭据。回执号与报告编号
        必须指向同一份已审年度稿，否则登记或发布都会被拒绝。
        """
        receipt = _receipt_by_code(entry.get("年度报告回执号"))
        if receipt is None:
            return
        entry["报告编号"] = entry.get("报告编号") or receipt.get("来源报告编号")
        entry["报告年份"] = entry.get("报告年份") or receipt.get("报告年份")
        entry["覆盖物种"] = entry.get("覆盖物种") or receipt.get("覆盖物种")

    def _issue_citation(self, entry: dict[str, Any]) -> str:
        return f"CITE-{entry['id']}-{uuid.uuid4().hex[:8]}"

    def _citation_status(self, entry: dict[str, Any]) -> str:
        receipt = _receipt_by_code(entry.get("年度报告回执号"))
        if receipt is None:
            return "未关联"
        if entry.get("status") == "已发布" and receipt and entry.get("引用凭据号") in (receipt.get("引用提交") or []):
            return CITED
        return PENDING

    def _confirm_citation(self, entry: dict[str, Any], receipt: dict[str, Any], code: str) -> None:
        """在当前事务内登记引用：回执引用数、资料凭据号与发布状态一起提交。"""
        submissions = list(receipt.get("引用提交") or [])
        if code not in submissions:
            submissions.append(code)
        receipt["引用提交"] = submissions
        receipt["引用次数"] = len(submissions)
        receipt["状态"] = CITED if submissions else "未引用"
        entry["引用凭据号"] = code
        entry["引用状态"] = CITED
        entry["status"] = "已发布"
        entry["pending"] = False
        entry["发布时间"] = datetime.now().isoformat(timespec="seconds")

    def attach_receipt(self, entry_id: int, code: str) -> tuple[bool, str]:
        """宣教编辑核对年度与报告编号后，把资料挂到指定的年度审阅发布回执。

        只允许尚未发布的资料挂接；已发布的历史资料不能追挂新回执，
        避免既有页面被冒认为新审阅稿的引用来源。
        """
        with store.edit(self.MODULE, RECEIPT_MODULE):
            entry = store.find(self.MODULE, entry_id)
            receipt = _receipt_by_code(code)
            if entry is None:
                return False, f"宣教资料 {entry_id} 不存在或已归档"
            if receipt is None:
                return False, f"年度审阅发布回执 {code} 不存在或已作废"
            if entry.get("status") == "已发布":
                return False, "该资料已发布，不能追挂新的年度审阅发布回执"
            report = self._receipt_report(receipt)
            if report.get("status") != "已发布":
                return False, f"年度审阅发布回执 {code} 对应的报告尚未正式发布"
            entry["年度报告回执号"] = code
            entry["报告编号"] = report.get("报告编号")
            entry["报告年份"] = receipt.get("报告年份")
            entry["覆盖物种"] = receipt.get("覆盖物种")
            return True, f"资料已挂到年度审阅发布回执 {code}（{report.get('报告编号')}）"

    def _receipt_report(self, receipt: dict[str, Any]) -> dict[str, Any]:
        return next(
            row for row in store.rows("annual_summary")
            if row["id"] == receipt.get("来源报告ID")
        )

    def _require_published_receipt(self, code: str, receipt: dict[str, Any]) -> None:
        report = next(
            (row for row in store.rows("annual_summary") if row["id"] == receipt.get("来源报告ID")),
            None,
        )
        if report is None or report.get("status") != "已发布":
            raise ActionRejected(
                f"年度审阅发布回执 {code} 对应的报告尚未正式发布，公众页面不能使用其内容")
        if report.get("发布回执号") != code:
            raise ActionRejected(
                f"年度报告当前发布回执为 {report.get('发布回执号') or '无'}，与资料填写的 {code} 不一致")

    def domain_snapshot(self) -> dict[str, Any]:
        snapshot = super().domain_snapshot()
        rows = store.rows(self.MODULE)
        snapshot["cited"] = sum(1 for row in rows if row.get("引用状态") == CITED)
        snapshot["pending_citations"] = sum(
            1 for row in rows if row.get("引用状态") == PENDING
        )
        snapshot["receipt_count"] = len(store.rows(RECEIPT_MODULE))
        return snapshot


def _receipt_by_code(code: str | None) -> dict[str, Any] | None:
    if not code:
        return None
    return next(
        (row for row in store.rows(RECEIPT_MODULE) if row.get("回执号") == code and row.get("状态") != "已作废"),
        None,
    )
