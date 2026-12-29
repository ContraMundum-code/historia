<template>
  <div class="qa-page">
    <h2>图谱智能问答</h2>
    <p class="hint">
      用自然语言提问，系统从人物关系知识图谱中取证并生成可溯源的答案。
      <el-tag size="small" :type="llmConfigured ? 'success' : 'info'">
        {{ llmConfigured ? '大模型引擎已接入' : '本地规则引擎（未配置大模型）' }}
      </el-tag>
    </p>

    <div class="ask-row">
      <el-input
        v-model="question"
        placeholder="例如：刘禹锡和白居易是什么关系？"
        clearable
        @keyup.enter="submit"
      />
      <el-button type="primary" :loading="loading" @click="submit">提问</el-button>
    </div>

    <div class="examples">
      <span>试试：</span>
      <el-link
        v-for="ex in examples"
        :key="ex"
        type="primary"
        :underline="false"
        class="example"
        @click="ask(ex)"
      >{{ ex }}</el-link>
    </div>

    <el-alert v-if="error" :title="error" type="error" show-icon class="error" />

    <div v-if="result" class="result">
      <el-card shadow="never">
        <template #header>
          <div class="card-header">
            <span>回答</span>
            <el-tag size="small">{{ intentLabel[result.intent] || result.intent }}</el-tag>
          </div>
        </template>
        <p class="answer">{{ result.answer }}</p>
      </el-card>

      <el-card shadow="never" class="evidence-card">
        <template #header>证据（可回溯到原文与出处）</template>
        <template v-if="evidenceList.length">
          <div v-for="(ev, i) in evidenceList" :key="i" class="evidence-item">
            <div class="evidence-title">{{ ev.title }}</div>
            <div class="evidence-body">{{ ev.body }}</div>
          </div>
        </template>
        <el-empty v-else description="没有检索到相关证据" :image-size="60" />
      </el-card>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { askQuestion, qaHealth } from '../api/qa'

const question = ref('')
const loading = ref(false)
const error = ref('')
const result = ref(null)
const llmConfigured = ref(false)

const examples = [
  '刘禹锡和白居易是什么关系？',
  '白居易是谁？',
  '刘禹锡参与了哪些事件？'
]

const intentLabel = {
  relation: '人物关系',
  person: '人物档案',
  events: '历史事件'
}

const evidenceList = computed(() => {
  if (!result.value) return []
  const ev = result.value.evidence || {}
  if (ev.relations) {
    return ev.relations.map(r => ({
      title: `${r.source_name} → ${r.target_name}：${r.relation_type}` +
        (r.document_title ? `（${r.document_title}）` : ''),
      body: r.evidence_text || ''
    }))
  }
  if (ev.events) {
    return ev.events.map(e => ({
      title: `${e.year ?? '年份不详'} ${e.event_name}（角色：${e.role}）`,
      body: e.source_citation || ''
    }))
  }
  if (ev.persons) {
    return ev.persons.map(p => ({
      title: `${p.name}（${p.dynasty || '朝代不详'}）`,
      body: [p.biography, p.aliases?.length ? `别名：${p.aliases.join('、')}` : '']
        .filter(Boolean).join(' ')
    }))
  }
  return []
})

async function ask(q) {
  question.value = q
  error.value = ''
  loading.value = true
  result.value = null
  try {
    const { data } = await askQuestion(q)
    result.value = data
  } catch (e) {
    error.value = e.response?.data?.error || '问答服务不可用，请确认后端已启动'
  } finally {
    loading.value = false
  }
}

function submit() {
  const q = question.value.trim()
  if (q) ask(q)
}

onMounted(async () => {
  try {
    const { data } = await qaHealth()
    llmConfigured.value = !!data.llm_configured
  } catch {
    llmConfigured.value = false
  }
})
</script>

<style scoped>
.qa-page { max-width: 860px; margin: 0 auto; padding: 24px; }
.hint { color: #666; }
.ask-row { display: flex; gap: 12px; margin-top: 16px; }
.examples { margin-top: 12px; color: #999; font-size: 13px; }
.example { margin-right: 12px; }
.error { margin-top: 16px; }
.result { margin-top: 20px; }
.evidence-card { margin-top: 16px; }
.card-header { display: flex; justify-content: space-between; align-items: center; }
.answer { white-space: pre-wrap; line-height: 1.8; margin: 0; }
.evidence-item { padding: 8px 0; border-bottom: 1px dashed #eee; }
.evidence-item:last-child { border-bottom: none; }
.evidence-title { font-weight: 600; }
.evidence-body { color: #666; font-size: 13px; margin-top: 4px; }
</style>
