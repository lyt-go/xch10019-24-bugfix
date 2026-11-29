/** 年度审阅发布、《年度公示》公众页与宣教引用的读取封装。 */
import { request } from './client'
import type { ActionResult } from '@/data/types'

export type ReviewReceipt = {
  回执号: string
  来源报告ID: number
  来源报告编号: string
  报告年份: string
  覆盖物种: string
  审阅操作: string
  发布人: string
  发布时间: string
  引用次数: number
  引用状态: string
  [field: string]: string | number | boolean
}

export type PublicReport = {
  回执号: string
  报告编号: string
  报告年份: string
  覆盖物种: string
  主要发现: string
  数据总量: string
  保护建议: string
  编制人: string
  审阅操作: string
  发布人: string
  发布时间: string
  引用次数: number
  状态: string
  [field: string]: string | number
}

export type CitationResult = {
  ok: boolean
  message: string
  receipt_code: string
  retryable?: boolean
  citation_state?: string
  citation_id?: string
  citation_count?: number | null
  review_no?: string | null
  material_id?: number
  material_status?: string
  published?: boolean
}

type Page<T> = { items: T[]; total: number }

async function readJson<T>(path: string, init?: RequestInit, fallback?: string): Promise<T | null> {
  try {
    const response = await request(path, init)
    if (!response.ok) {
      if (fallback) return { detail: fallback } as unknown as T
      return null
    }
    return (await response.json()) as T
  } catch {
    return null
  }
}

export async function listReceipts(): Promise<ReviewReceipt[]> {
  const payload = await readJson<Page<ReviewReceipt>>('/api/annual_review_receipt?size=200')
  return payload?.items ?? []
}

export async function listPublicReports(): Promise<PublicReport[]> {
  const payload = await readJson<Page<PublicReport>>('/api/public/reports')
  return payload?.items ?? []
}

export async function getPublicReport(code: string): Promise<PublicReport | null> {
  return await readJson<PublicReport>(`/api/public/reports/${encodeURIComponent(code)}`)
}

export async function getReceipt(code: string): Promise<ReviewReceipt | null> {
  return await readJson<ReviewReceipt>(`/api/annual-review-receipts/${encodeURIComponent(code)}`)
}

export async function attachReceipt(
  materialId: number,
  code: string,
): Promise<ActionResult | null> {
  return await readJson<ActionResult>(`/api/public_education/${materialId}/receipt`, {
    method: 'POST',
    body: JSON.stringify({ receipt_code: code, material_id: materialId }),
  })
}

export async function submitCitation(
  code: string,
  values: { material_id?: number; material_name?: string },
): Promise<CitationResult | null> {
  return await readJson<CitationResult>(
    `/api/public/reports/${encodeURIComponent(code)}/citations`,
    {
      method: 'POST',
      body: JSON.stringify({ receipt_code: code, ...values }),
    },
  )
}
