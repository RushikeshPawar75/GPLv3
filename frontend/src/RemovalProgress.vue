<script setup>
import { computed, watch } from 'vue'
import { removal } from './store'
import { scan } from './inventory'
import { size } from './format'
import Icon from './Icon.vue'

// The lists are measured again once a removal ends.
watch(() => removal.task, (t) => t && t.status !== 'running' && t.path && scan())

const task = computed(() => removal.task)
const stages = computed(() => {
  if (!task.value.path) return [] // deleting loose files has one stage
  // Backing up takes the first 60 percent, deleting files up to 95, the database the rest.
  const at = task.value.percent
  const list = [...(task.value.backup ? [['Back up', 0]] : []), ['Delete files', task.value.backup ? 60 : 0], ['Database', 95]]
  return list.map(([name, from], i) => ({ name, state: at >= (list[i + 1]?.[1] ?? 101) ? 'done' : at >= from ? 'running' : 'waiting' }))
})
</script>

<template>
  <div v-if="task" class="removal" :class="task.status" role="status">
    <header>
      <span class="mark">{{ task.status === 'done' ? '✓' : task.status === 'failed' ? '!' : '' }}<Icon v-if="task.status === 'running'" name="Cleanup" /></span>
      <div>
        <strong>{{ task.status === 'running' ? `Removing ${task.name}` : task.status === 'done' ? `Removed ${task.name}` : `Could not remove ${task.name}` }}</strong>
        <small>{{ task.status === 'running' ? `${task.step}…` : task.status === 'failed' ? task.error : task.result.freed !== undefined ? `Freed ${size(task.result.freed)}` : task.result.backup ? 'A backup was saved.' : 'No backup was made.' }}</small>
      </div>
      <b v-if="task.status === 'running'">{{ task.percent }}%</b>
    </header>
    <template v-if="task.status === 'running'">
      <progress max="100" :value="task.percent" :aria-label="`Removing ${task.name}`"></progress>
      <ol><li v-for="s in stages" :key="s.name" :class="s.state">{{ s.name }}</li></ol>
      <small>You can keep using BenchCraft.</small>
    </template>
    <template v-else>
      <small v-if="task.status === 'done' && task.result.backup" class="path">{{ task.result.backup }}</small>
      <small v-for="f in task.result?.failed" :key="f" class="bad">⚠ {{ f }}</small>
      <button class="secondary" @click="removal.task = null">Close</button>
    </template>
  </div>
</template>
