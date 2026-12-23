<script setup>
import { ref, useId } from 'vue'
defineProps({ label: String, error: String, hint: String, type: { type: String, default: 'text' } })
const model = defineModel()
const touched = ref(false)
const id = useId()
</script>

<template>
  <div class="field">
    <label :for="id">{{ label }}</label>
    <input :id="id" v-model="model" :type="type" spellcheck="false" autocomplete="off"
      :aria-invalid="touched && !!error" @blur="touched = true" />
    <small v-if="touched && error" class="bad">⚠ {{ error }}</small>
    <small v-else-if="hint">{{ hint }}</small>
  </div>
</template>
