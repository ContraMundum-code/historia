<script setup>
import {ref,computed,watch,onBeforeUnmount} from 'vue'
import {getGraph} from '../api/graph.js'
import {getPerson} from '../api/person.js'
import ApiChart from './ApiChart.vue'
import {mergeGraphEdges} from '../utils/graphEdges.js'
const props=defineProps({personId:Number})
const emit=defineEmits(['person'])
const depth=ref(1),graph=ref(null),loading=ref(false),error=ref(''),node=ref(null),edge=ref(null),summary=ref(null),summaryError=ref(''),summaryLoading=ref(false)
const memories=new Map();let controller,detailController
async function load(){controller?.abort();detailController?.abort();node.value=null;edge.value=null;summary.value=null;summaryError.value='';summaryLoading.value=false;const c=new AbortController();controller=c;loading.value=true;error.value='';graph.value=null;try{const r=await getGraph({person_id:props.personId,depth:depth.value},{signal:c.signal});if(!c.signal.aborted)graph.value=r}catch(e){if(!c.signal.aborted)error.value=e.message}finally{if(!c.signal.aborted)loading.value=false}}
watch(()=>props.personId,(id,old)=>{if(old)memories.set(old,depth.value);depth.value=memories.get(id)||1;load()},{immediate:true})
async function pickNode(id){detailController?.abort();const c=new AbortController();detailController=c;node.value=id;edge.value=null;summary.value=null;summaryError.value='';summaryLoading.value=true;try{const r=await getPerson(id,{signal:c.signal});if(!c.signal.aborted)summary.value=r}catch(e){if(!c.signal.aborted)summaryError.value=e.message}finally{if(!c.signal.aborted)summaryLoading.value=false}}
function select(p){if(p.dataType==='node')pickNode(p.data.personId);else{detailController?.abort();node.value=null;summary.value=null;edge.value=p.data}}
const mergedEdges=computed(()=>mergeGraphEdges(graph.value?.edges||[]))
const option=computed(()=>{
 const nodes=graph.value?.nodes||[],others=nodes.filter(n=>n.id!==props.personId)
 return {tooltip:{renderMode:'richText',confine:true,formatter:p=>p.dataType==='edge' ? name(p.data.source)+' — '+name(p.data.target)+'  '+p.data.relation : p.data.name},series:[{type:'graph',layout:'force',force:{initLayout:'circular',repulsion:260,edgeLength:[100,170],gravity:.08,layoutAnimation:false},symbol:'circle',symbolKeepAspect:true,roam:true,draggable:true,top:45,bottom:45,left:45,right:45,emphasis:{focus:'adjacency',label:{show:true}},
 data:nodes.map(n=>{const i=others.indexOf(n),center=n.id===props.personId;const ring=Math.floor(i/22),angle=(i%22)*Math.PI*2/Math.min(22,Math.max(others.length-ring*22,1)),radius=120+ring*90;return{id:String(n.id),personId:n.id,name:n.name,value:n.degree,symbolSize:center?72:66,label:{show:true,position:'inside',color:'#fff',fontSize:12,lineHeight:16,formatter:p=>p.data.name.replace(/([（(])/,match=>String.fromCharCode(10)+match)},itemStyle:{color:'#638571'}}}),
 links:mergedEdges.value.map(e=>({recordCount:e.recordCount,source:String(e.source),target:String(e.target),relation:e.relation,confidence:e.confidence,value:e.relation,lineStyle:{curveness:.12}})),lineStyle:{color:'#aab6c1',opacity:.65},scaleLimit:{min:.2,max:5}}]}
})
const name=id=>graph.value?.nodes.find(n=>String(n.id)===String(id))?.name||id
onBeforeUnmount(()=>{controller?.abort();detailController?.abort()})
</script>
<template><article><h3>人物关系图谱</h3><div class="network-toolbar"><label>关系层级<select v-model.number="depth" @change="load"><option :value="1">一度</option><option :value="2">二度</option></select></label><button @click="load">重新加载图谱</button></div><p>一度为直接关联人物，二度增加这些人物的直接关联。</p><p v-if="loading">正在加载关系网络…</p><p v-else-if="error" role="alert">{{error}}</p><template v-else-if="graph"><p>当前中心：{{name(personId)}} · {{graph.nodes.length}} 个节点 · {{mergedEdges.length}} 条连线</p><ApiChart v-if="graph.nodes.length" :option="option" :height="480" label="人物关系图谱，点击节点查看摘要，点击边查看关系" @select="select"/><p v-else>暂无关系网络</p><p>可拖拽节点、滚轮缩放。点击节点后，在下方查看摘要。</p><aside v-if="node"><p v-if="summaryLoading">正在加载人物摘要…</p><p v-else-if="summaryError" role="alert">{{summaryError}}</p><template v-else-if="summary"><h4>{{summary.name}}</h4><p>{{summary.dynasty||'朝代未记载'}} · {{summary.birth_year==null||String(summary.birth_year)==='-1'?'未知':summary.birth_year}} — {{summary.death_year==null||String(summary.death_year)==='-1'?'未知':summary.death_year}}</p><p>{{summary.categories.map(c=>c.name).join('、')||'身份未记载'}}</p><button @click="emit('person',summary.person_id)">查看此人物画像</button></template></aside><aside v-if="edge"><h4>{{name(edge.source)}} — {{name(edge.target)}}</h4><p>关系：{{edge.relation}}</p><p v-if="edge.recordCount>1">合并显示 {{edge.recordCount}} 条同类记录</p><p>置信度：{{edge.confidence==null?'未提供':edge.confidence}}</p><p>图谱接口尚未返回时间及原文证据，请查阅人物关联记录；不将置信度缺失解释为零。</p></aside><details><summary>按姓名选择节点</summary><div class="network-toolbar"><button v-for="n in graph.nodes" :key="n.id" @click="pickNode(n.id)">{{n.name}}</button></div></details></template></article></template>
<style scoped>.network-toolbar{display:flex;gap:10px;align-items:end;flex-wrap:wrap;margin:15px 0}p{font-size:14px}details{margin-top:20px}</style>
