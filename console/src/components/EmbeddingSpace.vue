<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import * as THREE from 'three'

import type { EmbeddingPoint, RetrievalQuery } from '@/api'
import { useThreeScene } from '@/composables/useThreeScene'

const props = defineProps<{
  points: EmbeddingPoint[]
  colors: Record<string, string>
  query: RetrievalQuery | null
  accepted: string[]
  excluded: string[]
  cited: string[]
  stage: number
  selected: string
  documentFilter: string
}>()
const emit = defineEmits<{ select: [id: string] }>()
const host = ref<HTMLElement | null>(null)
const scale = computed(() => 4.6 / Math.max(0.01, ...props.points.map((p) => Math.hypot(...p.position))))
const motion = window.matchMedia('(prefers-reduced-motion: reduce)')
const traces: { dot: THREE.Mesh; from: THREE.Vector3; to: THREE.Vector3; offset: number }[] = []
const accents = { query: '#83e9ff', accepted: '#8af2bd', excluded: '#ffad9b', cited: '#ffcf86' }
let queryRing: THREE.Sprite | undefined

function radialTexture(alpha: (radius: number) => number) {
  const size = 64
  const pixels = new Uint8Array(size * size * 4)
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      const radius = Math.hypot(x - (size - 1) / 2, y - (size - 1) / 2) / (size / 2)
      pixels.set([255, 255, 255, Math.round(255 * alpha(radius))], (y * size + x) * 4)
    }
  }
  const texture = new THREE.DataTexture(pixels, size, size)
  texture.magFilter = THREE.LinearFilter
  texture.minFilter = THREE.LinearFilter
  texture.needsUpdate = true
  return texture
}

const glow = radialTexture((radius) => Math.max(0, 1 - radius) ** 2.8)
const ring = radialTexture((radius) => Math.exp(-((radius - 0.76) ** 2) / 0.003))

function aura(group: THREE.Group, at: THREE.Vector3, color: string, size: number, texture: THREE.Texture, opacity: number) {
  const sprite = new THREE.Sprite(new THREE.SpriteMaterial({
    map: texture, color, opacity, depthWrite: false, blending: THREE.AdditiveBlending,
  }))
  sprite.position.copy(at)
  sprite.scale.setScalar(size)
  group.add(sprite)
  return sprite
}

function addFloor(group: THREE.Group) {
  const vertices: number[] = []
  const opacity: number[] = []
  for (const rotated of [false, true]) {
    for (let i = -8; i <= 8; i++) {
      for (let j = -8; j < 8; j++) {
        for (const step of [j, j + 1]) {
          const offset = i * 0.46
          const along = step * 0.46
          vertices.push(rotated ? along : offset, -3.05, rotated ? offset : along)
          opacity.push(Math.max(0, 1 - Math.hypot(i, step) / 9) * 0.53)
        }
      }
    }
  }
  const geometry = new THREE.BufferGeometry()
  geometry.setAttribute('position', new THREE.Float32BufferAttribute(vertices, 3))
  geometry.setAttribute('gridOpacity', new THREE.Float32BufferAttribute(opacity, 1))
  group.add(new THREE.LineSegments(geometry, new THREE.ShaderMaterial({
    transparent: true, depthWrite: false,
    vertexShader: `
      attribute float gridOpacity;
      varying float lineOpacity;
      void main() {
        lineOpacity = gridOpacity;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
      }`,
    fragmentShader: `
      varying float lineOpacity;
      void main() {
        gl_FragColor = vec4(0.31, 0.52, 0.66, lineOpacity);
      }`,
  })))
}

const { unavailable, redraw, reset } = useThreeScene(host, 0x0a1220, [6.5, 4.7, 8.55], (group) => {
  queryRing = undefined
  traces.length = 0
  addFloor(group)
  const hits = new Map(props.query?.hits.map(({ chunk_id, score }) => [chunk_id, score]))
  const queryPosition = props.stage >= 1 && props.query?.position
    ? new THREE.Vector3(...props.query.position).multiplyScalar(scale.value)
    : null

  if (queryPosition) {
    const marker = new THREE.Mesh(new THREE.OctahedronGeometry(0.22), new THREE.MeshBasicMaterial({ color: '#dbfaff' }))
    marker.position.copy(queryPosition)
    group.add(marker)
    aura(group, queryPosition, accents.query, 1.75, glow, 0.9)
    queryRing = aura(group, queryPosition, accents.query, 0.87, ring, 0.74)
  }

  for (const point of props.points) {
    const score = hits.get(point.chunk_id)
    const hit = props.stage >= 1 && score !== undefined
    const accepted = props.stage >= 2 && props.accepted.includes(point.chunk_id)
    const excluded = props.stage >= 2 && props.excluded.includes(point.chunk_id)
    const cited = props.stage >= 3 && props.cited.includes(point.chunk_id)
    const selected = props.selected === point.chunk_id
    const dimmed = props.documentFilter && point.document_id !== props.documentFilter && !selected
    const emphasized = selected || hit || accepted || excluded || cited
    const color = cited ? accents.cited : excluded ? accents.excluded : accepted ? accents.accepted : props.colors[point.document_id]
    const marker = new THREE.Mesh(
      new THREE.SphereGeometry(selected ? 0.145 : emphasized ? 0.115 : 0.074, 12, 8),
      new THREE.MeshBasicMaterial({
        color, transparent: true, depthWrite: false,
        opacity: dimmed ? 0.13 : props.stage === 0 || emphasized ? 1 : 0.32,
      }),
    )
    marker.position.set(...point.position).multiplyScalar(scale.value)
    marker.userData.id = point.chunk_id
    group.add(marker)

    if (!dimmed && (props.stage === 0 || emphasized)) {
      aura(group, marker.position, color, emphasized ? 0.88 : 0.47, glow, emphasized ? 0.61 : 0.32)
    }
    if (!dimmed && (selected || accepted || cited)) {
      aura(group, marker.position, selected ? '#f4fdff' : color, selected ? 0.59 : 0.42, ring, 0.77)
    }

    if (hit && queryPosition) {
      const delta = marker.position.clone().sub(queryPosition)
      const length = delta.length()
      if (length === 0) continue
      const thickness = 0.005 + 0.013 * THREE.MathUtils.clamp(score, 0, 1)
      const linkColor = selected ? '#caf7ff' : accents.query
      const link = new THREE.Mesh(
        new THREE.CylinderGeometry(thickness, thickness, length, 6),
        new THREE.MeshBasicMaterial({ color: linkColor, transparent: true, depthWrite: false, opacity: selected ? 0.95 : 0.56 }),
      )
      link.position.copy(queryPosition).addScaledVector(delta, 0.5)
      link.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), delta.normalize())
      group.add(link)

      if (!motion.matches) {
        const dot = new THREE.Mesh(new THREE.SphereGeometry(0.028, 8, 6), new THREE.MeshBasicMaterial({ color: linkColor }))
        traces.push({ dot, from: queryPosition, to: marker.position, offset: traces.length * 0.23 })
        group.add(dot)
      }
    }
  }
}, (id) => emit('select', id), {
  transparent: true,
  frame(time) {
    queryRing?.scale.setScalar(motion.matches ? 0.87 : 0.87 * (1 + 0.13 * Math.sin(time / 510)))
    for (const { dot, from, to, offset } of traces) {
      dot.visible = !motion.matches
      dot.position.lerpVectors(from, to, (time / 1900 + offset) % 1)
    }
  },
})

watch(() => [props.points, props.query, props.stage, props.selected, props.accepted, props.excluded, props.cited, props.documentFilter], redraw)
onBeforeUnmount(() => {
  glow.dispose()
  ring.dispose()
})
</script>

<template>
  <div class="space-visual">
    <div ref="host" class="viewport" aria-label="발췌문 3D 분포" />
    <button v-if="!unavailable" type="button" class="camera" @click="reset">
      <svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M4 11a8 8 0 1 1 3 7m-3-7V5m0 6h6" /></svg>
      시점 초기화
    </button>
    <slot />
    <p v-if="unavailable" class="fallback">3D 표시 불가 · 발췌문 목록에서 확인</p>
  </div>
</template>

<style scoped>
.space-visual {
  position: relative;
  min-width: 0;
  height: clamp(540px, 66vh, 760px);
  isolation: isolate;
  overflow: hidden;
  background: radial-gradient(ellipse at 50% 43%, #193548 0%, #11222c 49%, #0a141a 87%);
}
.space-visual::before {
  position: absolute;
  z-index: -1;
  inset: 0;
  background-image: radial-gradient(#7799b137 0.7px, transparent 0.7px);
  background-size: 25px 25px;
  mask-image: radial-gradient(ellipse, #000, transparent 87%);
  content: '';
}
.viewport { height: 100%; overflow: hidden; }
.viewport :deep(canvas) { display: block; touch-action: none; }
.camera {
  position: absolute;
  z-index: 1;
  top: 16px;
  right: 16px;
  display: inline-flex;
  gap: 6px;
  align-items: center;
  padding: 7px 9px;
  border: 1px solid #35495e;
  border-radius: 7px;
  color: #c8d6e4;
  background: #0d1a2be0;
  cursor: pointer;
  font-size: 11px;
}
.camera:hover { color: #fff; border-color: #7bbecb; }
.camera svg { width: 14px; height: 14px; stroke: currentColor; stroke-width: 1.6; stroke-linecap: round; stroke-linejoin: round; }
.fallback { position: absolute; inset: 35% 12% auto; color: #dfecff; text-align: center; }
@media (max-width: 960px) {
  .space-visual { height: clamp(395px, 54vh, 530px); }
}
@media (max-width: 760px) {
  .camera { top: 12px; right: 12px; }
}
</style>
