<script setup>
import {ref,computed,onMounted,onBeforeUnmount} from 'vue'
import {askQuestion,qaHealth} from '../api/qa.js'
const question=ref(''),loading=ref(false),error=ref(''),result=ref(null),llmConfigured=ref(false)
const examples=['刘禹锡和白居易是什么关系？','白居易是谁？','刘禹锡参与了哪些事件？']
const intentLabel={relation:'人物关系',person:'人物档案',events:'历史事件'}
let askController
const evidenceRows=computed(()=>{
  if(!result.value)return[]
  const ev=result.value.evidence||{}
  if(ev.relations)return ev.relations.map(r=>({title:`${r.source_name} → ${r.target_name}：${r.relation_type}${r.document_title?`（${r.document_title}）`:''}`,body:r.evidence_text||''}))
  if(ev.events)return ev.events.map(e=>({title:`${e.year??'年份不详'} ${e.event_name}（角色：${e.role}）`,body:e.source_citation||''}))
  if(ev.persons)return ev.persons.map(p=>({title:`${p.name}（${p.dynasty||'朝代不详'}）`,body:[p.biography,p.aliases?.length?`别名：${p.aliases.join('、')}`:''].filter(Boolean).join(' ')}))
  return[]
})
async function ask(q){
  question.value=q;error.value='';askController?.abort()
  const c=new AbortController();askController=c;loading.value=true;result.value=null
  try{result.value=await askQuestion(q)}
  catch(e){if(!c.signal.aborted)error.value=e.message}
  finally{if(!c.signal.aborted)loading.value=false}
}
function submit(){const q=question.value.trim();if(q)ask(q)}
onMounted(async()=>{try{llmConfigured.value=!!(await qaHealth()).llm_configured}catch{llmConfigured.value=false}})
onBeforeUnmount(()=>askController?.abort())
</script>
<template>
 <section>
  <h1>图谱智能问答</h1>
  <p>用自然语言直接向知识图谱提问，答案只依据图谱中的结构化证据生成，可回溯到原文与出处。</p>
  <article>
   <p>当前引擎：<strong>{{llmConfigured?'大模型（理解与表达）':'本地规则引擎'}}</strong>。大模型只负责理解问题与组织语言，事实全部来自知识图谱；未配置大模型时自动回退到本地规则。</p>
   <form @submit.prevent="submit"><label>问题<input v-model="question" maxlength="500" placeholder="例如：刘禹锡和白居易是什么关系？"></label><button class="primary" type="submit" :disabled="loading||!question.trim()">{{loading?'正在回答…':'提问'}}</button></form>
   <p class="examples">试试：
    <button v-for="ex in examples" :key="ex" type="button" @click="ask(ex)">{{ex}}</button>
   </p>
   <p v-if="error" role="alert">{{error}}</p>
  </article>
  <article v-if="result">
   <h3>回答<span v-if="result.intent" class="intent-tag">{{intentLabel[result.intent]||result.intent}}</span></h3>
   <p class="answer">{{result.answer}}</p>
   <h4>证据（可回溯到原文与出处）</h4>
   <div v-for="(ev,i) in evidenceRows" :key="i" class="evidence-row"><strong>{{ev.title}}</strong><p>{{ev.body||'未提供原文证据'}}</p></div>
   <p v-if="!evidenceRows.length">没有检索到相关证据。</p>
  </article>
 </section>
</template>
<style scoped>form{display:flex;gap:10px;flex-wrap:wrap;align-items:end}form label{flex:1;min-width:260px}form input{width:100%;max-width:none}.examples button{margin:4px 8px 4px 0;font-size:13px}.intent-tag{margin-left:12px;font-size:13px;border:1px solid #999;padding:2px 8px;border-radius:3px}.answer{white-space:pre-wrap;line-height:1.9}.evidence-row{border:1px solid #ddd;padding:12px;margin:10px 0}.evidence-row p{margin:6px 0 0;color:#555}</style>
