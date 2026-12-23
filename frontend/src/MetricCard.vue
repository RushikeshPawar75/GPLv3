<script setup>
// One measure: what it is now, whether that is a problem, and how it has moved.
import { computed, ref } from 'vue'
import Icon from './Icon.vue'
const props = defineProps({
  label: String, value: String, sub: String, percent: Number, samples: Array, field: String,
  warn: { type: Number, default: 80 }, bad: { type: Number, default: 92 },
})
const W = 320, H = 72
const hover = ref(null)
const level = computed(() => (props.percent >= props.bad ? 'critical' : props.percent >= props.warn ? 'warning' : 'good'))
const words = { good: '✓ Normal', warning: '⚠ High', critical: '✕ Very high' }

const points = computed(() => {
  const n = props.samples.length
  return props.samples.map((s, i) => ({
    x: n > 1 ? (i / (n - 1)) * W : W,
    y: H - (Math.min(s[props.field], 100) / 100) * H,
    value: s[props.field], time: s.time,
  }))
})
const line = computed(() => points.value.map((p, i) => `${i ? 'L' : 'M'}${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(''))
const last = computed(() => points.value.at(-1))
const clock = (t) => new Date(t * 1000).toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' })
function move(event) {
  const box = event.currentTarget.getBoundingClientRect()
  const x = ((event.clientX - box.left) / box.width) * W
  hover.value = points.value.reduce((best, p) => (Math.abs(p.x - x) < Math.abs(best.x - x) ? p : best), points.value[0])
}
</script>

<template>
  <article class="metric" :class="level">
    <header>
      <span class="chip"><Icon :name="label" /></span>
      <span class="name">{{ label }}</span>
      <span class="pill">{{ words[level] }}</span>
    </header>
    <p class="reading"><strong>{{ value }}</strong><small>{{ sub }}</small></p>
    <div class="track" role="meter" :aria-label="label" :aria-valuenow="Math.round(percent)" aria-valuemin="0" aria-valuemax="100">
      <div :style="{ width: `${Math.min(percent, 100)}%` }"></div>
    </div>
    <div class="plot">
      <svg :viewBox="`0 0 ${W} ${H}`" preserveAspectRatio="none" role="img" :aria-label="`${label} history`"
        @pointermove="points.length && move($event)" @pointerleave="hover = null">
        <path v-for="y in [0, 50, 100]" :key="y" class="rule" :d="`M0,${H - (y / 100) * H}H${W}`" />
        <template v-if="points.length > 1">
          <path class="area" :d="`${line}L${W},${H}L0,${H}Z`" />
          <path class="series" :d="line" />
        </template>
        <path v-if="hover" class="cross" :d="`M${hover.x},0V${H}`" />
      </svg>
      <span v-if="hover || last" class="dot" :style="{ left: `${(100 * (hover || last).x) / W}%`, top: `${(100 * (hover || last).y) / H}%` }"></span>
    </div>
    <footer class="scale">
      <span v-if="hover">{{ clock(hover.time) }} · <b>{{ hover.value.toFixed(0) }}%</b></span>
      <span v-else>{{ points.length > 1 ? `since ${clock(points[0].time)}` : 'collecting…' }}</span>
      <span v-if="!hover">now {{ Math.round(percent) }}%</span>
    </footer>
  </article>
</template>
