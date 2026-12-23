<script>
import { ref as kept } from 'vue'
// Kept while the app is open: the last reading shows at once and is then refreshed.
const data = kept(null)
</script>

<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { api } from './store'
import { inventory } from './inventory'
import { size } from './format'
import Icon from './Icon.vue'
import PageHeader from './PageHeader.vue'
import Fixes from './Fixes.vue'

const picked = ref([])
const error = ref('')
const note = ref('')
const busy = ref(false)
const confirming = ref(null) // 'stop' or 'force'
const stubborn = ref([]) // ids that did not close
let timer
let alive = true

const groups = [['app', 'Apps', 'Apps'], ['bench', 'Benches', 'Benches'], ['backup', 'Backups running now', 'Backups'],
  ['service', 'Services', 'System setup'], ['system', 'Locked: needed to keep running', 'Settings']]
const extra = () => ({ extra_folders: inventory.extra })

async function refresh() {
  clearTimeout(timer)
  try {
    data.value = await api('performance', extra())
    const there = new Set(data.value.items.filter((i) => !i.locked && i.running).map((i) => i.id))
    picked.value = picked.value.filter((id) => there.has(id))
  } catch (e) {
    error.value = e.message
  }
  // The list holds still while the user is deciding.
  if (alive) timer = setTimeout(() => (confirming.value || busy.value ? (timer = setTimeout(refresh, 2000)) : refresh()), 6000)
}
onMounted(refresh)
onUnmounted(() => {
  alive = false
  clearTimeout(timer)
})

const chosen = computed(() => (data.value?.items || []).filter((i) => picked.value.includes(i.id)))
const expected = computed(() => chosen.value.reduce((sum, i) => sum + i.memory, 0))
const stoppedServices = computed(() => (data.value?.items || []).filter((i) => i.kind === 'service' && !i.running))
const shown = (kind) => (data.value?.items || []).filter((i) => i.kind === kind && (kind !== 'service' || i.running))
const share = (i) => (data.value ? Math.min((100 * i.memory) / data.value.memory.total, 100) : 0)

async function run(force) {
  busy.value = true
  error.value = note.value = ''
  const ids = force ? stubborn.value : picked.value
  try {
    const result = await api('performance/stop', { ids, force, confirm: true, ...extra() })
    stubborn.value = ids.filter((id) => result.remaining.includes(data.value.items.find((i) => i.id === id)?.name))
    note.value = result.stopped.length ? `✓ Stopped: ${result.stopped.join(', ')}` : ''
    picked.value = []
  } catch (e) {
    error.value = e.message
  }
  confirming.value = null
  busy.value = false
  refresh()
}
async function start(id) {
  error.value = ''
  try {
    await api('performance/start', { name: id.slice(8) })
  } catch (e) {
    error.value = e.message
  }
  refresh()
}
async function saveMode() {
  await api('performance/work-mode', { ids: picked.value })
  data.value.work_mode = [...picked.value]
  note.value = '✓ Saved. Next time, “Tick my work-mode list” selects these; you still confirm.'
}
function useMode() {
  const there = new Set(data.value.items.filter((i) => !i.locked && i.running).map((i) => i.id))
  picked.value = data.value.work_mode.filter((id) => there.has(id))
  if (!picked.value.length) note.value = 'Nothing on your list is running now.'
}
const name = (id) => data.value.items.find((i) => i.id === id)?.name
</script>

<template>
  <PageHeader icon="Performance" title="Performance" text="See what is using your computer, and choose what to close or stop.">
    <button v-if="data?.work_mode.length" class="secondary" @click="useMode">Tick my work-mode list</button>
  </PageHeader>
  <p v-if="error" class="bad" role="alert">⚠ {{ error }}</p>
  <p v-if="note" class="finding good" role="status">{{ note }}</p>
  <div v-if="stubborn.length && data" class="finding warning" role="alert">
    <strong>⚠ Still running: {{ stubborn.map(name).filter(Boolean).join(', ') }}</strong>
    <p>It may be waiting for you to save something. Look at its window first. Forcing it closed loses unsaved work.</p>
    <p class="actions">
      <button v-if="confirming !== 'force'" class="secondary" @click="confirming = 'force'">Force close…</button>
      <button v-else class="danger" :disabled="busy" @click="run(true)">Yes, force close and lose unsaved work</button>
      <button class="link" @click="stubborn = []; confirming = null">Leave running</button>
    </p>
  </div>
  <p v-if="!data" class="lead">Looking at what is running…</p>
  <template v-else>
    <p class="lead">{{ size(data.memory.available) }} of {{ size(data.memory.total) }} memory is free · swap {{ size(data.swap.used) }} of
      {{ size(data.swap.total) }} used. Nothing is closed unless you tick it and confirm.</p>

    <template v-for="[kind, title, icon] in groups" :key="kind">
      <template v-if="shown(kind).length">
        <h2>{{ title }}</h2>
        <ul class="usage">
          <li v-for="i in shown(kind)" :key="i.id" :class="{ picked: picked.includes(i.id), locked: i.locked }">
            <label>
              <input v-model="picked" type="checkbox" :value="i.id" :disabled="i.locked" />
              <span class="chip"><Icon :name="icon" /></span>
              <span class="what"><strong>{{ i.name }}</strong><small>{{ i.about }}</small></span>
              <span class="amount"><b>{{ i.memory ? size(i.memory) : '—' }}</b>
                <small v-if="i.cpu !== null">{{ i.cpu.toFixed(1) }}% processor</small></span>
              <span class="track"><span :style="{ width: `${share(i)}%` }"></span></span>
            </label>
          </li>
        </ul>
      </template>
    </template>

    <template v-if="stoppedServices.length">
      <h2>Stopped services</h2>
      <ul class="usage">
        <li v-for="s in stoppedServices" :key="s.id" class="stopped">
          <span class="what"><strong>{{ s.name }}</strong><small>{{ s.about }}</small></span>
          <button class="secondary" @click="start(s.id)">Start</button>
        </li>
      </ul>
    </template>

    <div v-if="picked.length" class="panel confirm" role="region" aria-label="Your selection">
      <strong>{{ picked.length }} selected · about {{ size(expected) }} of memory</strong>
      <template v-if="confirming === 'stop'">
        <p>This will close or stop: <b>{{ chosen.map((i) => i.name).join(', ') }}</b>. Save your work first.</p>
        <p v-for="i in chosen.filter((c) => c.kind === 'service')" :key="i.id" class="state warning">⚠ {{ i.name }}: {{ i.about }}</p>
        <button class="danger" :disabled="busy" @click="run(false)">{{ busy ? 'Stopping…' : 'Yes, close and stop these' }}</button>
        <button class="secondary" :disabled="busy" @click="confirming = null">Go back</button>
      </template>
      <template v-else>
        <button class="primary" @click="confirming = 'stop'">Review and stop…</button>
        <button class="secondary" @click="saveMode">Save as work-mode list</button>
        <button class="link" @click="picked = []">Clear</button>
      </template>
    </div>

    <Fixes />
  </template>
</template>
