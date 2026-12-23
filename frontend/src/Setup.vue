<script setup>
import { defineAsyncComponent, computed, onMounted, onUnmounted, ref } from 'vue'
import { api } from './store'
import PageHeader from './PageHeader.vue'
import Pipeline from './Pipeline.vue'
const Terminal = defineAsyncComponent(() => import('./Terminal.vue'))

const data = ref(null)
const password = ref('')
const confirm = ref('')
const database = ref(null)
const error = ref('')
let timer
let alive = true

async function refresh() {
  clearTimeout(timer)
  try {
    data.value = await api('prepare')
    if (database.value === null) database.value = data.value.needs_database
  } catch (e) {
    error.value = e.message
  }
  if (alive && data.value?.job?.status === 'running') timer = setTimeout(refresh, 1000)
}
async function call(path, body) {
  error.value = ''
  try {
    await api(path, body, 'POST')
    password.value = confirm.value = ''
  } catch (e) {
    error.value = e.message
  }
  refresh()
}
onMounted(refresh)
onUnmounted(() => {
  alive = false
  clearTimeout(timer)
})

const job = computed(() => data.value?.job)
const problem = computed(() => {
  if (!database.value) return ''
  if (password.value.length < 1) return 'Choose a database password'
  if (/['\\]/.test(password.value)) return "Do not use ' or \\ in the password"
  return password.value === confirm.value ? '' : 'Passwords do not match'
})
const copied = ref('')
async function copy(text) {
  try {
    await navigator.clipboard.writeText(text)
    copied.value = text
  } catch {
    error.value = 'Could not copy. Select the text and copy it.'
  }
}
</script>

<template>
  <PageHeader icon="System setup" title="System setup" text="Get a new computer ready for Frappe and ERPNext." />
  <p v-if="error" class="bad" role="alert">⚠ {{ error }}</p>
  <p v-if="!data">Checking this computer…</p>
  <template v-else>
    <p><strong>{{ data.os }}</strong></p>
    <p v-if="!data.supported" class="finding warning">⚠ BenchCraft is tested on Ubuntu 22.04, 24.04 and 26.04. Setup may fail on this system.</p>
    <table>
      <tbody>
        <tr v-for="i in data.items" :key="i.name"><th scope="row">{{ i.name }}</th>
          <td><span class="badge" :class="i.ok ? 'safe' : 'rebuild'">{{ i.ok ? '✓ Ready' : '⚠ Missing' }}</span></td>
          <td>{{ i.detail }}
            <div v-if="!i.ok" class="fix">
              <small>Fix: press <b>Set up this computer</b> below<template v-if="i.fix">, or run this in a terminal:</template></small>
              <template v-if="i.fix"><code>{{ i.fix }}</code>
                <button class="secondary" @click="copy(i.fix)">{{ copied === i.fix ? '✓ Copied' : 'Copy' }}</button></template>
            </div>
          </td></tr>
      </tbody>
    </table>

    <template v-if="job">
      <h2 aria-live="polite">{{ { running: 'Setting up…', done: 'Setup complete', failed: 'Setup stopped', cancelled: 'Cancelled' }[job.status] }}</h2>
      <progress :value="job.progress" max="100" aria-label="Progress"></progress>
      <Pipeline :steps="job.steps" />
      <p v-if="job.result.error" class="finding critical" role="alert">⚠ {{ job.result.error }}</p>
      <Terminal :lines="job.logs" :total="job.total" :id="job.id" />
      <p class="actions">
        <button v-if="job.status === 'running'" class="secondary" :disabled="job.locked" @click="call('prepare/cancel', {})">Cancel</button>
        <button v-else-if="job.status !== 'done'" class="primary" @click="call('prepare/retry', {})">Retry</button>
      </p>
    </template>

    <template v-if="job?.status !== 'running'">
      <p v-if="data.ready" class="finding good"><strong>✓ This computer is ready.</strong> Open <strong>New setup</strong> to install ERPNext.</p>
      <div class="panel">
        <label class="check"><input v-model="database" type="checkbox" /> Prepare the database (sets the MariaDB root password)</label>
        <p class="muted">For a new computer. If MariaDB already has a password you use, leave this off.</p>
        <div v-if="database" class="login">
          <label>New database password <input v-model="password" type="password" autocomplete="off" /></label>
          <label>Confirm <input v-model="confirm" type="password" autocomplete="off" /></label>
          <small v-if="problem">{{ problem }}</small>
        </div>
        <p class="muted">Needs internet. Ubuntu will ask for your computer password.</p>
        <button class="primary" :disabled="!!problem || (data.ready && !database)"
          @click="call('prepare', { db_password: database ? password : '' })">Set up this computer</button>
      </div>
    </template>
  </template>
</template>
