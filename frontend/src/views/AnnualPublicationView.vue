<template>
  <section class="page" data-view="annual-publication">
    <header class="page-head">
      <div>
        <h2>年度审阅发布</h2>
        <p class="page-desc">
          报告按提交、审核、发布顺序流转；发布时同时写入报告状态与年度审阅发布回执。
          回执是公众宣教唯一可引用的凭据，审阅范围以回执快照为准。
        </p>
      </div>
      <div class="page-actions">
        <RouterLink class="btn" data-testid="back-annual" to="/annual_summary">返回年度列表</RouterLink>
        <RouterLink class="btn" data-testid="open-public" to="/public-reports">公众年度页面</RouterLink>
      </div>
    </header>

    <p v-if="notices.length" class="notice-list">
      <span
        v-for="(notice, index) in notices"
        :key="index"
        :class="['notice', `notice-${notice.kind}`]"
        role="status"
      >{{ notice.text }}</span>
    </p>

    <div class="stat-row">
      <article v-for="stat in stats" :key="stat.label" class="stat-card">
        <span class="stat-label">{{ stat.label }}</span>
        <strong class="stat-value">{{ stat.value }}</strong>
      </article>
    </div>

    <div class="publication-layout">
      <section class="panel">
        <h3>年度报告</h3>
        <div class="table-scroll"><table class="data-table">
          <thead>
            <tr>
              <th>报告编号</th><th>年份</th><th>覆盖物种</th><th>编制人</th>
              <th>当前状态</th><th>发布状态</th><th>发布回执号</th><th>下一步</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="report in reports" :key="report.id" :data-testid="`report-${report.id}`">
              <td>{{ report['报告编号'] || '—' }}</td>
              <td>{{ report['报告年份'] }}</td>
              <td>{{ report['覆盖物种'] }}</td>
              <td>{{ report['编制人'] || '—' }}</td>
              <td data-testid="report-status">{{ report.status }}</td>
              <td>
                <span :class="['badge', `badge-${publicationClass(report)}`]" data-testid="report-publication">
                  {{ report['发布状态'] }}
                </span>
                <small v-if="report['历史发布']" class="muted">（历史发布，按原报告查阅）</small>
              </td>
              <td data-testid="report-receipt">{{ report['发布回执号'] || '—' }}</td>
              <td>
                <button
                  v-if="nextAction(report)"
                  class="link"
                  type="button"
                  :data-testid="`report-${report.id}-next`"
                  @click="advance(report)"
                >{{ nextAction(report) }}</button>
                <span v-else class="muted">—</span>
              </td>
            </tr>
          </tbody>
        </table></div>
      </section>

      <section v-if="selected" class="panel" data-testid="report-detail">
        <h3>报告详情</h3>
        <dl class="detail-grid">
          <dt>报告编号</dt><dd data-testid="detail-number">{{ selected['报告编号'] }}</dd>
          <dt>报告年份</dt><dd>{{ selected['报告年份'] }}</dd>
          <dt>覆盖物种</dt><dd>{{ selected['覆盖物种'] }}</dd>
          <dt>当前状态</dt><dd>{{ selected.status }}</dd>
          <dt>发布状态</dt><dd>{{ selected['发布状态'] }}</dd>
          <dt>发布回执号</dt><dd>{{ selected['发布回执号'] || '—' }}</dd>
          <dt>发布时间</dt><dd>{{ selected['发布时间'] || '—' }}</dd>
          <dt>可引用</dt><dd>{{ selected['可引用'] ? '是' : '否' }}</dd>
        </dl>
        <p class="notice notice-info" data-testid="report-checksum">
          核对：{{ selected.status === '已发布' && selected['可引用']
            ? `状态、回执与对外内容一致（引用 ${selected['引用次数'] ?? 0} 次）`
            : '尚未形成可引用的发布回执，公众页面不展示该报告' }}
        </p>
        <h4>审阅后内容</h4>
        <pre class="snapshot" data-testid="report-snapshot">{{ snapshotText }}</pre>
        <p v-if="selected['审阅范围']" class="muted">
          公众可见内容取回执快照，审阅后另行登记的待核发现留在内部，不会混入。
        </p>
      </section>
    </div>

    <section class="panel">
      <h3>年度审阅发布回执与宣教引用</h3>
      <p class="muted">
        宣教编辑在资料工作台核对年度与报告编号后提交引用；回执上的引用次数是实际生效的引用数。
      </p>
      <div class="table-scroll"><table class="data-table">
        <thead>
          <tr>
            <th>回执号</th><th>报告编号</th><th>年份</th><th>覆盖物种</th>
            <th>审阅操作</th><th>实际引用数</th><th>对外可见</th><th>宣教引用提交</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="receipt in receipts" :key="receipt.回执号" :data-testid="`receipt-${receipt.回执号}`">
            <td>{{ receipt['回执号'] }}</td>
            <td>{{ receipt['来源报告编号'] }}</td>
            <td>{{ receipt['报告年份'] }}</td>
            <td>{{ receipt['覆盖物种'] }}</td>
            <td>{{ receipt['审阅操作'] }}</td>
            <td data-testid="receipt-count">{{ receipt['引用次数'] }}</td>
            <td>{{ receipt['对外可见'] ? '是' : '否' }}</td>
            <td>
              <form class="cite-form" @submit.prevent="cite(receipt)">
                <input
                  v-model="citeNames[receipt.回执号]"
                  :data-testid="`cite-name-${receipt.回执号}`"
                  placeholder="宣教资料名称"
                />
                <button class="btn" type="submit" :data-testid="`cite-submit-${receipt.回执号}`">提交引用</button>
              </form>
            </td>
          </tr>
          <tr v-if="!receipts.length">
            <td colspan="8" class="empty-state">暂无年度审阅发布回执，审核通过并发布后才可引用。</td>
          </tr>
        </tbody>
      </table></div>
    </section>

    <section class="panel" data-testid="material-recovery">
      <h3>宣教资料工作台</h3>
      <p class="muted">
        编辑核对年度与报告编号后，把待发布资料挂到回执再发布；引用在途的资料可在这里继续提交，
        已发布的历史资料不会追挂新回执。
      </p>
      <div class="table-scroll"><table class="data-table">
        <thead>
          <tr>
            <th>资料名称</th><th>资料状态</th><th>年度报告回执号</th><th>报告编号</th>
            <th>引用状态</th><th>实际引用数</th><th>核对与补交</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="material in materials" :key="material.id" :data-testid="`material-${material.id}`">
            <td>{{ material['资料名称'] }}</td>
            <td>{{ material.status }}</td>
            <td>{{ material['年度报告回执号'] || '—' }}</td>
            <td>{{ material['报告编号'] || '—' }}</td>
            <td :data-testid="`material-${material.id}-state`">{{ material['引用状态'] }}</td>
            <td>{{ material['引用次数'] ?? 0 }}</td>
            <td>
              <form
                v-if="String(material.status) !== '已发布'"
                class="cite-form"
                @submit.prevent="attachAndPublish(material)"
              >
                <input
                  v-model="attachCodes[String(material.id)]"
                  :data-testid="`material-${material.id}-receipt`"
                  placeholder="回执号"
                />
                <button class="btn" type="submit" :data-testid="`material-${material.id}-attach`">
                  挂接并发布
                </button>
              </form>
              <span v-else-if="String(material['引用状态']) === '引用中'" class="muted">
                <button
                  class="link"
                  type="button"
                  :data-testid="`material-${material.id}-resume`"
                  @click="resumeCitation(material)"
                >继续提交引用</button>
              </span>
              <span v-else class="muted">—</span>
            </td>
          </tr>
        </tbody>
      </table></div>
    </section>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import { listEntries, runAction } from '@/api/backend-service'
import {
  attachReceipt,
  listReceipts,
  submitCitation,
  type ReviewReceipt,
} from '@/api/publication'
import type { EntryRow, Notice } from '@/data/types'

const reports = ref<EntryRow[]>([])
const materials = ref<EntryRow[]>([])
const receipts = ref<ReviewReceipt[]>([])
const notifications = ref<Notice[]>([])
const selectedId = ref<number | null>(null)
const citeNames = ref<Record<string, string>>({})
const attachCodes = ref<Record<string, string>>({})

const nextSteps: Record<string, string> = {
  '编制中': '提交报告',
  '已提交': '审核通过',
  '已审核': '发布报告',
}

const selected = computed(() =>
  reports.value.find((row) => Number(row.id) === selectedId.value) ?? null,
)
const snapshotText = computed(() =>
  selected.value?.['审阅范围']
    ? JSON.stringify(selected.value['审阅范围'], null, 2)
    : '尚无审阅快照，发布后生成。',
)
const stats = computed(() => [
  { label: '报告总数', value: reports.value.length },
  { label: '已发布报告', value: reports.value.filter((row) => row.status === '已发布').length },
  { label: '可引用回执', value: receipts.value.filter((row) => row['对外可见']).length },
  { label: '实际引用数', value: receipts.value.reduce((sum, row) => sum + Number(row['引用次数'] || 0), 0) },
])
const notices = computed(() => notifications.value)

function nextAction(report: EntryRow): string | null {
  return nextSteps[String(report.status)] ?? null
}

function publicationClass(report: EntryRow): string {
  if (report['发布状态'] === '已发布') return 'done'
  if (report['发布状态'] === '历史发布') return 'legacy'
  if (report['发布状态'] === '待补发回执') return 'warn'
  return 'idle'
}

function notify(kind: Notice['kind'], text: string) {
  notifications.value = [...notifications.value.slice(-2), { kind, text }]
}

async function reload() {
  try {
    const [reportPage, materialPage, receiptRows] = await Promise.all([
      listEntries('annual_summary'),
      listEntries('public_education'),
      listReceipts(),
    ])
    reports.value = reportPage.items
    materials.value = materialPage.items
    receipts.value = receiptRows
    if (selectedId.value === null && reports.value.length) {
      selectedId.value = Number(reports.value[0].id)
    }
  } catch (error) {
    notify('error', error instanceof Error ? error.message : '业务列表读取失败')
  }
}

async function attachAndPublish(material: EntryRow) {
  const code = (attachCodes.value[String(material.id)] || material['年度报告回执号'] || '').toString().trim()
  if (!code) {
    notify('error', '请先填写要核对的年度审阅发布回执号')
    return
  }
  try {
    const attached = await attachReceipt(Number(material.id), code)
    if (!attached) {
      notify('error', '挂接请求未送达，可稍后重试')
      return
    }
    if (!attached.ok) {
      notify('error', attached.message)
      return
    }
    const published = await runAction('public_education', Number(material.id), '发布资料')
    notify(published.ok ? 'ok' : 'error', published.message)
    await reload()
  } catch (error) {
    notify('error', error instanceof Error ? error.message : '挂接或发布失败')
  }
}

async function resumeCitation(material: EntryRow) {
  const code = String(material['年度报告回执号'] || '').trim()
  if (!code) {
    notify('error', '资料缺少回执号，无法继续提交引用')
    return
  }
  try {
    const result = await submitCitation(code, { material_id: Number(material.id) })
    if (!result) {
      notify('error', '引用提交未送达，可稍后重试')
      return
    }
    notify(
      result.ok ? 'ok' : 'error',
      result.ok
        ? `${result.message}；报告审阅号 ${result.review_no}，实际引用 ${result.citation_count} 次`
        : result.message,
    )
    await reload()
  } catch (error) {
    notify('error', error instanceof Error ? error.message : '引用提交失败')
  }
}

async function advance(report: EntryRow) {
  const action = nextAction(report)
  if (!action) return
  selectedId.value = Number(report.id)
  try {
    const result = await runAction('annual_summary', Number(report.id), action)
    if (!result.ok) {
      notify('error', result.message)
    } else {
      notify('ok', result.message)
    }
    await reload()
  } catch (error) {
    notify('error', error instanceof Error ? error.message : '操作失败')
  }
}

async function cite(receipt: ReviewReceipt) {
  const code = receipt['回执号']
  const name = (citeNames.value[code] || '').trim()
  if (!name) {
    notify('error', '请填写宣教资料名称')
    return
  }
  try {
    const result = await submitCitation(code, { material_name: name })
    if (!result) {
      notify('error', '引用提交未送达，可稍后重试')
      return
    }
    if (!result.ok) {
      notify(result.retryable ? 'info' : 'error', result.message)
    } else {
      notify('ok', `${result.message}；报告审阅号 ${result.review_no}，实际引用 ${result.citation_count} 次`)
    }
    await reload()
  } catch (error) {
    notify('error', error instanceof Error ? error.message : '引用提交失败')
  }
}

onMounted(reload)
</script>
