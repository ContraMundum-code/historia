<script setup>
import { ref, onMounted, onBeforeUnmount, onActivated, watch } from 'vue'
import * as echarts from 'echarts/core'
import { BarChart, PieChart, GraphChart } from 'echarts/charts'
import { GridComponent, TooltipComponent, LegendComponent } from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'

echarts.use([BarChart, PieChart, GraphChart, GridComponent, TooltipComponent, LegendComponent, CanvasRenderer])
const props = defineProps({ option: Object, label: String, height: { type: Number, default: 300 } })
const emit = defineEmits(['select'])
const root = ref(null)
let chart, observer
onMounted(() => {
  chart = echarts.init(root.value)
  chart.on('click', params => emit('select', params))
  chart.setOption(props.option, true)
  observer = new ResizeObserver(() => chart?.resize())
  observer.observe(root.value)
})
onActivated(() => requestAnimationFrame(() => chart?.resize()))
watch(() => props.option, option => chart?.setOption(option, true), { deep: true })
onBeforeUnmount(() => { observer?.disconnect(); chart?.dispose() })
</script>

<template><div ref="root" :style="{height: `${height}px`, width:'100%', minWidth:0}" role="img" :aria-label="label" /></template>
