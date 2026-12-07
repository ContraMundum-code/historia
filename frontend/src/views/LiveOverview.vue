<script setup>
import { ref, computed, onMounted, onBeforeUnmount, watch, nextTick, onActivated, onDeactivated } from 'vue'
import ApiChart from '../components/ApiChart.vue'
import {mergeGraphEdges} from '../utils/graphEdges.js'
import { getOverview, getDynastyStatistics, getCategoryStatistics, getRelationStatistics } from '../api/statistics.js'
import { getGraph } from '../api/graph.js'

const emit = defineEmits(['person'])
const selectedNode=ref(null)
const networkScroll=ref(null)
let overviewActive=true
let savedGraphScroll=null
function rememberGraphScroll(e){if(overviewActive)savedGraphScroll={top:e.target.scrollTop,left:e.target.scrollLeft}}
onDeactivated(()=>{overviewActive=false})
onActivated(async()=>{await nextTick();if(savedGraphScroll&&networkScroll.value){networkScroll.value.scrollTop=savedGraphScroll.top;networkScroll.value.scrollLeft=savedGraphScroll.left}overviewActive=true})
watch(networkScroll,async element=>{
  if(!element)return
  await nextTick()
  if(networkScroll.value!==element)return
  element.scrollLeft=Math.max(0,(element.scrollWidth-element.clientWidth)/2)
  element.scrollTop=Math.max(0,(element.scrollHeight-element.clientHeight)/2)
},{flush:'post'})
function scrollNetwork(event){
  if(event.shiftKey&&event.deltaX===0&&networkScroll.value){
    event.preventDefault()
    networkScroll.value.scrollLeft+=event.deltaY
  }
}
const palette=['#995443','#b59962','#718674','#6b777c','#b37e59','#918372']
const data = ref({}), errors = ref({}), loading = ref(false)
let controller
const cards = [['persons','历史人物总量'], ['documents','历史文献数量'], ['relations','人物关系总量'], ['events','历史事件总量']]
const tasks = { overview: getOverview, dynasty: getDynastyStatistics, category: getCategoryStatistics, relation: getRelationStatistics, graph: options => getGraph({depth:1}, options) }
async function load() {
  controller?.abort()
  const current = new AbortController()
  controller = current
  loading.value = true
  data.value = {}; errors.value = {}; selectedNode.value=null
  await Promise.all(Object.entries(tasks).map(async ([key, task]) => {
    try { const result = await task({signal:current.signal}); if (!current.signal.aborted) data.value[key] = result }
    catch (error) { if (!current.signal.aborted) errors.value[key] = error.message }
  }))
  if (!current.signal.aborted) loading.value = false
}
onMounted(load)
onBeforeUnmount(() => controller?.abort())
const tooltip = {trigger:'item', renderMode:'richText', confine:true}
const format = value => value == null ? '—' : value.toLocaleString('zh-CN')
const dynastyOption = computed(() => ({
  tooltip, grid:{left:48,right:25,top:30,bottom:40},
  xAxis:{type:'category',data:(data.value.dynasty||[]).map(row=>row.dynasty)}, yAxis:{type:'value',minInterval:1},
  series:[{type:'bar',barMaxWidth:60,itemStyle:{color:params=>({唐:'#b59962',宋:'#718674',明:'#995443'})[data.value.dynasty[params.dataIndex].dynasty]||'#918372',borderRadius:[3,3,0,0]},label:{show:true,position:'top'},data:(data.value.dynasty||[]).map(row=>row.count)}],
}))
const categoryOption = computed(() => ({
  tooltip, grid:{left:78,right:40,top:15,bottom:30},
  xAxis:{type:'value',minInterval:1},yAxis:{type:'category',inverse:true,data:(data.value.category||[]).map(row=>row.category)},
  series:[{type:'bar',barMaxWidth:24,itemStyle:{color:'#718674',borderRadius:[0,3,3,0]},label:{show:true,position:'right'},data:(data.value.category||[]).map(row=>row.count)}],
}))
const relationOption = computed(() => ({
  tooltip, color:palette,
  series:[{type:'pie',radius:['48%','78%'],center:['50%','50%'],label:{show:false},itemStyle:{borderColor:'#fffaf0',borderWidth:3},data:(data.value.relation?.types||[]).map(row=>({name:row.relation_type,value:row.count}))}],
}))
const graphCenter = computed(()=>data.value.graph?.nodes?.find(node=>node.id===data.value.graph.person_id))
const graphNodes = computed(() => {
  const graph=data.value.graph
  if(!graph) return []
  const others=graph.nodes.filter(node=>node.id!==graph.person_id)
  return graph.nodes.map(node=>{
    const center=node.id===graph.person_id, index=others.indexOf(node)
    const ring=index%2, count=ring===0?Math.ceil(others.length/2):Math.floor(others.length/2)
    const angle=Math.floor(index/2)*Math.PI*2/Math.max(count,1), radius=ring===0?115:185
    return {id:String(node.id),personId:node.id,name:node.name,value:node.degree,
      x:center?0:Math.cos(angle)*radius,y:center?0:Math.sin(angle)*radius,
      symbolSize:[Math.max(86,node.name.length*17+24),40],
      label:{show:true,position:'inside',color:'#fff',fontSize:14},
      itemStyle:{color:({唐:'#a38865',宋:'#668675',明:'#995443'})[node.dynasty]||'#888'}}
  })
})
const graphTooltip={...tooltip,formatter:p=>{const find=id=>data.value.graph?.nodes.find(n=>String(n.id)===String(id))?.name||id;return p.dataType==='edge'?`${find(p.data.source)} — ${find(p.data.target)}  ${p.data.value}`:`${p.data.name} · 直接关联 ${p.data.value} 人`}}
const graphOption = computed(() => ({
  tooltip:graphTooltip,
  series:[{type:'graph',layout:'none',roam:true,draggable:true,top:65,bottom:65,left:80,right:80,
    label:{show:false,fontSize:12},emphasis:{focus:'adjacency',label:{show:true}},
    data:graphNodes.value,
    links:mergeGraphEdges(data.value.graph?.edges||[]).map(edge=>({source:String(edge.source),target:String(edge.target),value:edge.relation,lineStyle:{curveness:.12}})),
    lineStyle:{color:'#b9ac93',opacity:.7},scaleLimit:{min:.5,max:3},
  }],
}))
const networkPerson=computed(()=>data.value.graph?.nodes?.find(n=>n.id===selectedNode.value)||graphCenter.value)
const relationTotal=computed(()=>(data.value.relation?.types||[]).reduce((sum,r)=>sum+r.count,0))
function selectNode(params) { if(params.dataType==='node') selectedNode.value=params.data.personId }
</script>

<template>
 <section class="live-overview">
  <div class="overview-heading"><h1>数据总览</h1><button :disabled="loading" @click="load">{{loading?'正在加载…':'刷新数据'}}</button></div>

  <p v-if="errors.overview" role="alert">总量加载失败：{{errors.overview}}</p>
  <div class="cards"><article v-for="[key,label] in cards" :key="key"><p>{{label}}</p><strong>{{format(data.overview?.[key])}}</strong></article></div>
  <h2 class="section-title">资料分布与人物网络</h2>
  <div class="grid">
   <article><h3>各朝代人物数量</h3><p v-if="errors.dynasty" role="alert">{{errors.dynasty}}</p><template v-else-if="data.dynasty"><ApiChart v-if="data.dynasty.length" :option="dynastyOption" label="各朝代人物数量柱状图"/><p v-else>暂无朝代统计</p></template><p v-else>正在加载…</p></article>
   <article><h3>人物身份类型分布</h3><p v-if="errors.category" role="alert">{{errors.category}}</p><template v-else-if="data.category"><ApiChart v-if="data.category.length" :option="categoryOption" :height="360" label="人物身份类型数量柱状图"/><p v-else>暂无身份统计</p></template><p v-else>正在加载…</p></article>
   <article><h3>人物关系类型分布</h3><p v-if="errors.relation" role="alert">{{errors.relation}}</p><template v-else-if="data.relation"><div v-if="data.relation.types.length" class="relation-layout"><ApiChart :option="relationOption" :height="240" label="人物关系类型分布环形图"/><ul class="relation-key"><li v-for="(r,i) in data.relation.types" :key="r.relation_type"><i :style="{background:palette[i%palette.length]}"/><span>{{r.relation_type}}</span><b>{{format(r.count)}}</b><small>{{relationTotal?((r.count/relationTotal)*100).toFixed(1):0}}%</small></li></ul></div><p v-else>暂无关系统计</p></template><p v-else>正在加载…</p></article>

   <article class="network-panel"><h3>人物关系网络示例</h3><p v-if="errors.graph" role="alert">{{errors.graph}}</p><template v-else-if="data.graph"><template v-if="data.graph.nodes.length"><p class="graph-help">在图内滚动可缩放，拖拽空白区域可平移，节点也可单独拖动。</p><div class="network-layout"><div ref="networkScroll" class="network-scroll" tabindex="0" aria-label="可滚轮缩放、拖拽平移的人物关系图" @wheel="scrollNetwork" @scroll="rememberGraphScroll"><div class="network-large"><ApiChart :option="graphOption" :height="560" label="一度关系图谱，全部人物显示姓名，可缩放和平移" @select="selectNode"/></div></div><aside v-if="networkPerson" class="network-summary"><span>人物速览</span><h2>{{networkPerson.name}}</h2><p>所属朝代：{{networkPerson.dynasty||'未记载'}}</p><p>直接关联人数：{{networkPerson.degree}}</p><button @click="emit('person',networkPerson.id)">查看人物画像</button></aside></div><details><summary>按姓名查看网络人物</summary><div class="network-names"><button v-for="node in data.graph.nodes" :key="node.id" @click="emit('person',node.id)">{{node.name}}</button></div></details></template><p v-else>暂无关系网络</p></template><p v-else>正在加载…</p></article>
   <article class="ranking-panel"><h3>核心人物排名 · 前十名</h3><p v-if="errors.relation" role="alert">{{errors.relation}}</p><template v-else-if="data.relation"><div class="ranking-scroll"><table><thead><tr><th>排名</th><th>姓名</th><th>关联人数</th></tr></thead><tbody><tr v-for="(row,index) in data.relation.top_persons.slice(0,10)" :key="row.person_id"><td>{{index+1}}</td><td><button @click="emit('person',row.person_id)">{{row.name||`人物 ${row.person_id}`}}</button></td><td><div class="degree-cell"><span class="degree-track"><i :style="{width:(row.degree/Math.max(data.relation.top_persons[0]?.degree||1,1)*100)+'%'}"/></span><b>{{row.degree}}</b></div></td></tr></tbody></table></div><p v-if="!data.relation.top_persons.length">暂无排名数据</p></template><p v-else>正在加载…</p></article>
  </div>
 </section>
</template>

<style scoped>
.overview-heading{display:flex;align-items:center;justify-content:space-between;gap:12px}.stat-note{font-size:14px;color:#666}.graph-help{margin:0 0 10px;color:#766b5a;font-size:13px}.grid>article{min-width:0}details{margin-top:16px;font-size:14px}summary{cursor:pointer}.network-names{display:flex;flex-wrap:wrap;gap:6px;margin-top:12px}.ranking-scroll{overflow-x:auto}

.live-overview .cards{gap:16px;margin:20px 0 28px}.live-overview .cards article{margin:0;padding:18px 22px;border-top:2px solid #ae9470!important}.cards p{margin:0 0 8px;font-size:14px;color:#796b56}.cards strong{font-family:'Historia Serif',serif;font-size:34px;font-weight:400;color:#713e30}.section-title{font-size:20px;margin-bottom:18px}.live-overview .grid{grid-template-columns:minmax(0,2fr) minmax(0,3fr);gap:20px}.grid>article{padding:22px 24px;box-shadow:0 3px 14px #6b4e2305}.grid>article>h3{margin:0 0 15px;font-size:20px;color:#584932}.grid>article:nth-child(1){order:1}.grid>article:nth-child(2){order:2}.grid>article:nth-child(3){order:3}.ranking-panel{order:4}.network-panel{order:5;grid-column:1/-1}.relation-layout{display:grid;grid-template-columns:minmax(0,1fr) minmax(150px,1fr);align-items:center}.relation-key{list-style:none;padding:0;margin:0}.relation-key li{display:grid;grid-template-columns:9px 1fr auto auto;gap:8px;align-items:center;padding:10px 0;border-bottom:1px solid #d8ccb655;font-size:14px}.relation-key i{width:8px;height:8px;border-radius:50%}.relation-key b{font-weight:400;font-variant-numeric:tabular-nums}.relation-key small{color:#8b7c65;min-width:40px;text-align:right}.ranking-panel td,.ranking-panel th{padding:8px 8px;font-size:14px}.ranking-panel td button{border:0;background:transparent;padding:4px 0;color:#774e38}.ranking-panel tbody tr:hover{background:#eee2cc66}.ranking-panel tr:nth-child(-n+3) td:first-child{color:#994e38}.ranking-panel th:last-child{text-align:right}.degree-cell{display:flex;align-items:center;justify-content:end;gap:12px}.degree-cell b{font-weight:400;min-width:24px;text-align:right}.degree-track{width:90px;height:5px;background:#e7ddca;border-radius:4px;overflow:hidden}.degree-track i{display:block;height:100%;background:#ae8b57;border-radius:4px}.network-layout{display:grid;grid-template-columns:minmax(0,3fr) minmax(180px,1fr);gap:24px;align-items:center}.network-summary{border-left:1px solid #bda980;background:#f4ebd9!important;padding:25px}.network-summary>span{font-size:13px;color:#8b795b;letter-spacing:.15em}.network-summary h2{font-size:30px}.network-summary button{color:#854a36}.live-overview details{color:#85765d}.stat-note{font-size:13px;color:#8b7b62}
@media(max-width:850px){.live-overview .grid{grid-template-columns:1fr}.network-panel{grid-column:auto}.network-layout{grid-template-columns:1fr}.network-summary{border-left:0;border-top:1px solid #bda980}.relation-layout{grid-template-columns:minmax(0,1fr) minmax(140px,1fr)}}@media(max-width:480px){.grid>article{padding:18px 14px}.live-overview .cards article{padding:14px}.cards strong{font-size:28px}.relation-layout{grid-template-columns:1fr}.degree-track{width:55px}}
/* Asymmetric folios: subtle layered paper, ruled headings and vermilion corner marks. */
.live-overview .grid{column-gap:28px;row-gap:30px;align-items:start}.grid>article{position:relative;border:1px solid #cdbb98!important;border-radius:2px 9px 2px 2px;background:linear-gradient(110deg,#fffaf0f5,#f5ecd9ed)!important;padding:27px 28px 24px;box-shadow:4px 5px 0 -1px #e6dbc3,4px 5px 0 0 #cbb99455,0 8px 20px #6b4d1910}.grid>article:before{content:'';position:absolute;left:12px;top:19px;bottom:19px;border-left:1px solid #c2ac8250}.grid>article:after{content:'';position:absolute;right:16px;top:17px;width:12px;height:12px;border:1px solid #a6604777;box-shadow:inset 0 0 0 2px #fff8e9;opacity:.7;transform:rotate(-5deg)}.grid>article>h3{padding:0 20px 13px 0;border-bottom:1px solid #baa17466;letter-spacing:.08em}.grid>article:nth-child(1){margin-top:0;margin-right:8px}.grid>article:nth-child(2){margin-top:28px;margin-left:6px}.grid>article:nth-child(3){margin-top:0;margin-right:0}.grid>.ranking-panel{margin-top:22px;margin-left:18px}.grid>.network-panel{margin-top:10px;margin-right:14px;margin-left:0}.live-overview .cards article{position:relative;border-top:0!important;border-left:3px solid #ad8e58!important;background:linear-gradient(100deg,#fbf5e8,#f2e6ce)!important;box-shadow:2px 3px 0 #d4c1a144}.live-overview .cards article:nth-child(even){transform:translateY(7px)}.live-overview .cards{margin-bottom:35px}.live-overview .section-title{letter-spacing:.12em;color:#6a5438}.network-summary{background:transparent!important;border-left:2px solid #b69a68}.ranking-panel table th{color:#8a6844;font-weight:400}.ranking-panel table td{border-bottom-style:dashed}.ranking-panel details,.grid>article details{font-size:13px}@media(max-width:850px){.live-overview .grid{row-gap:22px}.grid>article:nth-child(n){margin:0 0 0 0}.grid>article:nth-child(even){margin-left:8px}.grid>article{padding:22px}.network-summary{border-left:0}}@media(max-width:480px){.grid>article:nth-child(n){margin:0}.grid>article{padding:20px 16px 20px 22px}.grid>article:before{left:9px}.live-overview .cards article:nth-child(even){transform:none}.live-overview .grid{gap:22px}}
/* Aligned folios without decorative corner squares. */
.grid>article:after{display:none}.live-overview .grid{align-items:stretch;gap:22px}.grid>article:nth-child(n){margin:0}.live-overview .cards article:nth-child(n){transform:none}.grid>article{border-radius:2px;box-shadow:0 3px 12px #6b4d1909}
.network-layout{grid-template-columns:minmax(0,1fr);align-items:stretch;gap:18px}.network-scroll{max-height:560px;overflow:auto;min-width:0;width:100%;border:1px solid #cfbfa244;scrollbar-color:#ad9470 #eee4d2;scrollbar-width:auto}.network-large{min-width:900px}.network-summary{border-left:0;border-top:1px solid #bda980;display:flex;align-items:center;gap:22px;flex-wrap:wrap;padding:18px 22px}.network-summary h2,.network-summary p{margin:0}.network-summary>span{width:100%}@media(max-width:700px){.network-scroll{max-height:480px}.network-large{min-width:760px}.network-summary{gap:14px;padding:16px}.network-summary h2{font-size:25px}}
</style>
