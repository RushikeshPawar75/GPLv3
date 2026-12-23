import { computed, reactive } from 'vue'

const token = new URLSearchParams(location.hash.slice(1)).get('token') || sessionStorage.getItem('token') || ''
if (token) sessionStorage.setItem('token', token)
history.replaceState(null, '', location.pathname)

export const state = reactive({
  catalog: null,
  error: '',
  job: null,
  page: 'Dashboard',
  repos: {},
  step: 0,
  reached: 0,
})

export const form = reactive({
  version: 'version-15',
  bench_name: 'my-bench',
  bench_path: '',
  backup_path: '',
  files_path: '',
  apps: ['erpnext'],
  refs: {},
  custom_apps: [],
  site_name: 'mysite.localhost',
  admin_password: '',
  confirm_password: '',
  db_user: 'root',
  db_password: '',
  data_mode: 'auto',
  company_name: 'Sunrise Traders Pvt Ltd',
})

export async function api(path, body, method) {
  const response = await fetch(`/api/${path}`, {
    method: method || (body ? 'POST' : 'GET'),
    headers: { 'X-Token': token, 'Content-Type': 'application/json' },
    body: body && JSON.stringify(body),
  })
  const data = await response.json().catch(() => null)
  if (!response.ok) {
    const detail = data?.detail
    throw new Error(Array.isArray(detail) ? detail.map((d) => d.msg).join(', ') : detail || 'Request failed')
  }
  return data
}

// A bench being removed. It carries on while the user works elsewhere in the app.
export const removal = reactive({ task: null })

export async function watchRemoval() {
  try {
    removal.task = await api('benches/removal')
  } catch {
    // Tried again below.
  }
  if (removal.task?.status === 'running') setTimeout(watchRemoval, 1000)
}

// A site being created or restored. It carries on while the user works elsewhere.
export const restore = reactive({ job: null })
// What the "New site" window was opened with, or null while it is closed.
export const newSite = reactive({ with: null })

export async function watchRestore() {
  try {
    restore.job = await api('restore')
  } catch {
    // Tried again below.
  }
  if (restore.job?.status === 'running') setTimeout(watchRestore, 1000)
}

export function watchJob() {
  const socket = new WebSocket(`ws://${location.host}/api/job/stream`)
  socket.onopen = () => socket.send(token)
  socket.onmessage = (event) => (state.job = JSON.parse(event.data))
}

export async function load() {
  try {
    state.catalog = await api('catalog')
    const home = state.catalog.home
    form.bench_path ||= `${home}/benchcraft/benches`
    form.backup_path ||= `${home}/benchcraft/backups`
    form.files_path ||= `${home}/benchcraft/files`
    state.job = await api('job')
    watchRemoval()
    watchRestore()
    if (state.job) {
      state.step = state.reached = 4
      if (state.job.status === 'running') watchJob()
    }
  } catch (e) {
    state.error = `Could not start: ${e.message}. Close BenchCraft and open it again.`
  }
}

export const allApps = computed(() => (state.catalog ? [state.catalog.frappe, ...state.catalog.apps] : []))

export async function loadRefs(url) {
  if (state.repos[url] && !state.repos[url].error) return
  state.repos[url] = { loading: true }
  try {
    state.repos[url] = await api('refs', { url })
  } catch (e) {
    state.repos[url] = { error: e.message }
  }
}

// The branch to preselect for the chosen Frappe version, or '' if the user has to decide.
export function recommended(repo) {
  if (form.version === 'develop') return repo.default
  if (repo.branches.includes(form.version)) return form.version
  const versioned = repo.branches.some((b) => /^version-1[2-9]$/.test(b))
  return versioned ? '' : repo.default
}

export function toggleApp(id) {
  const apps = new Set(form.apps)
  const byId = Object.fromEntries(state.catalog.apps.map((a) => [a.id, a]))
  if (apps.has(id)) {
    const drop = (name) => {
      apps.delete(name)
      for (const other of [...apps]) if (byId[other].requires.includes(name)) drop(other)
    }
    drop(id)
  } else {
    const add = (name) => {
      apps.add(name)
      byId[name].requires.forEach(add)
    }
    add(id)
  }
  form.apps = [...apps]
}

const path = (v) => (/^[/~]/.test(v) ? '' : 'Enter a full folder path, starting with /')

export const errors = computed(() => {
  const bench = {
    bench_name: /^[A-Za-z0-9_-]+$/.test(form.bench_name) ? '' : 'Use letters, numbers, - or _',
    bench_path: path(form.bench_path),
    backup_path: path(form.backup_path),
    files_path: path(form.files_path),
  }
  const apps = {}
  for (const id of ['frappe', ...form.apps]) apps[id] = form.refs[id] ? '' : 'Choose a branch or release'
  form.custom_apps.forEach((c, i) => {
    apps[`url${i}`] = /^(https:\/\/|git@)\S+$/.test(c.url) ? '' : 'Start with https:// or git@'
    apps[`branch${i}`] = /^[A-Za-z0-9._/][A-Za-z0-9._/-]*$/.test(c.branch) ? '' : 'Enter a branch name'
  })
  const site = {
    site_name: /^[a-z0-9]([a-z0-9.-]*[a-z0-9])?$/.test(form.site_name) ? '' : 'Use lowercase letters, numbers, dots or -',
    admin_password: form.admin_password ? '' : 'Required',
    confirm_password: form.confirm_password === form.admin_password ? '' : 'Passwords do not match',
    db_user: form.db_user ? '' : 'Required',
    db_password: form.db_password ? '' : 'Required',
  }
  const data = {}
  if (form.data_mode === 'auto') {
    data.company_name = form.company_name.trim() ? '' : 'Enter a company name'
    data.data_mode = form.apps.includes('erpnext') ? '' : 'Demo data needs ERPNext. Select it in Apps, or choose manual setup.'
  }
  return [bench, apps, site, data, {}]
})

export const valid = (i) => Object.values(errors.value[i]).every((e) => !e)

export function payload() {
  const { confirm_password, ...rest } = form
  return rest
}
