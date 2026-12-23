<script>
import { ref as kept } from 'vue'
// Kept while the app is open, so returning to this page is instant.
const items = kept(null)
const checked = kept(null)
</script>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { api } from './store'
import { inventory } from './inventory'
import { size } from './format'
import PageHeader from './PageHeader.vue'

const picked = ref([])
const confirm = ref('')
const busy = ref('')
const error = ref('')
const result = ref(null)

async function find() {
  busy.value = 'Looking for unwanted files…'
  error.value = ''
  picked.value = []
  confirm.value = ''
  try {
    items.value = await api('cleanup/scan', { extra_folders: inventory.extra })
    checked.value = new Date()
  } catch (e) {
    error.value = e.message
  }
  busy.value = ''
}
async function remove() {
  busy.value = 'Deleting…'
  error.value = ''
  try {
    result.value = await api('cleanup', { ids: picked.value, confirm: confirm.value, extra_folders: inventory.extra })
    inventory.data = null // sizes changed
    await find()
  } catch (e) {
    error.value = e.message
    busy.value = ''
  }
}
onMounted(() => items.value || find())

const total = (list) => list.reduce((sum, i) => sum + i.size, 0)
const chosen = computed(() => (items.value || []).filter((i) => picked.value.includes(i.id)))
const groups = computed(() => {
  const found = {}
  for (const i of items.value || []) (found[i.kind] ||= { ...i, list: [] }).list.push(i)
  return Object.values(found).sort((a, b) => total(b.list) - total(a.list))
})
const risks = { safe: '✓ Safe', rebuild: '⚠ Needs reinstall', permanent: '✕ Permanent' }
const selectSafe = () => (picked.value = items.value.filter((i) => i.risk === 'safe' && !i.blocked).map((i) => i.id))
</script>

<template>
  <PageHeader icon="Cleanup" title="Cleanup" text="Free disk space. Nothing is deleted until you select it and confirm." />
  <p v-if="error" class="bad" role="alert">⚠ {{ error }}</p>
  <div v-if="result" class="finding good" role="status">
    <strong>✓ Freed {{ size(result.freed) }}</strong>
    <p v-for="f in result.failed" :key="f" class="bad">⚠ {{ f }}</p>
  </div>
  <p v-if="busy" role="status">{{ busy }}</p>
  <template v-else-if="items">
    <p v-if="!items.length">Nothing to clean.</p>
    <template v-else>
      <p>Found up to <strong>{{ size(total(items)) }}</strong>. Files shared between folders free less than shown.
        <span class="muted">Checked at {{ checked.toLocaleTimeString() }}.</span></p>
      <p class="actions"><button class="secondary" @click="selectSafe">Select all safe</button>
        <button class="secondary" @click="picked = []">Clear</button><button class="secondary" @click="find">Look again</button></p>
      <details v-for="g in groups" :key="g.kind" class="panel item">
        <summary>
          <span><strong>{{ g.title }}</strong> <span class="badge" :class="g.risk">{{ risks[g.risk] }}</span><small>{{ g.about }}</small></span>
          <b>{{ size(total(g.list)) }}</b>
        </summary>
        <label v-for="i in g.list" :key="i.id" class="pick">
          <input v-model="picked" type="checkbox" :value="i.id" :disabled="!!i.blocked" />
          <span>{{ i.label }}<small>{{ i.blocked || i.path }}</small></span><b>{{ size(i.size) }}</b>
        </label>
      </details>
      <div v-if="chosen.length" class="panel confirm">
        <strong>{{ chosen.length }} selected, {{ size(total(chosen)) }}</strong>
        <p v-if="chosen.some((i) => i.risk === 'permanent')" class="bad">⚠ This includes items that cannot be recovered.</p>
        <label>Type DELETE to confirm <input v-model="confirm" autocomplete="off" /></label>
        <button class="primary" :disabled="confirm !== 'DELETE'" @click="remove">Delete selected</button>
      </div>
    </template>
  </template>
</template>
