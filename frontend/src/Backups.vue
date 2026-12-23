<script setup>
import { computed, onMounted, onUnmounted, reactive, ref } from 'vue'
import { api } from './store'
import { inventory } from './inventory'
import { size } from './format'
import FolderField from './FolderField.vue'
import PageHeader from './PageHeader.vue'

const data = ref(null)
const form = reactive({ time: '13:00', keep_daily: 7, keep_weekly: 4, copy_to: '', benches: {} })
const review = ref(null)
const error = ref('')
const note = ref('')
const busy = ref(false)
const testing = ref(null)
const login = reactive({ user: 'root', password: '' })
const waiting = ref({})
let timer
let alive = true
let loaded = false

const extra = () => ({ extra_folders: inventory.extra })
const schedules = [['off', 'Off'], ['6h', 'Every 6 hours'], ['daily', 'Daily'], ['weekly', 'Weekly']]

async function refresh() {
  clearTimeout(timer)
  try {
    data.value = await api('backups', extra())
    if (!loaded) {
      const { benches, ...rest } = data.value.settings
      Object.assign(form, rest)
      for (const b of data.value.benches) form.benches[b.path] = benches[b.path] || b.suggested
      loaded = true
    }
    for (const b of data.value.benches) if ((b.last.when || 0) > waiting.value[b.path]) delete waiting.value[b.path]
  } catch (e) {
    error.value = e.message
  }
  if (alive && Object.keys(waiting.value).length) timer = setTimeout(refresh, 3000)
}
onMounted(refresh)
onUnmounted(() => {
  alive = false
  clearTimeout(timer)
})

async function attempt(work) {
  busy.value = true
  error.value = note.value = ''
  try {
    await work()
  } catch (e) {
    error.value = e.message
  }
  busy.value = false
}
const values = () => ({ ...form, keep_daily: Number(form.keep_daily), keep_weekly: Number(form.keep_weekly), ...extra() })
const check = () => attempt(async () => (review.value = await api('backups/preview', values())))
const apply = () => attempt(async () => {
  const result = await api('backups/apply', values())
  note.value = `Schedule saved. Your earlier crontab is kept at ${result.saved_crontab}.`
  review.value = null
  await refresh()
})
const putBack = () => attempt(async () => {
  const result = await api('backups/restore-jobs', {}, 'POST')
  note.value = `${result.restored} earlier backup job(s) put back, and this schedule removed.`
  await refresh()
})
const now = (b) => attempt(async () => {
  waiting.value[b.path] = Date.now() / 1000 - 2
  await api('backups/run', { path: b.path, ...extra() })
  timer = setTimeout(refresh, 3000)
})
const test = () => attempt(async () => {
  const b = testing.value
  const result = await api('backups/test', { path: b.path, ...login, ...extra() })
  note.value = `${b.name}: ${result.file} restored correctly (${result.tables} tables), and the test database was removed.`
  testing.value = null
  login.password = ''
  await refresh()
})
const active = computed(() => Object.values(form.benches).filter((v) => v !== 'off').length)
const setAll = (every) => {
  for (const b of data.value.benches) form.benches[b.path] = every
}
const when = (t) => (t ? new Date(t * 1000).toLocaleString(undefined, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }) : 'Never')
</script>

<template>
  <PageHeader icon="Backups" title="Backups" text="One bench at a time, at low priority, on the schedule you choose." />
  <p v-if="error" class="bad" role="alert">⚠ {{ error }}</p>
  <p v-if="note" class="finding good" role="status">✓ {{ note }}</p>
  <p v-if="!data" class="lead">Reading your benches and crontab…</p>
  <template v-else>
    <p v-if="data.old_jobs" class="finding warning"><strong>⚠ {{ data.old_jobs }} separate backup job(s) are in your crontab</strong><br />
      Jobs set for the same time all run together. Saving a schedule below replaces them with one queue.</p>
    <p v-else-if="data.scheduled" class="finding good"><strong>✓ The BenchCraft backup queue is on.</strong></p>

    <div class="panel settings">
      <label>Time <input v-model="form.time" type="time" /></label>
      <label>Daily copies to keep <input v-model="form.keep_daily" type="number" min="1" max="90" /></label>
      <label>Weekly copies to keep <input v-model="form.keep_weekly" type="number" min="0" max="52" /></label>
      <div class="copy"><FolderField v-model="form.copy_to" label="Second copy (a drive or folder, optional)" />
        <small>Backups hold your data and site passwords, so use a drive only you control.</small></div>
    </div>

    <div class="actions views">
      <button class="secondary" @click="setAll('off')">All off</button>
      <button class="secondary" @click="setAll('weekly')">All weekly</button>
      <span class="muted count">{{ active }} of {{ data.benches.length }} benches scheduled</span>
    </div>
    <p v-if="!data.benches.length" class="panel empty">No benches found. Add their folder on the Storage page.</p>
    <div v-else class="tablewrap">
      <table>
        <thead><tr><th>Bench</th><th>Back up</th><th>Last backup</th><th>Next</th><th class="num">Kept</th><th><span class="sr">Actions</span></th></tr></thead>
        <tbody>
          <tr v-for="b in data.benches" :key="b.path">
            <td :title="b.path"><strong>{{ b.name }}</strong><small class="path">{{ b.path }}</small></td>
            <td><select v-model="form.benches[b.path]" :aria-label="`Schedule for ${b.name}`">
              <option v-for="[value, label] in schedules" :key="value" :value="value">{{ label }}</option></select></td>
            <td>
              <span v-if="b.last.when && !b.last.ok" class="bad">✕ Failed {{ when(b.last.when) }}<small>{{ b.last.error }}</small></span>
              <span v-else>{{ when(b.last.good) }}<small v-if="b.last.seconds !== undefined">took {{ b.last.seconds }} s</small></span>
              <small v-if="b.last.tested">restore tested {{ when(b.last.tested) }}</small>
            </td>
            <td>{{ b.every === 'off' ? '—' : b.next * 1000 <= Date.now() + 60000 ? 'Within the hour' : when(b.next) }}</td>
            <td class="num">{{ size(b.bytes) }}<small>{{ b.files }} files</small></td>
            <td><div class="rowactions stack">
              <button class="secondary" :disabled="!!waiting[b.path]" @click="now(b)">{{ waiting[b.path] ? 'Running…' : 'Back up now' }}</button>
              <button class="link" :disabled="!b.files" @click="testing = b">Test restore</button>
            </div></td>
          </tr>
        </tbody>
      </table>
    </div>

    <form v-if="testing" class="panel login" @submit.prevent="test">
      <strong>Test the newest backup of {{ testing.name }}</strong>
      <label>Database user <input v-model="login.user" autocomplete="off" /></label>
      <label>Password <input v-model="login.password" type="password" autocomplete="off" /></label>
      <button class="primary" :disabled="busy || !login.password">{{ busy ? 'Restoring…' : 'Run test' }}</button>
      <button type="button" class="secondary" @click="testing = null">Cancel</button>
      <small>It loads the backup into a new temporary database, counts the tables and deletes that database. Your sites are not touched.</small>
    </form>

    <div v-if="review" class="panel confirm">
      <strong>Saving this will:</strong>
      <p v-if="review.old_jobs">• Replace {{ review.old_jobs }} backup job(s) in your crontab with one queue. A copy of the crontab is saved first.</p>
      <p v-if="review.missing.length" class="state warning">• {{ review.missing.length }} of those jobs point to folders that are not there.</p>
      <p v-if="review.kept">• Leave {{ review.kept }} job(s) as they are, because their bench is not in this list.</p>
      <p v-if="active < data.benches.length" class="state warning">• {{ data.benches.length - active }} bench(es) set to Off get no automatic backup.</p>
      <p v-if="review.delete_files" class="state warning">• At each bench's next backup, delete {{ review.delete_files }} old backup file(s)
        ({{ size(review.delete_bytes) }}) that your keep numbers no longer cover.</p>
      <button class="primary" :disabled="busy" @click="apply">Yes, save the schedule</button>
      <button class="secondary" @click="review = null">Go back</button>
    </div>
    <p v-else class="actions">
      <button class="primary" :disabled="busy" @click="check">Review and save…</button>
      <button v-if="data.removed_jobs" class="secondary" :disabled="busy" @click="putBack">Put my earlier jobs back</button>
    </p>
  </template>
</template>
