<script setup>
import { onMounted, onUnmounted, ref } from 'vue'
import { api } from './store'
import { size } from './format'
import Meter from './Meter.vue'

const data = ref(null)
const error = ref('')
let timer
let alive = true

async function refresh() {
  try {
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
  <h1>Dashboard</h1>
  <p v-if="error" class="bad" role="alert">⚠ {{ error }}</p>
  <p v-if="!data" class="lead">Measuring your computer…</p>
  <template v-else>
    <p class="lead">{{ data.os }} · kernel {{ data.kernel }} · on for {{ uptime(data.uptime_hours) }} · updates every 5 seconds</p>
    <div class="tiles">
      <Meter label="Processor" :value="`${data.cpu_percent}%`" :percent="data.cpu_percent" :sub="`${data.cores} cores, load ${data.load}`" />
      <Meter label="Memory (RAM)" :value="size(data.memory.used)" :percent="100 * data.memory.used / data.memory.total"
        :sub="`of ${size(data.memory.total)}`" />
      <Meter label="Swap" :value="size(data.swap.used)" :percent="data.swap.total ? 100 * data.swap.used / data.swap.total : 0"
        :warn="25" :bad="75" :sub="`of ${size(data.swap.total)}`" />
      <Meter label="Disk" :value="size(data.disk.used)" :percent="100 * data.disk.used / (data.disk.used + data.disk.free)"
        :warn="85" :bad="95" :sub="`${size(data.disk.free)} free`" />
    </div>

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
    <table>
      <tbody>
        <tr v-for="v in data.versions" :key="v.name"><th scope="row">{{ v.name }}</th>
          <td>{{ v.version || 'Not installed' }}</td></tr>
      </tbody>
    </table>
  </template>
</template>
