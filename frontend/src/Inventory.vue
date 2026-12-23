<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { api } from './store'
import BenchPrograms from './BenchPrograms.vue'
import { inventory, open, scan } from './inventory'
import { date, size } from './format'
import PageHeader from './PageHeader.vue'
import RemoveBench from './RemoveBench.vue'
import BenchLog from './BenchLog.vue'

const props = defineProps({ page: String })
const started = ref([])
const problem = ref('')
const removing = ref(null)
const logOf = ref(null)
const result = ref(null)
async function removed(outcome) {
  removing.value = null
  result.value = outcome
  await scan()
}
async function control(action, path) {
  problem.value = ''
  try {
    started.value = await api(`benches/${action}`, { path, extra_folders: inventory.extra })
  } catch (e) {
    problem.value = e.message
  }
}
const live = ref({})
const expanded = ref('')
let timer
let alive = true
async function refresh() {
  try {
    live.value = await api('benches/live', { extra_folders: inventory.extra })
    started.value = await api('benches/started')
  } catch {
    // The buttons report a lost connection themselves.
  }
  if (alive) timer = setTimeout(refresh, 5000)
}
onMounted(async () => {
  await open()
  refresh()
})
onUnmounted(() => {
  alive = false
  clearTimeout(timer)
})
const web = (b) => live.value[b.path]?.web
const programs = (b) => live.value[b.path]?.programs || []
const status = (b) => (web(b) ? '● Running' : started.value.includes(b.path) ? '◔ Starting' : '○ Stopped')
const sites = computed(() => (inventory.data?.benches || []).flatMap((b) => b.sites.map((s) => ({ ...s, bench: b }))))
</script>

<template>
  <PageHeader :icon="page" :title="page" :text="`${page} found on this computer.`">
    <button class="secondary" :disabled="inventory.loading" @click="scan">Scan again</button>
  </PageHeader>
  <div v-if="result" class="finding good" role="status">
    <strong>✓ Removed {{ result.removed.join(', ') }}</strong>
    <p>{{ result.backup ? `Backups: ${result.backup}` : 'No backup was made.' }}</p>
    <p v-for="f in result.failed" :key="f" class="bad">⚠ {{ f }}</p>
  </div>
  <RemoveBench v-if="removing" :bench="removing" @close="removing = null" @removed="removed" />
  <p v-if="inventory.error" class="bad" role="alert">⚠ {{ inventory.error }}</p>
  <p v-if="problem" class="bad" role="alert">⚠ {{ problem }}</p>
  <p v-if="inventory.loading" role="status">Scanning…</p>
  <template v-if="inventory.data">
    <div class="tablewrap">
    <table v-if="page === 'Benches'" class="benches">
      <thead><tr><th>Bench</th><th>Status</th><th>Apps</th><th>Last log</th><th class="num">Size</th><th></th></tr></thead>
      <tbody>
        <template v-for="b in inventory.data.benches" :key="b.path">
        <tr>
          <td><strong>{{ b.name }}</strong><small>{{ b.path }}</small></td>
          <td><span class="badge" :class="{ on: web(b) }">{{ status(b) }}</span>
            <button v-if="programs(b).length" class="link programs" :aria-expanded="expanded === b.path"
              @click="expanded = expanded === b.path ? '' : b.path">{{ programs(b).length }} program{{ programs(b).length > 1 ? 's' : '' }} {{ expanded === b.path ? '▴' : '▾' }}</button></td>
          <td>{{ b.apps.join(', ') || '—' }}</td><td class="nowrap">{{ date(b.last_activity) }}</td><td class="num">{{ size(b.size) }}</td>
          <td><div class="rowactions">
            <template v-if="started.includes(b.path)">
              <button class="link" @click="logOf = b">Log</button>
              <button class="secondary" @click="control('stop', b.path)">Stop</button>
            </template>
            <template v-else>
              <button class="secondary" :disabled="web(b)" @click="control('start', b.path)">Start</button>
              <button class="link danger-text" :disabled="!!programs(b).length" :title="programs(b).length ? 'Stop the programs running in this bench first' : ''"
                @click="removing = b">Remove</button>
            </template>
          </div></td>
        </tr>
        <tr v-if="expanded === b.path && programs(b).length" class="expanded"><td colspan="6"><BenchPrograms :state="live[b.path]" /></td></tr>
        </template>
      </tbody>
    </table>
    <table v-else>
      <thead><tr><th>Site</th><th>Bench</th><th>Database</th><th class="num">Files size</th></tr></thead>
      <tbody>
        <tr v-for="s in sites" :key="s.path"><td>{{ s.name }}</td><td>{{ s.bench.name }}</td><td>{{ s.database || '—' }}</td>
          <td class="num">{{ size(s.size) }}</td></tr>
      </tbody>
    </table>
    </div>
    <BenchLog v-if="logOf && page === 'Benches'" :key="logOf.path" :path="logOf.path" :name="logOf.name" @close="logOf = null" />
    <p v-if="!(page === 'Benches' ? inventory.data.benches : sites).length">Nothing found. Add a folder on the Storage page.</p>
  </template>
</template>
