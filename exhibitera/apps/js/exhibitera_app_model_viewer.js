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
const TEXTURE_TIMEOUT = 10000 // How many milliseconds to wait for textures before showing the model without them

let current = null // The model being shown or loaded
let lastPicture = Promise.resolve() // Settles when the last picture that was asked for is done

export async function open (url, container, { onFail = () => {} } = {}) {
  // Show the model from url in container, replacing any earlier one. Returns whether it's now being shown, which is
  // false if it was closed while loading. Throws an error if the model can't be shown. If it stops working later,
  // it's closed and onFail is called.

  close()
  const view = createView()
  Object.assign(view, { container, onFail })
  current = view

  try {
    createRenderer(view)
    await loadModel(view, url)
    if (current !== view) {
      releaseView(view)
      return false
    }
    fitToContainer(view)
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
  // Stop showing or loading the model

  if (current === null) return
  const view = current
  current = null
  releaseView(view)
}

export function takePicture (url, size = 800) {
  // Return a promise for a PNG of the model from url, as it looks when it's opened. It's square, with a transparent
  // background. Only one is made at a time, since each needs its own 3D view.

  const picture = lastPicture.then(() => drawPicture(url, size))
  lastPicture = picture.catch(() => {})
  return picture
}

async function drawPicture (url, size) {
  const view = createView()
  try {
    createRenderer(view)
    await loadModel(view, url)
    resize(view, size * 2, size * 2) // Larger, since there is space around the model for when it turns
    draw(view)
    return await cropPicture(view.renderer.domElement, size)
  } finally {
    releaseView(view)
  }
}

function cropPicture (source, size) {
  // Return a promise for a square PNG of the part of the canvas that isn't empty

  // Look for the edges in a smaller copy, which is faster
  const small = document.createElement('canvas')
  small.width = small.height = 400
  const smallContext = small.getContext('2d', { willReadFrequently: true })
  smallContext.drawImage(source, 0, 0, small.width, small.height)
  const { data } = smallContext.getImageData(0, 0, small.width, small.height)
  let [left, top, right, bottom] = [small.width, small.height, -1, -1]
  for (let i = 3; i < data.length; i += 4) {
    if (data[i] < 10) continue
    const pixel = (i - 3) / 4
    const x = pixel % small.width
    const y = Math.floor(pixel / small.width)
    left = Math.min(left, x)
    right = Math.max(right, x)
    top = Math.min(top, y)
    bottom = Math.max(bottom, y)
  }
  if (right < 0) throw new Error('The picture is empty')

  const scale = source.width / small.width
  const side = (Math.max(right - left, bottom - top) + 1) * 1.1 * scale // With a small margin
  const x = (left + right + 1) / 2 * scale - side / 2
  const y = (top + bottom + 1) / 2 * scale - side / 2

  const picture = document.createElement('canvas')
  picture.width = picture.height = size
  const context = picture.getContext('2d')
  context.imageSmoothingQuality = 'high'
  context.drawImage(source, x, y, side, side, 0, 0, size, size)
  return new Promise((resolve, reject) => {
    picture.toBlob((blob) => { blob ? resolve(blob) : reject(new Error('The browser could not save the picture')) })
  })
}

function createView () {
  // Return the start of a 3D view, which holds everything that releaseView() has to free

  const view = { manager: new THREE.LoadingManager() }
  view.isComplete = new Promise((resolve) => { view.manager.onLoad = resolve })
  return view
}

function releaseView (view) {
  // Stop loading and drawing, and free the memory. Browsers only allow a few 3D views at once, and don't always notice
  // when one is no longer used, so this gives it up explicitly.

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

async function loadModel (view, url) {
  // Load the model from url and put it in the scene

  addModel(view, await load(url, view.manager, view.renderer))
  // Some types of files are ready before their textures
  await Promise.race([view.isComplete, new Promise((resolve) => { setTimeout(resolve, TEXTURE_TIMEOUT) })])
  removeMissingTextures(view.model)
}

function removeMissingTextures (model) {
  // Use the plain color of a material if its texture couldn't be loaded. Otherwise, it would be black.

  model.traverse((object) => {
    for (const material of getMaterials(object)) {
      for (const [name, value] of Object.entries(material)) {
        if (value?.isTexture && !value.image) material[name] = null
      }
    }
  })
}

export function resetView () {
  // Go back to how the model was first shown, and let it turn again

  if (!current?.distance) return // It's still loading
  current.controls.target.set(0, 0, 0)
  current.distance = null
  fitToContainer(current)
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
    fitToContainer(view)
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

function fitToContainer (view) {
  // Fit the canvas to the container. While the container is hidden, it has no size.

  const width = view.container.clientWidth || 1
  const height = view.container.clientHeight || 1
  resize(view, width, height, Math.min(window.devicePixelRatio, 2, Math.sqrt(MAX_PIXELS / (width * height))))
}

function resize (view, width, height, pixelRatio = 1) {
  // Change the size of the canvas, and fit the model to it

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
