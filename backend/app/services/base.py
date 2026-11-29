"""模块服务基类：共享查询、登记、动作和统计骨架，业务差异留在各模块文件。"""
from __future__ import annotations

from datetime import datetime

from typing import Any

from app.store import store


class ActionRejected(Exception):
    """动作被业务规则拒绝；在事务内抛出以便整体回滚，由 run_action 转成回执。"""

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class BaseModuleService:
    MODULE = ""
    ENTITY = ""
    OPERATION_TERM = ""
    LIST_FIELDS: list[str] = []
    REQUIRED_FIELDS: list[str] = []
    STATUS_ORDER: list[str] = []
    ACTION_RULES: dict[str, str] = {}
    NEGATIVE_ACTIONS: list[str] = []
    ACTION_HOLD = None
    # 每个状态允许执行的下一动作；只有配置了的服务才做顺序校验。
    TRANSITION_RULES: dict[str, list[str]] = {}
    SNAPSHOT_FIELDS: list[str] = []
    # 动作为最后一步时要建立的可引用凭据：（模块, 凭据实体, 凭据号前缀）
    RECEIPT_TARGET = None

    def list_entries(
        self,
        *,
        filters: dict[str, str] | None = None,
        keyword: str | None = None,
        status: str | None = None,
        page: int = 1,
        size: int = 20,
    ) -> tuple[list[dict[str, Any]], int]:
        rows = list(store.rows(self.MODULE))
        for field, expected in (filters or {}).items():
            if field in self.LIST_FIELDS:
                rows = [
                    row for row in rows
                    if expected.casefold() in str(row.get(field, "")).casefold()
                ]
        if keyword and self.LIST_FIELDS:
            field = self.LIST_FIELDS[0]
            rows = [row for row in rows if keyword.casefold() in str(row.get(field, "")).casefold()]
        if status:
            rows = [row for row in rows if row.get("status") == status]
        total = len(rows)
        start = (page - 1) * size
        return rows[start:start + size], total

    def get_entry(self, entry_id: int) -> dict[str, Any] | None:
        return store.find(self.MODULE, entry_id)

    def create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        with store.edit(self.MODULE):
            return self._create_entry(values)

    def _create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        missing = [
            field for field in self.REQUIRED_FIELDS
            if not str(values.get(field) or "").strip()
        ]
        if missing:
            return None, missing
        rows = store.rows(self.MODULE)
        entry = {"id": max((int(row.get("id", 0)) for row in rows), default=0) + 1}
        entry.update({field: values.get(field) for field in self.LIST_FIELDS})
        entry["status"] = self.STATUS_ORDER[0]
        entry["pending"] = True
        entry["abnormal"] = False
        rows.append(entry)
        return entry, []

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        try:
            with store.edit(*self._action_modules(action)):
                return self._run_action(entry_id, action)
        except ActionRejected as rejected:
            return None, rejected.message

    def _action_modules(self, action: str) -> tuple[str, ...]:
        if action in self.ACTION_RULES and self.RECEIPT_TARGET:
            return (self.MODULE, self.RECEIPT_TARGET[0])
        return (self.MODULE,)

    def _run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        target = self.ACTION_RULES.get(action)
        if target is None:
            return None, f"动作「{action}」不属于{self.MODULE}可执行范围"
        allowed = self.TRANSITION_RULES.get(entry.get("status"))
        if allowed is not None and action not in allowed:
            current = entry.get("status")
            order = self.STATUS_ORDER
            if target == current or current == order[-1]:
                return None, f"{self.ENTITY}已处于{current}，不能重复执行{action}"
            if target in order and current in order and order.index(target) < order.index(current):
                return None, f"{self.ENTITY}当前为{current}，不能退回执行{action}"
            missing_terms = [
                next(
                    (name for name, step in self.ACTION_RULES.items() if step == status),
                    f"进入{status}",
                )
                for status in order[order.index(current) + 1:order.index(target)]
            ]
            detail = f"缺少审阅操作：{'、'.join(missing_terms)}" if missing_terms else "状态顺序不允许该动作"
            return None, f"{self.ENTITY}当前为{current}，不能执行{action}；{detail}"
        hold = self.ACTION_HOLD
        if hold and action == hold['action']:
            field = hold['match_field']
            if not entry.get(field):
                return None, f"缺少{field}，无法核验"
            if any(row.get(field) == entry[field] and row['status'] == hold['source_status']
                   for row in store.rows(hold['source'])):
                return None, hold['message']
        entry["status"] = target
        entry["pending"] = target not in ("已确认", self.STATUS_ORDER[-1])
        entry["abnormal"] = action in self.NEGATIVE_ACTIONS
        for term_field in ("报告状态", "项目状态"):
            if term_field in self.LIST_FIELDS:
                entry[term_field] = target
        if target == self.STATUS_ORDER[-1]:
            code = self._attach_receipt(entry)
            if code:
                return entry, f"{self.ENTITY}已{action}，发布回执号 {code}"
        return entry, f"{self.ENTITY}已{action}"

    def _snapshot(self, entry: dict[str, Any]) -> dict[str, Any]:
        return {field: entry.get(field) for field in self.SNAPSHOT_FIELDS}

    def _attach_receipt(self, entry: dict[str, Any]) -> str | None:
        """登记可引用凭据；读写在同一事务内，供公众页核对发布状态与实际内容。"""
        if not self.RECEIPT_TARGET:
            return None
        module, entity, prefix = self.RECEIPT_TARGET
        rows = store.rows(module)
        sequence = max(
            (int(row.get("id", 0)) for row in rows if row.get("来源报告ID") == entry["id"]),
            default=0,
        )
        code = f"{prefix}-{entry['id']}-{sequence + 1:02d}"
        review_no = str(entry.get("报告编号") or "").strip()
        stamp = datetime.now().isoformat(timespec="seconds")
        rows.append({
            "id": max((int(row.get("id", 0)) for row in rows), default=0) + 1,
            "回执号": code,
            "来源报告ID": entry["id"],
            "来源报告编号": review_no or None,
            "报告审阅号": review_no or None,
            "报告年份": entry.get("报告年份"),
            "覆盖物种": entry.get("覆盖物种"),
            "报告状态": entry.get("status"),
            "审阅操作": "、".join(action for action, step in self.ACTION_RULES.items()),
            "发布人": entry.get("编制人"),
            "发布时间": stamp,
            "引用次数": 0,
            "引用提交": [],
            "报告快照": self._snapshot(entry),
            "状态": "未引用",
            "备注说明": "年度审阅发布回执",
            "legacy_publish": False,
        })
        entry["发布状态"] = "已发布"
        entry["发布回执号"] = code
        entry["发布时间"] = stamp
        entry["可引用"] = True
        entry["发布审阅号"] = review_no or None
        return code

    def domain_snapshot(self) -> dict[str, Any]:
        """返回本模块的状态统计与业务对象，供其他模块读取。"""
        rows = store.rows(self.MODULE)
        by_status = {
            status: sum(1 for row in rows if row.get("status") == status)
            for status in self.STATUS_ORDER
        }
        return {
            "module": self.MODULE,
            "entity": self.ENTITY,
            "artifact": f"{self.ENTITY}状态记录",
            "count": len(rows),
            "by_status": by_status,
            "abnormal": sum(1 for row in rows if row.get("abnormal")),
        }
