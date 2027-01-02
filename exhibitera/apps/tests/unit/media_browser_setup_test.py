"""Test the item options on Media Browser's setup page, and how the lightbox uses subtitles."""

# Standard modules
import json

# Third-party modules
import pytest

# Exhibitera modules
from exhibitera.common.tests import page_scripts

pytestmark = page_scripts.needs_jsdom

DEFINITION = {
    "uuid": "def-A", "name": "Images", "app": "media_browser", "language_order": ["en"],
    "languages": {"en": {"code": "en", "display_name": "English", "content": {}}},
    # Definitions made before 6.2 don't have use_original_image or subtitles
    "content": {"i1": {"uuid": "i1", "filename": "fossil.jpg", "filter_data": {}},
                "i2": {"uuid": "i2", "filename": "shell.jpg", "filter_data": {}, "use_original_image": True},
                "v1": {"uuid": "v1", "filename": "dig.mp4", "filter_data": {}},
                "v2": {"uuid": "v2", "filename": "lab.mp4", "filter_data": {}, "subtitles": {"filename": "lab.vtt"}}},
    "content_order": ["i1", "i2", "v1", "v2"], "style": {}
}


def run_setup(script: str, **changes) -> dict:
    """Open the definition on the setup page and run script, which can use select(uuid) to choose an item.

    changes are made to the definition first.
    """

    return page_scripts.run(f"""
        const definition = {json.dumps(DEFINITION | changes)}
        globalThis.server = (method, url) => {{
          const path = new URL(url).pathname
          if (path === '/internal/system/configuration') return {{ body: {{ app: {{}}, system: {{ standalone: true }} }} }}
          if (path.startsWith('/internal/definitions/app/')) {{
            return {{ body: {{ success: true, definitions: {{ 'def-A': definition }} }} }}
          }}
          if (path === '/internal/files/availableContent') {{
            return {{ body: {{ success: true, content: ['fossil.jpg', 'shell.jpg', 'dig.mp4', 'lab.mp4'] }} }}
          }}
          return {{ body: {{ version: {{}}, success: true }} }}
        }}
        console.log = () => {{}}
        console.warn = () => {{}}
        const window = await browser.openPage('apps', 'media_browser/setup.html', {{ search: '?definition=def-A' }})
        await browser.wait(1500)
        window.HTMLElement.prototype.scrollIntoView = () => {{}}
        const byID = (id) => window.document.getElementById(id)
        const select = (uuid) => byID('itemButton_' + uuid).click()
        const extra = {{}}
        {script}
        report({{ errors: browser.errors, ...extra }})
    """, browser="page")


def test_use_original_image_is_set_for_each_item():
    result = run_setup("""
        const checkbox = byID('editItemUseOriginalCheckbox')
        const check = (uuid) => { select(uuid); return checkbox.checked }
        const set = (uuid, value) => {
          select(uuid)
          checkbox.checked = value
          checkbox.dispatchEvent(new window.Event('change'))
        }
        extra.before = [check('i1'), check('i2')]
        set('i1', true)
        set('i2', false)
        extra.after = [check('i1'), check('i2')]
    """)

    assert result == {"errors": [], "before": [False, True], "after": [True, False]}


@pytest.mark.parametrize("has_thumbnail", [True, False])
def test_an_item_can_be_a_3d_model(has_thumbnail):
    # Its preview is an icon, unless it has a thumbnail. jsdom can't draw the model to make one.
    content = DEFINITION["content"] | {"i1": {"uuid": "i1", "filename": "skull.ply", "filter_data": {}}}
    result = run_setup("""
        const respond = globalThis.server
        globalThis.server = (method, url) => url.endsWith('/hasThumbnail')
          ? { body: { success: true, has_thumbnail: %s } }
          : respond(method, url)
        window.HTMLCanvasElement.prototype.getContext = () => null
        console.error = () => {}
        const image = byID('editItemPreviewImage')
        select('i1')
        extra.first = new URL(image.src).pathname
        await browser.wait(400)
        extra.preview = new URL(image.src).pathname
        extra.shown = image.style.display
        extra.subtitles = byID('editItemSubtitlesButton').style.display
        // The model's preview shouldn't replace the one of the next item
        select('i1')
        select('i2')
        await browser.wait(100)
        extra.next = new URL(image.src).pathname
    """ % json.dumps(has_thumbnail), content=content)
    assert result["first"].startswith("/_static/icons/model_")
    assert result["preview"] == ("/internal/files/skull.ply/thumbnail" if has_thumbnail else result["first"])
    assert result["next"] == "/internal/files/shell.jpg/thumbnail"
    assert (result["errors"], result["shown"], result["subtitles"]) == ([], "block", "none")


def test_only_images_can_use_the_original():
    content = DEFINITION["content"] | {"m1": {"uuid": "m1", "filename": "skull.glb", "filter_data": {}},
                                       "a1": {"uuid": "a1", "filename": "song.mp3", "filter_data": {}},
                                       "e1": {"uuid": "e1", "filename": "", "filter_data": {}}}
    result = run_setup("""
        window.HTMLCanvasElement.prototype.getContext = () => null
        console.error = () => {}
        extra.shown = ['i1', 'v1', 'm1', 'a1', 'e1', 'i2'].filter((uuid) => {
          select(uuid)
          return !byID('editItemUseOriginalOption').classList.contains('d-none')
        })
    """, content=content, content_order=list(content))
    assert result == {"errors": [], "shown": ["i1", "i2"]}


SUBTITLES = """
    const button = byID('editItemSubtitlesButton')
    const modal = byID('configureSubtitlesModal')
    const label = (uuid) => { select(uuid); return button.style.display === 'none' ? null : button.innerText }
    const file = () => byID('configureSubtitlesModalSelectButton').innerText
    const open = (uuid) => { select(uuid); button.click(); return file() }
    const save = () => byID('configureSubtitlesModalSubmitButton').click()
"""


def test_only_videos_have_a_subtitles_button():
    result = run_setup(SUBTITLES + "extra.labels = ['i1', 'v1', 'v2'].map(label)")

    assert result == {"errors": [], "labels": [None, "Add subtitles", "Configure subtitles"]}


def test_adding_and_removing_subtitles():
    result = run_setup(SUBTITLES + """
        open('v1')
        modal.dataset.filename = 'dig.vtt' // Chosen from the list of files
        save()
        extra.added = [button.innerText, open('v1')]
        open('v2')
        byID('configureSubtitlesModalDeleteButton').click()
        extra.removed = [button.innerText, open('v2')]
    """)

    assert result == {"errors": [], "added": ["Configure subtitles", "dig.vtt"],
                      "removed": ["Add subtitles", "Select subtitles file"]}


def test_subtitles_are_not_carried_over_to_another_video():
    result = run_setup(SUBTITLES + """
        open('v2')
        save()
        extra.opened = open('v1')
        save()
        extra.saved = [label('v1'), label('v2')]
    """)

    assert result == {"errors": [], "opened": "Select subtitles file",
                      "saved": ["Add subtitles", "Configure subtitles"]}


def test_missing_subtitles_are_reported():
    result = run_setup("""
        byID('checkContentButton').click()
        await browser.wait(100)
        extra.missing = [...window.document.querySelectorAll('#missingContentList li')].map((li) => li.textContent)
    """)

    assert result == {"errors": [], "missing": ["lab.vtt"]}


@pytest.mark.parametrize("attractor, missing", [("gone.jpg", ["gone.jpg", "lab.vtt"]), ("fossil.jpg", ["lab.vtt"]),
                                                ("", ["lab.vtt"])])
def test_a_missing_attractor_is_reported(attractor, missing):
    result = run_setup("""
        byID('checkContentButton').click()
        await browser.wait(100)
        extra.missing = [...window.document.querySelectorAll('#missingContentList li')].map((li) => li.textContent)
    """, attractor=attractor)

    assert result == {"errors": [], "missing": missing}


def run_app(style: dict, script: str) -> dict:
    """Open the definition's videos in the app with the given style and run script."""

    configuration = {"app": {"definition": "test"}, "system": {"standalone": True, "remote_display": True}}
    definition = {**DEFINITION, "content_order": ["v1", "v2"], "behavior": {}, "attractor": "",
                  "style": {"background": {"mode": "color", "color": "#fff"}, "color": {}, "font": {}, "layout": {},
                            "text_size": {}, **style}}
    definition["content"] = {uuid: {"custom_thumbnail": "", **item} for uuid, item in definition["content"].items()}
    return page_scripts.run(f"""
        globalThis.server = (method, url) => {{
          const {{ pathname }} = new URL(url)
          if (pathname === '/internal/system/configuration') return {{ body: {json.dumps(configuration)} }}
          if (pathname.startsWith('/internal/definitions/')) {{
            return {{ body: {{ success: true, definition: {json.dumps(definition)} }} }}
          }}
          return {{ body: {{ success: true }} }}
        }}
        console.log = () => {{}}
        const window = await browser.openPage('apps', 'media_browser/index.html')
        for (const name of ['load', 'play', 'pause']) window.HTMLMediaElement.prototype[name] = () => {{}}
        // jsdom doesn't have text tracks
        Object.defineProperty(window.HTMLTrackElement.prototype, 'track', {{
          get () {{ this.fakeTrack ??= {{ mode: 'disabled' }}; return this.fakeTrack }}
        }})
        for (let i = 0; i < 40 && window.document.querySelectorAll('.cardCol').length < 2; i++) await browser.wait(50)
        const extra = {{}}
        {script}
        report({{ errors: browser.errors, ...extra }})
    """, browser="page")


def test_the_lightbox_shows_the_subtitles_of_the_video_that_is_open():
    result = run_app({}, """
        const open = async (index) => {
          window.document.querySelectorAll('.cardCol')[index].querySelector('img').click()
          await browser.wait(20)
          return [...window.document.querySelectorAll('#mediaLightboxVideo track')]
            .map((el) => [new URL(el.src).pathname, el.track.mode])
        }
        extra.opened = [await open(0), await open(1), await open(1), await open(0)]
    """)

    subtitles = [["/content/lab.vtt", "showing"]]
    assert result == {"errors": [], "opened": [[], subtitles, subtitles, []]}


@pytest.mark.parametrize("style, expected", [
    # Definitions made before 6.2
    ({}, ["#f5f5f0", "var(--font-stack-sans)", '"wght" 500', "0"]),
    ({"color": {"subtitleColor": "#ffcc00"}, "text_size": {"subtitle": 1.5},
      "font": {"subtitle": {"path": "/_fonts/Noto/NotoSerif-VariableFont_wdth,wght.ttf", "axes": {"wght": 700}}}},
     ["#ffcc00", "var(--font-stack-serif)", '"wght" 700', "1.5"])])
def test_the_app_uses_the_subtitle_style(style, expected):
    result = run_app(style, """
        const root = window.document.documentElement
        extra.style = ['--subtitleColor', '--subtitle-font', '--subtitle-font-axes', '--subtitle-font-adjust']
          .map((name) => root.style.getPropertyValue(name))
    """)

    assert result == {"errors": [], "style": expected}


def test_subtitle_style_starts_at_the_defaults():
    # The definition was made before there were subtitles
    result = run_setup("""
        extra.color = byID('colorPicker_subtitleColor').value
        extra.size = byID('subtitleTextSizeSlider').value
        extra.fonts = window.document.querySelectorAll('[data-constAFP-path="style>font>subtitle"] .AFP-dropdown-toggle').length
    """)

    assert result == {"errors": [], "color": "#f5f5f0", "size": "0", "fonts": 1}


@pytest.mark.parametrize("orientation, items, layout", [
    ("horizontal", 2, {"image_height": 70, "num_columns": 2, "title_height": 40}),
    ("horizontal", 6, {"image_height": 75, "num_columns": 3, "title_height": 100}),
    ("horizontal", 8, {"image_height": 65, "num_columns": 4, "title_height": 65}),
    ("vertical", 2, {"image_height": 80, "num_columns": 1, "title_height": 70}),
    ("vertical", 6, {"image_height": 65, "num_columns": 2, "title_height": 70}),
    ("vertical", 8, {"image_height": 70, "num_columns": 2, "title_height": 85})])
def test_the_wizard_sets_the_layout(orientation, items, layout):
    result = run_setup(f"""
        // Keep what the wizard saves, and give it back when the page asks for the definitions
        let saved
        const respond = globalThis.server
        globalThis.server = (method, url, body) => {{
          const sent = typeof body === 'string' ? JSON.parse(body) : body
          if (sent?.definition && !sent.definition.uuid.startsWith('__preview')) saved = sent.definition
          const path = new URL(url).pathname
          if (saved && path.startsWith('/internal/definitions/app/')) {{
            return {{ body: {{ success: true, definitions: {{ [saved.uuid]: saved }} }} }}
          }}
          return respond(method, url, body)
        }}
        byID('wizardDefinitionNameInput').value = 'New'
        byID('wizardMediaImportOptionsSingle').checked = true
        byID('wizardOrientationSelect').value = '{orientation}'
        byID('wizardDensitySelect').value = '{items}'
        window.document.querySelector('.wizard-forward[data-current-page="ColorMode"]').click()
        await browser.wait(500)
        extra.layout = saved?.style?.layout
        extra.slider = byID('imageHeightSlider').querySelector('input').value
    """)

    shared = {"corner_radius": 10, "items_per_page": items, "thumbnail_shape": "square"}
    assert result == {"errors": [], "layout": layout | shared, "slider": str(layout["image_height"])}


@pytest.mark.parametrize("layout, expected", [
    ({}, ["6", "3"]), ({"items_per_page": 8, "num_columns": 4}, ["8", "4"])])
def test_the_setup_page_shows_the_layout_that_the_app_uses(layout, expected):
    setup = run_setup("extra.shown = [byID('itemsPerPageInput').value, byID('numColsSelect').value]",
                      style={"layout": layout})
    assert setup == {"errors": [], "shown": expected}

    # The app fits this many rows on the screen
    app = run_app({"layout": layout}, """
        const row = window.document.getElementById('resultsRow')
        extra.columns = row.className.match(/row-cols-(\\d)/)[1]
        extra.rows = Math.round(0.975 * window.innerHeight / parseFloat(row.style.getPropertyValue('--card-height')))
    """)
    assert app == {"errors": [], "columns": expected[1], "rows": int(expected[0]) // int(expected[1])}


@pytest.mark.parametrize("style, expected", [
    ({}, [True, "#f5f5f0", "#00000073"]),
    ({"color": {"lightboxButtonColor": "#ffcc00", "lightboxButtonBackgroundColor": "#123456"},
      "layout": {"lightbox_buttons": False}}, [False, "#ffcc00", "#123456"])])
def test_the_lightbox_button_options(style, expected):
    result = run_setup("""
        extra.shown = [byID('lightboxButtonsCheckbox').checked, byID('colorPicker_lightboxButtonColor').value,
                       byID('colorPicker_lightboxButtonBackgroundColor').value]
    """, style=style)
    assert result == {"errors": [], "shown": expected}


def run_filters(script: str, *values, used: tuple = ("Claude Monet", "Mary Cassatt", "Monet")) -> dict:
    """Open an item that has these values for a filter on the setup page, and run script.

    Other items have the values in used.
    """

    everything = [list(values) if len(values) > 1 else "".join(values), *used]
    return run_setup(f"""
        const input = () => window.document.querySelector('#editPaneContent .tag-field input')
        const tags = () => [...window.document.querySelectorAll('#editPaneContent .tag')]
        const names = () => tags().map((tag) => tag.children[0].textContent)
        const suggested = () => {{
          const menu = input().nextElementSibling
          return menu.classList.contains('show') ? [...menu.children].map((option) => option.textContent) : null
        }}
        const send = (type, values = {{}}) => {{
          input().dispatchEvent(Object.assign(new window.Event(type, {{ cancelable: true }}), values))
        }}
        const press = (key) => {{
          send('keydown', {{ key }})
          if (key === 'Tab') input().blur()
        }}
        const click = () => input().click()
        const type = (text) => {{ input().value = text; send('input'); return suggested() }}
        // Opening another item and coming back shows what was saved
        const reopen = () => {{ select('i1'); select('i0'); return names() }}
        select('i0')
        input().focus()
        {script}
        extra.saved ??= reopen()
    """, content={f"i{n}": {"uuid": f"i{n}", "filename": "fossil.jpg",
                            "filter_data": {"artist": {"uuid": "artist", "value": value}}}
                  for n, value in enumerate(everything)},
        content_order=[f"i{n}" for n in range(len(everything))],
        languages={"en": {"code": "en", "display_name": "English", "content": {}, "filter_order": ["artist"],
                          "filters": {"artist": {"uuid": "artist", "display_name": "Artist"}}}})


def test_values_of_other_items_are_suggested():
    result = run_filters("""
        extra.all = suggested()
        extra.typed = [type('C'), type('mon'), type('Kahlo')]
        type('')
        input().nextElementSibling.children[1].click()
        extra.chosen = [names(), suggested()]
        click()
        extra.rest = suggested() // Without the ones this item already has
        press('ArrowDown')
        press('ArrowDown')
        press('Enter')
    """, used=("van Gogh", " van Gogh ", ["Monet", "Cassatt"], "", 1889))
    assert result == {"errors": [], "all": ["1889", "Cassatt", "Monet", "van Gogh"],
                      "typed": [["Cassatt"], ["Monet"], None], "chosen": [["Cassatt"], None],
                      "rest": ["1889", "Monet", "van Gogh"], "saved": ["Cassatt", "Monet"]}


@pytest.mark.parametrize("values, script, expected", [
    ([], "", []),
    (["Degas"], "", ["Degas"]),
    (["Degas", "Kahlo"], "", ["Degas", "Kahlo"]),
    ([], "type('Degas'); press('Enter'); type(' Kahlo '); press('Enter')", ["Degas", "Kahlo"]),
    (["Degas"], "type('Kahlo'); input().blur()", ["Degas", "Kahlo"]),
    (["Degas"], "type('Kahlo'); send('change'); extra.saved = reopen()", ["Degas", "Kahlo"]),  # Ctrl+S sends this
    (["Degas"], "type('Degas'); press('Enter')", ["Degas"]),  # It already has this one
    ([], "type('Paris, France'); press('Enter')", ["Paris, France"]),
    (["Degas", "Kahlo"], "tags()[0].children[1].click()", ["Kahlo"]),
    (["Degas"], "tags()[0].children[1].click()", []),
    (["Degas", "Kahlo"], "press('Backspace')", ["Degas"]),
    (["Degas", "Kahlo"], "type('x'); press('Backspace')", ["Degas", "Kahlo", "x"]),
    # Edit a tag
    (["Degas", "Kahlo"], "tags()[0].children[0].click(); type('Edgar ' + input().value); press('Enter')",
     ["Edgar Degas", "Kahlo"]),
    (["Degas", "Kahlo"], "tags()[0].children[0].click()", ["Degas", "Kahlo"]),
    (["Degas", "Kahlo"], "tags()[0].children[0].click(); type('')", ["Kahlo"]),
    (["Degas", "Kahlo"], "type('Goya'); tags()[1].children[0].click(); tags()[0].children[1].click()",
     ["Kahlo", "Goya"])])
def test_an_item_can_have_several_values(values, script, expected):
    result = run_filters(script + "; input().blur()", *values)
    assert result == {"errors": [], "saved": expected}


def test_the_preview_waits_until_the_field_is_left():
    # Safari on iPad loses text that is typed while the preview loads
    result = run_filters("""
        const count = async () => {
          await browser.wait(50)
          return browser.requests.filter((request) => JSON.stringify(request).includes('/definitions/write')).length
        }
        const start = await count()
        type('Kahlo')
        press('Enter')
        extra.typing = await count() - start
        input().blur()
        extra.left = await count() - start
        tags()[0].children[1].click()
        extra.removed = await count() - start
        input().focus()
        input().blur()
        extra.unchanged = await count() - start
    """, "Degas")
    assert result == {"errors": [], "typing": 0, "left": 1, "removed": 2, "unchanged": 2, "saved": ["Kahlo"]}


@pytest.mark.parametrize("values, expected", [([], ""), (["A"], "A"), (["A", "B"], ["A", "B"])])
def test_only_several_values_are_saved_as_a_list(values, expected):
    # Exhibitera 6.1 can only read a single value
    result = page_scripts.run(f"""
        const {{ packFilterValues }} = await import({page_scripts.module_url("apps/media_browser/filter_values.js")})
        report(packFilterValues({json.dumps(values)}))
    """)
    assert result == expected


@pytest.mark.parametrize("values, script, expected", [
    ([], "click()", ["Claude Monet"]), ([], "type('m')", ["Claude Monet"]), ([], "type('mary')", ["Mary Cassatt"]),
    ([], "click(); press('ArrowDown'); press('ArrowDown')", ["Mary Cassatt"]),
    ([], "", []),  # Only passing the field
    (["Kahlo"], "click()", ["Kahlo"]),
    (["Kahlo"], "type('m')", ["Kahlo", "Claude Monet"]),
    ([], "type('m'); type('')", []),
    ([], "type('Monet')", ["Monet"]),  # Another item has this value, even though a longer one comes first
    ([], "type('m'); press('Enter')", ["m"]), ([], "type('m'); press('Escape')", ["m"]),
    (["Kahlo"], "type('m'); tags()[0].children[0].click()", ["Kahlo", "m"])])  # The list was for the other text
def test_tab_fills_in_the_first_suggestion(values, script, expected):
    result = run_filters(script + "; press('Tab')", *values)
    assert result == {"errors": [], "saved": expected}
