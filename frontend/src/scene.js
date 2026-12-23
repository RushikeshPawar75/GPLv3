// The 3D map. It only draws when something changes, so it costs nothing while idle.
import {
  AmbientLight, BoxGeometry, BufferGeometry, CylinderGeometry, DirectionalLight, EdgesGeometry, Group, Line,
  LineBasicMaterial, LineSegments, Mesh, MeshStandardMaterial, PerspectiveCamera, Raycaster, Scene, Vector2, Vector3,
  WebGLRenderer,
} from 'three'
import { OrbitControls } from 'three/addons/controls/OrbitControls.js'
import { CSS2DObject, CSS2DRenderer } from 'three/addons/renderers/CSS2DRenderer.js'

const COLOURS = { running: 0x15803d, stopped: 0x4f46e5, site: 0x0f766e, database: 0x64748b, orphan: 0xd97706 }
const GAP = 3.4

export function createScene(box, onPick) {
  const renderer = new WebGLRenderer({ antialias: true, alpha: true }) // throws without WebGL
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 1.5))
  const labels = new CSS2DRenderer()
  labels.domElement.className = 'labels'
  box.append(renderer.domElement, labels.domElement)

  const scene = new Scene()
  const camera = new PerspectiveCamera(40, 1, 0.1, 500)
  const light = new DirectionalLight(0xffffff, 1.8)
  light.position.set(4, 10, 8)
  scene.add(new AmbientLight(0xffffff, 1.4), light)
  const world = new Group()
  scene.add(world)

  const controls = new OrbitControls(camera, labels.domElement)
  controls.maxPolarAngle = Math.PI / 2.1
  let waiting = false
  const render = () => {
    if (waiting) return
    waiting = true
    requestAnimationFrame(() => {
      waiting = false
      renderer.render(scene, camera)
      labels.render(scene, camera)
      declutter()
    })
  }
  controls.addEventListener('change', render)

  let meshes = []
  let outline
  let framed = 0
  let tags = []
  let chosen = null
  let bounds = null

  function clear() {
    world.traverse((o) => {
      o.geometry?.dispose()
      o.material?.dispose()
      o.element?.remove()
    })
    world.clear()
    meshes = []
    tags = []
    outline = null
  }

  function add(geometry, colour, position, item, text, weight = -1) {
    const mesh = new Mesh(geometry, new MeshStandardMaterial({ color: colour, roughness: 0.55 }))
    mesh.position.copy(position)
    mesh.userData.id = item.id
    if (text) {
      const tag = document.createElement('button')
      tag.type = 'button'
      tag.tabIndex = -1 // the List view is the keyboard route
      tag.textContent = text
      tag.title = text
      tags.push({ element: tag, id: item.id, weight })
      // Keep the map controls from capturing the pointer, which would swallow the click.
      tag.addEventListener('pointerdown', (e) => e.stopPropagation())
      tag.addEventListener('click', () => onPick(item.id))
      const label = new CSS2DObject(tag)
      geometry.computeBoundingBox()
      label.position.set(0, geometry.boundingBox.max.y + 0.35, 0)
      mesh.add(label)
    }
    world.add(mesh)
    meshes.push(mesh)
    return mesh
  }

  const join = (a, b) => world.add(new Line(new BufferGeometry().setFromPoints([a, b]),
    new LineBasicMaterial({ color: 0x94a3b8 })))

  const CELL = 4.6 // room for one bench, left to right
  const PER_ROW = 3 // sites side by side in front of a bench

  // Benches stand in a grid of roughly the frame's shape, so they stay readable however many there are.
  function update(benches, orphans, selected) {
    clear()
    const largest = Math.max(...benches.map((b) => b.size), 1)
    const columns = Math.max(1, Math.ceil(Math.sqrt(benches.length * 1.5)))
    const width = Math.min(columns, benches.length) * CELL
    let z = 0
    for (let start = 0; start < benches.length; start += columns) {
      const row = benches.slice(start, start + columns)
      const depth = Math.max(...row.map((b) => Math.ceil(b.sites.length / PER_ROW)), 1)
      row.forEach((bench, i) => {
        const x = -width / 2 + CELL * (i + 0.5)
        const height = 0.5 + 2.4 * Math.sqrt(bench.size / largest)
        add(new BoxGeometry(1.7, height, 1.7), bench.running ? COLOURS.running : COLOURS.stopped,
          new Vector3(x, height / 2, z), bench, `${bench.running ? '● ' : ''}${bench.name}`, (bench.running ? 1e15 : 0) + bench.size)
        bench.sites.forEach((site, n) => {
          const inRow = Math.min(bench.sites.length - Math.floor(n / PER_ROW) * PER_ROW, PER_ROW)
          const sx = x + ((n % PER_ROW) - (inRow - 1) / 2) * 1.3
          const sz = z + 1.9 + Math.floor(n / PER_ROW) * 2.2
          add(new BoxGeometry(0.8, 0.4, 0.8), COLOURS.site, new Vector3(sx, 0.2, sz), site, site.name)
          join(new Vector3(x, 0.2, z + 0.85), new Vector3(sx, 0.2, sz - 0.4))
          if (site.database) {
            add(new CylinderGeometry(0.34, 0.34, 0.45, 20), COLOURS.database, new Vector3(sx, 0.22, sz + 1.1), site.database, site.database.name)
            join(new Vector3(sx, 0.2, sz + 0.4), new Vector3(sx, 0.2, sz + 0.76))
          }
        })
      })
      z += 2.6 + depth * 2.3
    }
    const perRow = Math.max(4, Math.floor(width / 1.5))
    orphans.forEach((orphan, i) => {
      const x = ((i % perRow) - (Math.min(orphans.length, perRow) - 1) / 2) * 1.5
      add(new CylinderGeometry(0.45, 0.45, 0.55, 20), COLOURS.orphan,
        new Vector3(x, 0.28, -2.6 - Math.floor(i / perRow) * 1.5), orphan, `⚠ ${orphan.name}`, 0)
    })
    const back = orphans.length ? 3 + Math.floor((orphans.length - 1) / perRow) * 1.5 : 1.2
    bounds = { width: Math.max(width, 6), near: z - 1.4, far: -back }
    // Move the camera only when the amount of content changes, not on every refresh.
    const count = benches.length + orphans.length
    if (count !== framed) {
      framed = count
      fit()
    }
    select(selected)
  }

  // Look down at the whole grid from far enough to see all of it.
  function fit() {
    if (!bounds) return
    const { width, near, far } = bounds
    const half = Math.tan((camera.fov * Math.PI) / 360)
    const distance = Math.max((width / 2 + 0.6) / (half * camera.aspect), ((near - far) * 0.42 + 1.5) / half) + (near - far) * 0.2
    controls.target.set(0, 0, (near + far) / 2 + (near - far) * 0.04)
    camera.position.set(0, distance * 0.82, controls.target.z + distance * 0.57)
    controls.update()
    render()
  }

  // Show as many names as fit without covering each other: the chosen one first, then by weight.
  function declutter() {
    const shown = []
    const order = [...tags].sort((a, b) => (b.id === chosen) - (a.id === chosen) || b.weight - a.weight)
    for (const tag of order) {
      const r = tag.element.getBoundingClientRect()
      const extra = tag.weight < 0 && tag.id !== chosen && distanceToTarget() > 16 // sites and databases wait for a closer look
      const covers = shown.some((s) => r.left < s.right + 3 && r.right + 3 > s.left && r.top < s.bottom + 2 && r.bottom + 2 > s.top)
      const hide = extra || (covers && tag.id !== chosen)
      tag.element.style.visibility = hide ? 'hidden' : 'visible'
      if (!hide) shown.push(r)
    }
  }
  const distanceToTarget = () => camera.position.distanceTo(controls.target)

  function select(id) {
    chosen = id
    if (outline) {
      outline.removeFromParent()
      outline.geometry.dispose()
      outline.material.dispose()
      outline = null
    }
    const mesh = meshes.find((m) => m.userData.id === id)
    if (mesh) {
      outline = new LineSegments(new EdgesGeometry(mesh.geometry, 30), new LineBasicMaterial({ color: 0xf59e0b }))
      outline.scale.setScalar(1.08)
      mesh.add(outline)
    }
    render()
  }

  const ray = new Raycaster()
  let down
  labels.domElement.addEventListener('pointerdown', (e) => (down = [e.clientX, e.clientY]))
  labels.domElement.addEventListener('pointerup', (e) => {
    // A drag turns the map; only a click picks.
    if (!down || Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 5 || e.target !== labels.domElement) return
    const r = labels.domElement.getBoundingClientRect()
    ray.setFromCamera(new Vector2(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1), camera)
    const hit = ray.intersectObjects(meshes, false)[0]
    if (hit) onPick(hit.object.userData.id)
  })

  let sized = false
  const observer = new ResizeObserver(() => {
    const { clientWidth: w, clientHeight: h } = box
    if (!w || !h) return
    renderer.setSize(w, h)
    labels.setSize(w, h)
    camera.aspect = w / h
    camera.updateProjectionMatrix()
    if (!sized) {
      sized = true
      fit()
    }
    render()
  })
  observer.observe(box)

  return {
    update,
    fit,
    select,
    dispose() {
      observer.disconnect()
      controls.dispose()
      clear()
      renderer.dispose()
      renderer.forceContextLoss()
      renderer.domElement.remove()
      labels.domElement.remove()
    },
  }
}
