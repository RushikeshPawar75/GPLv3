<script setup>
import { onMounted, onUnmounted, ref } from 'vue'
import { api } from './store'
import { inventory } from './inventory'
import { size } from './format'

const benches = ref(null)
const table = ref(false)
const charts = [['Processor', 'cpu'], ['Memory', 'memory'], ['Swap', 'swap'], ['Disk', 'disk']]
let timer
let alive = true

async function refresh() {
  try {
    benches.value = await api('benches/health', { extra_folders: inventory.extra })
  } catch {
    // The dashboard above already reports a lost connection.
  }
  if (alive) timer = setTimeout(refresh, 5000)
}
onMounted(async () => {
  if (!inventory.data) inventory.data = await api('scan').catch(() => null)
  refresh()
})
onUnmounted(() => {
  alive = false
  clearTimeout(timer)
})
const sizeOf = (path) => inventory.data?.benches.find((b) => b.path === path)?.size
</script>

<template>
  <h2>Bench health</h2>
  <p v-if="!benches" class="muted">Checking benches…</p>
  <p v-else-if="!benches.length" class="panel">No benches found yet.</p>
  <div v-else class="tablewrap">
    <table>
      <thead><tr><th>Bench</th><th>State</th><th class="num">Memory</th><th class="num">Disk</th><th class="num">Site answers in</th></tr></thead>
      <tbody>
        <tr v-for="b in benches" :key="b.path">
          <td><strong>{{ b.name }}</strong><small>{{ b.site || 'No site' }}</small></td>
          <td><span class="badge" :class="{ on: b.web }">{{ b.web ? '● Running' : '○ Stopped' }}</span>
            <small v-if="!b.web && b.processes">{{ b.processes }} program(s) in folder</small></td>
          <td class="num">{{ b.processes ? size(b.memory) : '—' }}</td>
          <td class="num">{{ sizeOf(b.path) ? size(sizeOf(b.path)) : '—' }}</td>
          <td class="num" :class="{ bad: b.web && b.site && b.response_ms === null }">
            {{ b.response_ms !== null ? `${b.response_ms} ms` : b.web && b.site ? 'No answer' : '—' }}</td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
