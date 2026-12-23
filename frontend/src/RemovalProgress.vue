<script setup>
import { removal } from './store'
</script>

<template>
  <div v-if="removal.task" class="removal panel" :class="removal.task.status" role="status">
    <template v-if="removal.task.status === 'running'">
      <strong>Removing {{ removal.task.name }} · {{ removal.task.percent }}%</strong>
      <progress max="100" :value="removal.task.percent" :aria-label="`Removing ${removal.task.name}`"></progress>
      <small>{{ removal.task.step }}. You can keep using BenchCraft.</small>
    </template>
    <template v-else>
      <template v-if="removal.task.status === 'done'">
        <strong>✓ Removed {{ removal.task.result.removed.join(', ') }}</strong>
        <small>{{ removal.task.result.backup ? `Backups: ${removal.task.result.backup}` : 'No backup was made.' }}</small>
        <small v-for="f in removal.task.result.failed" :key="f" class="bad">⚠ {{ f }}</small>
      </template>
      <template v-else>
        <strong class="bad">⚠ {{ removal.task.name }} could not be removed</strong>
        <small>{{ removal.task.error }}</small>
      </template>
      <button class="secondary" @click="removal.task = null">Close</button>
    </template>
  </div>
</template>
