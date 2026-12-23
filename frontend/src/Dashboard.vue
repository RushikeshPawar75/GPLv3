<script>
import { ref as kept } from 'vue'
// Kept while the app is open: the last reading shows at once and is then refreshed.
const data = kept(null)
const samples = kept([])
</script>

<script setup>
import { onMounted, onUnmounted, ref } from 'vue'
import { api } from './store'
import { size } from './format'
import MetricCard from './MetricCard.vue'
import PageHeader from './PageHeader.vue'
import Monitoring from './Monitoring.vue'

const table = ref(false)
const columns = [['Processor', 'cpu'], ['Memory', 'memory'], ['Swap', 'swap'], ['Disk', 'disk']]
const clock = (t) => new Date(t * 1000).toLocaleTimeString()
const error = ref('')
let timer
let alive = true

async function refresh() {
  try {
    api('metrics').then((m) => (samples.value = m)).catch(() => {})
    data.value = await api('system')
    error.value = ''
  } catch (e) {
    error.value = e.message
  }
  if (alive) timer = setTimeout(refresh, 5000)
}
onMounted(refresh)
onUnmounted(() => {
  alive = false
  clearTimeout(timer)
})
const uptime = (h) => (h >= 48 ? `${Math.round(h / 24)} days` : `${h} hours`)
</script>

<template>
  <PageHeader icon="Dashboard" title="Dashboard" text="How this computer is doing right now." />
  <p v-if="error" class="bad" role="alert">⚠ {{ error }}</p>
  <p v-if="!data" class="lead">Measuring your computer…</p>
  <template v-else>
    <p class="lead">{{ data.os }} · kernel {{ data.kernel }} · on for {{ uptime(data.uptime_hours) }} · updates every 5 seconds</p>
    <div class="metrics">
      <MetricCard label="Processor" field="cpu" :samples="samples" :value="`${data.cpu_percent}%`" :percent="data.cpu_percent"
        :sub="`${data.cores} cores · load ${data.load}`" />
      <MetricCard label="Memory" field="memory" :samples="samples" :value="size(data.memory.used)"
        :percent="100 * data.memory.used / data.memory.total" :sub="`of ${size(data.memory.total)}`" />
      <MetricCard label="Swap" field="swap" :samples="samples" :value="size(data.swap.used)"
        :percent="data.swap.total ? 100 * data.swap.used / data.swap.total : 0" :warn="25" :bad="75" :sub="`of ${size(data.swap.total)}`" />
      <MetricCard label="Disk" field="disk" :samples="samples" :value="size(data.disk.used)"
        :percent="100 * data.disk.used / (data.disk.used + data.disk.free)" :warn="85" :bad="95" :sub="`${size(data.disk.free)} free`" />
    </div>
    <p class="muted">The lines show the last half hour, collected while BenchCraft is open.
      <button class="link" :aria-expanded="table" @click="table = !table">{{ table ? 'Hide table' : 'View as table' }}</button></p>
    <div v-if="table" class="tablewrap scroll">
      <table>
        <thead><tr><th>Time</th><th v-for="[label] in columns" :key="label" class="num">{{ label }}</th></tr></thead>
        <tbody><tr v-for="s in [...samples].reverse()" :key="s.time">
          <td>{{ clock(s.time) }}</td><td v-for="[, field] in columns" :key="field" class="num">{{ s[field] }}%</td>
        </tr></tbody>
      </table>
    </div>

    <Monitoring />

    <h2>Why is my computer slow?</h2>
    <div v-if="!data.findings.length" class="finding good"><strong>✓ Nothing unusual right now</strong>
      <p>This is a live reading. Look again while the computer feels slow.</p></div>
    <div v-for="f in data.findings" :key="f.title" class="finding" :class="f.level">
      <strong>{{ f.level === 'critical' ? '✕' : '⚠' }} {{ f.title }}</strong>
      <p>{{ f.advice }}</p>
    </div>

    <div class="two">
      <section v-for="[title, rows, key] in [['Using the most memory', data.top_memory, 'memory'], ['Using the most processor', data.top_cpu, 'cpu']]" :key="key">
        <h2>{{ title }}</h2>
        <div class="panel">
          <div v-for="p in rows" :key="p.name" class="bar" :title="`${p.name}: ${p.count} processes`">
            <span>{{ p.name }}<small v-if="p.count > 1"> ×{{ p.count }}</small></span>
            <div><i :style="{ width: `${rows[0][key] ? (100 * p[key]) / rows[0][key] : 0}%` }"></i></div>
            <b>{{ key === 'memory' ? size(p.memory) : `${p.cpu.toFixed(1)}%` }}</b>
          </div>
        </div>
      </section>
    </div>

    <h2>Installed software</h2>
    <div class="software">
      <div v-for="v in data.versions" :key="v.name" class="tile"><span class="muted">{{ v.name }}</span>
        <strong>{{ v.version || 'Not installed' }}</strong></div>
    </div>
  </template>
</template>
