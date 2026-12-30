/* global bootstrap */

import * as exUtilities from '../../../common/utilities.js'

import hubConfig from '../../config.js'
import * as hubTools from '../tools.js'

export async function showCopyDefinitionModal (componentUUID, definitionUUID, definitionName) {
  // Set up and show the model for copying a definition from one component to another

  const component = hubTools.getExhibitComponent(componentUUID)
  const modal = document.getElementById('copyDefinitionModal')
  modal.dataset.definition = definitionUUID
  modal.dataset.component = componentUUID

  const submitButton = document.getElementById('copyDefinitionModalSubmitButton')
  submitButton.innerHTML = 'Copy'
  submitButton.disabled = false
  submitButton.classList.remove('btn-info')
  submitButton.classList.add('btn-primary')
  submitButton.style.display = 'none'
  document.getElementById('copyProgressContainer').style.display = 'none'

  if (component.getHelperURL() == null) {
    // We don't have enough information to contact the helper
    console.error('Error: No helper address')
  }

  let content = []
  let contentList = { content: [] }

  try {
    contentList = await component.makeRequest({
      method: 'GET',
      endpoint: '/definitions/' + definitionUUID + '/getContentList'
    })
  } catch (err) {
    console.error('Failed to fetch source content list:', err)
  }

  // The definition's own thumbnail, if it has one. Older versions of Apps don't report it.
  modal.dataset.sourceThumbnail = contentList?.thumbnail ?? ''

  // Populate source files
  const sourceDiv = document.getElementById('copyDefinitionModalSourceFiles')
  sourceDiv.innerHTML = ''

  sourceDiv.appendChild(copyDefinitionModalCreateSourceHTML(definitionName, '', true))

  if (contentList.content && contentList.content.length > 0) {
    content = contentList.content
    content = contentList.content.sort((a, b) => (b.size || 0) - (a.size || 0))

    modal.setAttribute('data-sourceFiles', JSON.stringify(contentList.content))

    let supportingText = ' supporting file'
    if (contentList.content.length > 1) supportingText = ' supporting files'
    sourceDiv.appendChild(copyDefinitionModalCreateSourceHTML(String(contentList.content.length) + supportingText, contentList?.total_size ?? ''))

    // Create a list for supporting files
    const fileList = document.createElement('ul')
    fileList.classList = 'list-unstyled ms-3 small text-muted'

    for (const file of content) {
      const li = document.createElement('li')
      li.classList.add('mb-1')

      const status = document.createElement('span')
      status.classList = 'file-status ms-2'
      status.dataset.filename = file.name
      li.appendChild(status)

      li.append(' ' + file.name + ' ')

      const size = document.createElement('span')
      size.classList = 'text-muted small'
      size.textContent = '(' + file.size_text + ')'
      li.appendChild(size)

      fileList.appendChild(li)
    }

    sourceDiv.appendChild(fileList)
  } else {
    modal.setAttribute('data-sourceFiles', JSON.stringify([]))
  }

  // Populate destination options
  const destDiv = document.getElementById('copyDefinitionModalDestinations')
  destDiv.innerHTML = ''

  const compsByGroup = hubTools.sortComponentsByGroup()
  const groups = Object.keys(compsByGroup)
  let totalComps = 0

  for (const group of groups) {
    const comps = compsByGroup[group]

    const compsToShow = []
    for (const comp of comps) {
      if (comp.type !== 'exhibit_component') continue
      if (comp.status === hubConfig.STATUS.STATIC) continue
      if (comp.uuid === componentUUID) continue
      totalComps += 1
      compsToShow.push(comp)
    }
    if (compsToShow.length === 0) continue

    const label = document.createElement('label')
    label.textContent = hubTools.getGroup(group)?.name ?? group
    label.classList = 'text-secondary'
    destDiv.appendChild(label)

    const compsToShowSorted = exUtilities.sortAlphabetically(compsToShow, 'id')

    for (const comp of compsToShowSorted) {
      const col = copyDefinitionModalCreateDestinationHTML(comp, group, definitionUUID, content)
      destDiv.appendChild(col)
    }
  }

  if (totalComps === 0) destDiv.innerHTML = '<i>No available components</i>'

  exUtilities.hideModal('#componentInfoModal')
  exUtilities.showModal('#copyDefinitionModal')
}

function copyDefinitionModalCreateDestinationHTML (component, group, def, content) {
  // Take an exhibit component and build an HTML representation.
  // Check if the given destination contains a definition or content of the
  // same name and warn the user.

  const modal = document.getElementById('copyDefinitionModal')
  const submitButton = document.getElementById('copyDefinitionModalSubmitButton')

  const col = document.createElement('div')

  const checkGroup = document.createElement('div')
  checkGroup.classList = 'form-check'
  col.appendChild(checkGroup)

  const input = document.createElement('input')
  input.classList = 'form-check-input copyDest'
  input.setAttribute('type', 'checkbox')
  input.setAttribute('id', 'copyOption_' + group + '_' + component.uuid)
  input.dataset.uuid = component.uuid
  input.value = ''

  input.addEventListener('change', (ev) => {
    const checked = modal.querySelectorAll('input.copyDest:checked')
    if (checked.length > 0) {
      submitButton.style.display = 'block'
    } else submitButton.style.display = 'none'
  })
  checkGroup.appendChild(input)

  const label = document.createElement('label')
  label.classList = 'form-check-label'
  label.setAttribute('for', 'copyOption_' + group + '_' + component.uuid)
  label.innerText = component.id

  const badgeContainer = document.createElement('span')
  badgeContainer.className = 'badge-container'

  const spinner = document.createElement('span')
  spinner.className = 'spinner-border spinner-border-sm ms-2 text-secondary align-middle'
  spinner.setAttribute('role', 'status')
  badgeContainer.appendChild(spinner)

  const successBadge = document.createElement('span')
  successBadge.dataset.uuid = component.uuid
  successBadge.classList = 'ms-2 badge text-bg-success copy-success'
  successBadge.style.display = 'none'
  successBadge.style.fontSize = '0.55em'
  successBadge.textContent = 'Copied'
  badgeContainer.appendChild(successBadge)

  const failBadge = document.createElement('span')
  failBadge.dataset.uuid = component.uuid
  failBadge.classList = 'ms-2 badge text-bg-danger copy-fail'
  failBadge.style.display = 'none'
  failBadge.textContent = 'Error'
  badgeContainer.appendChild(failBadge)

  label.appendChild(badgeContainer)
  checkGroup.appendChild(label)

  // Check if any content already exists on the destination
  checkDestinationStatus(component, badgeContainer, spinner, input, content)

  return col
}

async function checkDestinationStatus (component, badgeContainer, spinner, input, content) {
  // Check if any content is already on the given component.

  try {
    const [contentResponse] = await Promise.all([
      component.makeRequest({ method: 'GET', endpoint: '/files/availableContent' })
    ])

    let tooltipAdded = false

    if (contentResponse.content) {
      for (const file of content) {
        if (contentResponse.content.includes(file.name)) {
          const warning = document.createElement('span')
          warning.classList = 'badge bg-warning ms-1 align-middle'
          warning.dataset.bsToggle = 'tooltip'
          warning.dataset.bsPlacement = 'top'
          warning.title = file.name + ' already exists here and will be overwritten.'
          warning.style.fontSize = '0.55em'
          warning.textContent = '!'
          badgeContainer.appendChild(warning)
          tooltipAdded = true
        }
      }
    }

    if (tooltipAdded) {
      const tooltips = badgeContainer.querySelectorAll('[data-bs-toggle="tooltip"]'); [...tooltips].map(el => new bootstrap.Tooltip(el))
    }
  } catch (err) {
    // We cannot connect to this component
    console.warn(`Could not reach ${component.id}:`, err)

    input.disabled = true
    input.checked = false // Uncheck if the user managed to click it while loading
    input.closest('.form-check').classList.add('opacity-50')

    // Add an error badge explaining the state
    badgeContainer.insertAdjacentHTML('beforeend', '<span class="badge text-bg-danger ms-1 align-middle" style="font-size: 0.55em;">Connection Error</span>')

    // Trigger a change event to update the "Submit" button visibility if this was the only one checked
    input.dispatchEvent(new Event('change'))
  } finally {
    // Remove the loading spinner whether the check succeeded or timed out
    if (spinner && spinner.parentNode) {
      spinner.remove()
    }
  }
}

function copyDefinitionModalCreateSourceHTML (filename, sizeText, isDefinition = false) {
  // Create an HTML representation of the given file for the definitionCopyModal.

  const col = document.createElement('div')
  col.classList = ''

  const row = document.createElement('div')
  row.classList = 'row gy-2'
  col.appendChild(row)

  const name = document.createElement('div')
  name.classList = 'col-8'
  if (isDefinition) {
    name.classList.add('fw-bold')
  } else {
    name.classList.add('ps-4')
  }
  name.textContent = filename
  row.appendChild(name)

  const size = document.createElement('div')
  size.classList = 'col-4'
  size.textContent = sizeText
  row.appendChild(size)

  return col
}

async function requestCopy (component, endpoint, params) {
  // Ask the component to save something, and throw an error if it couldn't.

  const response = await component.makeRequest({ method: 'POST', endpoint, params, timeout: 120000 })
  // A file that couldn't be downloaded is reported in the body of a successful response
  if (response?.success === false) throw new Error(response.reason ?? `${endpoint} failed`)
}

export async function copyDefinitionModalPerformCopy () {
  // Collect information from the modal and trigger the file copy to each destinaition.

  const modal = document.getElementById('copyDefinitionModal')
  const submitButton = document.getElementById('copyDefinitionModalSubmitButton')
  const progressBar = document.getElementById('copyProgressBar')
  const progressContainer = document.getElementById('copyProgressContainer')

  submitButton.innerHTML = 'Copying...'
  submitButton.classList.replace('btn-primary', 'btn-info')
  submitButton.disabled = true

  progressContainer.style.display = 'flex'
  progressBar.style.width = '0%'
  progressBar.classList.remove('bg-success', 'bg-danger')
  progressBar.classList.add('progress-bar-animated')

  // Sources
  const definitionUUID = modal.dataset.definition
  let definition
  const sourceUUID = modal.dataset.component
  const sourceComponent = hubTools.getExhibitComponent(sourceUUID)
  const filesToCopy = JSON.parse(modal.getAttribute('data-sourceFiles')) ?? []
  const thumbnail = modal.dataset.sourceThumbnail ?? ''

  // Load the definition to be copies
  const defResponse = await sourceComponent.makeRequest({
    method: 'GET',
    endpoint: '/definitions/' + definitionUUID + '/load'
  })
  if (defResponse?.success) {
    definition = defResponse.definition
  } else {
    console.error('Could not reach source component:', sourceComponent)
    return
  }

  // Identify unique components to prevent redundant transfers
  const checkedElements = modal.querySelectorAll('input.copyDest:checked')
  const uniqueDestinations = new Map()

  for (const checkbox of checkedElements) {
    const uuid = checkbox.dataset.uuid
    if (uuid && !uniqueDestinations.has(uuid)) {
      const comp = hubTools.getExhibitComponent(uuid)
      if (comp) {
        uniqueDestinations.set(uuid, {
          component: comp,
          // Store all checkboxes associated with this UUID so we can update all badges
          elements: Array.from(modal.querySelectorAll(`input.copyDest[data-uuid="${uuid}"]`))
        })
      }
    }
  }

  const defSizeEstimate = 5000 // ~5 kB for the definition JSON
  const bytesPerDest = filesToCopy.reduce((acc, file) => acc + (file.size || 0), defSizeEstimate)
  const totalBytes = uniqueDestinations.size * bytesPerDest
  let completedBytes = 0

  const updateProgress = (bytes) => {
    completedBytes += bytes
    const percent = Math.min(Math.round((completedBytes / totalBytes) * 100), 100)
    progressBar.style.width = percent + '%'
    progressBar.textContent = percent + '%'
  }

  const totalDests = uniqueDestinations.size
  // Tracker: filename -> count of successful transfers
  const fileProgress = {}

  const getStatusIcon = (file) => modal.querySelector(`.file-status[data-filename="${CSS.escape(file.name)}"]`)

  // Set all files to a loading spinner initially
  filesToCopy.forEach(file => {
    fileProgress[file.name] = { success: 0, error: 0 }
    const statusIcon = getStatusIcon(file)
    if (statusIcon) {
      statusIcon.innerHTML = '<span class="spinner-border spinner-border-sm text-primary" role="status"></span>'
    }
  })

  // Initiate file transfers in parallel
  const transferPromises = Array.from(uniqueDestinations.values()).map(async (dest) => {
    const destComp = dest.component
    const destUrl = destComp.getHelperURL()
    const relatedCheckboxes = dest.elements

    if (!destUrl) {
      updateProgress(bytesPerDest) // Move the progress bar anyway
      return { success: false }
    }

    try {
      // Transfer Definition

      // Create a unique UUID
      const thisDef = structuredClone(definition)
      thisDef.uuid = exUtilities.uuid()

      await requestCopy(destComp, '/definitions/write', { definition: thisDef })
      updateProgress(defSizeEstimate)

      // Copy the definition's own thumbnail under the copy's UUID. It only affects how the definition
      // appears in lists, so a failure doesn't fail the copy.
      if (thumbnail !== '') {
        const extension = thumbnail.includes('.') ? thumbnail.slice(thumbnail.lastIndexOf('.')) : ''
        try {
          await requestCopy(destComp, '/files/retrieve', {
            file_url: `${sourceComponent.getHelperURL()}/thumbnails/definitions/${thumbnail}`,
            path_list: ['thumbnails', 'definitions', thisDef.uuid + extension]
          })
        } catch (err) {
          console.warn(`Could not copy the definition thumbnail to ${destComp.id}:`, err)
        }
      }

      // Transfer Supporting Files concurrently
      const filePromises = filesToCopy.map(async (file) => {
        try {
          await requestCopy(destComp, '/files/retrieve', {
            file_url: `${sourceComponent.getHelperURL()}/content/${encodeURIComponent(file.name)}`,
            path_list: ['content', file.name]
          })
          fileProgress[file.name].success++
        } catch (err) {
          fileProgress[file.name].error++
          throw err
        } finally {
          updateProgress(file.size)
          // Check if this file is finished across all components
          const statusIcon = getStatusIcon(file)
          if (statusIcon) {
            const prog = fileProgress[file.name]
            if (prog.success + prog.error === totalDests) {
              statusIcon.textContent = prog.error > 0 ? '⚠️' : '✅'
            }
          }
        }
      })

      // Wait for every file, even if one fails
      const failedFile = (await Promise.allSettled(filePromises)).find((result) => result.status === 'rejected')
      if (failedFile) throw failedFile.reason

      // Success: Show badges for ALL instances of this component in the list
      relatedCheckboxes.forEach(cb => {
        const successBadge = cb.parentElement.querySelector('.copy-success')
        if (successBadge) successBadge.style.display = 'inline'
      })

      return { success: true }
    } catch (e) {
      console.error(`Copy failed for ${destComp.id}:`, e)
      // Failure: Show badges for ALL instances
      relatedCheckboxes.forEach(cb => {
        const failBadge = cb.parentElement.querySelector('.copy-fail')
        if (failBadge) failBadge.style.display = 'inline'
      })
      return { success: false }
    }
  })

  const results = await Promise.all(transferPromises)
  const success = results.every((result) => result.success)

  // Files that were never sent to one of the destinations are still waiting
  for (const file of filesToCopy) {
    const statusIcon = getStatusIcon(file)
    if (statusIcon) statusIcon.textContent = fileProgress[file.name].success === totalDests ? '✅' : '⚠️'
  }

  progressBar.classList.remove('progress-bar-animated', 'progress-bar-striped')
  progressBar.classList.add(success ? 'bg-success' : 'bg-danger')
  progressBar.style.width = '100%'
  progressBar.textContent = success ? 'Complete' : 'Finished with errors'
  submitButton.style.display = 'none'
}
