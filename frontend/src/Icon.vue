<script setup>
defineProps({ name: String })
const paths = {
  Dashboard: 'M3 3h8v8H3zM13 3h8v5h-8zM13 10h8v11h-8zM3 13h8v8H3z',
  Storage: 'M4 6c0-4 16-4 16 0s-16 4-16 0v12c0 4 16 4 16 0V6M4 12c0 4 16 4 16 0',
  Cleanup: 'M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 11v5M14 11v5',
  'System setup': 'M4 5h16v11H4zM2 20h20M9 11l2 2 4-4',
  'New setup': 'M12 4v16M4 12h16',
  Benches: 'M3 8h18M5 8v11M19 8v11M3 8l2-3h14l2 3M5 14h14',
  Sites: 'M12 3a9 9 0 100 18 9 9 0 000-18M3 12h18M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18',
  Backups: 'M4 7h16v13H4zM3 4h18v3H3zM10 11h4',
  Logs: 'M6 3h9l4 4v14H6zM9 11h7M9 15h7',
  Settings: 'M4 7h9M19 7h1M4 17h1M11 17h9M16 4v6M8 14v6',
}
</script>

<template>
  <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8"
    stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path :d="paths[name]" /></svg>
</template>
