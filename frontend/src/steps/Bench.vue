<script setup>
import { errors, form, state } from '../store'
import Field from '../Field.vue'
import FolderField from '../FolderField.vue'

function pick(version) {
  form.version = version
  form.refs = {} // branches are chosen again for the new version
}
</script>

<template>
  <h1>Configure your bench</h1>
  <p class="lead">A bench is the folder that holds Frappe, your apps and your sites.</p>
  <fieldset class="cards">
    <legend>Frappe / ERPNext version</legend>
    <label v-for="v in state.catalog.versions" :key="v.id" class="card" :class="{ picked: form.version === v.id, off: !v.supported }">
      <input type="radio" name="version" :checked="form.version === v.id" :disabled="!v.supported" @change="pick(v.id)" />
      <strong>{{ v.label }}</strong>
      <span class="tag" :class="{ good: v.status.startsWith('Tested') }">{{ v.status }}</span>
    </label>
  </fieldset>
  <div class="grid">
    <Field v-model="form.bench_name" label="Bench name" :error="errors[0].bench_name" />
    <FolderField v-model="form.bench_path" label="Installation folder" :error="errors[0].bench_path" />
    <FolderField v-model="form.backup_path" label="Backups folder" :error="errors[0].backup_path" />
    <FolderField v-model="form.files_path" label="Files folder" :error="errors[0].files_path" />
  </div>
</template>
