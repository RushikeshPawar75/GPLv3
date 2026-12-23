<script setup>
import { computed, onMounted, ref } from 'vue'
import { api } from './store'
import { inventory, open, scan } from './inventory'
import { date, size } from './format'

const props = defineProps({ page: String })
const started = ref([])
const problem = ref('')
async function control(action, path) {
  problem.value = ''
  try {
    started.value = await api(`benches/${action}`, { path, extra_folders: inventory.extra })
  } catch (e) {
    problem.value = e.message
  }
}
onMounted(async () => {
  open()
  started.value = await api('benches/started')
})
const sites = computed(() => (inventory.data?.benches || []).flatMap((b) => b.sites.map((s) => ({ ...s, bench: b }))))
</script>

<template>
  <h1>{{ page }}</h1>
  <p class="lead">Found on this computer. <button class="link" :disabled="inventory.loading" @click="scan">Scan again</button></p>
  <p v-if="inventory.error" class="bad" role="alert">⚠ {{ inventory.error }}</p>
  <p v-if="problem" class="bad" role="alert">⚠ {{ problem }}</p>
  <p v-if="inventory.loading" role="status">Scanning…</p>
  <template v-if="inventory.data">
    <table v-if="page === 'Benches'">
      <thead><tr><th>Bench</th><th>Status</th><th>Apps</th><th>Last log</th><th class="num">Size</th><th></th></tr></thead>
      <tbody>
        <tr v-for="b in inventory.data.benches" :key="b.path">
          <td><strong>{{ b.name }}</strong><small>{{ b.path }}</small></td>
          <td><span class="badge" :class="{ on: b.running || started.includes(b.path) }">{{ b.running || started.includes(b.path) ? '● Running' : '○ Stopped' }}</span></td>
          <td>{{ b.apps.join(', ') || '—' }}</td><td>{{ date(b.last_activity) }}</td><td class="num">{{ size(b.size) }}</td>
          <td><button v-if="started.includes(b.path)" class="secondary" @click="control('stop', b.path)">Stop</button>
            <button v-else class="secondary" @click="control('start', b.path)">Start</button></td>
        </tr>
      </tbody>
    </table>
    <table v-else>
      <thead><tr><th>Site</th><th>Bench</th><th>Database</th><th class="num">Files size</th></tr></thead>
      <tbody>
        <tr v-for="s in sites" :key="s.path"><td>{{ s.name }}</td><td>{{ s.bench.name }}</td><td>{{ s.database || '—' }}</td>
          <td class="num">{{ size(s.size) }}</td></tr>
      </tbody>
    </table>
    <p v-if="!(page === 'Benches' ? inventory.data.benches : sites).length">Nothing found. Add a folder on the Storage page.</p>
  </template>
</template>
