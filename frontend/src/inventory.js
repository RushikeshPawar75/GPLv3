import { reactive } from 'vue'
import { api } from './store'

export const inventory = reactive({ loading: false, error: '', data: null, db: null, extra: [] })

// Show the last saved result at once; "Rescan" measures again.
export async function open() {
  if (inventory.data || inventory.loading) return
  try {
    inventory.data = await api('scan')
  } catch (e) {
    inventory.error = e.message
  }
  if (!inventory.data) await scan()
}

export async function scan() {
  if (inventory.loading) return
  inventory.loading = true
  inventory.error = ''
  try {
    inventory.data = await api('scan', { extra_folders: inventory.extra })
  } catch (e) {
    inventory.error = e.message
  }
  inventory.loading = false
}
