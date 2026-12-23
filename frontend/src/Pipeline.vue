<script setup>
defineProps({ steps: Array })
const marks = { waiting: '', running: '', done: '✓', failed: '✕' }
const words = { waiting: 'Waiting', running: 'Working', done: 'Done', failed: 'Failed' }
const time = (s) => (s === null || s === undefined ? '' : s < 60 ? `${s} s` : `${Math.floor(s / 60)} min ${s % 60} s`)
</script>

<template>
  <ol class="pipeline">
    <li v-for="(s, i) in steps" :key="s.id" :class="s.state" :aria-current="s.state === 'running' ? 'step' : undefined">
      <span class="node" aria-hidden="true">{{ marks[s.state] || (s.state === 'waiting' ? i + 1 : '') }}</span>
      <strong>{{ s.title }}</strong>
      <small>{{ words[s.state] }}<template v-if="time(s.seconds)"> · {{ time(s.seconds) }}</template></small>
    </li>
  </ol>
</template>
