<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { api, state } from './store'
import { inventory, open, scan } from './inventory'
import { size } from './format'
import PageHeader from './PageHeader.vue'
import Icon from './Icon.vue'

const view = ref('3d')
const started = ref([])
const live = ref({})
const picked = ref(null)
const problem = ref('')
const no3d = ref(false)
const box = ref(null)
let scene

const benches = computed(() => (inventory.data?.benches || []).map((b) => {
  const running = live.value[b.path]?.web || started.value.includes(b.path)
  return {
    id: b.path, kind: 'bench', name: b.name, size: b.size, running, path: b.path, apps: b.apps,
    sites: b.sites.map((s) => ({
      id: s.path, kind: 'site', name: s.name, size: s.size, bench: b.name, path: b.path, running,
      database: s.database && {
        id: `db:${s.database}`, kind: 'database', name: s.database, site: s.name,
        size: inventory.db?.databases.find((d) => d.name === s.database)?.size,
      },
    })),
  }
}))
const orphans = computed(() => (inventory.db?.databases || []).filter((d) => d.status === 'orphan')
  .map((d) => ({ id: `db:${d.name}`, kind: 'orphan', name: d.name, size: d.size })))
const items = computed(() => [...benches.value.flatMap((b) => [b, ...b.sites, ...b.sites.map((s) => s.database).filter(Boolean)]),
  ...orphans.value])
const largest = computed(() => Math.max(...benches.value.map((b) => b.size), 1))
const selected = computed(() => items.value.find((i) => i.id === picked.value))
const kinds = { bench: 'Bench', site: 'Site', database: 'Database', orphan: 'Database with no site' }

async function control(action, path) {
  problem.value = ''
  try {
    started.value = await api(`benches/${action}`, { path, extra_folders: inventory.extra })
  } catch (e) {
    problem.value = e.message
  }
}

async function show() {
  scene?.dispose()
  scene = null
  if (view.value !== '3d' || !box.value || !benches.value.length) return
  try {
    // Three.js is only downloaded into memory when this page is opened.
    const { createScene } = await import('./scene.js')
    if (!box.value) return
    scene?.dispose()
    scene = createScene(box.value, (id) => (picked.value = id))
    draw()
  } catch {
    no3d.value = true
    view.value = 'list'
  }
}
const draw = () => scene?.update(benches.value, orphans.value, picked.value)

onMounted(async () => {
  await open()
  started.value = await api('benches/started').catch(() => [])
  live.value = await api('benches/live', { extra_folders: inventory.extra }).catch(() => ({}))
  show()
})
onBeforeUnmount(() => scene?.dispose())
watch([view, box], show, { flush: 'post' })
watch([benches, orphans], () => (scene ? draw() : show()), { flush: 'post' })
watch(picked, () => scene?.select(picked.value))
</script>

<template>
  <PageHeader icon="Infrastructure" title="Infrastructure" text="Your benches, their sites and databases, and how they connect.">
    <button class="secondary" :disabled="inventory.loading" @click="scan">Scan again</button>
  </PageHeader>
  <p v-if="inventory.error" class="bad" role="alert">⚠ {{ inventory.error }}</p>
  <p v-if="problem" class="bad" role="alert">⚠ {{ problem }}</p>
  <p v-if="inventory.loading" role="status">Scanning…</p>
  <p v-if="inventory.data && !benches.length" class="panel empty">No benches found. Create one in New setup, or add its folder on the Storage page.</p>
  <template v-else-if="inventory.data">
    <div class="actions views" role="group" aria-label="View">
      <button :class="view === '3d' ? 'primary' : 'secondary'" :aria-pressed="view === '3d'" :disabled="no3d" @click="view = '3d'">3D map</button>
      <button :class="view === 'list' ? 'primary' : 'secondary'" :aria-pressed="view === 'list'" @click="view = 'list'">List</button>
      <button v-if="view === '3d'" class="secondary reset" @click="scene?.fit()">Reset view</button>
      <span class="muted count">{{ benches.length }} benches · {{ benches.filter((b) => b.running).length }} running</span>
    </div>
    <p v-if="no3d" class="muted">The 3D map is not available on this computer, so the list is shown.</p>
    <div v-if="selected" class="panel details" aria-live="polite">
      <span class="muted">{{ kinds[selected.kind] }}</span>
      <h2>{{ selected.name }}</h2>
      <p v-if="selected.size !== undefined">Uses {{ size(selected.size) }}</p>
      <p v-if="selected.kind === 'bench'">{{ selected.path }}<br />Apps: {{ selected.apps.join(', ') || '—' }}</p>
      <p v-if="selected.kind === 'site'">In bench {{ selected.bench }}</p>
      <p v-if="selected.kind === 'database'">Used by {{ selected.site }}</p>
      <p v-if="selected.kind === 'orphan'">No site in the searched folders uses it. Check before removing.</p>
      <p class="actions">
        <template v-if="selected.kind === 'bench'">
          <button v-if="started.includes(selected.path)" class="secondary" @click="control('stop', selected.path)">Stop</button>
          <button v-else class="primary" :disabled="selected.running" @click="control('start', selected.path)">Start</button>
          <button class="secondary" @click="state.page = 'Benches'">Remove in Benches…</button>
        </template>
        <button v-if="selected.kind === 'orphan'" class="secondary" @click="state.page = 'Storage'">Back up and drop in Storage…</button>
        <button class="link" @click="picked = null">Close</button>
      </p>
    </div>
    <template v-if="view === '3d'">
      <div ref="box" class="scene" role="img" aria-label="3D map of benches, sites and databases. Use the List view with a keyboard or screen reader."></div>
      <p class="legend muted"><span class="key run"></span>Running <span class="key stop"></span>Stopped
        <span class="key orphan"></span>Database with no site · Height shows disk use. Drag to turn, scroll to zoom, click for details. Names that would overlap appear as you zoom in.</p>
    </template>
    <div v-else class="nodes">
      <article v-for="b in benches" :key="b.id" class="bench" :class="{ on: b.running, picked: picked === b.id }">
        <header>
          <button class="title" @click="picked = b.id">{{ b.name }}</button>
          <span class="pill">{{ b.running ? '● Running' : '○ Stopped' }}</span>
        </header>
        <div class="weight"><div class="track"><div :style="{ width: `${(100 * b.size) / largest}%` }"></div></div><b>{{ size(b.size) }}</b></div>
        <ul v-if="b.sites.length">
          <li v-for="s in b.sites" :key="s.id">
            <button class="site" @click="picked = s.id"><Icon name="Sites" /><span>{{ s.name }}</span><small>{{ size(s.size) }}</small></button>
            <button v-if="s.database" class="database" @click="picked = s.database.id"><Icon name="Storage" /><span>{{ s.database.name }}</span>
              <small v-if="s.database.size !== undefined">{{ size(s.database.size) }}</small></button>
          </li>
        </ul>
        <p v-else class="muted">No sites</p>
      </article>
      <article v-if="orphans.length" class="bench orphan">
        <header><strong>Databases with no site</strong><span class="pill">⚠ {{ orphans.length }}</span></header>
        <ul><li v-for="o in orphans" :key="o.id">
          <button class="database" @click="picked = o.id"><Icon name="Storage" /><span>{{ o.name }}</span><small>{{ size(o.size) }}</small></button></li></ul>
      </article>
    </div>
    <p v-if="!inventory.db" class="muted">To include database sizes and databases with no site,
      <button class="link" @click="state.page = 'Storage'">sign in to MariaDB on the Storage page</button>.</p>

  </template>
</template>
