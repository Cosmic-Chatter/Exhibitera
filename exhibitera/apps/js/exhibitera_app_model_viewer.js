// Shows 3D models that can be turned and zoomed by touch. Everything that uses three.js is in this file, so that it's
// the only one to check after updating three.js with scripts/update_three.mjs.
//
// three.js is large, so import this file only when there is a model to show: await import('…/exhibitera_app_model_viewer.js')

import * as THREE from './three/build/three.module.js'
import { OrbitControls } from './three/examples/jsm/controls/OrbitControls.js'
import { RoomEnvironment } from './three/examples/jsm/environments/RoomEnvironment.js'

const LOADERS = './three/examples/jsm/loaders/'

const FIELD_OF_VIEW = 35 // Degrees
const START_ANGLE = 12 // How many degrees above the model the view starts
const SECONDS_PER_TURN = 40
const MAX_PIXELS = 2560 * 1440 // Drawing more than this is slow on small computers with large displays
const NEUTRAL_COLOR = 0xb8b8b8 // For models without any colors

let current = null // The model being shown or loaded

export async function open (url, container, { onFail = () => {} } = {}) {
  // Show the model from url in container, replacing any earlier one. Returns whether it's now being shown, which is
  // false if it was closed while loading. Throws an error if the model can't be shown. If it stops working later,
  // it's closed and onFail is called.

  close()
  const view = { container, onFail, manager: new THREE.LoadingManager() }
  current = view

  try {
    createRenderer(view)
    const model = await load(url, view.manager, view.renderer)
    if (current !== view) {
      disposeModel(model)
      return false
    }
    addModel(view, model)
    resize(view)
    await view.renderer.compileAsync(view.scene, view.camera) // Otherwise, drawing it for the first time is slow
    if (current !== view) return false
    startDrawing(view)
    return true
  } catch (error) {
    if (current !== view) return false // Closing stops the download, which is also an error
    close()
    throw error
  }
}

export function close () {
  // Stop showing or loading the model and free its memory. Browsers only allow a few 3D views at once, and don't
  // always notice when one is no longer used, so this gives it up explicitly.

  const view = current
  if (view === null) return
  current = null

  view.manager.abort()
  view.resizeObserver?.disconnect()
  view.controls?.dispose()
  if (view.model) disposeModel(view.model)
  view.environment?.dispose()
  if (view.renderer) {
    view.renderer.setAnimationLoop(null)
    view.renderer.dispose()
    view.renderer.forceContextLoss()
    view.renderer.domElement.remove()
  }
}

export function resetView () {
  // Go back to how the model was first shown, and let it turn again

  if (!current?.distance) return // It's still loading
  current.controls.target.set(0, 0, 0)
  current.distance = null
  resize(current)
  current.controls.autoRotate = true
}

export async function load (url, manager, renderer = null) {
  // Load the model from url and return it as a three.js object. renderer is used to choose the best kind of compressed
  // textures, which can't be loaded without it.

  const type = url.split(/[?#]/)[0].split('.').pop().toLowerCase()

  switch (type) {
    case 'glb':
    case 'gltf':
      return loadGLTF(url, manager, renderer)
    case 'obj': {
      const { OBJLoader } = await import(LOADERS + 'OBJLoader.js')
      const model = await new OBJLoader(manager).loadAsync(url)
      model.traverse((object) => {
        // The colors are in a separate file
        if (object.isMesh) object.material = createNeutralMaterial(object.geometry.hasAttribute('color'))
      })
      return model
    }
    case 'fbx': {
      const { FBXLoader } = await import(LOADERS + 'FBXLoader.js')
      return new FBXLoader(manager).loadAsync(url)
    }
    case 'stl': {
      const { STLLoader } = await import(LOADERS + 'STLLoader.js')
      const geometry = await new STLLoader(manager).loadAsync(url)
      return turnUpright(new THREE.Mesh(geometry, createNeutralMaterial(geometry.hasColors === true)))
    }
    case 'ply': {
      const { PLYLoader } = await import(LOADERS + 'PLYLoader.js')
      return turnUpright(createFromPLY(await new PLYLoader(manager).loadAsync(url)))
    }
    case '3mf': {
      const { ThreeMFLoader } = await import(LOADERS + '3MFLoader.js')
      const model = await new ThreeMFLoader(manager).loadAsync(url)
      model.traverse((object) => {
        if (!object.isMesh || object.material.name !== THREE.Loader.DEFAULT_MATERIAL_NAME) return
        object.material = createNeutralMaterial(false)
        object.material.flatShading = true // These files don't say which edges are smooth
      })
      return turnUpright(model)
    }
    case 'dae': {
      const { ColladaLoader } = await import(LOADERS + 'ColladaLoader.js')
      const result = await new ColladaLoader(manager).loadAsync(url)
      if (!result?.scene) throw new Error('The file has no scene')
      return result.scene
    }
    case '3ds': {
      const { TDSLoader } = await import(LOADERS + 'TDSLoader.js')
      return turnUpright(await new TDSLoader(manager).loadAsync(url))
    }
    case 'usdz': {
      const { USDLoader } = await import(LOADERS + 'USDLoader.js')
      return new USDLoader(manager).loadAsync(url)
    }
    default:
      throw new Error(`3D models of type ${type} aren't supported`)
  }
}

async function loadGLTF (url, manager, renderer) {
  // Load a glTF model, including ones whose shapes or textures are compressed

  const [{ GLTFLoader }, { DRACOLoader, DRACO_GLTF_CONFIG }, { KTX2Loader }, { MeshoptDecoder }] = await Promise.all([
    import(LOADERS + 'GLTFLoader.js'),
    import(LOADERS + 'DRACOLoader.js'),
    import(LOADERS + 'KTX2Loader.js'),
    import('./three/examples/jsm/libs/meshopt_decoder.module.js')
  ])

  const loader = new GLTFLoader(manager)
  // These only load their decoders if the model needs them
  const draco = new DRACOLoader(manager).setDecoderPath(DRACO_GLTF_CONFIG)
  const ktx2 = renderer ? new KTX2Loader(manager).detectSupport(renderer) : null
  loader.setDRACOLoader(draco)
  loader.setKTX2Loader(ktx2)
  loader.setMeshoptDecoder(MeshoptDecoder)

  try {
    const { scene } = await loader.loadAsync(url)
    if (!scene) throw new Error('The file has no scene')
    return scene
  } finally {
    draco.dispose()
    ktx2?.dispose()
  }
}

function createFromPLY (geometry) {
  // Return the model for a PLY file, which can be a surface or a cloud of points

  const hasColors = geometry.hasAttribute('color')
  if (geometry.index !== null) return new THREE.Mesh(geometry, createNeutralMaterial(hasColors))

  return new THREE.Points(geometry, new THREE.PointsMaterial({
    color: hasColors ? 0xffffff : NEUTRAL_COLOR,
    vertexColors: hasColors,
    size: 2,
    sizeAttenuation: false
  }))
}

function createNeutralMaterial (vertexColors) {
  // Return a material for models that don't have their own. Scanned models often have holes, so show both sides.

  return new THREE.MeshStandardMaterial({
    color: vertexColors ? 0xffffff : NEUTRAL_COLOR,
    vertexColors,
    roughness: 0.7,
    metalness: 0,
    side: THREE.DoubleSide
  })
}

function turnUpright (object) {
  // In these types of files, which don't say which way is up, it's usually Z. In three.js, it's Y.

  const group = new THREE.Group()
  group.rotation.x = -Math.PI / 2
  group.add(object)
  return group
}

function createRenderer (view) {
  // Create the canvas and what surrounds the model. Throws an error if the browser can't show 3D.

  view.renderer = new THREE.WebGLRenderer({ alpha: true, antialias: true })
  view.renderer.toneMapping = THREE.NeutralToneMapping // Keeps the colors of the model
  view.renderer.domElement.addEventListener('webglcontextlost', () => {
    // The browser took the 3D view away, such as when the graphics driver restarts
    if (current !== view) return
    close()
    view.onFail()
  })

  view.scene = new THREE.Scene()
  view.camera = new THREE.PerspectiveCamera(FIELD_OF_VIEW, 1, 0.01, 100)
  view.scene.add(view.camera)

  const generator = new THREE.PMREMGenerator(view.renderer)
  const room = new RoomEnvironment()
  view.environment = generator.fromScene(room, 0.04)
  view.scene.environment = view.environment.texture
  view.scene.environmentIntensity = 0.65 // Shows colors about as bright as they are in the file
  room.dispose()
  generator.dispose()
}

function addModel (view, model) {
  // Put the model in the scene at a standard size, since files can use any unit

  view.model = model
  prepareModel(view, model)

  const box = new THREE.Box3().setFromObject(model)
  const size = box.getSize(new THREE.Vector3())
  const radius = size.length() / 2
  if (!(radius > 0 && radius < Infinity)) throw new Error('The file has nothing to show')

  const group = new THREE.Group()
  group.add(model)
  group.scale.setScalar(1 / radius)
  group.position.copy(box.getCenter(new THREE.Vector3())).divideScalar(-radius)
  view.scene.add(group)
  view.size = size.divideScalar(radius)

  const controls = new OrbitControls(view.camera, view.renderer.domElement)
  view.controls = controls
  controls.enableDamping = true
  controls.maxTargetRadius = 1 // Keep the model in view
  controls.autoRotate = true
  controls.autoRotateSpeed = 60 / SECONDS_PER_TURN
  controls.addEventListener('start', () => { controls.autoRotate = false })
}

function prepareModel (view, model) {
  // Adapt the model to how it's shown here

  const lights = []
  let needsLight = false

  model.traverse((object) => {
    if (object.isLight) lights.push(object)
    if (!object.isMesh) return

    // Without normals, there is no shading
    if (!object.geometry.hasAttribute('normal')) object.geometry.computeVertexNormals()
    // Older kinds of materials ignore the environment
    if (getMaterials(object).some((material) => !material.isMeshStandardMaterial)) needsLight = true
  })

  // Lights meant for other programs can be far too bright
  for (const light of lights) light.removeFromParent()

  if (needsLight) {
    view.scene.add(new THREE.HemisphereLight(0xffffff, 0x999999, 1.5))
    const light = new THREE.DirectionalLight(0xffffff, 1.6)
    light.position.set(-1, 1, 1) // From the upper left of the screen, however the model is turned
    view.camera.add(light, light.target)
  }
}

function startDrawing (view) {
  // Show the model, and keep drawing it while it moves

  view.container.replaceChildren(view.renderer.domElement)
  draw(view)

  let needsDrawing = false
  view.resizeObserver = new ResizeObserver(() => {
    resize(view)
    needsDrawing = true
  })
  view.resizeObserver.observe(view.container)

  let lastTime = null
  view.renderer.setAnimationLoop((time) => {
    // After a pause, such as when the page was hidden, continue from the same place
    const seconds = lastTime === null ? 0 : Math.min((time - lastTime) / 1000, 0.1)
    lastTime = time
    if (view.controls.update(seconds) || needsDrawing) {
      draw(view)
      needsDrawing = false
    }
  })
}

function draw (view) {
  // Draw the model, with the light coming from the same place on the screen whichever side is in front

  view.scene.environmentRotation.y = view.controls.getAzimuthalAngle()
  view.renderer.render(view.scene, view.camera)
}

function resize (view) {
  // Fit the canvas to the container, and the model to the canvas. While the container is hidden, it has no size.

  const width = view.container.clientWidth || 1
  const height = view.container.clientHeight || 1

  const pixelRatio = Math.min(window.devicePixelRatio, 2, Math.sqrt(MAX_PIXELS / (width * height)))
  view.renderer.setPixelRatio(pixelRatio)
  view.renderer.setSize(width, height)

  const { camera, controls } = view
  camera.aspect = width / height
  camera.updateProjectionMatrix()

  // Keep the same zoom and angle as before
  const distance = getDistance(view.size, camera.aspect)
  const zoom = view.distance ? camera.position.distanceTo(controls.target) / view.distance : 1
  const direction = view.distance
    ? camera.position.clone().sub(controls.target).normalize()
    : new THREE.Vector3(0, 0, 1).applyAxisAngle(new THREE.Vector3(1, 0, 0), -THREE.MathUtils.degToRad(START_ANGLE))
  view.distance = distance
  controls.minDistance = distance * 0.2
  controls.maxDistance = distance
  camera.position.copy(controls.target).addScaledVector(direction, distance * zoom)
  camera.lookAt(controls.target)
}

function getDistance (size, aspect) {
  // Return how far away the camera has to be to see the whole model while it turns

  const turningRadius = Math.hypot(size.x, size.z) / 2
  const angle = THREE.MathUtils.degToRad(START_ANGLE)
  const halfHeight = size.y / 2 * Math.cos(angle) + turningRadius * Math.sin(angle)
  const vertical = Math.tan(THREE.MathUtils.degToRad(FIELD_OF_VIEW / 2))
  return Math.max(halfHeight / vertical, turningRadius / (vertical * aspect)) + turningRadius
}

function getMaterials (object) {
  return [object.material].flat().filter(Boolean)
}

function disposeModel (model) {
  // Free the memory used by the model, which isn't automatic in three.js

  model.traverse((object) => {
    object.geometry?.dispose()
    object.skeleton?.dispose()
    for (const material of getMaterials(object)) {
      for (const value of Object.values(material)) {
        if (!value?.isTexture) continue
        value.dispose()
        value.source?.data?.close?.() // An ImageBitmap
      }
      material.dispose()
    }
  })
}
