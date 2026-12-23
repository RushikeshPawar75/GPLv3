<script setup>
import { reactive, ref } from 'vue'
import { api, removal, watchRemoval } from './store'
import { inventory } from './inventory'
import { size } from './format'
import DangerDialog from './DangerDialog.vue'

const props = defineProps({ site: Object })
const emit = defineEmits(['close'])
const form = reactive({ confirm: '', user: 'root', password: '', backup: true })
const busy = ref(false)
const error = ref('')
const facts = [['Bench', props.site.bench.name], ['Database', props.site.database || 'Not set'], ['Files', size(props.site.size)]]

async function drop() {
  busy.value = true
  error.value = ''
  try {
    removal.task = await api('sites/drop', { ...form, site: props.site.name, path: props.site.bench.path, extra_folders: inventory.extra })
    watchRemoval()
    emit('close')
  } catch (e) {
    error.value = e.message
    busy.value = false
  }
}
</script>

<template>
  <DangerDialog :title="`Drop ${site.name}`" subtitle="The site's database and files are deleted. The bench and its apps stay."
    :facts="facts" :form="form" :word="site.name" action="Drop" login choice ready :busy="busy" :error="error"
    saved="The database and the site folder go to benchcraft-backups in your home folder." @close="emit('close')" @submit="drop" />
</template>
