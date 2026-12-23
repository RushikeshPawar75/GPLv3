<script setup>
import { computed, watch } from 'vue'
import { loadRefs, recommended, state } from './store'

const props = defineProps({ url: String, label: String, note: { type: Boolean, default: true } })
const model = defineModel()
const repo = computed(() => state.repos[props.url])
const ready = computed(() => repo.value?.branches)
const versions = computed(() => repo.value.branches.filter((b) => /^(version-\d+|develop|main|master)$/.test(b)))
const others = computed(() => repo.value.branches.filter((b) => !versions.value.includes(b)))

watch(() => props.url, loadRefs, { immediate: true })
watch(ready, () => {
  if (ready.value && !model.value) model.value = recommended(repo.value)
}, { immediate: true })
</script>

<template>
  <div class="ref">
    <small v-if="!repo || repo.loading">Loading branches…</small>
    <template v-else-if="repo.error">
      <small class="bad">⚠ {{ repo.error }}</small>
      <input v-model.trim="model" :aria-label="`${label} branch`" placeholder="Type a branch name" />
      <button type="button" class="link" @click="loadRefs(url)">Try again</button>
    </template>
    <template v-else>
      <select v-model="model" :aria-label="`${label} branch or release`">
        <option value="" disabled>Choose a branch or release</option>
        <optgroup label="Main branches"><option v-for="b in versions" :key="b" :value="b">{{ b }}</option></optgroup>
        <optgroup v-if="repo.tags.length" label="Releases (exact version)">
          <option v-for="t in repo.tags" :key="t" :value="t">{{ t }}</option>
        </optgroup>
        <optgroup v-if="others.length" label="Other branches"><option v-for="b in others" :key="b" :value="b">{{ b }}</option></optgroup>
      </select>
      <small v-if="note && !model" class="bad">⚠ No branch for this version. Choose one yourself.</small>
      <small v-else-if="note && model === repo.default && model !== 'develop' && !/^version-/.test(model)">Default branch; compatibility not checked.</small>
      <small v-else-if="note && model === 'develop'">Development branch; may not match your version.</small>
    </template>
  </div>
</template>
