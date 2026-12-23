<script setup>
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { api, newSite, removal, watchRemoval } from './store'
import { inventory } from './inventory'
import { date, size } from './format'
import PageHeader from './PageHeader.vue'
import DangerDialog from './DangerDialog.vue'
import Icon from './Icon.vue'

const data = ref(null)
const loading = ref(false)
const error = ref('')
const search = ref('')
const order = ref('newest')
const limit = ref(30)
const picked = ref([])
const asking = ref(false)
const form = reactive({ confirm: '' })
const busy = ref(false)
const refused = ref('')
const kinds = { database: 'Database', files: 'Public files', 'private-files': 'Private files', site_config_backup: 'Site settings',
  site: 'Site archive', sites: 'Sites archive' }

async function load() {
  loading.value = true
  error.value = ''
  try {
    data.value = await api('backupfiles', { extra_folders: inventory.extra })
    const left = new Set(files.value.map((f) => f.id))
    picked.value = picked.value.filter((id) => left.has(id))
  } catch (e) {
    error.value = e.message
  }
  loading.value = false
}
onMounted(load)
watch(() => removal.task, (t) => t && t.status !== 'running' && load())

const files = computed(() => (data.value?.sets || []).flatMap((s) => s.files))
const shown = computed(() => {
  const text = search.value.trim().toLowerCase()
  const found = (data.value?.sets || []).filter((s) => `${s.name} ${s.folder} ${s.site}`.toLowerCase().includes(text))
  return order.value === 'size' ? [...found].sort((a, b) => b.size - a.size) : found
})
const chosen = computed(() => files.value.filter((f) => picked.value.includes(f.id)))
const total = (list) => list.reduce((sum, f) => sum + f.size, 0)
// Backups that are the latest one of a site, among those about to be deleted.
const lastOnes = computed(() => (data.value?.sets || []).filter((s) => s.newest && s.files.some((f) => picked.value.includes(f.id))).map((s) => s.site))
const database = (set) => set.files.find((f) => f.kind === 'database' && !f.encrypted)
const all = (set) => set.files.every((f) => picked.value.includes(f.id))
function toggle(set) {
  const ids = set.files.map((f) => f.id)
  picked.value = all(set) ? picked.value.filter((id) => !ids.includes(id)) : [...new Set([...picked.value, ...ids])]
}
function ask() {
  form.confirm = ''
  refused.value = ''
  asking.value = true
}
async function remove() {
  busy.value = true
  refused.value = ''
  try {
    removal.task = await api('backupfiles/delete', { ids: picked.value, confirm: form.confirm, extra_folders: inventory.extra })
    watchRemoval()
    asking.value = false
    picked.value = []
  } catch (e) {
    refused.value = e.message
  }
  busy.value = false
}
</script>

<template>
  <PageHeader icon="Backup files" title="Backup files" text="Database and file backups found on this computer.">
    <button class="secondary" :disabled="loading" @click="load">Search again</button>
  </PageHeader>
  <p v-if="error" class="bad" role="alert">⚠ {{ error }}</p>
  <p v-if="loading && !data" role="status">Looking for backups…</p>
  <template v-if="data">
    <div class="stats">
      <div><small>Backups</small><strong>{{ data.sets.length }}</strong></div>
      <div><small>Space they use</small><strong>{{ size(total(files)) }}</strong></div>
      <div><small>Free disk space</small><strong>{{ size(data.free) }}</strong></div>
    </div>
    <div class="filters">
      <input v-model="search" class="search" type="search" placeholder="Search by file name, folder or site" aria-label="Search backups" />
      <select v-model="order" aria-label="Sort backups"><option value="newest">Newest first</option><option value="size">Largest first</option></select>
    </div>
    <p v-if="!shown.length">{{ data.sets.length ? 'No backup matches your search.' : 'No backup files were found.' }}</p>
    <article v-for="s in shown.slice(0, limit)" :key="s.folder + s.name" class="backupset">
      <header>
        <input type="checkbox" :checked="all(s)" :aria-label="`Select all files of ${s.name}`" @change="toggle(s)" />
        <div>
          <strong>{{ s.name }}</strong> <span v-if="s.newest" class="tag good">Newest backup of {{ s.site }}</span>
          <small>{{ date(s.modified) }} · {{ s.folder }}</small>
        </div>
        <b>{{ size(s.size) }}</b>
        <button v-if="database(s)" class="secondary restore" @click="newSite.with = { database: database(s).id }"><Icon name="Sites" />Restore</button>
      </header>
      <label v-for="f in s.files" :key="f.id" :class="{ picked: picked.includes(f.id) }">
        <input v-model="picked" type="checkbox" :value="f.id" />
        <span class="kind">{{ kinds[f.kind] }}<template v-if="f.encrypted"> · encrypted</template></span>
        <span class="file">{{ f.name }}</span>
        <b>{{ size(f.size) }}</b>
      </label>
    </article>
    <p v-if="shown.length > limit"><button class="secondary" @click="limit += 30">Show more ({{ shown.length - limit }} left)</button></p>
    <div v-if="chosen.length" class="panel confirm">
      <strong>{{ chosen.length }} selected · {{ size(total(chosen)) }}</strong>
      <button class="secondary" @click="picked = []">Clear</button>
      <button class="danger" @click="ask">Delete selected</button>
    </div>
  </template>
  <DangerDialog v-if="asking" :title="`Delete ${chosen.length} backup ${chosen.length === 1 ? 'file' : 'files'}`"
    subtitle="Deleted files do not go to the Trash and cannot be recovered." :facts="[['Files', chosen.length], ['Frees', size(total(chosen))]]"
    :form="form" word="DELETE" action="Delete" ready :busy="busy" :error="refused" @close="asking = false" @submit="remove">
    <ul class="deletelist"><li v-for="f in chosen" :key="f.id">{{ f.name }}</li></ul>
    <p v-if="lastOnes.length" class="finding critical">✕ This includes the newest backup of {{ lastOnes.join(', ') }}.</p>
  </DangerDialog>
</template>
