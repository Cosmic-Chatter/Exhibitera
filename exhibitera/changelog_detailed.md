# Detailed changelog

A working log of changes made by Claude, with more detail than [changelog.md](changelog.md). It is source material for that file, which is written by hand. Newest entries come first within each version.

# Exhibitera 6.2

## Apps

### Very large images: tiles made in the background
_2026-12-27. Groundwork: Media Browser's lightbox doesn't use the tiles yet. Not yet tried on Windows, Linux or a Raspberry Pi._

**New**
- Apps cuts images with more than 4,096 pixels on a side into small tiles, so that pages can later show them without loading the whole image.
- Images that are already present get tiles the next time Apps starts. Images that are uploaded, replaced or copied from Hub get them right away.
- Images added to the content folder by hand get them when Apps first makes a thumbnail for them, or the next time it starts.

**Fixed**
- Thumbnails for extremely large images (such as 20,000 x 20,000) couldn't be made, so they showed a placeholder. If the tiles aren't ready yet, the thumbnail can take up to a minute to appear.

**Good to know**
- Tiles use disk space: 206 MB for a 143 MB test photo. Apps always leaves at least 1 GB free.
- A 20,000 x 20,000 image takes about 2 GB of memory while its tiles are made. If there isn't enough memory or disk space, Apps logs it and tries again the next time it starts.
- A damaged image is logged and not tried again until the file changes.
- Animated images and SVGs don't get tiles.

**Technical**
- `apps/features/tiles.py` manages the queue. `apps/features/tile_maker.py` makes the tiles in a separate, low-priority process. A packaged Apps runs itself with `--make-tiles` for this (see `Exhibitera_Apps.py`).
- Tiles use the Deep Zoom layout, in `thumbnails/tiles`. They're upright and converted to sRGB. Images with transparency use WebP; the rest use JPEG.
- No API functions were added, and there are no new dependencies.
- Tests: `apps/tests/unit/tiles_test.py` and `tile_maker_test.py`

### Media Browser: pinch-to-zoom follows your fingers
_2026-12-23, updated 2026-12-27. Tried on a real iPad._

**New**
- Pinching in the lightbox zooms into the place being pinched. It used to always zoom around the center of the media.
- Media can be panned with two fingers while pinching.
- The media stays exactly under the fingers for the whole gesture. If that leaves uneven blank space around it, it glides into place when the fingers are lifted.

**Fixed**
- Quickly pinching all the way out could leave the media off-center until the zoom was reset.
- Media with a different shape than the lightbox, such as a panorama, could be left panned into the blank bars around it.
- The zoom indicator showed the wrong area for that media.
- In Safari, zooming out could leave thin lines from the edges of the media behind. The fix was confirmed on a real iPad.
- A finger or palm resting on the title, caption or credit affected the zoom.

**Unchanged**
- Applies to both images and videos.
- Zoom is still limited to 5x. A single tap still closes the lightbox, and a double tap still zooms out.

**Technical**
- While touched, the media is limited by `limitGesture()`; when released, it settles to `limitPan()`. Gestures are measured from the first movement rather than from touch-down, since fingers shift as they land.
- `setZoom()` makes Safari redraw all of `#zoomContainer` by switching its background between two transparent colors. `will-change: transform` also removes the lines but blurs zoomed images.
- The zoom math moved to a new module, `apps/media_browser/zoom.js`. Touch handling remains in `apps/media_browser/media_browser.js`.
- Tests: `apps/tests/unit/media_browser_zoom_test.py`

## Hub and Apps

### Version 6.2 and API level 6.2
_2026-12-23. Commit 6de3917._

**Compatibility**
- Hub 6.2 works with Apps 6.0 and 6.1.
- Apps 6.2 needs Hub 6.2, so Hub should be upgraded first or at the same time.

**Technical**
- Hub and Apps now call each other at `/external/v6.2`. Versions 6 and 6.1 are still served unchanged.
- No functions have been added to API 6.2 yet. New ones are marked with `since="6.2"`.
- Hub's `checkConnection` endpoints, including the Core API's, now list 6.2 as supported.

**To do before release**
- Hub's What's New window is titled 6.2, but still describes the features of 6.1.
