/* global OpenSeadragon */

// Draws very large images in the lightbox by loading only the tiles that are on the screen.
//
// OpenSeadragon chooses, loads and draws the tiles, but doesn't handle any touches. Instead, it copies the position of
// the lightbox's <img>, so that these images move exactly like any other media. The <img> holds a smaller version of
// the image, which can be seen until the first tiles are ready.

import * as mbZoom from './zoom.js'

let viewer = null
let imageEl = null
let current = null // The image being shown, as described by the server
let showWhenReady = null
let tileFailed = false

export function open (tiles, img, onReady) {
  // Show the image described by tiles, which comes from /files/{filename}/tiles, on top of img. The tiles stay hidden
  // until they fill the view, since the first ones to load are blurry. onReady is called when they appear.

  close()
  if (typeof OpenSeadragon === 'undefined') return // The browser is too old for it, so only show the smaller version

  if (viewer === null) createViewer()
  current = tiles
  imageEl = img
  showWhenReady = onReady
  tileFailed = false

  // Without this, faint lines show between the tiles of images with transparent parts
  const { ALWAYS, NEVER } = OpenSeadragon.SUBPIXEL_ROUNDING_OCCURRENCES
  viewer.subPixelRoundingForTransparency = tiles.format === 'webp' ? ALWAYS : NEVER

  viewer.open({
    width: tiles.width,
    height: tiles.height,
    tileSize: tiles.tile_size,
    tileOverlap: tiles.overlap,
    minLevel: 8, // The levels before this one are smaller than a single tile
    getTileUrl: (level, column, row) =>
      `${tiles.url}/tiles/${level}/${column}_${row}.${tiles.format}?v=${tiles.version}`,
    hasTransparency: () => tiles.format === 'webp'
  })
}

export function close () {
  // Stop showing tiles and free their memory

  if (current === null) return
  current = null
  imageEl.style.visibility = ''
  viewer.element.style.visibility = 'hidden'
  viewer.close()
}

export function follow () {
  // Move the tiles to where the <img> is now, including partway through a CSS transition

  if (current === null || !viewer.isOpen()) return

  const container = { width: imageEl.parentElement.clientWidth, height: imageEl.parentElement.clientHeight }
  if (!container.width || !container.height) return

  const { a, e, f } = new DOMMatrix(getComputedStyle(imageEl).transform)
  const { zoom, x, y } = mbZoom.viewport({ scale: a, x: e, y: f }, mbZoom.fittedSize(current, container), container)
  viewer.viewport.zoomTo(zoom, null, true)
  viewer.viewport.panTo(new OpenSeadragon.Point(x, y), true)
}

function createViewer () {
  // The same viewer is used for every image, since exhibits can run for months without reloading

  const element = document.getElementById('mediaLightboxTiles')
  element.style.visibility = 'hidden'

  viewer = new OpenSeadragon.Viewer({
    element,
    drawer: 'canvas', // WebGL can stop working on a display that is always on, and isn't used on iPads anyway
    showNavigationControl: false,
    mouseNavEnabled: false,
    keyboardNavEnabled: false,
    tileRetryMax: 3,
    tileRetryDelay: 1000
  })
  viewer.addHandler('open', () => {
    follow()
    viewer.world.getItemAt(0).addOnceHandler('fully-loaded-change', () => {
      if (current === null) return
      element.style.visibility = 'visible'
      // If a tile couldn't be loaded, the smaller version fills the gap. Otherwise, it's covered, and would only show
      // through any transparent parts.
      if (tileFailed) return
      imageEl.style.visibility = 'hidden'
      showWhenReady()
    })
  })
  viewer.addHandler('tile-load-failed', () => { tileFailed = true })
  // When the screen is turned or resized, OpenSeadragon keeps a different part of the image in view than the <img> does.
  // It moves the image just after this event, so wait for that.
  viewer.addHandler('resize', () => { queueMicrotask(follow) })
}
