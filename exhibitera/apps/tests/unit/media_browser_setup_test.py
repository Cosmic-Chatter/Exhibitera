"""Test the item options on Media Browser's setup page."""

# Standard modules
import json

# Exhibitera modules
from exhibitera.common.tests import page_scripts

pytestmark = page_scripts.needs_jsdom

DEFINITION = {
    "uuid": "def-A", "name": "Images", "app": "media_browser", "language_order": ["en"],
    "languages": {"en": {"code": "en", "display_name": "English", "content": {}}},
    # Definitions made before 6.2 don't have use_original_image
    "content": {"i1": {"uuid": "i1", "filename": "fossil.jpg", "filter_data": {}},
                "i2": {"uuid": "i2", "filename": "shell.jpg", "filter_data": {}, "use_original_image": True}},
    "content_order": ["i1", "i2"], "style": {}
}


def test_use_original_image_is_set_for_each_item():
    result = page_scripts.run(f"""
        const definition = {json.dumps(DEFINITION)}
        const previews = []
        globalThis.server = (method, url, body) => {{
          const path = new URL(url).pathname
          if (path === '/internal/system/configuration') return {{ body: {{ app: {{}}, system: {{ standalone: true }} }} }}
          if (path.startsWith('/internal/definitions/app/')) {{
            return {{ body: {{ success: true, definitions: {{ 'def-A': definition }} }} }}
          }}
          if (path === '/internal/files/availableContent') return {{ body: {{ success: true, content: [] }} }}
          if (body && String(body).includes('use_original_image')) previews.push(String(body))
          return {{ body: {{ version: {{}}, success: true }} }}
        }}
        console.log = () => {{}}
        console.warn = () => {{}}
        const window = await browser.openPage('apps', 'media_browser/setup.html', {{ search: '?definition=def-A' }})
        await browser.wait(1500)
        const document = window.document
        window.HTMLElement.prototype.scrollIntoView = () => {{}}
        const checkbox = document.getElementById('editItemUseOriginalCheckbox')
        const select = (uuid) => {{ document.getElementById('itemButton_' + uuid).click(); return checkbox.checked }}
        const before = [select('i1'), select('i2')]
        select('i1')
        checkbox.checked = true
        checkbox.dispatchEvent(new window.Event('change'))
        select('i2')
        checkbox.checked = false
        checkbox.dispatchEvent(new window.Event('change'))
        const after = [select('i1'), select('i2')]
        report({{ errors: browser.errors, before, after }})
    """, browser="page")

    assert result == {"errors": [], "before": [False, True], "after": [True, False]}
