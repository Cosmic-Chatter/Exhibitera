// The menu that guests use to filter the grid. Each filter is a group of options, and any number of them can be chosen.

import * as mbFilters from './filter_values.js'

export function populateFilterMenu (element, { filters, items, onChange }) {
  // Fill the element with the options for each of the filters, which come from the given items. Nothing is chosen yet.

  element.replaceChildren(...filters
    .map((details) => createFilterGroup(details, mbFilters.getUniqueFilterValues(items, details.uuid), onChange))
    .filter((group) => group !== null))
  element.scrollTop = 0
}

function createFilterGroup (details, values, onChange) {
  // Return the name of a filter with a button for each value, or null if there is nothing to choose

  if (values.length === 0) return null

  const group = document.createElement('div')
  group.classList = 'filter-group'
  group.dataset.uuid = details.uuid
  group.setAttribute('role', 'group')

  const label = document.createElement('div')
  label.classList = 'filter-label'
  label.id = 'filterLabel_' + details.uuid
  label.dir = 'auto'
  label.textContent = details.display_name
  group.setAttribute('aria-labelledby', label.id)
  group.appendChild(label)

  const options = document.createElement('div')
  options.classList = 'filter-entries'
  for (const value of values) {
    const button = document.createElement('button')
    button.type = 'button'
    button.classList = 'filter-entry'
    button.dir = 'auto'
    button.textContent = value
    button.dataset.value = value
    button.setAttribute('aria-pressed', 'false')
    button.addEventListener('click', () => {
      button.setAttribute('aria-pressed', String(!isChosen(button)))
      onChange()
    })
    options.appendChild(button)
  }
  group.appendChild(options)

  return group
}

function isChosen (button) {
  return button.getAttribute('aria-pressed') === 'true'
}

export function getChosenFilters (element) {
  // Return {uuid, values} for every filter with at least one chosen option

  return Array.from(element.querySelectorAll('.filter-group'))
    .map((group) => ({
      uuid: group.dataset.uuid,
      values: Array.from(group.querySelectorAll('.filter-entry')).filter(isChosen).map((button) => button.dataset.value)
    }))
    .filter((filter) => filter.values.length > 0)
}

export function clearFilterMenu (element) {
  // Go back to having nothing chosen

  element.querySelectorAll('.filter-entry').forEach((button) => button.setAttribute('aria-pressed', 'false'))
}
