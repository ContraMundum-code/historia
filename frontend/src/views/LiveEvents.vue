<script setup>
import {ref,onMounted,onBeforeUnmount,nextTick} from 'vue'
import {getEvents,getEvent} from '../api/event.js'
import {getDynasties} from '../api/person.js'
import LivePersonPreview from './LivePersonPreview.vue'
const props=defineProps({canReturn:Boolean})
const emit=defineEmits(['return-person'])
const localOrigin=ref(null)
async function returnLocalPerson(){const origin=localOrigin.value;if(!origin)return;person.value=origin.id;personHistory.value=origin.history;pendingPosition=origin.y;localOrigin.value=null}
function openPersonEvent(id){localOrigin.value={id:person.value,history:[...personHistory.value],y:window.scrollY};openEvent(id)}
const detailPanel=ref(null)
const q=ref(''),dynasty=ref(''),type=ref(''),from=ref(''),to=ref(''),page=ref(1),size=ref(20),total=ref(0),items=ref([]),dynasties=ref([]),detail=ref(null),error=ref(''),detailError=ref(''),loading=ref(false),detailLoading=ref(false),person=ref(null),personHistory=ref([]),mode=ref('时间线')
let listController,detailController,optionController
async function load(){listController?.abort();const c=new AbortController();listController=c;loading.value=true;error.value='';try{const r=await getEvents({q:q.value.trim(),dynasty_id:dynasty.value,event_type:type.value.trim(),year_from:from.value,year_to:to.value,page:page.value,per_page:size.value},{signal:c.signal});if(!c.signal.aborted){items.value=r.items;total.value=r.total}}catch(e){if(!c.signal.aborted)error.value=e.message}finally{if(!c.signal.aborted)loading.value=false}}
function search(){if(from.value!==''&&to.value!==''&&Number(from.value)>Number(to.value)){error.value='开始年份不能大于结束年份';return}page.value=1;load()}
function reset(){q.value='';dynasty.value='';type.value='';from.value='';to.value='';search()}
async function locateEvent(id,signal){
 if(!items.value.some(e=>e.event_id===id)){
  let offset=0,found=-1
  while(!signal.aborted){
   const r=await getEvents({page:Math.floor(offset/100)+1,per_page:100},{signal})
   const index=r.items.findIndex(e=>e.event_id===id)
   if(index>=0){found=offset+index;break}
   offset+=r.items.length
   if(!r.items.length||offset>=r.total)break
  }
  if(signal.aborted||found<0)return
  q.value='';dynasty.value='';type.value='';from.value='';to.value=''
  page.value=Math.floor(found/size.value)+1
  await load()
 }
 if(signal.aborted)return
 await nextTick()
 if(!window.matchMedia('(max-width:750px)').matches){
  const target=document.querySelector('.events-module [data-event-id="'+id+'"]')
  target?.scrollIntoView({block:'center',behavior:'instant'})
 }else detailPanel.value?.scrollIntoView({block:'start',behavior:'instant'})
}
async function openEvent(id){person.value=null;await nextTick();if(detailPanel.value){detailPanel.value.scrollTop=0;if(window.matchMedia('(max-width:750px)').matches)detailPanel.value.scrollIntoView({block:'start',behavior:'smooth'})}personHistory.value=[];detailController?.abort();const c=new AbortController();detailController=c;detail.value=null;detailError.value='';detailLoading.value=true;try{const r=await getEvent(id,{signal:c.signal});if(!c.signal.aborted){detail.value=r;await locateEvent(id,c.signal)}}catch(e){if(!c.signal.aborted)detailError.value=e.message}finally{if(!c.signal.aborted){detailLoading.value=false;await nextTick();if(window.matchMedia('(max-width:750px)').matches)detailPanel.value?.scrollIntoView({block:'start',behavior:'instant'})}}}
const positions=new Map()
let pendingPosition=null
function openPerson(id){positions.set(person.value,window.scrollY);if(person.value)personHistory.value.push(person.value);person.value=id;window.scrollTo(0,0)}
async function restorePosition(){if(pendingPosition==null)return;await nextTick();window.scrollTo({top:pendingPosition,left:0,behavior:'instant'});pendingPosition=null}
async function backPerson(){person.value=personHistory.value.pop()||null;pendingPosition=positions.get(person.value)||0;if(!person.value)await restorePosition()}
onMounted(async()=>{load();optionController=new AbortController();try{dynasties.value=await getDynasties({signal:optionController.signal})}catch(e){if(!optionController.signal.aborted)error.value='朝代选项加载失败：'+e.message}})
onBeforeUnmount(()=>{listController?.abort();detailController?.abort();optionController?.abort()})
defineExpose({openEvent})
const value=v=>v==null||v===''?'未记载':v
</script>
<template><div class="events-module"><LivePersonPreview v-if="person" :person-id="person" :back-label="personHistory.length?'返回上一人物':'返回事件详情'" @ready="restorePosition" @back="backPerson" @person="openPerson" @event="openPersonEvent"/><section v-else><button v-if="localOrigin" @click="returnLocalPerson">返回人物画像</button><button v-else-if="props.canReturn" @click="emit('return-person')">返回人物画像</button><h1>历史事件分析</h1><form class="event-filters" @submit.prevent="search"><label>事件名称<input v-model="q" placeholder="事件名称关键词"></label><label>朝代<select v-model="dynasty"><option value="">全部</option><option v-for="d in dynasties" :value="d.dynasty_id">{{d.dynasty_name}}</option></select></label><label>事件类型<input v-model="type" placeholder="输入类型，如政治" list="event-types"><datalist id="event-types"><option>政治</option><option>军事</option></datalist></label><label>开始年份<input type="number" v-model="from"></label><label>结束年份<input type="number" v-model="to"></label><button type="submit" class="primary">搜索事件</button><button type="button" @click="reset">重置</button></form><div class="event-columns"><article><h3>事件浏览 · 共 {{total}} 条</h3><div class="tabs"><button v-for="m in ['时间线','列表']" :class="{active:mode===m}" @click="mode=m">{{m}}</button></div><p v-if="loading">正在加载事件…</p><div v-else-if="error" role="alert"><p>{{error}}</p><button @click="load">重试</button></div><template v-else><ol v-if="mode==='时间线'" class="event-timeline"><li v-for="e in items" :key="e.event_id" :data-event-id="e.event_id" :class="{'selected-event':detail?.event_id===e.event_id}"><strong>{{value(e.year)}} 年</strong><p><button @click="openEvent(e.event_id)">{{e.event_name}}</button></p><small>{{value(e.event_type)}} · {{value(e.location)}}</small></li></ol><div v-else class="event-table"><table><thead><tr><th>年份</th><th>事件</th><th>类型</th></tr></thead><tbody><tr v-for="e in items" :key="e.event_id" :data-event-id="e.event_id" :class="{'selected-event':detail?.event_id===e.event_id}"><td>{{value(e.year)}}</td><td><button @click="openEvent(e.event_id)">{{e.event_name}}</button></td><td>{{value(e.event_type)}}</td></tr></tbody></table></div><p v-if="!items.length">没有符合条件的事件，请调整筛选。</p><div class="event-pages"><button :disabled="page<=1" @click="page--;load()">上一页</button><span>第 {{page}} / {{Math.max(1,Math.ceil(total/size))}} 页</span><button :disabled="page*size>=total" @click="page++;load()">下一页</button><label>每页<select v-model.number="size" @change="page=1;load()"><option :value="10">10</option><option :value="20">20</option><option :value="50">50</option></select></label></div></template></article><article ref="detailPanel" class="event-detail-panel" aria-label="事件详情"><h3>事件详情</h3><p v-if="detailLoading">正在加载详情…</p><p v-else-if="detailError" role="alert">{{detailError}}</p><template v-else-if="detail"><h2>{{detail.event_name}}</h2><p>年份：{{value(detail.year)}}　原始纪年：{{value(detail.year_raw)}}</p><p>类型：{{value(detail.event_type)}}　地点：{{value(detail.location)}}</p><h4>事件描述</h4><p>{{value(detail.description)}}</p><h4>参与人物及角色</h4><p v-for="(p,i) in detail.participants" :key="i"><button @click="openPerson(p.person_id)">{{p.name||p.person_id}}</button>　{{value(p.role)}}</p><p v-if="!detail.participants.length">暂无参与人物记录</p><h4>原文证据</h4><blockquote>{{value(detail.source_quote)}}</blockquote><h4>出处</h4><p>{{value(detail.source_citation)}}</p></template><p v-else>点击事件查看详情。</p></article></div></section></div></template>
<style scoped>.event-filters,.event-pages{display:flex;gap:12px;flex-wrap:wrap;align-items:end}.event-filters{background:white;padding:20px;border:1px solid #ddd}.event-columns{display:grid;grid-template-columns:1fr 1fr;gap:18px}.event-columns>article{min-width:0}.event-timeline{border-left:2px solid #aaa;padding-left:25px;margin-left:10px;list-style:none}.event-timeline li{padding:12px 0}.event-pages{margin-top:20px}.event-table{overflow:auto}.event-note{font-size:14px;color:#666}blockquote{margin:0;padding:16px;background:#f5f5f5;white-space:pre-wrap;overflow-wrap:anywhere}@media(max-width:750px){.event-columns{grid-template-columns:1fr}}.event-columns{align-items:start}.event-detail-panel{position:sticky;top:16px;max-height:calc(100dvh - 80px);overflow-y:auto;scrollbar-color:#ad9470 #eee4d2;overflow-wrap:anywhere;scroll-margin-top:16px}.event-detail-panel h2{line-height:1.5}@media(max-width:750px){.event-detail-panel{position:static;max-height:none;overflow:visible}}
.selected-event{background:#eadeca;border-left:3px solid #995443;padding-left:12px!important;scroll-margin-top:30px}.selected-event button{color:#8c4033;border-color:#ab8763}
</style>
