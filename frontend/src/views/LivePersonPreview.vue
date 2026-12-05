<script setup>
import { ref, watch, onBeforeUnmount } from 'vue'
import { getPerson } from '../api/person.js'
import PersonNetwork from '../components/PersonNetwork.vue'
const activeTab=ref('画像')

const props=defineProps({personId:Number,backLabel:{type:String,default:'返回数据总览'}})
const emit=defineEmits(['back','person','event','ready'])
const person=ref(null), error=ref(''), loading=ref(false)
let controller
async function load(){
 controller?.abort(); const current=new AbortController();controller=current
 person.value=null;error.value='';loading.value=true
 try{const result=await getPerson(props.personId,{signal:current.signal});if(!current.signal.aborted)person.value=result}
 catch(e){if(!current.signal.aborted)error.value=e.message}
 finally{if(!current.signal.aborted){loading.value=false;emit('ready')}}
}
watch(()=>props.personId,load,{immediate:true})
onBeforeUnmount(()=>controller?.abort())
const value=v=>v==null||v===''||String(v)==='-1'?'未记载':v
</script>
<template><div class="person-page">
 <section><button @click="emit('back')">{{backLabel}}</button><h1>历史人物画像</h1><p v-if="loading">正在加载人物资料…</p><article v-else-if="error" role="alert"><p>{{error}}</p><button @click="load">重试</button></article><template v-else-if="person">
 <article><h2>{{person.name}}</h2><p>朝代：{{value(person.dynasty)}}　生卒年：{{value(person.birth_year)}} — {{value(person.death_year)}}</p><p>字：{{value(person.courtesy_name)}}　号：{{value(person.pseudonym)}}　籍贯：{{value(person.birthplace)}}</p><p>主要身份：{{person.categories.map(c=>c.name).join('、')||value(person.occupation)}}</p><p>别名：{{person.aliases.map(a=>a.alias_name).join('、')||'未记载'}}</p></article>
 <div class="tabs"><button :class="{active:activeTab==='画像'}" @click="activeTab='画像'">人物画像</button><button :class="{active:activeTab==='图谱'}" @click="activeTab='图谱'">关系图谱</button></div>
 <div v-show="activeTab==='画像'">
 <article><h3>人物生平</h3><p>{{value(person.biography)}}</p></article>
 <article><h3>关联人物 · {{person.relations.length}} 条关系记录</h3><div class="preview-relations"><p v-for="row in person.relations" :key="row.relation_id"><button @click="emit('person',row.person_id)">{{row.name}}</button>　{{row.relation_type}}<span v-if="(row.start_year!=null && String(row.start_year)!=='-1')||(row.end_year!=null && String(row.end_year)!=='-1')">　{{value(row.start_year)}} — {{value(row.end_year)}}</span></p><p v-if="!person.relations.length">暂无关联关系记录</p></div></article>
 <article><h3>参与事件</h3><p v-for="e in person.events" :key="e.event_id">{{value(e.year)}} 年 · <button @click="emit('event',e.event_id)">{{e.event_name}}</button> · {{value(e.role)}}</p><p v-if="!person.events.length">暂无参与事件记录</p></article>
 </div>
 </template></section>
 <KeepAlive><PersonNetwork v-if="activeTab==='图谱'" :person-id="personId" @person="emit('person',$event)"/></KeepAlive>
</div></template>
<style scoped>.preview-relations{max-height:350px;overflow:auto}</style>
