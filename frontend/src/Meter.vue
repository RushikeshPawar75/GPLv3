<script setup>
import { computed } from 'vue'
const props = defineProps({ label: String, value: String, sub: String, percent: Number, warn: { type: Number, default: 80 }, bad: { type: Number, default: 92 } })
const level = computed(() => (props.percent >= props.bad ? 'critical' : props.percent >= props.warn ? 'warning' : 'good'))
const words = { good: '✓ Normal', warning: '⚠ High', critical: '✕ Very high' }
</script>

<template>
  <div class="tile">
    <span class="muted">{{ label }}</span>
    <strong class="hero">{{ value }}</strong>
    <div class="track" role="meter" :aria-label="label" :aria-valuenow="Math.round(percent)" aria-valuemin="0" aria-valuemax="100">
      <div :class="level" :style="{ width: `${Math.min(percent, 100)}%` }"></div>
    </div>
    <small><span :class="['state', level]">{{ words[level] }}</span> · {{ sub }}</small>
  </div>
</template>
