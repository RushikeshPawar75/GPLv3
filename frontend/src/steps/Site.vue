<script setup>
import { errors, form } from '../store'
import Field from '../Field.vue'
</script>

<template>
  <h1>Create your site</h1>
  <p class="lead">This is where you will sign in to ERPNext.</p>
  <div class="grid">
    <Field v-model="form.site_name" label="Site name" :error="errors[2].site_name" hint="For local use, end with .localhost" />
    <span></span>
    <Field v-model="form.admin_password" type="password" label="Administrator password" :error="errors[2].admin_password" />
    <Field v-model="form.confirm_password" type="password" label="Confirm password" :error="errors[2].confirm_password" />
    <Field v-model="form.db_user" label="Database admin user" :error="errors[2].db_user" />
    <Field v-model="form.db_password" type="password" label="Database admin password" :error="errors[2].db_password"
      hint="Your MariaDB password. It is used for this installation and not saved." />
  </div>
</template>
