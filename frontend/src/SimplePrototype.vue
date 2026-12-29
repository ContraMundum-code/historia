<script setup>
import {ref,nextTick} from 'vue'
import BambooBook from './components/BambooBook.vue'
import LiveOverview from './views/LiveOverview.vue'
import LivePeople from './views/LivePeople.vue'
import LiveEvents from './views/LiveEvents.vue'
import LiveMining from './views/LiveMining.vue'
import LiveQA from './views/LiveQA.vue'
const eventsView=ref(null)
const eventOrigin=ref(null)
async function openEvent(id){eventOrigin.value={page:page.value,y:window.scrollY};go(3);await nextTick();eventsView.value?.openEvent(id)}
async function returnToPerson(){const origin=eventOrigin.value;if(!origin)return;page.value=origin.page;eventOrigin.value=null;await nextTick();window.scrollTo({top:origin.y,left:0,behavior:'instant'})}
import LivePersonPreview from './views/LivePersonPreview.vue'
const selectedId=ref(null)
let overviewPosition=0
function openPerson(id){if(page.value===0)overviewPosition=window.scrollY;selectedId.value=Number(id);go(1)}
async function backToOverview(){selectedId.value=null;page.value=0;await nextTick();window.scrollTo({top:overviewPosition,left:0,behavior:'instant'})}
const nav=['数据总览','历史人物检索与画像','文本挖掘工作台','历史事件分析','图谱智能问答'],page=ref(-1)
function go(n){page.value=n;window.scrollTo(0,0)}
</script>
<template><div :class="{'homepage':page===-1}">
<header><button class="seal-home" aria-label="返回首页" @click="go(-1)"><BambooBook/></button><nav><button v-for="(n,i) in nav" :class="{active:page===i}" :aria-current="page===i?'page':undefined" @click="selectedId=null;go(i)"><span>{{n}}</span></button></nav></header>
<main>
<section v-if="page===-1" class="homepage-art" aria-label="杏园雅集图首页背景"><img src="/assets/apricot-gathering.jpg" alt="杏园雅集图中的明代人物雅集"><div class="home-title"><h1>历史人物分析系统</h1><p>欲知大道，必先为史。</p></div></section>
<KeepAlive><LiveOverview v-if="page===0" @person="openPerson"/></KeepAlive>
<LivePersonPreview v-if="page===1 && selectedId" :person-id="selectedId" @back="backToOverview" @person="openPerson" @event="openEvent"/>
<KeepAlive><LivePeople v-if="page===1 && !selectedId" @event="openEvent"/></KeepAlive>
<KeepAlive><LiveMining v-if="page===2"/></KeepAlive>
<KeepAlive><LiveEvents v-if="page===3" ref="eventsView" :can-return="!!eventOrigin" @return-person="returnToPerson"/></KeepAlive>
<KeepAlive><LiveQA v-if="page===4"/></KeepAlive>
</main></div>
</template>
<style>
*{box-sizing:border-box}body{margin:0;font-family:Arial,'Microsoft YaHei',sans-serif;color:#333;background:#fafafa}button,input,select,textarea{font:inherit}button{cursor:pointer;background:white;border:1px solid #bbb;padding:9px 14px;border-radius:3px;color:inherit}button:hover{background:#eee}.primary,.active{background:#333!important;color:white!important}button:disabled{opacity:.5}header{padding:20px 4%;display:flex;align-items:center;justify-content:space-between;gap:25px;flex-wrap:wrap;background:white;border-bottom:1px solid #ccc}.brand{border:0;font-size:25px;font-weight:bold;padding:0}.brand small{display:block;font-size:12px;font-weight:normal;margin-top:6px}nav,.tabs{display:flex;gap:10px;flex-wrap:wrap}nav button{border:0}main{max-width:1180px;margin:auto;padding:26px 24px;min-height:80vh}.hero{height:68vh;min-height:350px;background:#e7e7e7;border:1px dashed #aaa;display:flex;flex-direction:column;align-items:center;justify-content:center}h1{font-size:26px}h2{font-size:22px}h3{font-size:18px}p{line-height:1.8}.cards{display:grid;grid-template-columns:repeat(4,1fr);gap:18px}.cards strong{font-size:30px}.grid{display:grid;grid-template-columns:1fr 1fr;gap:18px}article{background:white;border:1px solid #ddd;padding:22px;margin:18px 0}.grid article{margin:0}.placeholder{height:150px;border:1px dashed #ccc;background:#f3f3f3;display:grid;place-items:center;color:#777}.filters{display:flex;gap:12px;flex-wrap:wrap;align-items:end}label{font-size:14px}label>input:not([type=checkbox]),label>select{display:block;margin-top:7px}input:not([type=checkbox]),select{max-width:210px;border:1px solid #bbb;background:white;padding:9px}textarea{width:100%;height:170px;display:block;margin:20px 0;padding:12px;border:1px solid #bbb}table{width:100%;border-collapse:collapse;text-align:left}td,th{padding:14px 7px;border-bottom:1px solid #ddd}.tabs{margin-top:18px}.network{display:flex;align-items:center;justify-content:center;gap:10px;flex-wrap:wrap;background:#f3f3f3;min-height:220px;margin-top:18px}.network b{border:1px solid #999;border-radius:50%;padding:25px;background:white}aside{padding:18px;background:#eee}footer{text-align:center;font-size:13px;color:#777;padding:25px}@media(max-width:700px){.grid{grid-template-columns:1fr}.cards{grid-template-columns:1fr 1fr}main{padding:16px}nav button{font-size:13px;padding:9px}}
</style>
