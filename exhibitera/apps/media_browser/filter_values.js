// Read and write the filter values of items, for both the app and the setup page

import * as exUtilities from '../../common/utilities.js'

export function getFilterValues (item, filterUUID) {
  // Return a list of the item's unique values for the given filter.
  // Definitions have a list for items with several values, and a string for those with one (or none).

  const value = item?.filter_data?.[filterUUID]?.value ?? ''
  const values = [value].flat().map((entry) => String(entry).trim())
  return Array.from(new Set(values)).filter((entry) => entry !== '')
}

export function getUniqueFilterValues (items, filterUUID) {
  // Return the values that the given items have for this filter, without duplicates and in alphabetical order

  const values = new Set(items.flatMap((item) => getFilterValues(item, filterUUID)))
  return exUtilities.sortAlphabetically(Array.from(values))
}

export function matchesFilters (item, filters) {
  // Return whether the item has at least one of the chosen values for every filter.
  // `filters` is a list of {uuid, values}.

  return filters.every(({ uuid, values }) => {
    const itemValues = getFilterValues(item, uuid)
    return values.some((value) => itemValues.includes(value))
  })
}

export function packFilterValues (values) {
  // Return the given list in the format used by the definition

  return values.length > 1 ? [...values] : values[0] ?? ''
}
