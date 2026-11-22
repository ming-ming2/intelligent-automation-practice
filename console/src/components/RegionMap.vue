<script setup lang="ts">
import { onMounted, ref, watch } from 'vue'
import * as THREE from 'three'

import { useThreeScene } from '@/composables/useThreeScene'

type Ring = [number, number][]
type Polygon = Ring[]
type Feature = {
  properties: { shapeName: string }
  geometry: { type: 'Polygon'; coordinates: Polygon } | { type: 'MultiPolygon'; coordinates: Polygon[] }
}

// Label locations are fixed display positions, independent of the API's addresses.
const regions: Record<string, [string, number, number]> = {
  Seoul: ['서울특별시', 127.02, 37.57],
  Incheon: ['인천광역시', 126.64, 37.47],
  Gyeonggi: ['경기도', 127.29, 37.26],
  Gangwon: ['강원특별자치도', 128.45, 37.67],
  'North Chungcheong': ['충청북도', 127.76, 36.87],
  'South Chungcheong': ['충청남도', 126.87, 36.49],
  Sejong: ['세종특별자치시', 127.29, 36.59],
  Daejeon: ['대전광역시', 127.39, 36.33],
  'North Jeolla': ['전북특별자치도', 127.14, 35.76],
  'South Jeolla': ['전라남도', 126.87, 34.87],
  Gwangju: ['광주광역시', 126.89, 35.16],
  'North Gyeongsang': ['경상북도', 128.87, 36.43],
  'South Gyeongsang': ['경상남도', 128.14, 35.27],
  Daegu: ['대구광역시', 128.58, 35.86],
  Ulsan: ['울산광역시', 129.27, 35.55],
  Busan: ['부산광역시', 129.06, 35.18],
  Jeju: ['제주특별자치도', 126.53, 33.39],
}

const props = defineProps<{ counts: Record<string, number>; selected: string }>()
const emit = defineEmits<{ select: [name: string] }>()
const host = ref<HTMLElement | null>(null)
const features = ref<Feature[]>([])
const failure = ref(false)

function project([lon, lat]: [number, number]) {
  return new THREE.Vector2((lon - 128) * 1.9, (lat - 35.7) * 2.35)
}

const { unavailable, redraw, reset } = useThreeScene(host, 0xe8f2f1, [0, 15, 9.5], (group) => {
  const maximum = Math.max(1, ...Object.values(props.counts))
  const light = new THREE.DirectionalLight(0xffffff, 2.0)
  light.position.set(-6, 10, 4)
  group.add(light, new THREE.AmbientLight(0xffffff, 1.25))
  for (const feature of features.value) {
    const region = regions[feature.properties.shapeName]
    if (!region) continue
    const [name, lon, lat] = region
    const active = props.selected === name
    const polygons = feature.geometry.type === 'Polygon' ? [feature.geometry.coordinates] : feature.geometry.coordinates
    for (const [outer, ...holes] of polygons) {
      if (!outer || outer.length < 4) continue
      const shape = new THREE.Shape(outer.map(project))
      for (const hole of holes) shape.holes.push(new THREE.Path(hole.map(project)))
      const area = new THREE.Mesh(
        new THREE.ExtrudeGeometry(shape, { depth: 0.075, bevelEnabled: false }),
        [
          new THREE.MeshBasicMaterial({ color: active ? 0xadebd8 : 0xe1eeea }),
          new THREE.MeshBasicMaterial({ color: active ? 0x64bcaa : 0xc3d9d2 }),
        ],
      )
      area.rotation.x = -Math.PI / 2
      area.userData.id = name
      group.add(area)
      const outline = new THREE.LineLoop(
        new THREE.BufferGeometry().setFromPoints(outer.map((coord) => {
          const { x, y } = project(coord)
          return new THREE.Vector3(x, 0.08, -y)
        })),
        new THREE.LineBasicMaterial({ color: active ? 0x008676 : 0x9dbbb3 }),
      )
      group.add(outline)
    }
    const count = props.counts[name] ?? 0
    if (!count && !active) continue
    const height = count ? 2.65 * count / maximum : 0.055
    const bar = new THREE.Mesh(
      new THREE.BoxGeometry(0.2, height, 0.2),
      [
        new THREE.MeshLambertMaterial({ color: active ? 0x007d7b : 0x337f71 }),
        new THREE.MeshLambertMaterial({ color: active ? 0x087c74 : 0x52988a }),
        new THREE.MeshBasicMaterial({ color: active ? 0xa2eccd : 0x8ac2b2 }),
        new THREE.MeshLambertMaterial({ color: 0x286e62 }),
        new THREE.MeshLambertMaterial({ color: active ? 0x0a8f82 : 0x488e80 }),
        new THREE.MeshLambertMaterial({ color: 0x337f71 }),
      ],
    )
    const { x, y } = project([lon, lat])
    bar.userData.id = name
    bar.position.set(x, 0.075 + height / 2, -y)
    group.add(bar)
  }
}, (name) => emit('select', name), { transparent: true })

async function load() {
  failure.value = false
  try {
    const response = await fetch('/sido.geojson')
    if (!response.ok) throw new Error('경계 불러오기 실패')
    const data = await response.json() as { features: Feature[] }
    if (data.features.length !== 17 || data.features.some((item) => !regions[item.properties.shapeName])) {
      throw new Error('시·도 경계 불일치')
    }
    features.value = data.features
  } catch {
    failure.value = true
  }
}
onMounted(load)
watch(() => [features.value, props.counts, props.selected], redraw)
</script>

<template>
  <div class="map-visual">
    <div ref="host" class="viewport" aria-label="시·도별 공개 실종정보 3차원 지도" />
    <button v-if="!unavailable && !failure" type="button" class="btn camera" @click="reset">시점 초기화</button>
    <div v-if="!unavailable && !failure" class="map-key"><span aria-hidden="true" />막대 높이 · 등록 건수</div>
    <div v-else class="map-fallback">
      {{ failure ? '시·도 경계 조회 실패' : '3D 지도 표시 불가' }} · 지역별 건수는 목록에서 확인
      <button v-if="failure" type="button" class="btn" @click="load">다시 불러오기</button>
    </div>
  </div>
</template>

<style scoped>
.map-visual {
  position: relative;
  min-width: 0;
  background-color: #edf6f3;
  background-image: linear-gradient(#87ada322 1px, transparent 1px), linear-gradient(90deg, #87ada322 1px, transparent 1px);
  background-size: 26px 26px;
}
.viewport { height: clamp(410px, 63vh, 720px); overflow: hidden; }
.viewport :deep(canvas) { display: block; touch-action: none; }
.camera { position: absolute; top: 12px; right: 12px; background: var(--bg-card); }
.map-key { position: absolute; left: 12px; bottom: 12px; display: flex; align-items: center; gap: 6px; padding: 5px 8px; border: 1px solid var(--border-soft); border-radius: var(--radius); background: var(--bg-card); color: var(--text-secondary); font-size: 11px; pointer-events: none; }
.map-key span { width: 6px; height: 12px; border-top: 2px solid #8ac2b2; background: #488e80; }
.map-fallback { position: absolute; inset: 25% 15% auto; }
</style>
