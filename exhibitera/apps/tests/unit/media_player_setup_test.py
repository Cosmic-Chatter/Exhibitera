"""Test the subtitles window on Media Player's setup page."""

# Standard modules
import json

# Exhibitera modules
from exhibitera.common.tests import page_scripts

pytestmark = page_scripts.needs_jsdom

DEFINITION = {
    "uuid": "def-A", "name": "Videos", "app": "media_player",
    "content": {"v1": {"uuid": "v1", "type": "file", "filename": "dig.mp4", "duration": 30},
                "v2": {"uuid": "v2", "type": "file", "filename": "lab.mp4", "duration": 30,
                       "subtitles": {"filename": "lab.vtt"}}},
    "content_order": ["v1", "v2"], "style": {}, "watermark": {}
}


def run_setup(script: str) -> dict:
    """Open the definition on the setup page and run script, which can open an item's subtitles window and save it."""

    return page_scripts.run(f"""
        const definition = {json.dumps(DEFINITION)}
        globalThis.server = (method, url) => {{
          const path = new URL(url).pathname
          if (path === '/internal/system/configuration') return {{ body: {{ app: {{}}, system: {{ standalone: true }} }} }}
          if (path.startsWith('/internal/definitions/app/')) {{
            return {{ body: {{ success: true, definitions: {{ 'def-A': definition }} }} }}
          }}
          if (path === '/internal/files/availableContent') return {{ body: {{ success: true, content: [] }} }}
          return {{ body: {{ version: {{}}, success: true }} }}
        }}
        console.log = () => {{}}
        console.warn = () => {{}}
        const window = await browser.openPage('apps', 'media_player/setup.html', {{ search: '?definition=def-A' }})
        await browser.wait(1500)
        const byID = (id) => window.document.getElementById(id)
        const button = (uuid) => byID('subttileButton_' + uuid)
        const open = (uuid) => {{
          button(uuid).click()
          return byID('configureSubtitlesModalSelectButton').textContent
        }}
        const choose = (filename) => {{ byID('configureSubtitlesModal').dataset.filename = filename }}
        const save = () => byID('configureSubtitlesModalSubmitButton').click()
        const extra = {{}}
        {script}
        report({{ errors: browser.errors, ...extra }})
    """, browser="page")


def test_subtitles_are_not_carried_over_to_another_video():
    result = run_setup("""
        open('v2')
        choose('new.vtt')
        save()
        extra.opened = open('v1')
        save()
        extra.saved = [open('v1'), open('v2')]
        extra.buttons = [button('v1').innerHTML, button('v2').innerHTML]
    """)

    assert result == {"errors": [], "opened": "Select subtitles file", "saved": ["Select subtitles file", "new.vtt"],
                      "buttons": ["Add subtitles", "Configure subtitles"]}


def test_saving_without_a_change_keeps_the_subtitles():
    result = run_setup("open('v2'); save(); extra.saved = open('v2')")

    assert result == {"errors": [], "saved": "lab.vtt"}


def test_adding_and_removing_subtitles_updates_the_button():
    result = run_setup("""
        open('v1')
        choose('dig.vtt')
        save()
        extra.added = [button('v1').innerHTML, open('v1')]
        byID('configureSubtitlesModalDeleteButton').click()
        extra.removed = [button('v1').innerHTML, open('v1')]
    """)

    assert result == {"errors": [], "added": ["Configure subtitles", "dig.vtt"],
                      "removed": ["Add subtitles", "Select subtitles file"]}
