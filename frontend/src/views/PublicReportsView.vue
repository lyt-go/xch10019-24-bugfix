<template>
  <section class="page" data-view="public-reports">
    <header class="page-head">
      <div>
        <h2>公众年度报告</h2>
        <p class="page-desc">
          仅展示已正式发布并持有年度审阅发布回执的报告。尚未正式发布的年度稿不会出现在这里，
          历史已发布但没有新回执的页面仍按原报告查阅并标明历史发布。
        </p>
      </div>
      <div class="page-actions">
        <RouterLink class="btn" data-testid="back-publication" to="/annual_summary/publication">年度审阅发布</RouterLink>
        <button class="btn" data-testid="public-refresh" type="button" @click="reload">刷新</button>
      </div>
    </header>

    <p v-if="state === 'loading'" role="status">正在读取公众年度报告…</p>
    <p v-else-if="state === 'error'" role="alert">公众报告暂时无法读取。</p>

    <p v-if="message" class="notice notice-info" data-testid="public-message">{{ message }}</p>

    <div v-if="state === 'ready'" class="publication-layout">
      <section class="panel">
        <h3>可查阅的年度报告</h3>
        <ul class="report-list">
          <li v-for="report in reports" :key="report['回执号']" class="report-item">
            <button
              class="link report-link"
              type="button"
              :data-testid="`public-report-${report['回执号']}`"
              @click="open(report['回执号'])"
            >
              {{ report['报告年份'] }} 年 · {{ report['覆盖物种'] }}（{{ report['报告编号'] }}）
            </button>
            <span class="badge badge-done">已发布</span>
            <small class="muted">引用 {{ report['引用次数'] }} 次</small>
          </li>
          <li v-if="!reports.length" class="empty-state">
            暂无已正式发布的年度报告。
          </li>
        </ul>

        <h3>历史发布</h3>
        <ul class="report-list">
          <li v-for="report in legacyReports" :key="report.id" class="report-item">
            <RouterLink
              class="report-link"
              :data-testid="`legacy-report-${report.id}`"
              :to="`/annual_summary`"
            >
              {{ report['报告年份'] }} 年 · {{ report['覆盖物种'] }}（{{ report['报告编号'] }}）
            </RouterLink>
            <span class="badge badge-legacy" data-testid="legacy-badge">历史发布</span>
            <small class="muted">无新审阅回执，按原报告查阅</small>
          </li>
          <li v-if="!legacyReports.length" class="empty-state">暂无历史发布的年度报告。</li>
        </ul>
      </section>

      <section v-if="report" class="panel public-report" data-testid="public-report-detail">
        <h3>{{ report['报告年份'] }} 年度 · {{ report['覆盖物种'] }}</h3>
        <dl class="detail-grid">
          <dt>报告编号</dt><dd data-testid="public-number">{{ report['报告编号'] }}</dd>
          <dt>审阅回执号</dt><dd data-testid="public-receipt">{{ report['回执号'] }}</dd>
          <dt>审阅操作</dt><dd>{{ report['审阅操作'] }}</dd>
          <dt>编制人</dt><dd>{{ report['编制人'] }}</dd>
          <dt>发布人</dt><dd>{{ report['发布人'] }}</dd>
          <dt>发布时间</dt><dd>{{ report['发布时间'] }}</dd>
          <dt>实际引用数</dt><dd data-testid="public-citations">{{ report['引用次数'] }}</dd>
        </dl>
        <article class="findings">
          <h4>主要发现</h4>
          <p data-testid="public-findings">{{ report['主要发现'] }}</p>
          <h4>数据总量</h4>
          <p>{{ report['数据总量'] }}</p>
          <h4>保护建议</h4>
          <p>{{ report['保护建议'] }}</p>
        </article>
      </section>
    </div>
  </section>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'

import { listEntries } from '@/api/backend-service'
import { getPublicReport, listPublicReports, type PublicReport } from '@/api/publication'
import type { EntryRow } from '@/data/types'

const reports = ref<PublicReport[]>([])
const legacyReports = ref<EntryRow[]>([])
const report = ref<PublicReport | null>(null)
const state = ref<'loading' | 'ready' | 'error'>('loading')
const message = ref('')

async function open(code: string) {
  report.value = await getPublicReport(code)
  message.value = report.value ? '' : '该回执没有对应的已发布报告'
}

async function reload() {
  state.value = 'loading'
  message.value = ''
  try {
    const [published, annual] = await Promise.all([
      listPublicReports(),
      listEntries('annual_summary'),
    ])
    reports.value = published
    legacyReports.value = annual.items.filter((row) => row['历史发布'])
    if (!report.value && reports.value.length) {
      report.value = reports.value[0]
    }
    state.value = 'ready'
  } catch {
    state.value = 'error'
  }
}

onMounted(reload)
</script>
