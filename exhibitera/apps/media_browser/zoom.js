// The math for zooming and panning media in the lightbox

// A view is {scale, x, y}: how far the media is zoomed in and how far, in pixels, it is moved from the center of
// its container. Points are also relative to the center of the container. Sizes are {width, height} in pixels.

export const MIN_SCALE = 1
export const MAX_SCALE = 5 // Unless the media has more detail than that. See maxScale().

export function fittedSize (natural, container) {
  // Return the size of the media at a scale of 1, when it fills as much of the container as its shape allows

  if (!natural.width || !natural.height) return { ...container }
  const ratio = Math.min(container.width / natural.width, container.height / natural.height)
  return { width: natural.width * ratio, height: natural.height * ratio }
}

export function maxScale (natural, media) {
  // Return how far the media can be zoomed in: at least until each of its pixels fills a CSS pixel

  return Math.max(MAX_SCALE, (natural.width || 0) / media.width)
}

export function limitPan (view, media, container) {
  // Return where the media should rest: with its edges outside the container or, in a direction in which it doesn't
  // fill the container, centered.

  return clampPan(view, {
    x: (media.width * view.scale - container.width) / 2,
    y: (media.height * view.scale - container.height) / 2
  })
}

export function limitGesture (view, media) {
  // Return where the media can be while it's being touched: with its edges no further in than when it isn't zoomed.
  // Pinching any part of the media stays within this limit as it zooms in, so the media can follow the fingers
  // exactly. limitPan() doesn't allow that until the media fills the container.

  return clampPan(view, {
    x: media.width * (view.scale - 1) / 2,
    y: media.height * (view.scale - 1) / 2
  })
}

function clampPan (view, max) {
  const clamp = (value, limit) => Math.min(Math.max(value, -Math.max(0, limit)), Math.max(0, limit))
  return { scale: view.scale, x: clamp(view.x, max.x), y: clamp(view.y, max.y) }
}

export function moveView (view, from, to, factor = 1, max = MAX_SCALE) {
  // Zoom by the given factor while moving the part of the media at the point `from` to the point `to`

  const scale = Math.min(Math.max(view.scale * factor, MIN_SCALE), max)
  const applied = scale / view.scale // Less than what was asked for if we've reached a limit

  return {
    scale,
    x: to.x - (from.x - view.x) * applied,
    y: to.y - (from.y - view.y) * applied
  }
}

export function wheelFactor (event) {
  // Return how much to zoom for a turn of the mouse wheel. Browsers also report pinching a trackpad as a wheel event,
  // with the Ctrl key held and much smaller distances.

  const pixels = event.deltaY * (event.deltaMode === 1 ? 33 : event.deltaMode === 2 ? 600 : 1)
  const limited = Math.min(Math.max(pixels, -200), 200)
  return Math.exp(-limited * (event.ctrlKey && Math.abs(limited) < 50 ? 0.01 : 0.002))
}

export function viewport (view, media, container) {
  // Return the view as OpenSeadragon describes it: the zoom is how many times wider the media is than the container,
  // and x and y are the part of the media at the center of the container, as fractions of the media's width

  const width = media.width * view.scale
  return {
    zoom: width / container.width,
    x: 0.5 - view.x / width,
    y: media.height / media.width / 2 - view.y / width
  }
}

export function visibleArea (view, media, container) {
  // Return the part of the media that can be seen, as fractions of its width and height

  const range = (offset, mediaSize, containerSize) => {
    const size = mediaSize * view.scale
    const start = Math.max(0, 0.5 - (containerSize / 2 + offset) / size)
    const end = Math.min(1, 0.5 + (containerSize / 2 - offset) / size)
    return { start, size: end - start }
  }

  const horizontal = range(view.x, media.width, container.width)
  const vertical = range(view.y, media.height, container.height)
  return { left: horizontal.start, top: vertical.start, width: horizontal.size, height: vertical.size }
}
