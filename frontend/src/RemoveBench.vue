<script setup>
import { onMounted, reactive, ref } from 'vue'
import { api, removal, watchRemoval } from './store'
import { inventory } from './inventory'
import { size } from './format'

const props = defineProps({ bench: Object })
const emit = defineEmits(['close'])
const info = ref(null)
const form = reactive({ confirm: '', user: 'root', password: '', lose: false, backup: true })
const busy = ref(false)
const error = ref('')
const dialog = ref(null)

onMounted(async () => {
  dialog.value.showModal()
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
  <dialog ref="dialog" aria-labelledby="remove-title" @cancel.prevent="busy || emit('close')">
    <h2 id="remove-title">Remove {{ bench.name }}</h2>
    <p>This deletes <strong>{{ bench.path }}</strong> ({{ size(bench.size) }}) and its site databases.</p>
    <p v-if="!info && !error">Checking the bench…</p>
    <form v-if="info" @submit.prevent="remove">
      <template v-if="info.sites.length">
        <label class="check"><input v-model="form.backup" type="checkbox" /> Save a backup first</label>
        <p v-if="form.backup" class="muted">Site databases and site folders are saved to <strong>benchcraft-backups</strong> in your home
          folder. App code is not saved.</p>
        <p v-else class="finding critical" role="alert">✕ No backup will be made. The databases, uploaded files and earlier backups
          inside this bench are deleted permanently and cannot be recovered.</p>
      </template>
      <p v-if="info.sites.length" class="muted">Sites: {{ info.sites.map((s) => s.name).join(', ') }}</p>
      <div v-if="info.unsaved.length" class="finding critical">
        <strong>✕ Code that exists only here</strong>
        <p v-for="line in info.unsaved" :key="line">{{ line }}</p>
        <label class="check"><input v-model="form.lose" type="checkbox" /> I accept that this code will be lost</label>
      </div>
      <div v-if="info.sites.length" class="login">
        <label>MariaDB user <input v-model="form.user" autocomplete="off" /></label>
        <label>Password <input v-model="form.password" type="password" autocomplete="off" /></label>
      </div>
      <div class="login"><label>Type {{ bench.name }} to confirm <input v-model="form.confirm" autocomplete="off" /></label></div>
    </form>
    <p v-if="error" class="bad" role="alert">⚠ {{ error }}</p>
    <p class="actions end">
      <button class="secondary" :disabled="busy" @click="emit('close')">Cancel</button>
      <button class="danger" :disabled="busy || !info || form.confirm !== bench.name || (info.unsaved.length > 0 && !form.lose) || (info.sites.length > 0 && !form.password)"
        @click="remove">{{ busy ? 'Checking…' : form.backup && info?.sites.length ? 'Back up and remove' : info?.sites.length ? 'Remove without backup' : 'Remove' }}</button>
    </p>
  </dialog>
</template>
