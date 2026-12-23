<script setup>
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { api, newSite, restore, watchRestore } from './store'
import { inventory, open } from './inventory'
import { date, size } from './format'
import Icon from './Icon.vue'

const dialog = ref(null)
const form = reactive({ path: newSite.with.bench || '', site: '', admin_password: '', confirm: '', user: 'root', password: '',
  source: newSite.with.database ? 'backup' : 'empty', database: newSite.with.database || '', extra: [], apps: [], quiet: true, use: true })
const sets = ref(null)
const info = ref(null)
const search = ref('')
const busy = ref(false)
const error = ref('')

const benches = computed(() => inventory.data?.benches || [])
const databases = computed(() => (sets.value || []).flatMap((set) => set.files.filter((f) => f.kind === 'database' && !f.encrypted)
  .map((file) => ({ ...file, set }))))
const shown = computed(() => {
  const text = search.value.trim().toLowerCase()
  const found = databases.value.filter((f) => `${f.name} ${f.set.folder}`.toLowerCase().includes(text))
  // The chosen one stays in the list however the search changes.
  const top = found.slice(0, 40)
  const chosen = databases.value.find((f) => f.id === form.database)
  return chosen && !top.includes(chosen) ? [chosen, ...top] : top
})
const chosen = computed(() => databases.value.find((f) => f.id === form.database))
const extras = computed(() => (chosen.value?.set.files || []).filter((f) => f.kind !== 'database' && !f.encrypted
  && ['files', 'private-files', 'site_config_backup'].includes(f.kind)))
const names = { files: 'Public files', 'private-files': 'Private files', site_config_backup: 'Encryption key of the original site' }
watch(chosen, (file) => (form.extra = file ? extras.value.map((f) => f.id) : []), { immediate: true })

const picked = computed(() => (form.source === 'backup' && chosen.value
  ? [chosen.value, ...extras.value.filter((f) => form.extra.includes(f.id))] : []))
const problem = computed(() => {
  if (!form.path) return 'Choose a bench'
  if (!/^[a-z0-9]([a-z0-9.-]*[a-z0-9])?$/.test(form.site)) return 'Enter a site name in lowercase, such as shop.localhost'
  if (!form.admin_password) return 'Choose an Administrator password'
  if (form.admin_password !== form.confirm) return 'The Administrator passwords do not match'
  if (!form.user || !form.password) return 'Enter the MariaDB password'
  if (form.source === 'backup' && !chosen.value) return 'Choose a database backup'
  return ''
})

watch(() => form.path, async (path) => {
  info.value = null
  form.apps = []
  if (!path) return
  try {
    info.value = await api('restore/info', { path, extra_folders: inventory.extra })
  } catch (e) {
    error.value = e.message
  }
}, { immediate: true })

onMounted(async () => {
  dialog.value.showModal()
  open()
  try {
    sets.value = (await api('backupfiles', { extra_folders: inventory.extra })).sets
  } catch (e) {
    error.value = e.message
  }
})
async function create() {
  busy.value = true
  error.value = ''
  try {
    const { confirm, source, database, extra, ...body } = form
    restore.job = await api('restore', { ...body, apps: source === 'empty' ? form.apps : [],
      files: picked.value.map((f) => f.id), extra_folders: inventory.extra })
    watchRestore()
    newSite.with = null // progress is shown outside this window
  } catch (e) {
    error.value = e.message
    busy.value = false
  }
}
</script>

<template>
  <dialog ref="dialog" class="newsite" aria-labelledby="newsite-title" @cancel.prevent="busy || (newSite.with = null)">
    <header>
      <span class="mark"><Icon name="Sites" /></span>
      <div><h2 id="newsite-title">New site</h2><p>Start empty, or restore a backup into it.</p></div>
    </header>
    <form @submit.prevent="problem || create()">
      <div class="grid">
        <div class="field"><label for="ns-bench">Bench</label>
          <select id="ns-bench" v-model="form.path">
            <option value="" disabled>Choose a bench</option>
            <option v-for="b in benches" :key="b.path" :value="b.path">{{ b.name }} — {{ b.path }}</option>
          </select>
          <small v-if="info">Frappe {{ info.version || '?' }} · {{ info.apps.join(', ') }}</small></div>
        <div class="field"><label for="ns-site">Site name</label>
          <input id="ns-site" v-model.trim="form.site" placeholder="shop.localhost" autocomplete="off" spellcheck="false" /></div>
        <div class="field"><label for="ns-admin">Administrator password</label>
          <input id="ns-admin" v-model="form.admin_password" type="password" autocomplete="new-password" /></div>
        <div class="field"><label for="ns-again">Repeat it</label>
          <input id="ns-again" v-model="form.confirm" type="password" autocomplete="new-password" /></div>
        <div class="field"><label for="ns-user">MariaDB user</label>
          <input id="ns-user" v-model="form.user" autocomplete="off" /></div>
        <div class="field"><label for="ns-password">MariaDB password</label>
          <input id="ns-password" v-model="form.password" type="password" autocomplete="off" /></div>
      </div>

      <fieldset class="choices two-up">
        <legend>Start from</legend>
        <label :class="{ picked: form.source === 'empty' }">
          <input v-model="form.source" type="radio" value="empty" />
          <span><strong>Empty site</strong><small>A fresh site with the apps you tick.</small></span></label>
        <label :class="{ picked: form.source === 'backup' }">
          <input v-model="form.source" type="radio" value="backup" />
          <span><strong>Restore a backup</strong><small>Data and files from a backup on this computer.</small></span></label>
      </fieldset>

      <div v-if="form.source === 'empty' && info" class="appchecks">
        <label v-for="a in info.apps.filter((x) => x !== 'frappe')" :key="a"><input v-model="form.apps" type="checkbox" :value="a" /> {{ a }}</label>
      </div>

      <template v-if="form.source === 'backup'">
        <input v-model="search" class="search" type="search" placeholder="Search backups by name or folder" aria-label="Search backups" />
        <p v-if="!sets && !error" role="status">Looking for backups…</p>
        <p v-else-if="sets && !databases.length">No database backup was found in your home folder.</p>
        <ul v-else class="backuplist">
          <li v-for="f in shown" :key="f.id"><label :class="{ picked: form.database === f.id }">
            <input v-model="form.database" type="radio" name="database" :value="f.id" />
            <span><strong>{{ f.name }}</strong><small>{{ date(f.modified) }} · {{ f.set.folder }}</small></span>
            <b>{{ size(f.size) }}</b></label></li>
        </ul>
        <div v-if="chosen" class="extras">
          <label v-for="f in extras" :key="f.id"><input v-model="form.extra" type="checkbox" :value="f.id" />
            {{ names[f.kind] }} <small>{{ size(f.size) }}</small></label>
          <label><input v-model="form.quiet" type="checkbox" /> Turn off scheduled jobs and outgoing email
            <small>Recommended for a copy of a live site</small></label>
          <p v-if="info" class="muted">Backup files: {{ size(picked.reduce((n, f) => n + f.size, 0)) }}. Free disk space: {{ size(info.free) }}.
            A database grows several times when loaded.</p>
        </div>
      </template>

      <div class="extras">
        <label><input v-model="form.use" type="checkbox" /> Open this site when the bench runs
          <small>A development bench shows one site at a time. Untick to keep the current one.</small></label>
      </div>
      <p v-if="error" class="finding critical" role="alert">⚠ {{ error }}</p>
      <p class="actions end">
        <small class="muted why">{{ problem }}</small>
        <button type="button" class="secondary" :disabled="busy" @click="newSite.with = null">Cancel</button>
        <button class="primary" :disabled="busy || !!problem">{{ busy ? 'Checking…' : form.source === 'backup' ? 'Create and restore' : 'Create site' }}</button>
      </p>
    </form>
  </dialog>
</template>
