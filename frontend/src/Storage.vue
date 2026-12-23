<script setup>
import { computed, onMounted, reactive, ref, toRef } from 'vue'
import { api } from './store'
import { inventory, open, scan } from './inventory'
import { date, size } from './format'
import FolderField from './FolderField.vue'
import PageHeader from './PageHeader.vue'

const login = reactive({ user: 'root', password: '' })
const db = toRef(inventory, 'db') // shared with the Infrastructure page
const busy = ref(false)
const error = ref('')
const folder = ref('')
const onlyUnused = ref(false)
const picked = ref([])
const confirm = ref('')
const dropped = ref(null)

async function drop() {
  busy.value = true
  error.value = ''
  try {
    dropped.value = await api('databases/drop', { ...login, names: picked.value, confirm: confirm.value, extra_folders: inventory.extra })
    picked.value = []
    confirm.value = ''
    await readDatabases()
  } catch (e) {
    error.value = e.message
    busy.value = false
  }
}

onMounted(open)

async function readDatabases() {
  picked.value = []
  busy.value = true
  error.value = ''
  try {
    db.value = await api('databases', { ...login, extra_folders: inventory.extra })
  } catch (e) {
    error.value = e.message
  }
  busy.value = false
}
async function include() {
  if (folder.value && !inventory.extra.includes(folder.value)) inventory.extra.push(folder.value)
  db.value = null
  await scan()
}
const benches = computed(() => [...(inventory.data?.benches || [])].sort((a, b) => b.size - a.size))
const sum = (list) => list.reduce((total, x) => total + x.size, 0)
const orphans = computed(() => db.value?.databases.filter((d) => d.status === 'orphan') || [])
const rows = computed(() => db.value.databases.filter((d) => d.status !== 'system' && (!onlyUnused.value || d.status === 'orphan')))
const statuses = { used: '✓ In use', orphan: '⚠ No site found', other: 'Not a Frappe database' }
</script>

<template>
  <PageHeader icon="Storage" title="Storage" text="What benches and databases take up, and which databases nothing uses." />
  <p v-if="inventory.error" class="bad" role="alert">⚠ {{ inventory.error }}</p>
  <p v-if="inventory.data?.measured_at" class="muted">Measured {{ new Date(inventory.data.measured_at * 1000).toLocaleString() }}. Use Rescan for current sizes.</p>
  <p v-if="inventory.loading" role="status">Measuring folders… large benches can take a minute.</p>

  <div class="tiles">
    <div class="tile"><span class="muted">Benches</span><strong class="hero">{{ size(sum(benches)) }}</strong><small>{{ benches.length }} found</small></div>
    <div class="tile"><span class="muted">Databases</span><strong class="hero">{{ db ? size(sum(db.databases)) : '—' }}</strong>
      <small>{{ db ? `MariaDB ${db.version}` : 'Sign in below' }}</small></div>
    <div class="tile"><span class="muted">Databases with no site</span><strong class="hero">{{ db ? size(sum(orphans)) : '—' }}</strong>
      <small>{{ db ? `${orphans.length} found` : 'Sign in below' }}</small></div>
  </div>

  <h2>Benches, largest first</h2>
  <details v-for="b in benches" :key="b.path" class="panel item">
    <summary>
      <span><strong>{{ b.name }}</strong> <span class="badge" :class="{ on: b.running }">{{ b.running ? '● Running' : '○ Stopped' }}</span>
        <small>{{ b.path }} · last log {{ date(b.last_activity) }}</small></span>
      <b>{{ size(b.size) }}</b>
    </summary>
    <div v-for="(bytes, part) in b.breakdown" :key="part" class="bar">
      <span>{{ part }}</span><div><i :style="{ width: `${b.size ? (100 * bytes) / b.size : 0}%` }"></i></div><b>{{ size(bytes) }}</b>
    </div>
  </details>
  <p v-if="inventory.data && !benches.length">No benches found. Add the folder that holds them below.</p>

  <h2>Databases</h2>
  <form v-if="!db" class="panel login" @submit.prevent="readDatabases">
    <label>User <input v-model="login.user" autocomplete="off" /></label>
    <label>Password <input v-model="login.password" type="password" autocomplete="off" /></label>
    <button class="primary" :disabled="busy || !login.user || !login.password">{{ busy ? 'Reading…' : 'Show databases' }}</button>
    <small>Use the MariaDB root account to see every database. The password is not saved.</small>
  </form>
  <p v-if="error" class="bad" role="alert">⚠ {{ error }}</p>
  <template v-if="db">
    <p v-if="orphans.length" class="finding warning">
      <strong>⚠ {{ orphans.length }} Frappe database(s) match no site, using {{ size(sum(orphans)) }}</strong><br />
      They are often left after a bench folder is deleted. A bench outside the searched folders looks the same, so check and back up before removing anything.</p>
    <label class="check"><input v-model="onlyUnused" type="checkbox" /> Show only databases with no site</label>
    <table>
      <thead><tr><th><span class="sr">Select</span></th><th>Database</th><th>Status</th><th>Site</th><th class="num">Size</th></tr></thead>
      <tbody>
        <tr v-for="d in rows" :key="d.name">
          <td><input v-if="d.status === 'orphan'" v-model="picked" type="checkbox" :value="d.name" :aria-label="`Select ${d.name}`" /></td><td>{{ d.name }}</td><td>{{ statuses[d.status] }}</td>
          <td>{{ d.site || '—' }}</td><td class="num">{{ size(d.size) }}</td></tr>
      </tbody>
    </table>
    <div v-if="picked.length" class="panel confirm">
      <strong>{{ picked.length }} database(s) selected</strong>
      <p>Each one is backed up to <b>benchcraft-backups</b> in your home folder, then dropped.</p>
      <label>Type DELETE to confirm <input v-model="confirm" autocomplete="off" /></label>
      <button class="danger" :disabled="busy || confirm !== 'DELETE'" @click="drop">{{ busy ? 'Backing up and dropping…' : 'Back up and drop' }}</button>
    </div>
  </template>
  <div v-if="dropped" class="finding good" role="status">
    <strong>✓ Dropped {{ dropped.removed.length }} database(s)</strong>
    <p>Backups: {{ dropped.backup }}</p>
    <p v-for="f in dropped.failed" :key="f" class="bad">⚠ {{ f }}</p>
  </div>

  <h2>Search another folder</h2>
  <p><small>Searched: {{ inventory.data?.roots.join(', ') }} (up to four levels deep).</small></p>
  <FolderField v-model="folder" label="Folder that holds benches" />
  <p class="actions">
    <button class="secondary" :disabled="inventory.loading || !folder" @click="include">Add and scan</button>
    <button class="secondary" :disabled="inventory.loading" @click="scan(); db = null">Rescan</button>
  </p>
</template>
