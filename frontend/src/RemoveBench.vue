<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { api, removal, watchRemoval } from './store'
import { inventory } from './inventory'
import { size } from './format'
import DangerDialog from './DangerDialog.vue'

const props = defineProps({ bench: Object })
const emit = defineEmits(['close'])
const info = ref(null)
const form = reactive({ confirm: '', user: 'root', password: '', lose: false, backup: true })
const busy = ref(false)
const error = ref('')
const hasSites = computed(() => !!info.value?.sites.length)
const facts = computed(() => [
  ['Folder', props.bench.path],
  ['Size', size(props.bench.size)],
  ...(info.value ? [['Sites', info.value.sites.map((s) => s.name).join(', ') || 'None']] : []),
])

onMounted(async () => {
  try {
    info.value = await api('benches/check', { path: props.bench.path, extra_folders: inventory.extra })
  } catch (e) {
    error.value = e.message
  }
})
async function remove() {
  busy.value = true
  error.value = ''
  try {
    const { lose, ...body } = form
    removal.task = await api('benches/remove', { ...body, path: props.bench.path, extra_folders: inventory.extra })
    watchRemoval()
    emit('close') // the progress is shown outside this dialog
  } catch (e) {
    error.value = e.message
    busy.value = false
  }
}
</script>

<template>
  <DangerDialog :title="`Remove ${bench.name}`" subtitle="The bench folder and its site databases are deleted." :facts="facts"
    :form="form" :word="bench.name" action="Remove" :login="hasSites" :choice="hasSites" :ready="!!info" :busy="busy" :error="error"
    :blocked="!!info?.unsaved.length && !form.lose"
    saved="Site databases and site folders go to benchcraft-backups in your home folder. App code is not saved."
    @close="emit('close')" @submit="remove">
    <div v-if="info?.unsaved.length" class="finding critical">
      <strong>✕ Code that exists only here</strong>
      <p v-for="line in info.unsaved" :key="line">{{ line }}</p>
      <label class="check"><input v-model="form.lose" type="checkbox" /> I accept that this code will be lost</label>
    </div>
  </DangerDialog>
</template>
