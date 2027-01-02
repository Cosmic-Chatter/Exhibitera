/* global bootstrap textFit */

import * as exFiles from '../../common/files.js'
import * as exCommon from '../js/exhibitera_app_common.js'
import * as exMarkdown from '../js/exhibitera_app_markdown.js'
import * as exModelThumbnails from '../js/exhibitera_app_model_thumbnails.js'
import * as mbFilterMenu from './filter_menu.js'
import * as mbFilters from './filter_values.js'
import * as mbTiles from './tile_viewer.js'
import * as mbZoom from './zoom.js'

function changePage (direction) {
  // Display the next page of results (1) or the previous one (-1)

  const page = getAdjacentPage(direction)
  if (page === null) return

  currentPage = page
  populateResultsRow()
}

function getAdjacentPage (direction) {
  // Return the index of the page after (1) or before (-1) the current one, or null if there isn't one

  const lastPage = getLastPage(getMatchingItems())
  if (lastPage === 0) return null

  const page = currentPage + direction
  if (shouldLoop()) return (page + lastPage + 1) % (lastPage + 1)
  return page < 0 || page > lastPage ? null : page
}

function shouldLoop () {
  // Return whether going past the last page leads to the first one, and the other way around

  return exCommon.config.definition?.behavior?.loop_results ?? true
}

function getLastPage (items) {
  // Return the index of the last page needed to show the given items

  return Math.max(Math.ceil(items.length / cardsPerPage) - 1, 0)
}

function getAvailableItems () {
  // Return the items that have a file, in order. The grid doesn't show the others.

  const { content, content_order: order } = exCommon.config.definition
  return order.map((uuid) => content[uuid]).filter((item) => item.filename)
}

function getMatchingItems () {
  // Return the available items that match every filter that is set, in order

  const filters = getActiveFilters()
  return getAvailableItems().filter((item) => mbFilters.matchesFilters(item, filters))
}

function getActiveFilters () {
  // Return {uuid, values} for every filter that is set

  return mbFilterMenu.getChosenFilters(document.getElementById('filterList'))
}

function clear () {
  currentPage = 0
  // document.getElementById('searchInput').value = ''
  // keyboard.input.default = ''
  // keyboard.input.searchInput = ''
  mbFilterMenu.clearFilterMenu(document.getElementById('filterList'))
  // Close the filter dropdown
  bootstrap.Dropdown.getOrCreateInstance(document.getElementById('filterDropdownButton')).hide()

  localize(defaultLang)
}

function createCard (obj) {
  // Take a JSON object and turn it into a card in the resultsRow

  const def = exCommon.config.definition

  // Get a thumbnail
  let thumbName
  if (obj.custom_thumbnail !== '') {
    // Use a user-supplied thumbnail
    thumbName = obj.custom_thumbnail
  } else {
    // Pull the default thumbnail
    thumbName = obj.filename
  }

  const thumb = getThumbnailURL(thumbName, getCardWidth())

  const title = def.languages?.[currentLang]?.content?.[obj.uuid]?.title ?? ''

  const col = document.createElement('div')
  col.classList = 'cardCol col align-items-center justify-content-center d-flex'

  const card = document.createElement('div')
  card.classList = 'resultCard row w-100 d-flex align-content-center'
  card.addEventListener('click', function () {
    displayMedia(obj.uuid)
  })
  col.appendChild(card)

  const imgCol = document.createElement('div')
  imgCol.classList = 'resultImgContainer col col-12 d-flex justify-content-center align-items-end'
  imgCol.style.height = String(def?.style?.layout?.image_height ?? 70) + '%'
  card.appendChild(imgCol)

  const img = document.createElement('img')
  img.classList = 'resultImg'
  img.src = thumb
  img.setAttribute('id', 'Entry_' + obj.uuid)

  img.style.borderRadius = String(def?.style?.layout?.corner_radius ?? 0) + '%'

  if (getThumbnailShape() === null) {
    // Use the shape of the image, which isn't known until it loads
    img.style.visibility = 'hidden'
    img.addEventListener('load', () => {
      img.style.setProperty('--thumbnail-shape', img.naturalWidth / img.naturalHeight || 1)
      img.style.visibility = ''
    })
    img.addEventListener('error', () => { img.style.visibility = '' })
  }

  imgCol.appendChild(img)

  if (exFiles.guessMimetype(thumbName) === 'model') {
    exModelThumbnails.prepare(thumbName).then(() => {
      // The address is different if the thumbnail was only made now
      const url = getThumbnailURL(thumbName, getCardWidth())
      if (img.getAttribute('src') !== url) img.src = url
    })
  }

  let titleSpan
  if ((def.style.layout.image_height && def.style.layout.image_height < 100) || !def.style.layout.image_height) {
    const titleCol = document.createElement('div')
    titleCol.classList = 'col col-12 text-center cardTitleContainer'

    const imageHeight = def?.style?.layout?.image_height ?? 70

    // The style sheet uses these to size the title. Its height is a fraction of the space left by the image.
    titleCol.style.setProperty('--title-space', (100 - imageHeight) / 100)
    titleCol.style.setProperty('--title-height', (def?.style?.layout?.title_height || 100) / 100)
    card.appendChild(titleCol)

    titleSpan = document.createElement('div')
    titleSpan.classList = 'cardTitle'
    titleSpan.innerHTML = exMarkdown.formatText(title, { string: true, removeParagraph: true })
    titleCol.appendChild(titleSpan)
  }

  document.getElementById('resultsRow').appendChild(col)
}

function getThumbnailShape () {
  // Return the width of every thumbnail divided by its height, or null if each one keeps the shape of its image

  const display = window.innerWidth / window.innerHeight
  const shapes = { square: 1, viewport: display, 'anti-viewport': 1 / display }
  return shapes[exCommon.config.definition?.style?.layout?.thumbnail_shape] ?? null
}

function sizeGrid () {
  // Fit the grid to the screen. The style sheet uses these to size the cards and thumbnails.

  if (!numRows) return // There's no definition yet

  const resultsRow = document.getElementById('resultsRow')
  resultsRow.style.setProperty('--card-height', `${0.975 * window.innerHeight / numRows}px`)
  resultsRow.style.setProperty('--thumbnail-shape', getThumbnailShape() ?? 1)
}

function fitCardTitles () {
  // Shrink any card titles that don't fit. Don't allow text to get larger than what the user has set.

  const titles = document.getElementsByClassName('cardTitle')
  if (titles.length === 0) return

  // Remove the results of the last fit. Otherwise, a title that was on one line could never wrap.
  for (const title of titles) {
    title.style.whiteSpace = ''
    const text = title.querySelector('.textFitted')
    if (text) text.style.fontSize = ''
  }

  const fontSize = parseFloat(window.getComputedStyle(titles[0], null).getPropertyValue('font-size'))
  try {
    textFit(titles, { maxFontSize: fontSize })
  } catch {
    // Ignore a failed resize
  }
}

function getCardWidth () {
  // Return the width of a card in screen pixels

  return Math.round(window.innerWidth * window.devicePixelRatio / numCols)
}

function getThumbnailURL (filename, width) {
  const url = exCommon.config.helperAddress + exCommon.config.api + '/files/' + encodeURIComponent(filename) + '/thumbnail/' + String(width) + '?force_image=true'
  return exModelThumbnails.addVersion(url, filename)
}

function hideMediaLightBox () {
  // Fade out the lightbox, and then hide it so it doesn't steal touches

  const video = document.getElementById('mediaLightboxVideo')
  video.pause()

  const audio = document.getElementById('mediaLightboxAudio')
  audio.pause()

  const mediaLightbox = document.getElementById('mediaLightbox')
  openItem = null
  clearTimeout(changeTimer)
  clearTimeout(fadeTimer)
  fadeTimer = null
  mediaLightbox.style.opacity = 0
  zoomContainer.style.pointerEvents = 'none' // Touching the media while it fades would stop it from zooming out
  clearTimeout(lightboxTimer)
  lightboxTimer = setTimeout(() => {
    mediaLightbox.style.display = 'none'
    mediaLightbox.classList.remove('changing')
    clearLightbox()
  }, 500)
}

function onFilterOptionChange () {
  currentPage = 0
  updateFilterFooter()
  populateResultsRow()
}

function populateFilterOptions (order, filters) {
  // Fill the filter menu with the given filters

  mbFilterMenu.populateFilterMenu(document.getElementById('filterList'), {
    filters: order.map((uuid) => filters[uuid]),
    items: getAvailableItems(),
    onChange: onFilterOptionChange
  })
  updateFilterFooter()
}

function updateFilterFooter () {
  // Show how many items match, since the menu can cover them

  document.getElementById('filterCount').textContent = `${getMatchingItems().length}/${getAvailableItems().length}`

  // The button is only useful when a filter is set
  document.getElementById('clearFiltersButton').disabled = getActiveFilters().length === 0
}

function updateFilterListFade () {
  // Show whether there are more filter options to scroll to

  const list = document.getElementById('filterList')
  list.classList.toggle('more-below', list.scrollHeight - list.clientHeight - list.scrollTop > 2)
}

function clearFilters () {
  // Clear any filters

  mbFilterMenu.clearFilterMenu(document.getElementById('filterList'))
  onFilterOptionChange()
}

function _populateResultsRow (currentKey) {
  // Empty and repopulate the results row based on the given filters
  // currentKey accounts for the key being pressed right now, which is not
  // yet part of the input value

  document.getElementById('resultsRow').innerHTML = ''

  const filteredData = getMatchingItems()
  const lastPage = getLastPage(filteredData)
  currentPage = Math.min(currentPage, lastPage)

  // Only show the arrows that lead to another page
  document.getElementById('previousPageButton').classList.toggle('hidden', getAdjacentPage(-1) === null)
  document.getElementById('nextPageButton').classList.toggle('hidden', getAdjacentPage(1) === null)

  // Make sure we have the correct number of results to display
  const displayedResults = filteredData.slice(cardsPerPage * currentPage, cardsPerPage * (currentPage + 1))

  // Create a card for each item and add it to the display
  for (const item of displayedResults) {
    createCard(item)
  }
  if (filteredData.length === 0 && getActiveFilters().length > 0) showNoMatchesMessage()

  fitCardTitles()
  setTimeout(fitCardTitles, 10) // Sometimes need to run twice on first load
  document.fonts.ready.then(fitCardTitles) // Until its font loads, a title's size is based on a different font
  const row = document.getElementById('resultsRow')
  if (pageSwipe?.axis !== 'x') {
    // If the last page was swiped away, show this one in the normal place instead of sliding it back
    slideResults(0, true)
    row.getBoundingClientRect() // Makes the browser apply that before the transition is turned on again
    row.style.transition = ''
  }
  row.style.opacity = 1
}

function showNoMatchesMessage () {
  // Explain why the grid is empty

  const text = exCommon.config.definition.languages?.[currentLang]?.no_matches_text ?? ''
  if (text.trim() === '') return

  const message = document.createElement('div')
  message.id = 'noMatchesMessage'
  message.innerHTML = exMarkdown.formatText(text, { string: true, removeParagraph: true })
  document.getElementById('resultsRow').appendChild(message)
}

function populateResultsRow (currentKey = '') {
  // Stub function to do the fade, then call the helper function

  document.getElementById('resultsRow').style.opacity = 0
  // Several filter options can be chosen in quick succession, so only show the last result
  clearTimeout(resultsTimer)
  resultsTimer = setTimeout(() => { _populateResultsRow(currentKey) }, 300)
}

function displayMedia (uuid) {
  // Take the given uuid and display the media in the overlay.

  const def = exCommon.config.definition
  const obj = def.content[uuid]

  openItem = uuid
  updateLightboxButtons()

  const title = def.languages?.[currentLang].content?.[uuid]?.title ?? ''
  const caption = def.languages?.[currentLang].content?.[uuid]?.caption ?? ''
  const credit = def.languages?.[currentLang].content?.[uuid]?.credit ?? ''

  showMediaInLightbox(obj.filename, {
    title,
    caption,
    credit,
    subtitles: obj?.subtitles?.filename,
    thumbnail: obj?.custom_thumbnail,
    useOriginal: obj?.use_original_image
  })
}

function getAdjacentItem (direction) {
  // Return the uuid of the item after (1) or before (-1) the one in the lightbox, or null if there isn't one

  if (openItem === null) return null

  const items = getMatchingItems().map((item) => item.uuid)
  const index = items.indexOf(openItem)
  if (index === -1 || items.length === 1) return null

  if (shouldLoop()) return items[(index + direction + items.length) % items.length]
  return items[index + direction] ?? null
}

function updateLightboxButtons () {
  // Only show the buttons that lead to another item

  document.getElementById('previousItemButton').classList.toggle('hidden', !getAdjacentItem(-1))
  document.getElementById('nextItemButton').classList.toggle('hidden', !getAdjacentItem(1))
}

function changeItem (direction) {
  // Replace the item in the lightbox with the one after (1) or before (-1) it

  const uuid = getAdjacentItem(direction)
  if (!uuid) return

  openItem = uuid
  updateLightboxButtons()

  // Show the item's page in the grid, for when the lightbox closes
  const index = getMatchingItems().findIndex((item) => item.uuid === uuid)
  const page = Math.floor(index / cardsPerPage)
  if (page !== currentPage) {
    currentPage = page
    populateResultsRow()
  }

  document.getElementById('mediaLightboxVideo').pause()
  document.getElementById('mediaLightboxAudio').pause()

  // Stop waiting for the current item, in case it's still loading
  clearTimeout(fadeTimer)
  fadeTimer = null
  imageRequest = null

  document.getElementById('mediaLightbox').classList.add('changing')
  clearTimeout(changeTimer)
  changeTimer = setTimeout(displayMedia, 200, uuid)
}

function updateParser (update) {
  // Read updates specific to the media browser

  if (update?.permissions != null && 'audio' in update.permissions) {
    document.getElementById('mediaLightboxVideo').muted = !update.permissions.audio
    document.getElementById('mediaLightboxAudio').muted = !update.permissions.audio
  }
}

function loadDefinition (def) {
  // Take an object parsed from an INI string and use it to load a new set of contet

  exCommon.config.definition = def

  const root = document.querySelector(':root')

  const langs = Object.keys(def.languages)
  if (langs.length === 0) return

  exCommon.createLanguageSwitcher(def, localize)

  // Configure the attractor
  inactivityTimeout = (def?.inactivity_timeout ?? 30) * 1000

  if ((def?.attractor ?? '').trim() !== '') {
    if (exFiles.guessMimetype(def.attractor) === 'video') {
      attractorType = 'video'

      document.getElementById('attractorVideo').src = exFiles.contentURL(def.attractor)
      document.getElementById('attractorVideo').style.display = 'block'
      document.getElementById('attractorImage').style.display = 'none'
      document.getElementById('attractorVideo').play()
    } else {
      attractorType = 'image'
      try {
        document.getElementById('attractorVideo').stop()
      } catch {
        // Ignore the error that arises if we're pausing a video that doesn't exist.
      }

      document.getElementById('attractorImage').src = exFiles.contentURL(def.attractor)
      document.getElementById('attractorImage').style.display = 'block'
      document.getElementById('attractorVideo').style.display = 'none'
    }

    attractorAvailable = true
  } else {
    hideAttractor()
    attractorAvailable = false
  }

  numCols = def?.style?.layout?.num_columns ?? 3
  document.getElementById('resultsRow').classList = 'h-100 row row-cols-' + String(numCols)

  cardsPerPage = parseInt(def?.style?.layout?.items_per_page ?? 6)
  numRows = Math.ceil(cardsPerPage / numCols)
  sizeGrid()

  document.getElementById('mediaLightbox').classList.toggle('no-buttons', def?.style?.layout?.lightbox_buttons === false)
  document.getElementById('mediaLightboxTitle').style.height = String(def?.style?.layout?.lightbox_title_height ?? 9) + '%'
  document.getElementById('mediaLightboxCaption').style.height = String(def?.style?.layout?.lightbox_caption_height ?? 15) + '%'
  document.getElementById('mediaLightboxCredit').style.height = String(def?.style?.layout?.lightbox_credit_height ?? 6) + '%'

  const imageHeight = def.style.layout.lightbox_image_height || 70
  document.getElementById('zoomContainer').style.height = String(imageHeight) + '%'
  document.getElementById('lightboxPane').style.setProperty('--lightbox-image-height', imageHeight / 100)

  // Modify the style

  // Color
  // First, reset to defaults (in case a style option doesn't exist in the definition)
  root.style.setProperty('--background-color', '#0f1419')
  root.style.setProperty('--titleColor', '#f5f5f0')
  root.style.setProperty('--filterBackgroundColor', '#e6e6e2')
  root.style.setProperty('--filterLabelColor', '#0f1419')
  root.style.setProperty('--filterTextColor', '#0f1419')
  root.style.setProperty('--lightboxBackgroundColor', '#0f1419f9')
  root.style.setProperty('--lightboxTitleColor', '#f5f5f0')
  root.style.setProperty('--lightboxCaptionColor', '#e6e6e2')
  root.style.setProperty('--lightboxCreditColor', '#6b7280')
  root.style.setProperty('--lightboxButtonColor', '#f5f5f0')
  root.style.setProperty('--lightboxButtonBackgroundColor', '#00000073')
  root.style.setProperty('--subtitleColor', '#f5f5f0')
  root.style.setProperty('--noMatchesColor', 'var(--titleColor)') // This suits the background of older definitions

  // Then, apply the definition settings
  for (let key of Object.keys(def.style.color)) {
    // Fix for change from backgroundColor to background-color in v4
    if (key === 'backgroundColor') key = 'background-color'
    document.documentElement.style.setProperty('--' + key, def.style.color[key])
  }

  // Backgorund settings
  exCommon.setBackground(def?.style?.background, root, '#0f1419', true)

  // Set icon colors based on the background color.
  let backgroundClassification = 'dark'
  try {
    const backgroundColor = exCommon.getColorAsRGBA(document.body, 'background')
    backgroundClassification = exCommon.classifyColor(backgroundColor)
  } catch (e) {

  }

  if (backgroundClassification === 'light') {
    document.getElementById('langSwitchDropdownIcon').src = '../_static/icons/translation-icon_black.svg'
    document.getElementById('filterDropdownIcon').src = '../_static/icons/filter_black.svg'
  } else {
    document.getElementById('langSwitchDropdownIcon').src = '../_static/icons/translation-icon_white.svg'
    document.getElementById('filterDropdownIcon').src = '../_static/icons/filter_white.svg'
  }

  // Font

  // First, reset to defaults (in case a style option doesn't exist in the definition)
  root.style.setProperty('--Header-font', 'var(--font-stack-sans)')
  root.style.setProperty('--Title-font', 'var(--font-stack-sans)')
  root.style.setProperty('--Lightbox_title-font', 'var(--font-stack-sans)')
  root.style.setProperty('--Lightbox_caption-font', 'var(--font-stack-sans)')
  root.style.setProperty('--Lightbox_credit-font', 'var(--font-stack-sans)')
  root.style.setProperty('--filter_label-font', 'var(--font-stack-sans)')
  root.style.setProperty('--filter_text-font', 'var(--font-stack-sans)')
  root.style.setProperty('--subtitle-font', 'var(--font-stack-sans)')
  root.style.setProperty('--no_matches-font', 'var(--font-stack-sans)')
  // Definitions made before 6.2 don't set these
  root.style.setProperty('--subtitle-font-axes', '"wght" 500')
  root.style.setProperty('--no_matches-font-axes', '"wght" 700')

  exCommon.configureFonts(def?.style?.font)

  // Text size settings

  // First, reset to defaults (in case a style option doesn't exist in the definition)
  root.style.setProperty('--Header-font-adjust', 0)
  root.style.setProperty('--Title-font-adjust', 0)
  root.style.setProperty('--Lightbox_title-font-adjust', 0)
  root.style.setProperty('--Lightbox_caption-font-adjust', 0)
  root.style.setProperty('--Lightbox_credit-font-adjust', 0)
  root.style.setProperty('--filter_label-font-adjust', 0)
  root.style.setProperty('--filter_text-font-adjust', 0)
  root.style.setProperty('--subtitle-font-adjust', 0)
  root.style.setProperty('--no_matches-font-adjust', 0)

  // Then, apply the definition settings
  for (const key of Object.keys(def.style.text_size)) {
    const value = def.style.text_size[key]
    root.style.setProperty('--' + key + '-font-adjust', value)
  }

  // Find the default language
  defaultLang = def.language_order[0]

  localize(defaultLang)

  // Send a thumbnail to the helper
  setTimeout(() => exCommon.saveScreenshotAsThumbnail(def.uuid + '.png'), 500)
}

function localize (lang) {
  // Set the content to the given language

  exCommon.configureLanguage(lang)
  currentLang = lang

  const definition = exCommon.config.definition

  if ((definition?.languages?.[lang]?.filter_order?.length ?? 0) > 0) {
    // Show the filter icon
    document.getElementById('filterDropdown').style.display = 'block'
    populateFilterOptions(definition.languages[lang].filter_order, definition.languages[lang].filters)
  } else {
    // Delete any filter elements
    document.getElementById('filterList').innerHTML = ''
    // Hide the filter icon
    document.getElementById('filterDropdown').style.display = 'none'
  }

  populateResultsRow()
}

function showAttractor () {
  // Make the attractor layer visible

  // Don't show the attractor if a video is playing
  if (isMediaPlaying()) {
    resetActivityTimer()
    return
  }

  exCommon.endInteraction()

  // Get ready for the next visitor, even if the attractor turns out not to work
  hideMediaLightBox()
  resetZoom()
  clear()

  if (attractorAvailable) startAttractor()
}

function isMediaPlaying () {
  // Check if the video or audio in the lightbox has played since the last check (or since it was opened). One that is
  // missing, damaged, or stuck doesn't count, so that it can't keep the lightbox open forever.

  const media = ['mediaLightboxVideo', 'mediaLightboxAudio']
    .map((id) => document.getElementById(id))
    .find((el) => !el.paused && !el.ended)
  if (!media) return false

  const hasPlayed = media.currentTime !== lastMediaTime
  lastMediaTime = media.currentTime
  return hasPlayed
}

async function startAttractor () {
  // Show the attractor once its file is ready. If the file is missing or damaged, the grid stays visible.

  const video = document.getElementById('attractorVideo')
  const timer = inactivityTimer

  try {
    if (attractorType === 'video') {
      if (video.error) video.load() // Try again, since the problem may have been temporary
      await video.play()
    } else if (attractorImageFailed) {
      await reloadAttractorImage()
    }
  } catch {
    return
  }

  if (inactivityTimer === timer) {
    fadeInAttractor()
  } else {
    video.pause() // The attractor took a while to be ready, and a visitor has arrived
  }
}

function reloadAttractorImage () {
  // Try again to load the attractor image, since the problem may have been temporary

  const image = document.getElementById('attractorImage')
  return new Promise((resolve, reject) => {
    image.onload = resolve
    image.onerror = reject
    image.src = image.getAttribute('src') // Setting it again makes the browser request it again
  })
}

function fadeInAttractor () {
  const attractorOverlay = document.getElementById('attractorOverlay')
  attractorOverlay.style.display = 'flex'
  setTimeout(() => { attractorOverlay.style.opacity = 1 }, 0)
}

function hideAttractor () {
  // Make the attractor layer invisible

  document.getElementById('attractorOverlay').style.opacity = 0
  setTimeout(() => {
    if (attractorType === 'video') {
      document.getElementById('attractorVideo').pause()
    }
    resetActivityTimer()
  }, 400)
}

function resetActivityTimer () {
  // Cancel the existing activity timer and set a new one

  clearTimeout(inactivityTimer)
  inactivityTimer = setTimeout(showAttractor, inactivityTimeout)
}

function showMediaInLightbox (media, details = {}) {
  // Set the img or video source to the provided media, set the caption, and reveal the light box.

  // Hide elements until image is loaded
  document.querySelectorAll('.lightboxMedia').forEach((el) => {
    el.style.display = 'none'
  })

  document.querySelectorAll('.lightbox-text').forEach((el) => {
    el.style.opacity = 0
  })

  // If the last media is still fading out, don't let it hide this one
  clearTimeout(lightboxTimer)
  clearTimeout(changeTimer)
  clearTimeout(fadeTimer)
  clearLightbox()

  const lightbox = document.getElementById('mediaLightbox')
  const audioEl = document.getElementById('mediaLightboxAudio')
  const imageEl = document.getElementById('mediaLightboxImage')
  const videoEl = document.getElementById('mediaLightboxVideo')
  const titleDiv = document.getElementById('mediaLightboxTitle')
  const captionDiv = document.getElementById('mediaLightboxCaption')
  const creditDiv = document.getElementById('mediaLightboxCredit')
  // The title, caption and credit are Markdown
  titleDiv.innerHTML = exMarkdown.formatText(details?.title ?? '', { string: true, removeParagraph: true })
  captionDiv.innerHTML = exMarkdown.formatText(details?.caption ?? '', { string: true, removeParagraph: true })
  creditDiv.innerHTML = exMarkdown.formatText(details?.credit ?? '', { string: true, removeParagraph: true })

  // Load the media with a callback to fade it in when it is loaded
  const mimetype = exFiles.guessMimetype(media)
  lastMediaTime = 0
  if (mimetype === 'audio') {
    audioEl.src = exFiles.contentURL(media)
    audioEl.load()
    audioEl.play()
    document.querySelectorAll('.lightbox-text').forEach((el) => {
      el.style.opacity = 1
    })
    imageEl.style.display = 'block'
    if (details.thumbnail) {
      imageEl.src = exFiles.contentURL(details.thumbnail)
      imageEl.style.opacity = 1
    } else {
    // No image to show, so make invisible (but still active to claim space)
      imageEl.style.opacity = 0
    }
  } else if (mimetype === 'image') {
    imageEl.style.opacity = 1
    showImage(media, details.useOriginal)
  } else if (mimetype === 'model') {
    document.querySelectorAll('.lightbox-text').forEach((el) => {
      el.style.opacity = 1
    })
    showModel(media, details.thumbnail)
  } else if (mimetype === 'video') {
    videoEl.src = exFiles.contentURL(media)
    videoEl.load()
    if (details.subtitles) {
      const subtitleEl = document.createElement('track')
      subtitleEl.src = exFiles.contentURL(details.subtitles)
      videoEl.appendChild(subtitleEl)
      subtitleEl.track.mode = 'showing'
    }
    videoEl.play()
    document.querySelectorAll('.lightbox-text').forEach((el) => {
      el.style.opacity = 1
    })
    videoEl.style.display = 'block'
  }

  lightbox.classList.toggle('showing-model', mimetype === 'model')
  lightbox.style.display = 'flex'
  captionDiv.scrollTop = 0
  zoomContainer.style.pointerEvents = ''
  // Images and models start the fade when they're ready. If that takes too long, show the image's thumbnail or the model's
  // loading indicator for now, so it's clear that the tap worked.
  if (mimetype === 'image') {
    fadeTimer = setTimeout(showThumbnail, 400, media, imageRequest)
  } else {
    fadeTimer = setTimeout(fadeInLightbox, mimetype === 'model' ? 400 : 0)
  }
  setTimeout(() => { fixLightboxTextSize(titleDiv, creditDiv) }, 0)
}

function fadeInLightbox () {
  // Fade in the lightbox, unless that has already started or the lightbox was closed

  if (fadeTimer === null) return
  clearTimeout(fadeTimer)
  fadeTimer = null

  const lightbox = document.getElementById('mediaLightbox')
  lightbox.classList.remove('changing')
  lightbox.getBoundingClientRect() // Makes the browser apply the display mode first. Otherwise, it skips the fade.
  lightbox.style.opacity = 1
}

async function setImage (src, request) {
  // Show src in the lightbox once it can be drawn. Until then, any image that is already there stays.
  // A loaded image still has to be decoded. Without waiting for that, the lightbox starts to fade in without the image,
  // which then appears suddenly.

  const image = new Image()
  image.src = src
  try {
    await image.decode()
  } catch {
    // Let the lightbox show whatever the browser can
  }
  if (imageRequest === request) document.getElementById('mediaLightboxImage').src = src
}

async function showThumbnail (filename, request) {
  // Fade in the lightbox with the card's thumbnail, which has usually loaded already, because the image is taking a while

  const imageEl = document.getElementById('mediaLightboxImage')
  const src = getThumbnailURL(filename, getCardWidth())
  const image = new Image()
  image.src = src
  try {
    await image.decode()
  } catch {
    return // Keep waiting for the image
  }
  // Don't replace the image if it was ready first
  if (imageRequest === request && fadeTimer !== null && !imageEl.getAttribute('src')) imageEl.src = src
}

function revealImage () {
  // Show the image in the lightbox and its text at the same time. For an image with tiles, this happens when either the
  // tiles or the smaller version is ready.

  document.querySelectorAll('.lightbox-text').forEach((el) => {
    el.style.opacity = '1'
  })
  document.getElementById('mediaLightboxImage').style.display = 'block'
  fadeInLightbox()
}

async function showImage (filename, useOriginal = false) {
  // Show an image in the lightbox, using tiles if it's very large. Loading all of a very large image can use more memory
  // than the browser has, so if its tiles aren't ready, show a smaller version until they are.
  // useOriginal always loads the whole image, since the colors of tiles can differ slightly from the original.

  const request = {}
  imageRequest = request
  const imageEl = document.getElementById('mediaLightboxImage')

  if (useOriginal) {
    setImage(exFiles.contentURL(filename), request)
    return
  }

  while (true) {
    let tiles
    try {
      tiles = await exCommon.makeHelperRequest({
        method: 'GET',
        endpoint: '/files/' + encodeURIComponent(filename) + '/tiles',
        timeout: 5000
      })
    } catch {
      tiles = { status: 'not_needed' }
    }
    if (imageRequest !== request) return // Something else has been opened, or the lightbox was closed

    if (tiles.status === 'ready') {
      imageTiles = tiles
      setImage(`${tiles.url}/${tiles.preview}?v=${tiles.version}`, request)
      mbTiles.open(tiles, imageEl, revealImage)
      return
    }
    if (tiles.status === 'pending') {
      // The card has usually loaded this already
      if (!imageEl.getAttribute('src')) imageEl.src = getThumbnailURL(filename, getCardWidth())
      await new Promise((resolve) => { setTimeout(resolve, 1000) })
      if (imageRequest !== request) return
      continue
    }
    if (tiles.status === 'unavailable') {
      const width = Math.round(tiles.width * 4096 / Math.max(tiles.width, tiles.height))
      setImage(getThumbnailURL(filename, width), request)
      return
    }
    setImage(exFiles.contentURL(filename), request)
    return
  }
}

async function showModel (filename, thumbnail) {
  // Show a 3D model in the lightbox, with a loading indicator until it's ready

  const request = {}
  imageRequest = request
  const modelEl = document.getElementById('mediaLightboxModel')
  const indicator = document.createElement('div')
  indicator.className = 'spinner-border'
  modelEl.replaceChildren(indicator)
  modelEl.style.display = 'block'

  const showThumbnailInstead = () => {
    if (imageRequest !== request) return
    modelEl.style.display = 'none'
    const imageEl = document.getElementById('mediaLightboxImage')
    imageEl.style.opacity = 1
    imageEl.src = getThumbnailURL(thumbnail || filename, getCardWidth())
  }

  try {
    modelViewer ??= await import('../js/exhibitera_app_model_viewer.js')
    if (imageRequest !== request) return // Something else has been opened, or the lightbox was closed
    const isReady = await modelViewer.open(exFiles.contentURL(filename), modelEl, { onFail: showThumbnailInstead })
    if (isReady) fadeInLightbox()
  } catch (error) {
    // The file is missing or damaged, or the browser can't show 3D
    console.log(`Could not show the 3D model ${filename}:`, error)
    showThumbnailInstead()
  }
}

function pressModel (event) {
  // Remember where the model was pressed, to tell a tap from turning it. The model viewer handles the rest.

  resetActivityTimer()
  if (event.isPrimary) {
    modelPress = { x: event.clientX, y: event.clientY, moved: false }
  } else if (modelPress) {
    modelPress.moved = true // Two fingers can't tap
  }
}

function moveModel (event) {
  resetActivityTimer()
  if (modelPress && Math.hypot(event.clientX - modelPress.x, event.clientY - modelPress.y) > 5) modelPress.moved = true
}

function clearLightbox () {
  // Stop loading or showing the image or model in the lightbox, and zoom out right away.
  // resetZoom() zooms out smoothly, but a touch can stop that partway, so it can't be relied on for the next media.

  clearTimeout(zoomAnimationTimer)
  clearTimeout(wheelTimer)
  clearTimeout(tapTimeout)
  tapCount = 0
  gesture = null
  mouseDrag = null
  cancelSwipe()
  for (const id of ['mediaLightboxImage', 'mediaLightboxVideo']) {
    const el = document.getElementById(id)
    el.classList.remove('smooth-zoom')
    el.style.transform = ''
  }
  setZoom({ scale: 1, x: 0, y: 0 })

  imageRequest = null
  imageTiles = null
  mbTiles.close()
  modelViewer?.close()
  document.getElementById('mediaLightboxModel').replaceChildren()
  document.getElementById('mediaLightboxImage').removeAttribute('src')
  document.getElementById('mediaLightboxVideo').replaceChildren() // Remove any subtitles
}

function fixLightboxTextSize (titleDiv, creditDiv) {
  // Fit the lightbox title and credit text
  // (caption is allowed to overflow for scroll)

  const def = exCommon.config.definition

  const titleFontSize = parseFloat(window.getComputedStyle(titleDiv, null).getPropertyValue('font-size'))
  const creditFontSize = parseFloat(window.getComputedStyle(creditDiv, null).getPropertyValue('font-size'))
  titleDiv.style.whiteSpace = 'normal'
  creditDiv.style.whiteSpace = 'normal'

  if (def.style.layout) {
    if ((def?.style?.layout?.lightbox_title_height ?? 0) > 0) {
      try {
        textFit(titleDiv, { maxFontSize: titleFontSize })
      } catch {
        // Ignore a failed resize
      }
    }
    if ((def?.style?.layout?.lightbox_credit_height ?? 0) > 0) {
      try {
        textFit(creditDiv, { maxFontSize: creditFontSize })
      } catch {
        // Ignore a failed resieze
      }
    }
  }
}

// const Keyboard = window.SimpleKeyboard.default

// // Add a listener to each input so we direct keyboard input to the right one
// document.querySelectorAll('.input').forEach(input => {
//   input.addEventListener('focus', onInputFocus)
// })
// function onInputFocus (event) {
//   keyboard.setOptions({
//     inputName: event.target.id
//   })
// }
// function onInputChange (event) {
//   keyboard.setInput(event.target.value, event.target.id)
// }
// function onKeyPress (button) {
//   if (button === '{lock}' || button === '{shift}') handleShiftButton()
//   currentPage = 0
//   populateResultsRow(button)
// }
// document.querySelector('.input').addEventListener('input', event => {
//   keyboard.setInput(event.target.value)
// })
// function onChange (input) {
//   document.querySelector('#searchInput').value = input
// }

// const keyboard = new Keyboard({
//   onChange: input => onChange(input),
//   onKeyPress: button => onKeyPress(button),
//   layout: {
//     default: [
//       'Q W E R T Y U I O P',
//       'A S D F G H J K L',
//       'Z X C V B N M {bksp}',
//       '{space}'
//     ]
//   }
// })

function getZoomElement () {
  // Return the element for the media being shown in the lightbox

  const videoEl = document.getElementById('mediaLightboxVideo')
  return videoEl.style.display === 'block' ? videoEl : document.getElementById('mediaLightboxImage')
}

function getZoomSizes () {
  // Return the size of the container, the size of the media within it before any zoom, and how far it can be zoomed in

  const mediaEl = getZoomElement()
  const container = { width: zoomContainer.clientWidth, height: zoomContainer.clientHeight }
  const natural = imageTiles ?? {
    width: mediaEl.naturalWidth || mediaEl.videoWidth,
    height: mediaEl.naturalHeight || mediaEl.videoHeight
  }
  const media = mbZoom.fittedSize(natural, container)
  return { container, media, maxScale: mbZoom.maxScale(natural, media) }
}

function resetZoom () {
  // Zoom back out in the media lightbox

  animateZoom({ scale: 1, x: 0, y: 0 })
}

function animateZoom (view) {
  // Smoothly zoom and pan the media

  const mediaEl = getZoomElement()
  mediaEl.classList.add('smooth-zoom')
  setZoom(view)

  // Remove the class after the transition (400ms) so manual zoom remains snappy
  clearTimeout(zoomAnimationTimer)
  zoomAnimationTimer = setTimeout(() => {
    mediaEl.classList.remove('smooth-zoom')
    mbTiles.follow()
  }, 400)

  const followAnimation = () => {
    if (!mediaEl.classList.contains('smooth-zoom')) return
    mbTiles.follow()
    requestAnimationFrame(followAnimation)
  }
  if (imageTiles) requestAnimationFrame(followAnimation)
}

function stopZoomAnimation () {
  // If the media is moving by itself, stop it where it is now so that it can be touched without jumping

  const mediaEl = getZoomElement()
  if (!mediaEl.classList.contains('smooth-zoom')) return

  const current = new DOMMatrix(getComputedStyle(mediaEl).transform)
  clearTimeout(zoomAnimationTimer)
  mediaEl.classList.remove('smooth-zoom')
  setZoom({ scale: current.a, x: current.e, y: current.f })
}

function setZoom (view) {
  // Zoom and pan the media, then show which part is visible in the zoomIndicator

  const { container, media } = getZoomSizes()
  zoomState = view
  zoomedWidth = media.width
  getZoomElement().style.transform = `translate(${zoomState.x}px, ${zoomState.y}px) scale(${zoomState.scale})`
  mbTiles.follow()

  // Safari sometimes doesn't clear the edges of the media's old position, which leaves lines behind as it shrinks.
  // Switching between two transparent colors makes it redraw the whole container. (Giving the media its own layer with
  // will-change also works, but blurs it when zoomed in.)
  const color = zoomContainer.style.backgroundColor
  zoomContainer.style.backgroundColor = color === 'rgba(1, 0, 0, 0)' ? 'rgba(0, 0, 0, 0)' : 'rgba(1, 0, 0, 0)'

  const indicator = document.getElementById('zoomIndicator')
  if (zoomState.scale === 1) {
    indicator.style.display = 'none'
    return
  }

  indicator.style.display = 'block'
  const visible = mbZoom.visibleArea(zoomState, media, container)
  const box = document.getElementById('zoomIndicatorBox')
  for (const side of ['left', 'top', 'width', 'height']) {
    box.style[side] = `${visible[side] * 100}%`
  }
}

function readFingers (event) {
  // Return the point between the (first two) fingers on the media, relative to the center of the container, and the
  // distance between them. With one finger, the distance is 0.

  const fingers = Array.from(event.touches)
    .filter((touch) => gestureAreas.some((area) => area.contains(touch.target)))
    .slice(0, 2)
  if (fingers.length === 0) return null

  const first = fingers[0]
  const last = fingers[fingers.length - 1]
  const rect = zoomContainer.getBoundingClientRect()
  return {
    x: (first.clientX + last.clientX) / 2 - rect.left - rect.width / 2,
    y: (first.clientY + last.clientY) / 2 - rect.top - rect.height / 2,
    clientY: first.clientY,
    distance: Math.hypot(first.clientX - last.clientX, first.clientY - last.clientY)
  }
}

function changeFingers (event) {
  // A finger was added or lifted, so start a new gesture or, if it was the last finger, let the media settle

  resetActivityTimer()
  gesture = null

  // Only a single finger can swipe, including after one of two fingers is lifted
  if (event.type === 'touchstart') canSwipe = event.touches.length === 1
  if (event.type === 'touchcancel' || !canSwipe) cancelSwipe()

  if (readFingers(event)) {
    stopZoomAnimation()
    return
  }

  finishSwipe()
}

function shouldSwipe (view) {
  // Return whether dragging the media should swipe it instead of moving around the media

  return view.scale === 1 && openItem !== null
}

function moveSwipe (drag, to) {
  // Move the media sideways or the whole lightbox down with the finger or mouse. `drag` holds where it started and
  // the view at that time.

  const x = to.x - drag.start.x
  const y = to.clientY - drag.start.clientY // to.y is relative to the media, which moves along when swiping down
  if (!drag.axis) {
    if (Math.hypot(x, y) < 10) return
    drag.axis = Math.abs(x) > Math.abs(y) ? 'x' : 'y'
  }

  if (drag.axis === 'y') {
    swipe = { axis: 'y', distance: Math.max(y, 0) }
    slideLightbox(swipe.distance, true)
    return
  }

  swipe = { axis: 'x', distance: x }
  const leadsSomewhere = getAdjacentItem(getSwipeDirection(x)) !== null
  setZoom({ scale: 1, x: drag.view.x + (leadsSomewhere ? x : x / 4), y: 0 })
}

function slideLightbox (distance, dragging = false) {
  // Move the contents of the lightbox down by the given number of pixels: right away when dragging, otherwise smoothly

  const pane = document.getElementById('lightboxPane')
  pane.classList.toggle('dragging', dragging)
  pane.style.transform = distance > 0 ? `translateY(${distance}px)` : ''
}

function getSwipeDirection (distance) {
  // Return whether swiping sideways by this distance leads to the next item (1) or the previous one (-1)

  const isRTL = document.documentElement.dir === 'rtl'
  return (distance < 0) === isRTL ? -1 : 1
}

function cancelSwipe () {
  swipe = null
  slideLightbox(0)
}

function finishSwipe () {
  // If the media was swiped far enough, change to another item or close the lightbox. Otherwise, let it settle.

  const { axis, distance } = swipe ?? {}
  swipe = null

  const size = axis === 'y' ? zoomContainer.clientHeight : zoomContainer.clientWidth
  const isFarEnough = Math.abs(distance) > Math.min(size * 0.15, 100)

  if (axis === 'y' && isFarEnough) {
    hideMediaLightBox()
    slideLightbox(distance + size / 2) // Keep going down while it fades out
    return
  }
  slideLightbox(0)

  const direction = getSwipeDirection(distance)
  if (axis === 'x' && isFarEnough && getAdjacentItem(direction)) {
    animateZoom({ scale: 1, x: Math.sign(distance) * size / 2, y: 0 }) // Keep going the same way while it fades out
    changeItem(direction)
  } else {
    settleZoom()
  }
}

function startPageSwipe (event) {
  // A finger or the mouse was pressed on the results, which might become a swipe to another page

  if (!event.isPrimary || event.button !== 0 || event.target.closest('.btn-group')) return
  pageSwipe = { id: event.pointerId, x: event.clientX, y: event.clientY, axis: null, distance: 0 }
}

function movePageSwipe (event) {
  // Slide the results sideways with the finger or mouse

  if (event.pointerId !== pageSwipe?.id) return
  resetActivityTimer()

  const x = event.clientX - pageSwipe.x
  const y = event.clientY - pageSwipe.y
  if (!pageSwipe.axis) {
    if (Math.hypot(x, y) < 10) return
    pageSwipe.axis = Math.abs(x) > Math.abs(y) ? 'x' : 'y'
  }
  if (pageSwipe.axis === 'y') return

  pageSwipe.distance = x
  const leadsSomewhere = getAdjacentPage(getSwipeDirection(x)) !== null
  slideResults(leadsSomewhere ? x : x / 4, true)
}

function finishPageSwipe (event) {
  // If the results were swiped far enough, change to another page. Otherwise, let them settle.

  if (event.pointerId !== pageSwipe?.id) return
  const { axis, distance } = pageSwipe
  pageSwipe = null
  if (axis !== 'x') return

  // With a mouse, the browser reports a click after this, which shouldn't open an item
  ignoreResultsClick = true
  setTimeout(() => { ignoreResultsClick = false }, 0)

  const width = document.getElementById('resultsRow').clientWidth
  const direction = getSwipeDirection(distance)
  const isFarEnough = Math.abs(distance) > Math.min(width * 0.15, 100)
  if (event.type === 'pointerup' && isFarEnough && getAdjacentPage(direction) !== null) {
    slideResults(distance + Math.sign(distance) * width / 4) // Keep going the same way while they fade out
    changePage(direction)
  } else {
    slideResults(0)
  }
}

function slideResults (distance, instantly = false) {
  // Move the results sideways by the given number of pixels from their normal place

  const row = document.getElementById('resultsRow')
  row.style.transition = instantly ? 'none' : ''
  row.style.transform = distance === 0 ? '' : `translateX(${distance}px)`
}

function resizeZoom () {
  // Keep the same part of the media in the center when the screen is turned or resized

  const { container, media, maxScale } = getZoomSizes()
  if (!container.width || !container.height) return // The lightbox is closed

  if (zoomState.scale > 1 && zoomedWidth && media.width !== zoomedWidth) {
    const ratio = media.width / zoomedWidth
    const scale = Math.min(zoomState.scale, maxScale)
    const moved = ratio * scale / zoomState.scale
    gesture = null
    mouseDrag = null
    stopZoomAnimation()
    setZoom(mbZoom.limitPan({ scale, x: zoomState.x * moved, y: zoomState.y * moved }, media, container))
  }
}

function settleZoom () {
  // Move the media to where it should rest

  const { container, media } = getZoomSizes()
  const rest = mbZoom.limitPan(zoomState, media, container)
  if (rest.x !== zoomState.x || rest.y !== zoomState.y) animateZoom(rest)
}

function moveFingers (event) {
  // Keep the same part of the media under the fingers as they move and spread

  resetActivityTimer()
  event.preventDefault()

  const fingers = readFingers(event)
  if (!fingers) return

  if (!gesture) {
    // Measure from the first movement, not the touch, since fingers shift as they land on the screen
    gesture = { start: fingers, view: zoomState }
    return
  }

  const start = gesture.start
  if (canSwipe && shouldSwipe(gesture.view)) {
    moveSwipe(gesture, fingers)
    return
  }
  const factor = start.distance > 0 ? fingers.distance / start.distance : 1
  dragZoom(gesture.view, start, fingers, factor)
}

function dragZoom (view, from, to, factor) {
  // Zoom by the given factor from the given view, while moving the part of the media at `from` to `to`

  const { media, maxScale } = getZoomSizes()
  setZoom(mbZoom.limitGesture(mbZoom.moveView(view, from, to, factor, maxScale), media))
}

function readMouse (event) {
  // Return the position of the mouse relative to the center of the container

  const rect = zoomContainer.getBoundingClientRect()
  return {
    x: event.clientX - rect.left - rect.width / 2,
    y: event.clientY - rect.top - rect.height / 2,
    clientY: event.clientY
  }
}

function turnWheel (event) {
  // Zoom into the place under the mouse

  resetActivityTimer()
  event.preventDefault()
  stopZoomAnimation()

  const mouse = readMouse(event)
  dragZoom(zoomState, mouse, mouse, mbZoom.wheelFactor(event))
  clearTimeout(wheelTimer)
  wheelTimer = setTimeout(settleZoom, 200)
}

function pressMouse (event) {
  // Start dragging the media with the mouse

  if (event.button !== 0) return
  event.preventDefault() // Otherwise, the browser drags a copy of the image
  stopZoomAnimation()
  clearTimeout(wheelTimer)
  mouseDrag = { start: readMouse(event), view: zoomState, moved: false }
}

function moveMouse (event) {
  if (!mouseDrag) return

  resetActivityTimer()
  const mouse = readMouse(event)
  // Hands shift a little while clicking
  if (Math.hypot(mouse.x - mouseDrag.start.x, mouse.y - mouseDrag.start.y) > 5) mouseDrag.moved = true
  if (!mouseDrag.moved) return
  if (shouldSwipe(mouseDrag.view)) {
    moveSwipe(mouseDrag, mouse)
  } else {
    dragZoom(mouseDrag.view, mouseDrag.start, mouse, 1)
  }
}

function releaseMouse () {
  if (!mouseDrag) return

  // The browser reports a click after this, which shouldn't close the lightbox if the media was dragged
  ignoreClick = mouseDrag.moved
  setTimeout(() => { ignoreClick = false }, 0)
  mouseDrag = null
  finishSwipe()
}

function updateIndicatorAspectRatio (mediaEl) {
  // Adjust the shape of the zoomIndicator to match the shape of the loaded media file

  const indicator = document.getElementById('zoomIndicator')
  const maxSize = 5 // The maximum dimension in vmax

  // Get natural dimensions (works for both <img> and <video>)
  const naturalWidth = mediaEl.naturalWidth || mediaEl.videoWidth
  const naturalHeight = mediaEl.naturalHeight || mediaEl.videoHeight

  if (!naturalWidth || !naturalHeight) return

  const aspectRatio = naturalWidth / naturalHeight

  if (aspectRatio > 1) {
    // Landscape
    indicator.style.width = `${maxSize}vmax`
    indicator.style.height = `${maxSize / aspectRatio}vmax`
  } else {
    // Portrait
    indicator.style.width = `${maxSize * aspectRatio}vmax`
    indicator.style.height = `${maxSize}vmax`
  }
}

let currentPage = 0
let cardsPerPage, numCols, numRows

exCommon.configureApp({
  name: 'media_browser',
  debug: true,
  loadDefinition,
  parseUpdate: updateParser
})

let defaultLang = ''
let currentLang = ''

let resultsTimer = null
let inactivityTimer = null
let inactivityTimeout = 30000
let attractorAvailable = false
let attractorType = 'image'
let attractorImageFailed = false
let lastMediaTime = 0 // How far the video or audio in the lightbox had played when it was last checked

let zoomState = { scale: 1, x: 0, y: 0 }
let zoomedWidth = 0 // The width of the media at a scale of 1 when zoomState was set
let gesture = null // Where the fingers and the media were when the current touch gesture started
let zoomAnimationTimer
let wheelTimer
let mouseDrag = null // Where the mouse and the media were when the mouse button was pressed
let ignoreClick = false
let canSwipe = false
let swipe = null // The axis and distance (in pixels) of the current swipe

let pageSwipe = null // Where the finger or mouse was pressed on the results and how far it has moved
let ignoreResultsClick = false

let openItem = null // The uuid of the item in the lightbox
let changeTimer

let lightboxTimer
let fadeTimer = null // Set while the lightbox is waiting to fade in
let imageRequest = null // Identifies the image or model being opened, so that an earlier one doesn't replace it
let imageTiles = null // The tiles of the image being shown, if it has them
let modelViewer = null // The module that shows 3D models, which is large, so it's loaded when first needed
let modelPress = null // Where the model was pressed and whether the finger or mouse has moved since
let tapCount = 0
let tapTimeout

// Attach event listeners
document.getElementById('previousPageButton').addEventListener('click', () => {
  changePage(-1)
})
document.getElementById('nextPageButton').addEventListener('click', () => {
  changePage(1)
})
const displayPane = document.getElementById('displayPane')
displayPane.addEventListener('pointerdown', startPageSwipe)
window.addEventListener('pointermove', movePageSwipe)
window.addEventListener('pointerup', finishPageSwipe)
window.addEventListener('pointercancel', finishPageSwipe)
displayPane.addEventListener('dragstart', (event) => event.preventDefault()) // Otherwise, the mouse drags an image
displayPane.addEventListener('click', (event) => {
  if (ignoreResultsClick) event.stopPropagation()
}, { capture: true })
document.getElementById('previousItemButton').addEventListener('click', () => {
  if (!ignoreClick) changeItem(-1)
})
document.getElementById('nextItemButton').addEventListener('click', () => {
  if (!ignoreClick) changeItem(1)
})
document.getElementById('clearFiltersButton').addEventListener('click', clearFilters)
document.getElementById('filterList').addEventListener('scroll', updateFilterListFade, { passive: true })
document.getElementById('filterDropdownButton').addEventListener('shown.bs.dropdown', updateFilterListFade)
exCommon.trackInteractions()
document.body.addEventListener('click', resetActivityTimer)
document.getElementById('attractorOverlay').addEventListener('click', hideAttractor)
document.getElementById('mediaLightboxImage').addEventListener('load', (e) => {
  updateIndicatorAspectRatio(e.target)
})
document.getElementById('mediaLightboxVideo').addEventListener('loadedmetadata', (e) => {
  updateIndicatorAspectRatio(e.target)
})
document.querySelectorAll('.hideLightboxTrigger').forEach((el) => {
  el.addEventListener('click', hideMediaLightBox)
})
for (const type of ['scroll', 'touchstart', 'wheel']) {
  // Reading a long caption or looking through the filters doesn't involve any clicks
  for (const id of ['mediaLightboxCaption', 'filterList']) {
    document.getElementById(id).addEventListener(type, resetActivityTimer, { passive: true })
  }
}
document.getElementById('mediaLightboxVideo').addEventListener('ended', (event) => {
  resetActivityTimer()
})
document.getElementById('mediaLightboxAudio').addEventListener('ended', (event) => {
  resetActivityTimer()
})
for (const id of ['attractorImage', 'attractorVideo']) {
  document.getElementById(id).addEventListener('error', () => {
    // The file is missing or damaged, so don't leave an empty attractor covering the grid
    document.getElementById('attractorOverlay').style.opacity = 0
  })
}
document.getElementById('attractorImage').addEventListener('error', () => { attractorImageFailed = true })
document.getElementById('attractorImage').addEventListener('load', () => { attractorImageFailed = false })
document.getElementById('attractorOverlay').addEventListener('transitionend', (ev) => {
  if (parseInt(ev.target.style.opacity) === 0) {
    ev.target.style.display = 'none'
  }
})
document.getElementById('mediaLightboxImage').addEventListener('load', revealImage)
document.getElementById('mediaLightboxImage').addEventListener('error', () => {
  // The file is missing or damaged, so show the text without it
  if (imageRequest === null) return
  revealImage()
  document.getElementById('mediaLightboxImage').style.display = 'none'
})

const zoomContainer = document.getElementById('zoomContainer')
// The buttons float over the media, so gestures can start on them too
const gestureAreas = [zoomContainer, ...document.querySelectorAll('.lightboxButton')]

zoomContainer.addEventListener('click', (e) => {
  resetActivityTimer()
  e.stopPropagation()
  if (ignoreClick) return

  tapCount++
  if (tapCount === 1) {
    tapTimeout = setTimeout(() => {
      // Single tap: The user wants to close the lightbox
      hideMediaLightBox()
      resetZoom()
      tapCount = 0
    }, 300) // 300ms window to detect the second tap
  } else {
    // Double tap: The user wants to zoom out
    clearTimeout(tapTimeout)
    resetZoom()
    modelViewer?.resetView()
    tapCount = 0
  }
})

for (const area of gestureAreas) {
  for (const type of ['touchstart', 'touchend', 'touchcancel']) {
    area.addEventListener(type, changeFingers)
  }
  area.addEventListener('touchmove', moveFingers, { passive: false })
  area.addEventListener('wheel', turnWheel, { passive: false })
  area.addEventListener('mousedown', pressMouse)
}

// Dragging and pinching a model turns and zooms it, so they shouldn't also swipe or zoom the media
const lightboxModel = document.getElementById('mediaLightboxModel')
for (const type of ['touchstart', 'touchmove', 'touchend', 'touchcancel', 'wheel', 'mousedown']) {
  lightboxModel.addEventListener(type, (event) => {
    resetActivityTimer()
    event.stopPropagation()
  }, { passive: true })
}
lightboxModel.addEventListener('pointerdown', pressModel)
lightboxModel.addEventListener('pointermove', moveModel)
lightboxModel.addEventListener('click', (event) => {
  if (modelPress?.moved) event.stopPropagation()
})

new ResizeObserver(resizeZoom).observe(zoomContainer)
window.addEventListener('resize', () => {
  sizeGrid()
  fitCardTitles()
  updateFilterListFade()
})

window.addEventListener('mousemove', moveMouse)
window.addEventListener('mouseup', releaseMouse)

// Ensure zoom resets when closing lightbox
document.querySelectorAll('.hideLightboxTrigger').forEach((el) => {
  el.addEventListener('click', resetZoom)
})
