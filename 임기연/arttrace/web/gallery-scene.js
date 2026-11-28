import * as THREE from "./vendor/three/three-gallery.js";

const EASE_TIME = 580;
const lerp = (a, b, progress) => a + (b - a) * progress;

function frame(art, texture) {
  const holder = new THREE.Group();
  const height = 3.4;
  const width = height * art.dimensions[0] / art.dimensions[1];
  const photo = new THREE.Mesh(
    new THREE.PlaneGeometry(width, height),
    new THREE.MeshBasicMaterial({map: texture, toneMapped: false}),
  );
  photo.position.z = .105;
  holder.add(photo);
  const brass = new THREE.MeshStandardMaterial({color: 0xb38952, metalness: .35, roughness: .66});
  const dark = new THREE.MeshStandardMaterial({color: 0x432a1b, metalness: .2, roughness: .7});
  const highlight = new THREE.MeshBasicMaterial({color: 0xc9a76d});
  function rim(extra, depth, thickness, material, z) {
    const x = width / 2 + extra;
    const y = height / 2 + extra;
    for (const side of [-1, 1]) {
      const horizontal = new THREE.Mesh(new THREE.BoxGeometry(2 * x + thickness, thickness, depth), material);
      horizontal.position.set(0, side * y, z);
      holder.add(horizontal);
      const vertical = new THREE.Mesh(new THREE.BoxGeometry(thickness, 2 * y - thickness, depth), material);
      vertical.position.set(side * x, 0, z);
      holder.add(vertical);
    }
  }
  rim(.097, .23, .17, brass, 0);
  rim(.159, .04, .048, dark, .094);
  rim(.037, .014, .032, highlight, .119);
  rim(.109, .023, .027, brass, .123);
  return holder;
}

export async function mountScene(container, works, onFail) {
  const renderer = new THREE.WebGPURenderer({antialias: true, alpha: true});
  const canvas = renderer.domElement;
  try {
    await renderer.init();
  } catch (error) {
    renderer.dispose();
    throw error;
  }
  renderer.setClearColor(0, 0);
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.6));
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(37, 1, .1, 30);
  camera.position.set(0, .05, 7.1);
  scene.add(new THREE.AmbientLight(0xfff2d7, 1.65));
  const galleryLight = new THREE.PointLight(0xffcd89, 45, 14);
  galleryLight.position.set(-1.3, 2.8, 4);
  scene.add(galleryLight);
  const loader = new THREE.TextureLoader();
  const textures = [];
  try {
    for (const art of works) {
      const texture = await loader.loadAsync(art.image);
      texture.colorSpace = THREE.SRGBColorSpace;
      textures.push(texture);
    }
  } catch (error) {
    textures.forEach((texture) => texture.dispose());
    renderer.dispose();
    throw error;
  }
  const frames = works.map((art, index) => frame(art, textures[index]));
  frames.forEach((object, index) => {
    object.userData.workIndex = index;
    scene.add(object);
  });
  const picking = new THREE.Raycaster();

  let width = 0;
  let height = 0;
  let selected = 0;
  let frameRequest = 0;
  let visible = false;
  let disposed = false;
  let started = null;
  let startPoses = [];
  let targetPoses = [];

  function pose(index) {
    if (index === selected) return [0, .04, .12, 0, 1];
    const side = index < selected ? -1 : 1;
    const gap = Math.min(3.15, camera.aspect * 1.45 + .82);
    return [side * gap, -.04, -.79, -side * .41, .82];
  }
  function transform(object, values) {
    object.position.set(values[0], values[1], values[2]);
    object.rotation.y = values[3];
    object.scale.setScalar(values[4]);
  }
  function render() {
    if (!visible || disposed || !width || !height) return;
    try { renderer.render(scene, camera); }
    catch (error) { onFail(error); }
  }

  function tick(now) {
    frameRequest = 0;
    if (!visible || disposed) return;
    if (started === null) started = now;
    const ratio = Math.min(1, (now - started) / EASE_TIME);
    const eased = 1 - (1 - ratio) ** 3;
    frames.forEach((object, index) => transform(object, startPoses[index].map(
      (value, axis) => lerp(value, targetPoses[index][axis], eased),
    )));
    render();
    if (ratio < 1 && !disposed) frameRequest = requestAnimationFrame(tick);
  }
  function stop() {
    if (frameRequest) cancelAnimationFrame(frameRequest);
    frameRequest = 0;
  }
  function snap() {
    stop();
    frames.forEach((object, index) => transform(object, pose(index)));
    render();
  }
  function resize() {
    width = container.clientWidth;
    height = container.clientHeight;
    if (!width || !height) return;
    camera.aspect = width / height;
    camera.position.z = camera.aspect < .76 ? 8.25 : 7.1;
    camera.updateProjectionMatrix();
    renderer.setSize(width, height, false);
    snap();
  }
  const observer = new ResizeObserver(resize);
  canvas.className = "artwork-canvas";
  container.append(canvas);
  observer.observe(container);
  canvas.addEventListener("webglcontextlost", (event) => {
    event.preventDefault();
    if (!disposed) onFail(new Error("WebGL context lost"));
  });
  renderer.backend?.device?.lost?.then(() => {
    if (!disposed) onFail(new Error("WebGPU device lost"));
  });
  return {
    backend: renderer.backend.isWebGPUBackend ? "webgpu" : "webgl2",
    select(index, animate = true) {
      const changed = index !== selected;
      selected = index;
      if (!animate || !visible || !changed) { snap(); return; }
      startPoses = frames.map((object) => [
        object.position.x, object.position.y, object.position.z, object.rotation.y, object.scale.x,
      ]);
      targetPoses = frames.map((_, position) => pose(position));
      stop();
      started = null;
      frameRequest = requestAnimationFrame(tick);
    },
    show(next) {
      visible = next;
      if (visible) resize();
      else stop();
    },
    pick(x, y) {
      const bounds = canvas.getBoundingClientRect();
      if (!bounds.width || !bounds.height) return null;
      picking.setFromCamera(new THREE.Vector2(
        ((x - bounds.left) / bounds.width) * 2 - 1,
        -((y - bounds.top) / bounds.height) * 2 + 1,
      ), camera);
      const match = picking.intersectObjects(frames, true)[0];
      return match?.object.parent.userData.workIndex ?? null;
    },
    dispose() {
      if (disposed) return;
      disposed = true;
      stop();
      observer.disconnect();
      scene.traverse((node) => {
        node.geometry?.dispose();
        node.material?.dispose();
      });
      textures.forEach((texture) => texture.dispose());
      renderer.dispose();
      canvas.remove();
    },
  };
}
