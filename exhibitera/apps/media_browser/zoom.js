// The math for zooming and panning media in the lightbox

// A view is {scale, x, y}: how far the media is zoomed in and how far, in pixels, it is moved from the center of
// its container. Points are also relative to the center of the container. Sizes are {width, height} in pixels.

export const MIN_SCALE = 1
export const MAX_SCALE = 5

export function fittedSize (natural, container) {
  // Return the size of the media at a scale of 1, when it fills as much of the container as its shape allows

  if (!natural.width || !natural.height) return { ...container }
  const ratio = Math.min(container.width / natural.width, container.height / natural.height)
  return { width: natural.width * ratio, height: natural.height * ratio }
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

export function moveView (view, from, to, factor = 1) {
  // Zoom by the given factor while moving the part of the media at the point `from` to the point `to`

  const scale = Math.min(Math.max(view.scale * factor, MIN_SCALE), MAX_SCALE)
  const applied = scale / view.scale // Less than what was asked for if we've reached a limit

  return {
    scale,
    x: to.x - (from.x - view.x) * applied,
    y: to.y - (from.y - view.y) * applied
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
