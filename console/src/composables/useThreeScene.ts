import { onBeforeUnmount, onMounted, ref, type Ref } from 'vue'
import * as THREE from 'three'
import { OrbitControls } from 'three/addons/controls/OrbitControls.js'

export function useThreeScene(
  host: Ref<HTMLElement | null>, background: number, cameraPosition: [number, number, number],
  renderObjects: (group: THREE.Group) => void, select: (id: string) => void,
  options: { transparent?: boolean; frame?: (time: number) => void } = {},
) {
  const unavailable = ref(false)
  const objects = new THREE.Group()
  const scene = new THREE.Scene()
  const camera = new THREE.PerspectiveCamera(42, 1, 0.1, 150)
  const raycaster = new THREE.Raycaster()
  let renderer: THREE.WebGLRenderer | undefined
  let controls: OrbitControls | undefined
  let observer: ResizeObserver | undefined
  let start: [number, number] | undefined

  if (!options.transparent) scene.background = new THREE.Color(background)
  scene.add(objects)
  camera.position.set(...cameraPosition)

  function clear() {
    objects.traverse((child) => {
      if (child instanceof THREE.Mesh || child instanceof THREE.Line) {
        child.geometry.dispose()
        const materials = Array.isArray(child.material) ? child.material : [child.material]
        materials.forEach((material) => material.dispose())
      } else if (child instanceof THREE.Sprite) {
        child.material.dispose()
      }
    })
    objects.clear()
  }

  function redraw() {
    clear()
    if (renderer) renderObjects(objects)
  }

  function pick(event: PointerEvent) {
    if (!start || Math.hypot(start[0] - event.clientX, start[1] - event.clientY) > 5 || !renderer) return
    const bounds = renderer.domElement.getBoundingClientRect()
    raycaster.setFromCamera(new THREE.Vector2(
      2 * (event.clientX - bounds.left) / bounds.width - 1,
      1 - 2 * (event.clientY - bounds.top) / bounds.height,
    ), camera)
    const hit = raycaster.intersectObjects(objects.children).find(({ object }) => object.userData.id)
    if (hit) select(hit.object.userData.id)
  }

  onMounted(() => {
    const container = host.value
    if (!container) return
    try {
      renderer = new THREE.WebGLRenderer({ antialias: true, alpha: options.transparent })
    } catch {
      unavailable.value = true
      return
    }
    const canvas = renderer.domElement
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2))
    container.appendChild(canvas)
    controls = new OrbitControls(camera, canvas)
    controls.enableDamping = true
    controls.minDistance = 4
    controls.maxDistance = 34
    controls.update()
    controls.saveState()
    canvas.addEventListener('pointerdown', (event) => { start = [event.clientX, event.clientY] })
    canvas.addEventListener('pointerup', pick)
    observer = new ResizeObserver(() => {
      const { clientWidth, clientHeight } = container
      if (!clientWidth || !clientHeight) return
      camera.aspect = clientWidth / clientHeight
      camera.updateProjectionMatrix()
      renderer?.setSize(clientWidth, clientHeight)
    })
    observer.observe(container)
    redraw()
    renderer.setAnimationLoop((time) => {
      options.frame?.(time)
      controls?.update()
      renderer?.render(scene, camera)
    })
  })

  onBeforeUnmount(() => {
    observer?.disconnect()
    controls?.dispose()
    renderer?.setAnimationLoop(null)
    clear()
    renderer?.dispose()
  })

  return { unavailable, redraw, reset: () => controls?.reset() }
}
