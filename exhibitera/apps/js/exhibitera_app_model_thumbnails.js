// Makes the thumbnails of 3D models. Only a browser can draw them, so the first page that needs one takes a picture of
// the model and sends it to Apps, which keeps it for the other pages and for next time.

import * as exFiles from '../../common/files.js'
import * as exCommon from './exhibitera_app_common.js'

const inProgress = new Map() // The promise for each thumbnail that's being checked or made
const failed = new Set() // Models that can't be drawn, so that this doesn't keep trying
const versions = new Map() // When this page made each thumbnail

export function prepare (filename) {
  // Make the model's thumbnail if it doesn't have one yet. Returns a promise for whether it has one.

  if (!inProgress.has(filename)) {
    inProgress.set(filename, makeIfMissing(filename).finally(() => { inProgress.delete(filename) }))
  }
  return inProgress.get(filename)
}

export function addVersion (url, filename) {
  // Add a version to the address of a thumbnail, if it's one of a model. Browsers show an image that is already on the
  // page again without asking for it, so the version changes when this page makes the thumbnail. Before that, it's
  // still needed: Apps used to send an icon from the address without one, which browsers may have kept.

  if (exFiles.guessMimetype(filename) !== 'model') return url
  return url + (url.includes('?') ? '&' : '?') + 'v=' + (versions.get(filename) ?? 1)
}

async function makeIfMissing (filename) {
  try {
    const { has_thumbnail: hasThumbnail } = await exCommon.makeHelperRequest({
      method: 'GET',
      endpoint: '/files/' + encodeURIComponent(filename) + '/hasThumbnail'
    })
    if (hasThumbnail) return true
    if (failed.has(filename)) return false

    const modelViewer = await import('./exhibitera_app_model_viewer.js')
    const picture = await modelViewer.takePicture(exCommon.config.helperAddress + exFiles.contentURL(filename))

    const formData = new FormData()
    formData.append('file', picture, 'thumbnail.png')
    const address = exCommon.config.helperAddress + exCommon.config.api
    const response = await fetch(address + '/files/' + encodeURIComponent(filename) + '/thumbnail', {
      method: 'POST',
      body: formData
    })
    const { success } = await response.json()
    if (success) versions.set(filename, Date.now())
    return success === true
  } catch (error) {
    // The file is missing or damaged, the browser can't show 3D, or Apps can't be reached
    console.log(`Could not make a thumbnail for the 3D model ${filename}:`, error)
    failed.add(filename)
    return false
  }
}
