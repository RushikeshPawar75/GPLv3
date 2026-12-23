<script setup>
import { onMounted, ref, useId, watch } from 'vue'
import { api } from './store'

defineProps({ label: String, error: String })
const model = defineModel()
const id = useId()
const folders = ref([])
const exists = ref(true)
const open = ref(false)
const on = ref(-1)
const naming = ref(false)
const name = ref('')
const problem = ref('')
let latest = 0

async function refresh() {
  const request = ++latest
  problem.value = ''
  if (!model.value) {
    folders.value = []
    exists.value = false
    return
  }
  try {
    const found = await api(`folders?path=${encodeURIComponent(model.value)}`)
    if (request !== latest) return
    folders.value = found.folders
    exists.value = found.exists
  } catch {
    if (request === latest) folders.value = []
  }
  on.value = -1
}
watch(model, refresh)
onMounted(refresh)

function choose(path) {
  model.value = `${path}/` // trailing slash lists the next level
  on.value = -1
}
function leave() {
  open.value = false
  if (model.value.length > 1) model.value = model.value.replace(/\/+$/, '')
}
function key(event) {
  if (event.key === 'Escape') open.value = false
  else if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
    event.preventDefault()
    open.value = true
    const n = folders.value.length
    if (n) on.value = (on.value + (event.key === 'ArrowDown' ? 1 : n)) % n
  } else if (event.key === 'Enter' && open.value && on.value >= 0) {
    event.preventDefault()
    choose(folders.value[on.value])
  }
}
async function create(path) {
  problem.value = ''
  try {
    const made = await api('folders', { path })
    naming.value = false
    name.value = ''
    if (model.value === made.path) refresh()
    else model.value = made.path
  } catch (e) {
    problem.value = e.message
  }
}
const createNamed = () => {
  const clean = name.value.trim()
  if (!clean || clean.includes('/')) return (problem.value = 'Enter a folder name without /')
  create(`${model.value.replace(/\/+$/, '')}/${clean}`)
}
</script>

<template>
  <div class="field folder">
    <label :for="id">{{ label }}</label>
    <div class="row">
      <input :id="id" v-model="model" role="combobox" :aria-expanded="open && folders.length > 0" :aria-controls="`${id}-list`"
        spellcheck="false" autocomplete="off" :aria-invalid="!!error"
        @focus="open = true; refresh()" @input="open = true" @keydown="key" @blur="leave" />
      <button type="button" class="secondary" @click="naming = !naming">+ New folder</button>
    </div>
    <div style="position: relative">
      <ul v-if="open && folders.length" :id="`${id}-list`" class="suggest" role="listbox">
        <li v-for="(f, i) in folders" :key="f" role="option" :aria-selected="i === on" :class="{ on: i === on }"
          @mousedown.prevent="choose(f)">📁 {{ f }}</li>
      </ul>
    </div>
    <div v-if="naming" class="newfolder">
      <input v-model="name" aria-label="New folder name" placeholder="New folder name" @keydown.enter="createNamed" />
      <button type="button" class="primary" @click="createNamed">Create</button>
    </div>
    <small v-if="error" class="bad">⚠ {{ error }}</small>
    <small v-else-if="!model"></small>
    <small v-else-if="exists">✓ Folder exists</small>
    <small v-else>This folder does not exist yet.
      <button type="button" class="link" @click="create(model)">Create folder</button></small>
    <small v-if="problem" class="bad" role="alert">⚠ {{ problem }}</small>
  </div>
</template>
