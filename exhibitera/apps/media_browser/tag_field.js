/* global bootstrap */

// A text field that holds several values, each shown as a tag, and suggests values from a list

export function createTagField ({ values, suggestions, name, onChange, onFinish }) {
  // Return the element for a field that starts with the given values. When they change, `onChange` gets the new list.
  // `onFinish` is called after that, once the user has left the field.

  const tags = [...values]
  let saved = JSON.stringify(tags)
  let finished = true
  let position = null // Where the next tag goes, if that isn't the end

  const field = document.createElement('div')
  field.classList = 'form-control tag-field'

  const input = document.createElement('input')
  input.type = 'text'
  input.dir = 'auto'
  input.autocomplete = 'off' // Otherwise, the browser's own suggestions can cover the menu
  input.setAttribute('aria-label', name)
  field.appendChild(input)

  const save = () => {
    const current = JSON.stringify(tags)
    if (current === saved) return
    saved = current
    onChange([...tags])
    finished = false
    if (document.activeElement !== input) finish()
  }

  const finish = () => {
    if (finished) return
    finished = true
    onFinish()
  }

  const render = () => {
    // The text field stays in place, since moving it would take away its focus
    field.querySelectorAll('.tag').forEach((el) => el.remove())
    const split = position ?? tags.length
    input.before(...tags.slice(0, split).map((tag, i) => createTag(tag, i)))
    field.append(...tags.slice(split).map((tag, i) => createTag(tag, split + i)))
    input.placeholder = tags.length === 0 ? 'Add a value' : 'Add another'
  }

  const commit = (text) => {
    // Turn the text into a tag, unless it's empty or there already is one
    const value = text.trim()
    input.value = ''
    if (value !== '' && !tags.includes(value)) tags.splice(position ?? tags.length, 0, value)
    position = null
    render()
    save()
  }

  const createTag = (value, index) => {
    const tag = document.createElement('span')
    tag.classList = 'tag badge text-bg-secondary'

    const text = document.createElement('button')
    text.type = 'button'
    text.tabIndex = -1
    text.dir = 'auto'
    text.title = 'Edit'
    text.textContent = value
    text.addEventListener('click', () => {
      // Turn the tag back into text. First, keep anything that was being typed, which can move this tag.
      commit(input.value)
      position = tags.indexOf(value)
      tags.splice(position, 1)
      render()
      input.focus()
      input.value = value
      closeSuggestions()
    })
    tag.appendChild(text)

    const remove = document.createElement('button')
    remove.type = 'button'
    remove.tabIndex = -1
    remove.textContent = '✕'
    remove.setAttribute('aria-label', `Remove ${value}`)
    remove.addEventListener('click', () => removeTag(index))
    tag.appendChild(remove)

    return tag
  }

  const removeTag = (index) => {
    closeSuggestions()
    tags.splice(index, 1)
    if (position !== null && index < position) position -= 1
    render()
    // While a tag is being edited, it isn't in the list. Saving waits for that to finish.
    if (position === null) save()
  }

  // Keep the text field focused when something else in the field is pressed
  field.addEventListener('mousedown', (event) => {
    if (event.target !== input) event.preventDefault()
  })
  field.addEventListener('click', (event) => {
    if (event.target === field) input.focus()
  })

  const closeSuggestions = addSuggestions({
    input,
    field,
    getValues: () => suggestions.filter((value) => !tags.includes(value)),
    isEmpty: () => tags.length === 0 && input.value === '',
    choose: commit
  })

  input.addEventListener('keydown', (event) => {
    if (event.defaultPrevented || event.isComposing) return

    if (event.key === 'Enter') {
      event.preventDefault()
      commit(input.value)
    } else if (event.key === 'Backspace' && input.value === '' && !event.repeat) {
      const index = (position ?? tags.length) - 1
      if (index >= 0) removeTag(index)
    }
  })
  // Saving with the keyboard sends this, to include text that is still being typed
  input.addEventListener('change', () => commit(input.value))
  input.addEventListener('blur', () => {
    // When the whole window loses focus, the user might come back to finish typing
    if (document.activeElement === input) return
    commit(input.value)
    finish()
  })

  render()
  return field
}

function addSuggestions ({ input, field, getValues, isEmpty, choose }) {
  // Show a menu with the values from getValues() under the field. Typing narrows them down.
  // Returns a function that closes the menu.
  // The browser's own version of this (datalist) differs between browsers, and may not show until something is typed.

  const menu = document.createElement('div')
  menu.classList = 'dropdown-menu overflow-y-auto'
  menu.style.maxHeight = '15rem'
  input.after(menu)
  const dropdown = new bootstrap.Dropdown(input, {
    reference: field,
    popperConfig: (config) => ({
      ...config,
      strategy: 'fixed', // Otherwise, the scrolling pane cuts off the menu
      // Always place the menu by its top edge. Safari on iPad is wrong about the bottom of the screen when the
      // keyboard is open, so a menu that opens upward would cover the field.
      modifiers: [...config.modifiers, { name: 'computeStyles', options: { adaptive: false } }]
    })
  })

  const select = (value) => {
    dropdown.hide()
    choose(value)
  }

  const show = (matches) => {
    menu.replaceChildren(...matches.map((value) => {
      const button = document.createElement('button')
      button.type = 'button'
      button.tabIndex = -1
      button.classList = 'dropdown-item text-wrap'
      button.textContent = value
      button.addEventListener('click', () => select(value))
      return button
    }))
    if (matches.length === 0) {
      dropdown.hide()
      return
    }
    menu.style.width = `${field.offsetWidth}px`
    dropdown.show()
    dropdown.update()
  }

  // Whether Tab chooses the first option. It shouldn't change a field that is only passed on the way to another one,
  // add to values that were already there, or fill in a field that was just emptied.
  let tabFills = false
  const reposition = () => dropdown.update()
  input.addEventListener('focus', () => {
    tabFills = false
    // On a tablet, the keyboard opens after the menu and can cover it
    window.visualViewport?.addEventListener('resize', reposition)
    show(getValues())
  })
  input.addEventListener('click', () => {
    tabFills = isEmpty()
    show(getValues()) // This also opens it again after choosing a value
  })
  input.addEventListener('blur', () => {
    window.visualViewport?.removeEventListener('resize', reposition)
    dropdown.hide()
  })
  input.addEventListener('input', () => {
    const text = input.value.trim()
    const values = getValues()
    tabFills = text !== '' && !values.includes(text)
    show(values.filter((value) => value.toLowerCase().includes(text.toLowerCase()) && value !== text))
  })
  input.addEventListener('keydown', (event) => {
    if (!menu.classList.contains('show') || event.isComposing) return

    const options = Array.from(menu.children)
    const current = options.findIndex((option) => option.classList.contains('active'))
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault()
      const step = event.key === 'ArrowDown' ? 1 : -1
      const next = current === -1 && step === -1 ? options.length - 1 : (current + step + options.length) % options.length
      options[current]?.classList.remove('active')
      options[next].classList.add('active')
      options[next].scrollIntoView({ block: 'nearest' })
    } else if (event.key === 'Enter') {
      if (current === -1) {
        dropdown.hide() // Keep the text as it is
      } else {
        event.preventDefault()
        select(options[current].textContent)
      }
    } else if (event.key === 'Tab' && !event.shiftKey && (current !== -1 || tabFills)) {
      select(options[Math.max(current, 0)].textContent) // The browser then moves on to the next field
    } else if (event.key === 'Escape') {
      dropdown.hide()
    }
  })

  return () => dropdown.hide()
}
