<script setup>
import { computed, defineAsyncComponent, ref, watch } from 'vue'
import { api, restore, watchRestore } from './store'
import { scan } from './inventory'
import Icon from './Icon.vue'
import Pipeline from './Pipeline.vue'
const Terminal = defineAsyncComponent(() => import('./Terminal.vue'))

const job = computed(() => restore.job)
const details = ref(false)
const dialog = ref(null)
const current = computed(() => job.value.steps.find((s) => s.state === 'running' || s.state === 'failed'))
const number = computed(() => job.value.steps.filter((s) => s.state === 'done').length + 1)
const clock = (s) => (s < 60 ? `${s} s` : `${Math.floor(s / 60)} min ${s % 60} s`)
watch(() => job.value?.status, (status, before) => before === 'running' && scan())
watch(dialog, (box) => box?.showModal())

async function act(action) {
  restore.job = await api(`restore/${action}`, undefined, 'POST')
  if (action === 'retry') watchRestore()
  if (action === 'close') details.value = false
}
</script>

<template>
  <div v-if="job" class="removal restoring" :class="job.status" role="status">
    <header>
      <span class="mark">{{ job.status === 'done' ? '✓' : job.status === 'running' ? '' : '!' }}<Icon v-if="job.status === 'running'" name="Sites" /></span>
      <div>
        <strong>{{ job.status === 'running' ? `Creating ${job.name}` : job.status === 'done' ? `${job.name} is ready` : job.status === 'failed' ? `Could not create ${job.name}` : `Stopped ${job.name}` }}</strong>
        <small v-if="job.status === 'running' && current">Step {{ number }} of {{ job.steps.length }}: {{ current.title }} · {{ clock(job.elapsed) }}</small>
        <small v-else-if="job.status === 'failed'">{{ job.result.error }}</small>
        <small v-else-if="job.status === 'done'">{{ job.result.url }} · {{ clock(job.elapsed) }}</small>
      </div>
      <b v-if="job.status === 'running'">{{ job.progress }}%</b>
    </header>
    <template v-if="job.status === 'running'">
      <progress max="100" :value="job.progress" :aria-label="`Creating ${job.name}`"></progress>
      <span class="working" aria-hidden="true"></span>
      <small>You can keep using BenchCraft.</small>
    </template>
    <p class="actions end">
      <button class="link" @click="details = true">Details</button>
      <button v-if="job.status === 'failed' || job.status === 'cancelled'" class="secondary" @click="act('retry')">Try again</button>
      <button v-if="job.status !== 'running'" class="secondary" @click="act('close')">Close</button>
    </p>
  </div>
  <dialog v-if="job && details" ref="dialog" class="details-dialog" aria-label="Restore details" @cancel.prevent="details = false">
    <h2>{{ job.name }}</h2>
    <Pipeline :steps="job.steps" />
    <Terminal :lines="job.logs" :total="job.total" :id="job.id" />
    <p class="actions end">
      <button v-if="job.status === 'running'" class="secondary" @click="act('cancel')">Stop</button>
      <button class="primary" @click="details = false">Close</button>
    </p>
  </dialog>
</template>
