"""年度审阅发布回执的对外接口：可引用凭据、公众页和宣教引用提交。

公众页只读取已正式发布且持有有效回执的报告快照；审阅后另行登记的
待核发现留在内部，不会进入快照。引用提交先记入回执的引用清单，
响应里同时返回实际引用数和报告审阅号，便于与发布状态彼此核对。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.services import service_for
from app.services.public_education import CITED, PENDING, PublicEducationService, _receipt_by_code
from app.store import store

router = APIRouter(prefix="/api", tags=["年度审阅发布"])
RECEIPT_MODULE = "annual_review_receipt"


class CitationPayload(BaseModel):
    receipt_code: str
    material_id: int | None = None
    material_name: str | None = None


class AttachPayload(BaseModel):
    receipt_code: str
    material_id: int


@router.post("/public_education/{material_id}/receipt")
def attach_material(material_id: int, payload: AttachPayload) -> dict[str, Any]:
    """资料工作台核对年度与报告编号后，把待发布资料挂到审阅回执。"""
    service = service_for("public_education")
    assert isinstance(service, PublicEducationService)
    ok, message = service.attach_receipt(material_id, payload.receipt_code.strip())
    entry = service.get_entry(material_id) if ok else None
    return {"ok": ok, "message": message, "entry": entry}


def _public_receipt(code: str) -> dict[str, Any] | None:
    receipt = _receipt_by_code(code)
    if receipt is None:
        return None
    report = next(
        (row for row in store.rows("annual_summary") if row["id"] == receipt.get("来源报告ID")),
        None,
    )
    if report is None or report.get("status") != "已发布":
        return None
    if report.get("发布回执号") != receipt["回执号"]:
        return None
    return receipt


@router.get("/annual-review-receipts")
def list_receipts() -> dict[str, Any]:
    items = []
    for receipt in store.rows(RECEIPT_MODULE):
        public = _public_receipt(receipt["回执号"]) is not None
        items.append({
            "id": receipt.get("id"),
            "回执号": receipt.get("回执号"),
            "来源报告ID": receipt.get("来源报告ID"),
            "来源报告编号": receipt.get("来源报告编号"),
            "报告年份": receipt.get("报告年份"),
            "覆盖物种": receipt.get("覆盖物种"),
            "审阅操作": receipt.get("审阅操作"),
            "发布人": receipt.get("发布人"),
            "发布时间": receipt.get("发布时间"),
            "引用次数": receipt.get("引用次数", 0),
            "引用状态": receipt.get("状态"),
            "对外可见": public,
        })
    return {"items": items, "total": len(items)}


def list_receipts_entries(page: int = 1, size: int = 20) -> tuple[list[dict[str, Any]], int]:
    """按通用列表分页返回回执行，id 便于在资料工作台按行核对。"""
    items = list_receipts()["items"]
    start = (page - 1) * size
    return items[start:start + size], len(items)


@router.get("/annual-review-receipts/{code}")
def get_receipt(code: str) -> dict[str, Any]:
    receipt = _receipt_by_code(code)
    if receipt is None:
        raise HTTPException(status_code=404, detail=f"年度审阅发布回执 {code} 不存在或已作废")
    return receipt


@router.get("/public/reports")
def public_reports() -> dict[str, Any]:
    """公众栏目：只列已正式发布并持有回执的报告。"""
    items = []
    for receipt in store.rows(RECEIPT_MODULE):
        if _public_receipt(receipt["回执号"]) is None:
            continue
        items.append({
            "回执号": receipt["回执号"],
            "报告编号": receipt.get("来源报告编号"),
            "报告年份": receipt.get("报告年份"),
            "覆盖物种": receipt.get("覆盖物种"),
            "审阅操作": receipt.get("审阅操作"),
            "发布人": receipt.get("发布人"),
            "发布时间": receipt.get("发布时间"),
            "审阅范围": receipt.get("报告快照"),
            "引用次数": receipt.get("引用次数", 0),
            "状态": "已发布",
        })
    return {"items": items, "total": len(items)}


@router.get("/public/reports/{code}")
def public_report(code: str) -> dict[str, Any]:
    receipt = _public_receipt(code)
    if receipt is None:
        raise HTTPException(
            status_code=404,
            detail="该年度报告尚未正式发布或回执无效，公众页面不展示其内容",
        )
    return {
        "回执号": receipt["回执号"],
        "报告编号": receipt.get("来源报告编号"),
        "报告年份": receipt.get("报告年份"),
        "覆盖物种": receipt.get("覆盖物种"),
        "主要发现": (receipt.get("报告快照") or {}).get("主要发现"),
        "数据总量": (receipt.get("报告快照") or {}).get("数据总量"),
        "保护建议": (receipt.get("报告快照") or {}).get("保护建议"),
        "编制人": (receipt.get("报告快照") or {}).get("编制人"),
        "审阅操作": receipt.get("审阅操作"),
        "发布人": receipt.get("发布人"),
        "发布时间": receipt.get("发布时间"),
        "引用次数": receipt.get("引用次数", 0),
        "状态": "已发布",
    }


@router.post("/public/reports/{code}/citations")
def submit_citation(code: str, payload: CitationPayload) -> dict[str, Any]:
    """宣教编辑提交引用；重复提交同一引用返回同一结果，不重复计数。"""
    if payload.receipt_code.strip() != code:
        return {
            "ok": False,
            "message": f"提交的回执号 {payload.receipt_code} 与路径中的 {code} 不一致",
            "receipt_code": code,
            "citation_count": None,
            "review_no": None,
        }
    receipts = store.rows(RECEIPT_MODULE)
    target = next((row for row in receipts if row.get("回执号") == code), None)
    if target is None and payload.material_id is None and (payload.material_name or "").strip():
        # 引用与发布互斥：发布事务尚未提交时按名称找不到凭据，
        # 返回可重试的冲突，避免编辑误以为资料失效或重复建单。
        return {
            "ok": False,
            "retryable": True,
            "message": "年度报告正在发布，回执尚未生效；请稍后重新提交同一引用",
            "receipt_code": code,
            "citation_count": 0,
            "review_no": None,
        }
    if target is None:
        raise HTTPException(status_code=404, detail=f"年度审阅发布回执 {code} 不存在或已作废")
    public = _public_receipt(code)
    if public is None:
        return {
            "ok": False,
            "message": "年度报告尚未正式发布或回执无效，引用未生效",
            "receipt_code": code,
            "citation_count": target.get("引用次数", 0),
            "review_no": None,
        }
    service = service_for("public_education")
    assert isinstance(service, PublicEducationService)
    material = None
    if payload.material_id is not None:
        material = store.find("public_education", payload.material_id)
        if material is None:
            return {
                "ok": False,
                "message": f"宣教资料 {payload.material_id} 不存在",
                "receipt_code": code,
                "citation_count": target.get("引用次数", 0),
                "review_no": public.get("来源报告编号"),
            }
    else:
        name = (payload.material_name or "").strip()
        if not name:
            return {
                "ok": False,
                "message": "请提供宣教资料编号或资料名称",
                "receipt_code": code,
                "citation_count": target.get("引用次数", 0),
                "review_no": public.get("来源报告编号"),
            }
        material = next(
            (row for row in store.rows("public_education") if row.get("资料名称") == name),
            None,
        )
        if material is not None:
            bound = str(material.get("年度报告回执号") or "").strip()
            if not bound:
                return {
                    "ok": False,
                    "message": (
                        f"宣教资料「{name}」尚未关联年度审阅回执，不能把既有页面当作本次引用；"
                        "请先在资料工作台核对年度与报告编号并挂接回执"
                    ),
                    "receipt_code": code,
                    "citation_count": target.get("引用次数", 0),
                    "review_no": public.get("来源报告编号"),
                    "material_id": material.get("id"),
                }
            if bound != code:
                return {
                    "ok": False,
                    "message": (
                        f"宣教资料「{name}」已挂接回执 {bound}，与提交的 {code} 不一致"
                    ),
                    "receipt_code": code,
                    "citation_count": target.get("引用次数", 0),
                    "review_no": public.get("来源报告编号"),
                    "material_id": material.get("id"),
                }
            if material.get("status") == "已发布" and material.get("引用状态") != CITED:
                return {
                    "ok": False,
                    "message": (
                        f"宣教资料「{name}」引用尚未生效，请在资料工作台重新发布或继续提交引用"
                    ),
                    "receipt_code": code,
                    "citation_count": target.get("引用次数", 0),
                    "review_no": public.get("来源报告编号"),
                    "material_id": material.get("id"),
                }
        else:
            created = service.create_entry({
                "资料名称": name,
                "宣教主题": f"{public.get('报告年份')}年度审阅",
                "目标受众": "公众",
                "年度报告回执号": code,
            })
            material = created[0]
            if material is None:
                return {
                    "ok": False,
                    "message": f"缺少必填字段：{'、'.join(created[1])}",
                    "receipt_code": code,
                    "citation_count": target.get("引用次数", 0),
                    "review_no": public.get("来源报告编号"),
                }
    entry, message = service.run_action(material["id"], "发布资料")
    if entry is None:
        return {
            "ok": False,
            "message": message,
            "receipt_code": code,
            "citation_count": target.get("引用次数", 0),
            "review_no": public.get("来源报告编号"),
        }
    effective = _receipt_by_code(code)
    ok = entry.get("引用状态") == CITED
    return {
        "ok": ok,
        "message": message,
        "receipt_code": code,
        "review_no": entry.get("报告审阅号") or entry.get("报告编号"),
        "citation_state": entry.get("引用状态"),
        "citation_id": entry.get("引用凭据号"),
        "material_id": entry.get("id"),
        "material_status": entry.get("status"),
        "citation_count": (effective or {}).get("引用次数", 0),
        "review_no": public.get("来源报告编号"),
        "published": True,
    }
