<script setup>
import { computed, onMounted, ref } from 'vue'
import Icon from './Icon.vue'

// The one dialog for deleting something: what goes, whether to back it up, and a typed confirmation.
const props = defineProps({
  title: String, subtitle: String, facts: Array, form: Object, word: String, action: String,
  login: Boolean, choice: Boolean, saved: String, ready: Boolean, blocked: Boolean, busy: Boolean, error: String,
})
const emit = defineEmits(['close', 'submit'])
const dialog = ref(null)
onMounted(() => dialog.value.showModal())
const disabled = computed(() => props.busy || !props.ready || props.blocked || props.form.confirm !== props.word
  || (props.login && !props.form.password))
const label = computed(() => {
  if (props.busy) return 'Checking…'
  if (!props.choice) return props.action
  return props.form.backup ? `Back up and ${props.action.toLowerCase()}` : `${props.action} without backup`
})
</script>

<template>
  <dialog ref="dialog" class="danger-dialog" aria-labelledby="danger-title" @cancel.prevent="busy || emit('close')">
    <header>
      <span class="mark"><Icon name="Cleanup" /></span>
      <div><h2 id="danger-title">{{ title }}</h2><p>{{ subtitle }}</p></div>
    </header>
    <form @submit.prevent="disabled || emit('submit')">
      <dl class="facts">
        <template v-for="[name, value] in facts" :key="name"><dt>{{ name }}</dt><dd>{{ value }}</dd></template>
      </dl>
      <p v-if="!ready && !error" role="status">Checking…</p>
      <template v-if="ready">
        <fieldset v-if="choice" class="choices">
          <legend>Backup</legend>
          <label :class="{ picked: form.backup }">
            <input v-model="form.backup" type="radio" name="backup" :value="true" />
            <span><strong>Back up first <em>Recommended</em></strong><small>{{ saved }}</small></span>
          </label>
          <label class="risky" :class="{ picked: !form.backup }">
            <input v-model="form.backup" type="radio" name="backup" :value="false" />
            <span><strong>No backup</strong><small>Deleted permanently, including uploaded files and earlier backups inside it.</small></span>
          </label>
        </fieldset>
        <slot />
        <div v-if="login" class="login">
          <label>MariaDB user <input v-model="form.user" autocomplete="off" /></label>
          <label>Password <input v-model="form.password" type="password" autocomplete="off" /></label>
        </div>
        <div class="login"><label class="grow"><span>Type <code>{{ word }}</code> to confirm</span> <input v-model="form.confirm" autocomplete="off" spellcheck="false" /></label></div>
      </template>
      <p v-if="error" class="finding critical" role="alert">⚠ {{ error }}</p>
      <p class="actions end">
        <button type="button" class="secondary" :disabled="busy" @click="emit('close')">Cancel</button>
        <button class="danger" :disabled="disabled">{{ label }}</button>
      </p>
    </form>
  </dialog>
</template>
