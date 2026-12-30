/* global platform, html2canvas */

import exConfig from '../../common/config.js'
import * as exFiles from '../../common/files.js'
import * as exUtilities from '../../common/utilities.js'

export const config = {
  api: '/internal', // The API that Apps' own pages use to talk to this Apps server
  permissions: {
    audio: true,
    refresh: true,
    restart: false,
    shutdown: false,
    sleep: false
  },
  autoplayAudio: false,
  connectionChecker: null, // A function to check the connection with Hub and act on it
  exhibiteraAppID: 'none',
  currentDefinition: '',
  currentExhibit: 'Default',
  currentInteraction: false, // Whether a visitor is using the app, which Hub shows as active
  interactionWindow: 30000, // How long the app counts as active after the last interaction, in ms
  definitionUUID: '',
  definition: {}, // Holds the current definition
  definitionLoader: null, // A function used by loadDefinition() to set up the specific app.
  fontCache: {},
  group: 'Default',
  helperAddress: window.location.origin, // This Apps server
  id: 'TEMP ' + String(new Date().getTime()),
  notifications: {},
  remoteDisplay: false, // false == we are using the webview app, true == browser
  serverAddress: '',
  software_version: {}, // format of {major: 6, minor: 0, patch: 0}
  standalone: false, // false == we are using Hub
  updateParser: null, // Function used by readUpdate() to parse app-specific updates
  uuid: ''
}

// Ex6.1: map old Open Sans fonts into a related Noto Sans style
const legacyFontMap = {
  '/_fonts/OpenSans-Light.ttf': { path: '/_fonts/Noto/NotoSans-VariableFont_wdth,wght.ttf', axes: { wght: 300, wdth: 100 } },
  '/_fonts/OpenSans-LightItalic.ttf': { path: '/_fonts/Noto/NotoSans-Italic-VariableFont_wdth,wght.ttf', axes: { wght: 300, wdth: 100 } },
  '/_fonts/OpenSans-Regular.ttf': { path: '/_fonts/Noto/NotoSans-VariableFont_wdth,wght.ttf', axes: { wght: 400, wdth: 100 } },
  '/_fonts/OpenSans-Italic.ttf': { path: '/_fonts/Noto/NotoSans-Italic-VariableFont_wdth,wght.ttf', axes: { wght: 400, wdth: 100 } },
  '/_fonts/OpenSans-Medium.ttf': { path: '/_fonts/Noto/NotoSans-VariableFont_wdth,wght.ttf', axes: { wght: 500, wdth: 100 } },
  '/_fonts/OpenSans-MediumItalic.ttf': { path: '/_fonts/Noto/NotoSans-Italic-VariableFont_wdth,wght.ttf', axes: { wght: 500, wdth: 100 } },
  '/_fonts/OpenSans-SemiBold.ttf': { path: '/_fonts/Noto/NotoSans-VariableFont_wdth,wght.ttf', axes: { wght: 600, wdth: 100 } },
  '/_fonts/OpenSans-SemiBoldItalic.ttf': { path: '/_fonts/Noto/NotoSans-Italic-VariableFont_wdth,wght.ttf', axes: { wght: 600, wdth: 100 } },
  '/_fonts/OpenSans-Bold.ttf': { path: '/_fonts/Noto/NotoSans-VariableFont_wdth,wght.ttf', axes: { wght: 700, wdth: 100 } },
  '/_fonts/OpenSans-BoldItalic.ttf': { path: '/_fonts/Noto/NotoSans-Italic-VariableFont_wdth,wght.ttf', axes: { wght: 700, wdth: 100 } },
  '/_fonts/OpenSans-ExtraBold.ttf': { path: '/_fonts/Noto/NotoSans-VariableFont_wdth,wght.ttf', axes: { wght: 800, wdth: 100 } },
  '/_fonts/OpenSans-ExtraBoldItalic.ttf': { path: '/_fonts/Noto/NotoSans-Italic-VariableFont_wdth,wght.ttf', axes: { wght: 800, wdth: 100 } }
}

// Load the current software version
const versionResponse = await exUtilities.makeRequest({
  api: '',
  method: 'GET',
  url: window.location.origin,
  endpoint: '/_static/semantic_version.json'
})
config.software_version = versionResponse.version

// platform.js might not be included in 3rd-party apps
try {
  config.platformDetails = {
    operating_system: String(platform.os),
    browser: platform.name + ' ' + platform.version
  }
} catch {
  console.log('Script platform.js not found. Include this script to send additional details to Hub.')
  config.platformDetails = {}
}

makeHelperRequest({
  method: 'GET',
  endpoint: '/system/platformDetails'
})
  .then((result) => {
    config.platformDetails.outdated = result?.outdated ?? false
    // Older versions of Apps could report an empty version, so fall back on the version this page loaded
    const reported = result?.exhibitera_version
    config.platformDetails.exhibitera_version = Number.isInteger(reported?.major) ? reported : (config.software_version ?? {})
  })

// Fix bootstrap modal accessibility issue
document.addEventListener('hidden.bs.modal', function (event) {
  if (document.activeElement) document.activeElement.blur()
})

export function configureApp (opt = {}) {
  // Perform basic app setup

  config.helperAddress = window.location.origin

  if ('checkConnection' in opt) config.connectionChecker = opt.checkConnection
  if ('debug' in opt) config.debug = opt.debug
  if ('loadDefinition' in opt) {
    config.definitionLoader = opt.loadDefinition
  } else {
    console.log('exhibitera_app_common: configureApp: you must specify the option loadDefinition')
  }
  if (opt.name) config.exhibiteraAppID = opt.name
  if (opt.parseUpdate) config.updateParser = opt.parseUpdate

  const searchParams = parseQueryString()
  if (searchParams.has('standalone')) {
  // We are displaying this inside of a setup iframe
    if (searchParams.has('definition')) {
      loadDefinition(searchParams.get('definition'))
        .then((result) => {
          config.definition = result.definition
          config.definitionLoader(result.definition)
        })
    }
  } else {
  // We are displaying this for real. The definition is loaded below, so don't let askForDefaults() load it too.
    askForDefaults(false)
      .then(() => {
        // If we've already got a definition, load it
        if (config.definitionUUID && config.definitionUUID !== '') {
          loadDefinition(config.definitionUUID)
            .then((result) => {
              config.definition = result.definition
              config.definitionLoader(result.definition)
            })
        }

        // Listen for fullscreen key, if not using a remote display
        listenForFullscreenKey(window)

        if (config.standalone === false) {
          // Using Hub
          sendPing()
          setInterval(sendPing, 5000)
          if (config.connectionChecker != null) setInterval(config.connectionChecker, 500)
        } else {
          // Not using Hub
          setInterval(checkForHelperUpdates, 500)
        }
      })
    // Hide the cursor
    document.body.style.cursor = 'none'
  }
}

export function configureLanguage (code) {
  // Configure the app for the given language.

  if (code == null) return

  const bsStylesheetRTL = document.getElementById('bsStylesheetRTL')
  const bsStylesheetLTR = document.getElementById('bsStylesheetLTR')

  document.documentElement.lang = code
  if (code.startsWith('ar') || code.startsWith('he')) {
    // Enable RTL support
    document.documentElement.dir = 'rtl'
    bsStylesheetRTL.disabled = false
    bsStylesheetLTR.disabled = true
  } else {
    // Enable LTR support
    document.documentElement.dir = 'ltr'
    bsStylesheetRTL.disabled = true
    bsStylesheetLTR.disabled = false
  }
}

export function makeServerRequest (opt) {
  // Shortcut for making a Hub request and returning a Promise

  opt.url = config.serverAddress
  return exUtilities.makeRequest(opt)
}

export function makeHelperRequest (opt) {
  // Shortcut for making an Apps request and returning a Promise

  opt.url = config.helperAddress
  if (opt.api == null) opt.api = config.api
  return exUtilities.makeRequest(opt)
}

export function sendKioskData (app, definition, data, options = {}) {
  // Record data from Voting or Survey Kiosk. Hub stores it by the definition's data ID, so renaming
  // the definition doesn't split its data. Definitions made before data IDs existed send only their name.
  // Standalone, this Apps server stores it by name.
  // options.location is the UUID of the Hub group the kiosk is at, if it's set to one. Hub tags the
  // record with the program running there, or that ended up to options.minutesAfterProgram minutes before.

  if (config.standalone === true) {
    return makeHelperRequest({
      method: 'POST',
      endpoint: '/data/' + definition.name + '/append',
      params: { data }
    })
  }
  const params = { data_id: definition.data_id ?? null, name: definition.name, app, data }
  if (options?.location) {
    params.location = options.location
    if (options?.minutesAfterProgram != null) params.minutes_after_program = Number(options.minutesAfterProgram)
  }
  return makeServerRequest({
    method: 'POST',
    endpoint: '/datasets/kiosk/append',
    params
  })
}

export function appendWordCloudText (collection, text) {
  // Add text to a Word Cloud collection, with Hub or, standalone, this Apps server

  if (config.standalone === true) {
    return makeHelperRequest({
      method: 'POST',
      endpoint: '/data/Word_Cloud_' + collection + '/rawText',
      params: { text }
    })
  }
  return makeServerRequest({
    method: 'POST',
    endpoint: '/datasets/wordCloud/append',
    params: { collection, text }
  })
}

export async function getWordCloudText (collection) {
  // Return all the text in a Word Cloud collection, from Hub or, standalone, this Apps server

  let result
  if (config.standalone === true) {
    result = await makeHelperRequest({
      method: 'GET',
      endpoint: '/data/Word_Cloud_' + collection + '/rawText'
    })
  } else {
    result = await makeServerRequest({
      method: 'GET',
      endpoint: '/datasets/wordCloud/text?collection=' + encodeURIComponent(collection)
    })
  }
  return result?.success === true ? (result.text ?? '') : ''
}

export function parseQueryString () {
  // Read the query string to determine what options to set

  const queryString = decodeURIComponent(window.location.search)
  return new URLSearchParams(queryString)
}

export function createNotification (message, type = 'info', notificationUUID = null) {
  // Create a notification and add it to config.notifications
  // `type` should be one of ['error', 'warning', 'info']

  if (!notificationUUID) notificationUUID = exUtilities.uuid()

  const notification = {
    message,
    type,
    uuid: notificationUUID
  }
  config.notifications[notificationUUID] = notification
}

export function clearNotifications () {
  // Clear all stored notifications

  config.notifications = {}
}

export function clearNotification (notificationUUID) {
  // Clear the given notification

  delete config.notifications[notificationUUID]
}

let interactionTimer = null

export function trackInteractions () {
  // Count the app as active while visitors use it: until config.interactionWindow after the last touch, click,
  // key press, scroll, or typing, and while a video they started keeps playing. Call once, from apps that
  // visitors interact with.

  for (const type of ['pointerdown', 'touchstart', 'click', 'keydown', 'wheel', 'input']) {
    document.addEventListener(type, markInteraction, { capture: true, passive: true })
  }
}

export function markInteraction () {
  // Count the app as active, from now until config.interactionWindow has passed.

  config.currentInteraction = true
  clearTimeout(interactionTimer)
  interactionTimer = setTimeout(checkInteraction, config.interactionWindow)
}

function checkInteraction () {
  // The window has passed, so stop counting as active, unless a video the visitor started is still playing.
  // Attractors and other videos that play by themselves are set to autoplay, so they don't count.

  const videoPlaying = Array.from(document.querySelectorAll('video'))
    .some((video) => !video.paused && !video.ended && !video.autoplay)
  if (videoPlaying) {
    interactionTimer = setTimeout(checkInteraction, config.interactionWindow)
    return
  }
  config.currentInteraction = false
}

export function endInteraction () {
  // Stop counting as active now, such as when the attractor shows because the visitor has left.

  clearTimeout(interactionTimer)
  config.currentInteraction = false
}

export function sendPing () {
  // Contact Hub and ask for any updates

  if (config.serverAddress === '') {
    console.log('Aborting ping... no config.serverAddress')
    return
  }

  config.notifications.outdated_os = config?.platformDetails?.outdated ?? false

  const pingRequest = function () {
    const requestDict = {
      uuid: config.uuid,
      api_level: exConfig.api_level, // The level of the API Apps is using
      exhibiteraAppID: config.exhibiteraAppID,
      helper_address: config.helperAddress,
      notifications: config.notifications,
      permissions: config.permissions,
      platform_details: config.platformDetails,
      currentInteraction: config.currentInteraction
    }

    makeServerRequest(
      {
        method: 'POST',
        endpoint: '/system/ping',
        params: requestDict
      })
      .then(readServerUpdate)
      .catch(() => {
        // Hub is unreachable, so keep showing the current definition and try again at the next ping
      })
  }

  // First, check the helper for updates, then send the ping
  checkForHelperUpdates()
    .then(pingRequest)
    .catch(pingRequest)
}

export function wakeDisplay () {
  // Send a message to the local helper process and ask it to sleep the
  // displays

  makeHelperRequest({
    method: 'GET',
    endpoint: '/system/wakeDisplay'
  })
}

function sleepDisplay () {
  // Send a message to the local helper process and ask it to sleep the displays

  makeHelperRequest({
    method: 'GET',
    endpoint: '/system/sleepDisplay'
  })
}

export function askForRestart () {
  // Send a message to the local helper and ask for it to restart the PC

  makeHelperRequest({
    method: 'GET',
    endpoint: '/system/restart'
  })
}

export function askForShutdown () {
  // Send a message to the local helper and ask for it to shutdown the PC

  makeHelperRequest({
    method: 'GET',
    endpoint: '/system/shutdown'
  })
}

function readUpdate (update) {
  // Read an dictionary containing updates and act on them

  for (const cmd of update?.commands ?? []) {
    if (cmd === 'restart') {
      askForRestart()
    } else if (cmd === 'shutdown' || cmd === 'power_off') {
      askForShutdown()
    } else if (cmd === 'sleep_display') {
      sleepDisplay()
    } else if (cmd === 'wake_display' || cmd === 'power_on') {
      wakeDisplay()
    } else if (cmd === 'refresh_page') {
      if (exUtilities.withPermissionDefaults(config.permissions).refresh === true) {
        location.reload()
      }
    } else if (cmd === 'reloadDefaults') {
      askForDefaults()
    } else if (cmd.slice(0, 15) === 'set_dmx_scene__') {
      makeHelperRequest({
        method: 'GET',
        endpoint: '/DMX/scene/' + cmd.slice(15) + '/set'
      })
    } else {
      console.log(`Command not recognized: ${cmd}`)
    }
  }

  if (update.permissions) {
    config.permissions = update.permissions
  }

  if (update?.software_update?.update_available) {
    config.notifications.software_update = update.software_update
  }
}

function readServerUpdate (update) {
  // Function to read a message from Hub and take action based on the contents
  // 'update' should be an object

  readUpdate(update)

  const updateDict = {}

  if (update.id) {
    if (config.id !== update.id) {
      config.id = update.id
      updateDict.id = update.id
    }
  }
  if (update.group) {
    config.group = update.group
  }
  if ((update.server_ip_address) && (update.server_port)) {
    config.serverAddress = 'http://' + update.server_ip_address + ':' + update.server_port
  }
  if (update.helperAddress) {
    config.helperAddress = update.helperAddress
  }
  if (update.current_exhibit) {
    if (update.current_exhibit !== config.currentExhibit) {
      updateDict.current_exhibit = update.current_exhibit
      config.currentExhibit = update.current_exhibit
    }
  }

  if (update.definition) {
    if (update.definition !== config.definitionUUID) {
      updateDict.definition = update.definition
    }
  }

  // Save any changes before we might reload the page to switch apps
  if (Object.keys(updateDict).length > 0) {
    sendConfigUpdate(updateDict)
  }

  // Check the definition file for a changed app.
  let definitionChanged = false
  if (config.exhibiteraAppID !== 'dmx_control' && update.definition && update.definition !== config.definitionUUID) {
    config.definitionUUID = update.definition
    definitionChanged = true
    makeHelperRequest({
      method: 'GET',
      endpoint: '/definitions/' + update.definition + '/load'
    })
      .then((result) => {
        if (result?.success !== true) return

        const def = result.definition
        if (def.app && def.app !== '') {
          if (def.app !== config.exhibiteraAppID) {
            gotoApp(def.app)
          }
        }
      })
  }

  if (definitionChanged) {
    loadDefinition(config.definitionUUID)
      .then((result) => {
        config.definitionLoader(result.definition)
      })
  }

  // Call the updateParser, if provided, to parse actions for the specific app
  if (typeof config.updateParser === 'function') {
    config.updateParser(update)
  }
}

function readHelperUpdate (update, changeApp = true) {
  // Function to read a message from the helper and take action based on the contents
  // 'update' should be an object
  // Set changeApp === false to suppress changing the app if the definition has changed

  readUpdate(update)

  // App settings
  const previousDefinition = config.definitionUUID
  if (update?.app?.id) config.id = update.app.id
  if (update?.app?.definition) config.definitionUUID = update.app.definition

  if (update?.app?.uuid) config.uuid = update.app.uuid

  if ((update?.control_server?.ip_address) && (update?.control_server?.port)) {
    config.serverAddress = 'http://' + update.control_server.ip_address + ':' + update.control_server.port
  }

  if (update?.system?.remote_display) {
    config.remoteDisplay = update.system.remote_display
  }
  if (update?.system?.standalone) {
    config.standalone = update.system.standalone
  }

  // After we have saved any updates, see if we should change the app based on the current definition

  let definitionChanged = false
  if (
    changeApp === true &&
    config.standalone === true &&
    update?.app?.definition &&
    update.app.definition !== previousDefinition
  ) {
    definitionChanged = true
    makeHelperRequest({
      method: 'GET',
      endpoint: '/definitions/' + update.app.definition + '/load'
    })
      .then((result) => {
        if (result?.success !== true) return

        const def = result.definition
        if (def.app && def.app !== '') {
          if (def.app !== config.exhibiteraAppID) {
            gotoApp(def.app)
          }
        }
      })
  }

  if (definitionChanged && typeof config.definitionLoader === 'function') {
    loadDefinition(config.definitionUUID)
      .then((result) => {
        config.definitionLoader(result.definition)
      })
  }

  // Call the updateParser, if provided, to parse actions for the specific app
  if (typeof config.updateParser === 'function') {
    config.updateParser(update)
  }
}

function showHelperConnectionWarning (show) {
  const warning = document.getElementById('helperConnectionWarning')
  if (warning == null) return // Not every page has the warning

  document.getElementById('helperConnectionWarningAddress').textContent = config.helperAddress
  warning.style.display = show ? 'block' : 'none'
}

export function listenForFullscreenKey (target) {
  // Toggle fullscreen when F11 is pressed in the given window. Key presses go to whichever page has focus, so
  // apps that show content in an iframe also call this for the iframe's window each time it loads a page.
  // With a remote display, fullscreen is up to the browser showing it.

  if (config.remoteDisplay !== false) return
  try {
    if (target.exhibiteraFullscreenKey === true) return // Already listening
    target.addEventListener('keydown', function (e) {
      if (e.key === 'F11') {
        e.preventDefault()
        window.pywebview.api.toggle_fullscreen()
      }
    })
    target.exhibiteraFullscreenKey = true
  } catch {
    // Browsers don't let a page listen inside another website's page
  }
}

export function askForDefaults (changeApp = true) {
  // Send a message to the local helper and ask for the latest configuration, then use it.
  // Set changeApp === false to supress changing the app based on the current definition
  // Keeps trying until Apps answers, so the returned Promise only resolves once the configuration is in use.

  return makeHelperRequest({
    method: 'GET',
    endpoint: '/system/configuration'
  })
    .then((update) => {
      showHelperConnectionWarning(false)
      readHelperUpdate(update, changeApp)
    }, () => {
      showHelperConnectionWarning(true)
      console.log('Could not get defaults... checking again')
      return new Promise((resolve) => setTimeout(resolve, 500))
        .then(() => askForDefaults(changeApp))
    })
}

export function checkForHelperUpdates () {
  // Function to ask the helper for any new updates

  return makeHelperRequest({
    method: 'GET',
    endpoint: '/system/update',
    timeout: 500
  })
    .then(readHelperUpdate)
}

export function sendConfigUpdate (update) {
  // Send a message to the helper with the latest configuration to set as
  // the default

  const defaults = { app: {} }
  if (update?.id) defaults.app.id = update.id
  if (update?.definition) defaults.app.definition = update.definition
  if (update?.current_exhibit) defaults.current_exhibit = update.current_exhibit

  const requestDict = { defaults }

  makeHelperRequest(
    {
      method: 'POST',
      endpoint: '/system/configuration/update',
      params: requestDict
    })
}

export function sendAnalytics (data) {
  // Take the provided dictionary of data and send it to Hub

  if (config.uuid === '') return

  // Append the date and time of this recording
  const tzoffset = (new Date()).getTimezoneOffset() * 60000 // Time zone offset in milliseconds
  data.datetime = (new Date(Date.now() - tzoffset)).toISOString().slice(0, -1)

  // Append the current exhibit
  data.exhibit = config.current_exhibit

  const requestDict = {
    data
  }

  makeServerRequest(
    {
      method: 'POST',
      endpoint: '/analytics/' + config.uuid + '/append',
      params: requestDict,
      timeout: 5000
    })
}

export function gotoApp (app) {
  // Change the browser location to point to the given app.

  const appLocations = {
    dmx_control: '/dmx_control',
    image_compare: '/image_compare',
    infostation: '/infostation',
    media_browser: '/media_browser',
    media_player: '/media_player',
    other: '/other',
    survey_kiosk: '/survey_kiosk',
    timelapse_viewer: '/timelapse_viewer',
    timeline_explorer: '/timeline_explorer',
    voting_kiosk: '/voting_kiosk',
    word_cloud_input: '/word_cloud/input',
    word_cloud_viewer: '/word_cloud/viewer'
  }
  window.location = config.helperAddress + appLocations[app]
}

export async function getAvailableDefinitions (appID = '') {
  // Ask the helper for all the definition files for the given app and return a Promise with the result.

  let endpoint = '/definitions/app/' + appID
  if (appID === '') endpoint = '/definitions'

  return makeHelperRequest({ method: 'GET', endpoint })
}

export async function writeDefinition (definition) {
  // Send the given JSON definition to the helper to write to the content directory.

  // Tag the definition with some useful properties
  definition.exhibitera_version = config.software_version
  definition.lastEditedDate = new Date().toISOString()
  return makeHelperRequest({
    method: 'POST',
    endpoint: '/definitions/write',
    params: { definition }
  })
}

export function loadDefinition (defName) {
  // Ask the helper for the given definition and return a promise containing it.

  if (defName && typeof defName === 'string' && defName !== '') {
    config.definitionUUID = defName
    return makeHelperRequest({
      method: 'GET',
      endpoint: '/definitions/' + defName + '/load'
    })
  }
}

export function saveScreenshotAsThumbnail (filename) {
  // Use html2canvas to get an approximate screenshot to use as a thumbnail.

  html2canvas(document.body, {
    allowTaint: true
  }).then((canvas) => {
    canvas.toBlob((img) => {
      const formData = new FormData()
      if (img != null) {
        formData.append('files', img, filename)
        fetch(config.api + '/files/uploadThumbnail', {
          method: 'POST',
          body: formData
        })
          .catch(error => {
            console.error(error)
          })
      }
    })
  })
}

export function createLanguageSwitcher (def, localize) {
  // Take a definition file and use the language entries to make an appropriate language switcher.
  // localize is the name of a function that handles implementing the change in language
  // based on the provided language code.

  if (!def.languages) return

  const langs = Object.keys(def.languages)

  const langSwitchDropdown = document.getElementById('langSwitchDropdown')
  const langSwitchOptions = document.getElementById('langSwitchOptions')

  if (langs.length < 2) {
    // No switcher necessary
    langSwitchDropdown.style.display = 'none'
    return
  }

  langSwitchDropdown.style.display = 'flex'

  // Cycle the languages and build an entry for each
  const langOrder = def?.language_order ?? langs
  langSwitchOptions.innerHTML = ''

  for (const code of langOrder) {
    const name = def.languages[code].display_name

    const li = document.createElement('li')

    const button = document.createElement('button')
    button.classList = 'dropdown-item langSwitch-entry'
    button.addEventListener('click', function () {
      localize(code)
    })
    li.appendChild(button)

    const flag = document.createElement('img')
    const customImg = def.languages[code].custom_flag
    if (customImg != null) {
      flag.src = exFiles.contentURL(customImg)
    } else {
      flag.src = '../_static/flags/' + code + '.svg'
    }
    flag.style.width = '10vmin'
    flag.addEventListener('error', function () {
      this.src = '../_static/icons/translation-icon_black.svg'
    })
    button.appendChild(flag)

    const span = document.createElement('span')
    span.classList = 'ps-2'
    span.style.verticalAlign = 'middle'
    span.textContent = name
    button.appendChild(span)

    langSwitchOptions.appendChild(li)
  }
}

export function enableHardwareControl (options = {}) {
  // Create event listeners for requested hardware features
  // options = {
  //  language: localize() function
  //  size: adjustFontSize() function
  // }
  // Omit any options you don't want to provide hardware control for

  document.addEventListener('keydown', (ev) => {
    if (ev.key === 'l' && options.language != null) {
      const currentLangIndex = Math.max(config.definition.language_order.indexOf(document.documentElement.lang), 0)
      let nextLangIndex = currentLangIndex + 1
      if (nextLangIndex === config.definition.language_order.length) nextLangIndex = 0
      options.language(config.definition.language_order[nextLangIndex])
    } else if (options.size != null) {
      if (ev.key === 'o') {
        options.size(-0.1)
      } else if (ev.key === 'p') {
        options.size(0.1)
      }
    }
  })
}

export function getColorAsRGBA (el, prop) {
  // Look up the given CSS property on the given element and return an object with the RGBA values.

  // Get the element (assumes el is a DOM element or a selector string)
  const element = typeof el === 'string' ? document.querySelector(el) : el
  if (!element) {
    throw new Error(`Element ${el} not found.`)
  }

  // Get the computed style for the given property
  const color = window.getComputedStyle(element).getPropertyValue(prop)
  const colorSplit = color.split(', ')
  const result = {
    r: parseInt(colorSplit[0].split('(')[1]),
    g: parseInt(colorSplit[1].trim()),
    b: parseInt(colorSplit[2].split(')')[0].trim())
  }

  if (color.slice(0, 4).toLowerCase() === 'rgba') {
    try {
      result.a = parseFloat(colorSplit[3].split(')')[0].trim())
    } catch {
      console.log('getColorAsRGBA: error getting opacity')
    }
  }
  return result
}

export function classifyColor (color) {
  // Take an object of the form {r: 134, g: 234, b: 224} and return 'light' or 'dark'
  // Depending on the luminance
  // From https://stackoverflow.com/questions/3942878/how-to-decide-font-color-in-white-or-black-depending-on-background-color

  if ((color.r * 0.299 + color.g * 0.587 + color.b * 0.114) > 125) {
    return 'light'
  }
  return 'dark'
}

export function setBackground (details, root, defaultColor = '#22222E', setStatusBar = false) {
  // Take the 'background' section of a definition and use it to configure the background

  // Configure the status bar for PWAs to black by default
  if (setStatusBar === true) {
    document.querySelector('meta[name="theme-color"]').setAttribute('content', '#000')
    document.querySelector('meta[name="msapplication-TileColor"]').setAttribute('content', '#000')
  }

  if ((details?.mode ?? 'color') === 'color') {
    // Solid colors
    const color = details?.color ?? defaultColor
    root.style.setProperty('--background-color', color)

    // Configure the status bar for PWAs to match the background
    if (setStatusBar === true) {
      document.querySelector('meta[name="theme-color"]').setAttribute('content', color)
      document.querySelector('meta[name="msapplication-TileColor"]').setAttribute('content', color)
    }
  } else if (details.mode === 'gradient') {
    // Gradient
    const angle = details?.gradient_angle ?? 0
    const color1 = details?.gradient_color_1 ?? defaultColor
    const color2 = details?.gradient_color_2 ?? defaultColor

    const grad = `linear-gradient(${angle}deg, ${color2}, ${color1})`
    root.style.setProperty('--background-color', grad)
  } else if (details.mode === 'image') {
    // Image
    root.style.setProperty('--background-color', `url("${exFiles.contentURL(details.image)}")`)
  }
}

export function setELementBackground (details, el, defaultColor = '#22222E') {
  // Set the background of the given element based on an Advanced Color Picker definition.

  if (typeof el === 'string') el = document.getElementById(el)
  if (el == null) return

  if ((details?.mode ?? 'color') === 'color') {
    // Solid colors
    const color = details?.color ?? defaultColor
    el.style.background = color
  } else if (details.mode === 'gradient') {
    // Gradient
    const angle = details?.gradient_angle ?? 0
    const color1 = details?.gradient_color_1 ?? defaultColor
    const color2 = details?.gradient_color_2 ?? defaultColor

    const grad = `linear-gradient(${angle}deg, ${color2}, ${color1})`
    el.style.background = grad
  } else if (details.mode === 'image') {
    // Image
    el.style.background = `url("${exFiles.contentURL(details.image)}")`
    el.style.backgroundPosition = 'center center'
    el.style.backgroundRepeat = 'no-repeat'
    el.style.backgroundSize = 'cover'
  }
}

export function normalizeFontDefinition (fontValue) {
  // Take pre-Ex6.1 font definitions and convert them to the new object format

  if (typeof fontValue === 'object' && fontValue !== null && fontValue.path) {
    return fontValue
  }

  // If it's a string, check if it's a known legacy font that needs upgrading
  if (typeof fontValue === 'string') {
    const legacyFont = _findLegacyFont(fontValue)
    if (legacyFont) {
      return legacyFont
    }

    // If it's a string but NOT in the map (e.g., a custom user-uploaded static font),
    // wrap it in the new schema format with empty axes to prevent breaking.
    return {
      path: fontValue,
      axes: {}
    }
  }

  // Fallback for undefined/corrupted data
  return legacyFontMap['/_fonts/OpenSans-Regular.ttf']
}

function _findLegacyFont (fontPath) {
  // Match a bundled Open Sans font however its path was written. Ex5 saved
  // '../_fonts/OpenSans-Bold.ttf', Ex6.0 saved '/_fonts/OpenSans-Bold.ttf', and the
  // Ex6.0 InfoStation default was spelled 'OpenSans-SemiboldItalic.ttf'.

  const match = fontPath.match(/(?:^|\/)_fonts\/(OpenSans-[^/]+\.ttf)$/i)
  if (match == null) return null

  const fileName = match[1].toLowerCase()
  const key = Object.keys(legacyFontMap).find((path) => path.toLowerCase() === '/_fonts/' + fileName)
  return key ? legacyFontMap[key] : null
}

export function createFont (name, fontPath) {
  // Create the desired font, if it doesn't already exist.

  // First check is this is a built-in Noto font and divert to the correct
  // pre-configured font stack

  if (fontPath.includes('NotoSans-VariableFont')) {
    return 'var(--font-stack-sans)'
  } else if (fontPath.includes('NotoSerif-VariableFont')) {
    return 'var(--font-stack-serif)'
  } else if (fontPath.includes('NotoSansMono-VariableFont')) {
    return 'var(--font-stack-mono)'
  }

  // If not, load the font and return a reference

  const safeName = name.replaceAll(' ', '').replaceAll('.', '').replaceAll('/', '').replaceAll('\\', '')

  if ((safeName in config.fontCache) === false) {
    const fontDef = new FontFace(safeName, `url("${exFiles.encodePath(fontPath)}")`)
    document.fonts.add(fontDef)
    config.fontCache[safeName] = true
  }
  // Fall back to Noto Sans if the font file can't be loaded
  return safeName + ', var(--font-stack-sans)'
}

export function configureFonts (fontDict) {
  // Take the definition.style.font object and set up the fonts
  // needed for this definition. Definitions that don't customize fonts won't have one.

  Object.keys(fontDict ?? {}).forEach((key) => {
    // Convert from pre-Ex6.1 format if needed
    const fontDef = normalizeFontDefinition(fontDict[key])

    const fontVar = _getFontCSSName(key, fontDef.path)
    document.documentElement.style.setProperty('--' + key + '-font', fontVar)

    // Apply the axes if this is a variable font
    const axesVar = getFontCSSAxesString(fontDef.axes)
    document.documentElement.style.setProperty(`--${key}-font-axes`, axesVar)
  })
}

function _getFontCSSName (key, fontPath) {
  // Get the CSS name of a font derived from the given font path
  // Returns a Noto font stack if a default font is passed or the
  // name of a (new or existing) font variable

  const pathLower = (fontPath || '').toLowerCase()

  if (pathLower.includes('notosans-')) {
    return 'var(--font-stack-sans)'
  } else if (pathLower.includes('notoserif-')) {
    return 'var(--font-stack-serif)'
  } else if (pathLower.includes('notosansmono-')) {
    return 'var(--font-stack-mono)'
  }

  // Create and load a custom user font
  return createFont(key, fontPath)
}

export function getFontCSSAxesString (fontAxes) {
  // Return a string that should be the value of the
  // font-variation-settings CSS parameter

  if (Object.keys(fontAxes).length > 0) {
    const axisString = Object.entries(fontAxes)
      .map(([axis, val]) => `"${axis}" ${val}`)
      .join(', ')
    return axisString
  }

  return 'normal'
}
