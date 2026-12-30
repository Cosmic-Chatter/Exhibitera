"""Verify the axis sliders that setup pages show for each font picker.

Variable fonts have adjustable axes, such as weight, and get a slider for each. Static fonts have none.
Opening a definition resets each picker to its default variable font and then sets the definition's font.
Both fonts are checked in the background, and the large default font used to finish last, so a static font
was shown with the default font's sliders.
"""

# Standard modules
import json

# Third-party modules
import pytest

# Exhibitera modules
from exhibitera.common.tests import page_scripts

pytestmark = page_scripts.needs_jsdom


def open_infostation_with_header_font(font_path: str) -> dict:
    """Open an InfoStation definition with the given header font and report the header picker."""

    definition = {"uuid": "def-A", "name": "Fonts", "app": "infostation", "language_order": ["en"],
                  "languages": {"en": {"code": "en", "display_name": "English", "english_name": "English",
                                       "tab_order": [], "tabs": {}}},
                  "style": {"font": {"header": {"path": font_path, "axes": {}}}}}

    return page_scripts.run(f"""
        const {{ readFileSync }} = await import('node:fs')
        const opentype = (await import({page_scripts.module_url("apps/js/opentype@1.3.1.js")})).default

        // A small static font, which has no axes
        const notdef = new opentype.Glyph({{ name: '.notdef', unicode: 0, advanceWidth: 650, path: new opentype.Path() }})
        const staticFont = new opentype.Font({{
          familyName: 'Static Test', styleName: 'Regular', unitsPerEm: 1000, ascender: 800, descender: -200, glyphs: [notdef]
        }}).toArrayBuffer()

        const definition = {json.dumps(definition)}
        globalThis.server = (method, url) => {{
          const path = decodeURIComponent(new URL(url).pathname)
          if (path === '/internal/system/configuration') return {{ body: {{ app: {{}}, system: {{ standalone: true }} }} }}
          if (path.startsWith('/internal/definitions/app/')) {{
            return {{ body: {{ success: true, definitions: {{ 'def-A': definition }} }} }}
          }}
          if (path === '/internal/files/availableContent') return {{ body: {{ success: true, content: ['Static.ttf'] }} }}
          if (path === '/content/Static.ttf') return {{ bytes: staticFont }}
          // The default fonts are large files, so in a browser they arrive after a small font
          if (path.startsWith('/_fonts/')) {{
            return {{ bytes: readFileSync({json.dumps(str(page_scripts.EXHIBITERA_DIR / "apps"))} + path), delay: 300 }}
          }}
          return {{ body: {{ version: {{}}, success: false }} }}
        }}
        console.log = () => {{}}
        console.warn = () => {{}}
        const window = await browser.openPage('apps', 'infostation/setup.html', {{ search: '?definition=def-A' }})
        await browser.wait(4000)
        const picker = window.document.querySelector('.AFP-select[data-path="style>font>header"]').closest('.advanced-font-picker')
        report({{
          errors: browser.errors,
          font: picker.querySelector('.AFP-btn-text').textContent,
          sliders: [...picker.querySelectorAll('.font-axis-slider')].map((s) => s.dataset.axis)
        }})
    """, browser="page")


def test_static_font_has_no_axis_sliders():
    result = open_infostation_with_header_font("/content/Static.ttf")

    assert result == {"errors": [], "font": "Static Test Regular", "sliders": []}


def test_variable_font_has_axis_sliders():
    result = open_infostation_with_header_font("/_fonts/Noto/NotoSerif-VariableFont_wdth,wght.ttf")

    assert result["errors"] == []
    assert sorted(result["sliders"]) == ["wdth", "wght"]


def test_font_buttons_use_the_themes_text_color():
    # The button showing each picker's font used white text, which can't be read on a light page
    result = page_scripts.run("""
        globalThis.server = (method, url) => {
          const path = decodeURIComponent(new URL(url).pathname)
          if (path === '/internal/system/configuration') return { body: { app: {}, system: { standalone: true } } }
          if (path === '/internal/files/availableContent') return { body: { success: true, content: [] } }
          return { body: { version: {}, success: false } }
        }
        console.log = () => {}
        console.warn = () => {}
        const window = await browser.openPage('apps', 'infostation/setup.html')
        await browser.wait(1000)
        const buttons = [...window.document.querySelectorAll('.AFP-dropdown-toggle')]
        const fixedColors = ['text-light', 'text-white', 'text-dark', 'text-black']
        report({
          buttons: buttons.length > 0,
          fixed: buttons.filter((b) => fixedColors.some((c) => b.classList.contains(c))).length,
          themed: buttons.every((b) => b.classList.contains('text-body'))
        })
    """, browser="page")

    assert result == {"buttons": True, "fixed": 0, "themed": True}


def test_font_previews_use_the_fonts_themselves():
    # The previews loaded each font under its display name without spaces, so Serif and Monospace became the CSS
    # keywords serif and monospace, and showed the browser's own fonts, which the weight and width sliders can't change
    result = page_scripts.run("""
        globalThis.server = (method, url) => {
          const path = decodeURIComponent(new URL(url).pathname)
          if (path === '/internal/system/configuration') return { body: { app: {}, system: { standalone: true } } }
          if (path === '/internal/files/availableContent') return { body: { success: true, content: [] } }
          return { body: { version: {}, success: false } }
        }
        console.log = () => {}
        console.warn = () => {}
        const window = await browser.openPage('apps', 'infostation/setup.html')
        await browser.wait(1000)
        const keywords = ['serif', 'sans-serif', 'monospace', 'cursive', 'fantasy', 'system-ui', 'math', 'emoji',
                          'ui-serif', 'ui-sans-serif', 'ui-monospace', 'ui-rounded', 'fangsong']
        const unquoted = (family) => family.replace(/^["']|["']$/g, '')
        const picker = window.document.querySelector('.advanced-font-picker')
        const previews = [...picker.querySelectorAll('.AFP-scroll-zone .dropdown-item')].map((item) => ({
          font: item.dataset.value.split('/').pop(),
          family: unquoted(item.querySelector('span:nth-child(2)').style.fontFamily)
        }))
        const selected = picker.querySelector('.dropdown-item.active')
        report({
          errors: browser.errors,
          keywords: previews.filter((p) => keywords.includes(p.family.toLowerCase())).map((p) => p.font),
          distinct: new Set(previews.map((p) => p.family)).size === previews.length,
          button: unquoted(picker.querySelector('.AFP-dropdown-toggle').style.fontFamily) ===
                  unquoted(selected.querySelector('span:nth-child(2)').style.fontFamily)
        })
    """, browser="page")

    assert result == {"errors": [], "keywords": [], "distinct": True, "button": True}


NOTO = "/_fonts/Noto/{}-VariableFont_wdth,wght.ttf"

# Every setup page with font pickers
SETUP_PAGES = sorted(str(page.relative_to(page_scripts.EXHIBITERA_DIR / "apps"))
                     for page in (page_scripts.EXHIBITERA_DIR / "apps").glob("**/setup.html")
                     if "advanced-font-picker" in page.read_text(encoding="utf-8"))


def run_setup_page(page: str, script: str, definition: dict | None = None) -> dict:
    """Open a setup page, with a definition if one is given, and run script. It can read the working definition from
    `setup.config`, and use fontPicker(path) to find a font picker."""

    return page_scripts.run(f"""
        const {{ readFileSync }} = await import('node:fs')
        const definition = {json.dumps(definition)}
        globalThis.server = (method, url) => {{
          const path = decodeURIComponent(new URL(url).pathname)
          if (path === '/internal/system/configuration') return {{ body: {{ app: {{}}, system: {{ standalone: true }} }} }}
          if (path === '/internal/files/availableContent') return {{ body: {{ success: true, content: [] }} }}
          if (path.startsWith('/internal/definitions/app/') && definition != null) {{
            return {{ body: {{ success: true, definitions: {{ [definition.uuid]: definition }} }} }}
          }}
          if (path.startsWith('/_fonts/')) {{
            return {{ bytes: readFileSync({json.dumps(str(page_scripts.EXHIBITERA_DIR / "apps"))} + path) }}
          }}
          return {{ body: {{ version: {{}}, success: false }} }}
        }}
        console.log = () => {{}}
        console.warn = () => {{}}
        const search = definition == null ? '' : '?definition=' + definition.uuid
        const window = await browser.openPage('apps', {json.dumps(page)}, {{ search }})
        await browser.wait(2500)
        const setup = await import({page_scripts.module_url("apps/js/exhibitera_setup_common.js")})
        const fontPicker = (path) => window.document.querySelector(`.AFP-select[data-path="${{path}}"]`)
          .closest('.advanced-font-picker')
        const sliders = (picker) => Object.fromEntries([...picker.querySelectorAll('.font-axis-slider')]
          .map((el) => [el.dataset.axis, parseFloat(el.getAttribute('value'))]))
        const extra = {{}}
        {script}
        report({{ errors: browser.errors, ...extra }})
    """, browser="page")


@pytest.mark.parametrize("page", SETUP_PAGES)
def test_new_definitions_save_the_default_font_axes(page):
    # Resetting the pickers for a new definition used to clear every font's weight and width
    result = run_setup_page(page, """
        const read = (path) => path.split('>').reduce((value, key) => value?.[key], setup.config.workingDefinition)
        extra.wrong = [...window.document.querySelectorAll('.AFP-select')].map((el) => {
          const expected = JSON.parse(el.dataset.defaultAxes.replace(/([a-z]+)(?=\\s*:)/g, '"$1"'))
          return { path: el.dataset.path, expected, saved: read(el.dataset.path)?.axes }
        }).filter(({ expected, saved }) => expected.wght !== saved?.wght || expected.wdth !== saved?.wdth)
        extra.pickers = window.document.querySelectorAll('.AFP-select').length > 0
    """)

    assert result == {"errors": [], "wrong": [], "pickers": True}


def test_choosing_a_built_in_font_saves_the_axes_its_sliders_show():
    result = run_setup_page("media_browser/setup.html", """
        const picker = fontPicker('style>font>Title')
        picker.querySelector('.dropdown-item[data-value*="NotoSerif-"]').click()
        await browser.wait(500)
        extra.saved = setup.config.workingDefinition.style.font.Title
        extra.sliders = sliders(picker)
    """)

    axes = {"wght": 700, "wdth": 100}
    assert result == {"errors": [], "saved": {"path": NOTO.format("NotoSerif"), "axes": axes}, "sliders": axes}


def test_opening_a_definition_keeps_a_font_saved_without_axes():
    # Adding the default axes would change how an existing exhibit looks
    font = {"path": NOTO.format("NotoSans"), "axes": {}}
    definition = {"uuid": "def-A", "name": "Fonts", "app": "media_browser", "language_order": [], "languages": {},
                  "content": {}, "content_order": [], "style": {"color": {}, "font": {"Title": font}, "layout": {},
                                                                "text_size": {}}}
    result = run_setup_page("media_browser/setup.html", """
        extra.saved = setup.config.workingDefinition.style.font
    """, definition)

    assert result == {"errors": [], "saved": {"Title": font}}
