<script setup>
import { defineAsyncComponent, computed, onMounted, ref } from 'vue'
import { api, allApps, form, payload, state, watchJob } from '../store'
import Pipeline from '../Pipeline.vue'
const Terminal = defineAsyncComponent(() => import('../Terminal.vue'))

const busy = ref(false)
const problem = ref('')
const started = ref([])

const summary = computed(() => [
  ['Version', state.catalog.versions.find((v) => v.id === form.version).label],
  ['Frappe', form.refs.frappe],
  ['Bench', `${form.bench_path}/${form.bench_name}`],
  ['Backups', form.backup_path],
  ['Files', form.files_path],
  ['Apps', [...allApps.value.filter((a) => form.apps.includes(a.id)).map((a) => `${a.name} (${form.refs[a.id]})`),
    ...form.custom_apps.map((c) => `${c.url} (${c.branch})`)].join(', ') || 'Frappe only'],
  ['Site', form.site_name],
  ['Data', form.data_mode === 'auto' ? `Demo data for ${form.company_name}` : 'Manual setup'],
])

async function call(path, body) {
  busy.value = true
  problem.value = ''
  try {
    state.job = await api(path, body, 'POST')
    if (state.job.status === 'running') watchJob()
  } catch (e) {
    problem.value = e.message
  }
  busy.value = false
}

const running = computed(() => started.value.includes(state.job?.result.bench))
const time = (s) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`
async function bench(action) {
  problem.value = ''
  try {
    started.value = await api(`benches/${action}`, { path: state.job.result.bench })
  } catch (e) {
    problem.value = e.message
  }
}
onMounted(async () => (started.value = await api('benches/started')))

function startOver() {
  state.job = null
  state.step = state.reached = 0
}
</script>

<template>
  <template v-if="!state.job">
    <h1>Review and create</h1>
    <p class="lead">Check the details, then start.</p>
    <dl class="panel">
      <template v-for="[k, v] in summary" :key="k"><dt>{{ k }}</dt><dd>{{ v }}</dd></template>
    </dl>
    <p class="muted">A real installation takes several minutes and needs internet. Keep BenchCraft open until it finishes.</p>
    <footer>
      <button class="secondary" @click="state.step = 3">Back</button>
      <button class="primary" :disabled="busy" @click="call('job', payload())">Create setup</button>
    </footer>
  </template>
  <template v-else>
    <h1 aria-live="polite">{{ { running: 'Creating your setup…', done: 'Your setup is ready', failed: 'Something went wrong', cancelled: 'Cancelled' }[state.job.status] }}</h1>
    <p class="muted">{{ state.job.progress }}% · {{ time(state.job.elapsed) }} elapsed</p>
    <progress :value="state.job.progress" max="100" aria-label="Progress"></progress>
    <div v-if="state.job.status === 'done'" class="panel ready">
      <p><strong>{{ state.job.result.site }}</strong> is installed in {{ state.job.result.bench }}.</p>
      <p>Sign in as <strong>Administrator</strong> with the password you chose.</p>
      <p class="actions">
        <button class="primary" v-if="!running" @click="bench('start')">Start site</button>
        <template v-else>
          <button class="primary" @click="api('open', {})">Open in browser</button>
          <button class="secondary" @click="bench('stop')">Stop</button>
        </template>
      </p>
      <p v-if="running" class="muted">{{ state.job.result.url }} · allow a few seconds after starting.</p>
    </div>
    <Pipeline :steps="state.job.steps" />
    <p v-if="state.job.status === 'failed'" class="finding critical" role="alert">⚠ {{ state.job.result.error }}</p>
    <h2>Command output</h2>
    <Terminal :lines="state.job.logs" :total="state.job.total" :id="state.job.id" />
    <footer>
      <button v-if="state.job.status === 'running'" class="secondary" :disabled="busy" @click="call('job/cancel')">Cancel</button>
      <template v-else>
        <button class="secondary" @click="startOver">{{ state.job.status === 'done' ? 'New setup' : 'Edit settings' }}</button>
        <button v-if="state.job.status !== 'done'" class="primary" :disabled="busy" @click="call('job/retry')">Retry from this step</button>
      </template>
    </footer>
  </template>
  <p v-if="problem" class="bad" role="alert">⚠ {{ problem }}</p>
</template>
