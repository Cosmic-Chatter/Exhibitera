"""Test the pages, thumbnail shapes, and titles of Media Browser's grid.

jsdom doesn't lay out pages, so these tests check the values that the style sheet uses, not the final sizes.
"""

# Standard modules
import json
import re

# Third-party modules
import pytest

# Exhibitera modules
from exhibitera.common.tests import page_scripts

pytestmark = page_scripts.needs_jsdom


def run(script: str, items: int = 6, matching: int = 0, without_file: int = 0, layout: dict = None,
        loop: bool = True, lang: str = "en") -> dict:
    """Open the app with the given number of items, six to a page, and run script.

    The first items (as many as matching) have the filter value A and the rest have B. Items without a file are extra,
    and come last.
    """

    uuids = [f"i{number}" for number in range(items + without_file)]
    definition = {
        "uuid": "test", "app": "media_browser", "language_order": [lang],
        "languages": {lang: {"code": lang, "display_name": lang,
                             "content": {uuid: {"title": uuid} for uuid in uuids},
                             "filter_order": ["f"], "filters": {"f": {"uuid": "f", "display_name": "Artist"}}}},
        "content": {uuid: {"uuid": uuid, "filename": f"{uuid}.jpg" if number < items else "", "custom_thumbnail": "",
                           "filter_data": {"f": {"uuid": "f", "value": "A" if number < matching else "B"}}}
                    for number, uuid in enumerate(uuids)},
        "content_order": uuids,
        "style": {"background": {"mode": "color", "color": "#fff"}, "color": {}, "font": {}, "text_size": {},
                  "layout": {"items_per_page": 6, "num_columns": 3} | (layout or {})},
        "behavior": {"loop_results": loop}, "attractor": ""
    }
    configuration = {"app": {"definition": "test"}, "system": {"standalone": True, "remote_display": True}}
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
        const all = (selector) => [...window.document.querySelectorAll(selector)]
        for (let i = 0; i < 40 && all('.cardCol').length === 0; i++) await browser.wait(50)
        const shown = () => all('.resultCard').length
        const press = async (id, times) => {{
          const pages = []
          for (let i = 0; i < times; i++) {{
            window.document.getElementById(id).click()
            await browser.wait(350) // The grid fades out first
            pages.push(shown())
          }}
          return pages
        }}
        const row = window.document.getElementById('resultsRow')
        Object.defineProperty(row, 'clientWidth', {{ value: 1000 }})
        const pointer = (type, x, y, target = all('.resultImg')[0], values = {{}}) => {{
          const event = new window.Event(type, {{ bubbles: true, cancelable: true }})
          target.dispatchEvent(Object.assign(event, {{ pointerId: 1, isPrimary: true, button: 0 }}, values,
            {{ clientX: 500 + x, clientY: 300 + y }}))
        }}
        const swipe = async (x, y = 0, target = undefined, end = 'pointerup') => {{
          // Drag across the results. Returns the first item that is shown afterwards.
          pointer('pointerdown', 0, 0, target)
          for (const part of [0.2, 0.6, 1]) pointer('pointermove', x * part, y * part, target)
          pointer(end, x, y, target)
          await browser.wait(350)
          return firstTitle()
        }}
        const firstTitle = () => all('.cardTitle')[0].textContent.trim()
        const filter = async (value) => {{
          for (const option of all('.filter-group')[0].querySelectorAll('.filter-entry')) {{
            const isChosen = option.getAttribute('aria-pressed') === 'true'
            if (isChosen !== (option.textContent === value)) option.click()
          }}
          await browser.wait(350)
        }}
        const resize = (width, height) => {{
          window.innerWidth = width
          window.innerHeight = height
          window.dispatchEvent(new window.Event('resize'))
        }}
        const variable = (name, el = window.document.getElementById('resultsRow')) => {{
          return parseFloat(el.style.getPropertyValue(name))
        }}
        {script}
    """, browser="page")


@pytest.mark.parametrize("loop, expected", [(True, [2, 6, 2]), (False, [2, 2, 2])])
def test_only_pages_with_matching_items_are_shown(loop, expected):
    result = run("""
        await filter('A')
        const first = shown()
        const next = await press('nextPageButton', 3)
        report({ errors: browser.errors, first, next })
    """, items=20, matching=8, loop=loop)
    assert result == {"errors": [], "first": 6, "next": expected}


@pytest.mark.parametrize("loop, expected", [(True, [2, 6]), (False, [6, 6])])
def test_going_back_from_the_first_page_never_shows_a_blank_page(loop, expected):
    result = run("""
        await filter('A')
        report({ errors: browser.errors, previous: await press('previousPageButton', 2) })
    """, items=20, matching=8, loop=loop)
    assert result == {"errors": [], "previous": expected}


@pytest.mark.parametrize("loop, items, expected", [
    (True, 14, ["both", "both", "both", "both"]),  # The fourth is the first page again
    (False, 14, ["next", "both", "previous", "previous"]),
    (True, 6, ["none", "none", "none", "none"]), (False, 6, ["none", "none", "none", "none"])])
def test_only_arrows_that_lead_to_another_page_are_shown(loop, items, expected):
    result = run("""
        const arrows = () => {
          const [previous, next] = ['previousPageButton', 'nextPageButton']
            .map((id) => !window.document.getElementById(id).classList.contains('hidden'))
          return previous && next ? 'both' : previous ? 'previous' : next ? 'next' : 'none'
        }
        const seen = [arrows()]
        for (let i = 0; i < 3; i++) {
          await press('nextPageButton', 1)
          seen.push(arrows())
        }
        report({ errors: browser.errors, seen })
    """, items=items, loop=loop)
    assert result == {"errors": [], "seen": expected}


def test_arrows_are_updated_when_a_filter_changes_the_number_of_pages():
    result = run("""
        const shows = () => ['previousPageButton', 'nextPageButton']
          .map((id) => !window.document.getElementById(id).classList.contains('hidden'))
        await press('nextPageButton', 1)
        const before = shows()
        await filter('A') // Starts again from the first page
        const two = shows()
        await filter('')
        report({ errors: browser.errors, before, two, after: shows() })
    """, items=14, matching=8, loop=False)
    assert result == {"errors": [], "before": [True, True], "two": [False, True], "after": [False, True]}


def test_items_without_a_file_do_not_add_a_page():
    result = run("report({ errors: browser.errors, next: await press('nextPageButton', 2) })", items=12, without_file=1)
    assert result == {"errors": [], "next": [6, 6]}


def test_every_page_is_shown_without_a_filter():
    result = run("""
        const next = await press('nextPageButton', 3)
        await filter('A') // Fewer pages than the current one
        const filtered = shown()
        await filter('')
        report({ errors: browser.errors, next, filtered, unfiltered: shown() })
    """, items=20, matching=3)
    assert result == {"errors": [], "next": [6, 6, 2], "filtered": 3, "unfiltered": 6}


@pytest.mark.parametrize("shape, horizontal, vertical", [
    ("square", 1, 1), ("viewport", 2, 0.5), ("anti-viewport", 0.5, 2)
])
def test_thumbnail_shapes_follow_the_display(shape, horizontal, vertical):
    result = run("""
        resize(2000, 1000)
        const horizontal = variable('--thumbnail-shape')
        resize(1000, 2000)
        report({ errors: browser.errors, horizontal, vertical: variable('--thumbnail-shape') })
    """, layout={"thumbnail_shape": shape})
    assert result == {"errors": [], "horizontal": horizontal, "vertical": vertical}


@pytest.mark.parametrize("layout", [{}, {"thumbnail_shape": "original"}])
def test_original_thumbnails_keep_the_shape_of_their_image(layout):
    result = run("""
        const image = all('.resultImg')[0]
        const before = image.style.visibility
        Object.defineProperty(image, 'naturalWidth', { value: 300 })
        Object.defineProperty(image, 'naturalHeight', { value: 100 })
        image.dispatchEvent(new window.Event('load'))
        report({ errors: browser.errors, before, after: image.style.visibility,
                 shape: variable('--thumbnail-shape', image) })
    """, layout=layout)
    assert result == {"errors": [], "before": "hidden", "after": "", "shape": 3}


def test_cards_fit_the_screen_after_it_turns():
    result = run("""
        resize(2000, 1000)
        const horizontal = variable('--card-height')
        resize(1000, 2000)
        report({ errors: browser.errors, horizontal, vertical: variable('--card-height') })
    """)
    assert result == {"errors": [], "horizontal": 487.5, "vertical": 975}


@pytest.mark.parametrize("layout, space, height", [
    ({}, 0.3, 1), ({"image_height": 60}, 0.4, 1), ({"title_height": 40}, 0.3, 0.4),
    ({"image_height": 80, "title_height": 50}, 0.2, 0.5)
])
def test_titles_use_the_space_left_by_the_image(layout, space, height):
    result = run("""
        const title = all('.cardTitleContainer')[0]
        report({ errors: browser.errors, space: variable('--title-space', title),
                 height: variable('--title-height', title) })
    """, layout=layout)
    assert result == {"errors": [], "space": pytest.approx(space), "height": pytest.approx(height)}


def test_titles_are_fitted_again_when_their_font_loads():
    result = run("""
        await browser.wait(50) // Let the first page finish
        let fitted = 0
        window.textFit = globalThis.textFit = () => { fitted += 1 }
        let finishLoading
        const ready = new Promise((resolve) => { finishLoading = resolve })
        Object.defineProperty(window.document.fonts, 'ready', { configurable: true, value: ready })
        await press('nextPageButton', 1)
        await browser.wait(50)
        const before = fitted
        finishLoading()
        await browser.wait(10)
        report({ errors: browser.errors, before, after: fitted })
    """, items=12)
    assert result == {"errors": [], "before": 2, "after": 3}


def test_fitting_a_title_does_not_depend_on_the_last_fit():
    result = run("""
        await browser.wait(50) // Let the first page finish
        const title = all('.cardTitle')[0]
        const found = []
        window.textFit = globalThis.textFit = () => {
          found.push([title.style.whiteSpace, title.querySelector('.textFitted')?.style.fontSize ?? ''])
          title.innerHTML = '<span class="textFitted" style="font-size: 20px">Title</span>'
          title.style.whiteSpace = 'nowrap'
        }
        resize(2000, 1000)
        resize(1000, 2000)
        report({ errors: browser.errors, found })
    """)
    assert result == {"errors": [], "found": [["", ""], ["", ""]]}


def test_the_setup_page_shows_the_default_title_height():
    page = (page_scripts.EXHIBITERA_DIR / "apps" / "media_browser" / "setup.html").read_text(encoding="UTF-8")
    assert re.search(r'id="titleHeightSlider".*?data-start="(\d+)"', page).group(1) == "100"


@pytest.mark.parametrize("lang, expected", [("en", ["i6", "i12", "i6"]), ("ar-eg", ["i12", "i6", "i12"])])
def test_swiping_changes_the_page(lang, expected):
    result = run("""
        const seen = [await swipe(-300), await swipe(-300), await swipe(300)]
        report({ errors: browser.errors, seen, transform: row.style.transform, opacity: row.style.opacity })
    """, items=18, lang=lang)
    assert result == {"errors": [], "seen": expected, "transform": "", "opacity": "1"}


@pytest.mark.parametrize("loop, expected", [(True, "i12"), (False, "i0")])
def test_swiping_past_the_ends_follows_the_loop_setting(loop, expected):
    result = run("report({ errors: browser.errors, seen: await swipe(300), transform: row.style.transform })",
                 items=18, loop=loop)
    assert result == {"errors": [], "seen": expected, "transform": ""}


@pytest.mark.parametrize("swipe", [
    "swipe(-60)",  # Not far enough
    "swipe(-120, 300)",  # Mostly up or down
    "swipe(-300, 0, undefined, 'pointercancel')",
    "swipe(-300, 0, window.document.getElementById('filterOptions'))"])
def test_other_touches_do_not_change_the_page(swipe):
    result = run(f"report({{ errors: browser.errors, seen: await {swipe}, transform: row.style.transform }})",
                 items=18)
    assert result == {"errors": [], "seen": "i0", "transform": ""}


def test_a_second_finger_does_not_take_part_in_the_swipe():
    result = run("""
        const second = { pointerId: 2, isPrimary: false }
        pointer('pointerdown', 0, 0)
        pointer('pointerdown', 200, 0, undefined, second)
        pointer('pointermove', -300, 0, undefined, second)
        pointer('pointerup', -300, 0, undefined, second)
        pointer('pointerup', 0, 0)
        await browser.wait(350)
        report({ errors: browser.errors, seen: firstTitle(), transform: row.style.transform })
    """, items=18)
    assert result == {"errors": [], "seen": "i0", "transform": ""}


@pytest.mark.parametrize("distance, opens", [(0, True), (-60, False)])
def test_only_a_click_without_a_swipe_opens_an_item(distance, opens):
    # After the mouse is released, the browser reports a click even if it moved
    result = run(f"""
        pointer('pointerdown', 0, 0)
        pointer('pointermove', {distance}, 0)
        pointer('pointerup', {distance}, 0)
        all('.resultImg')[0].click()
        await browser.wait(50)
        const display = () => window.document.getElementById('mediaLightbox').style.display
        const swiped = display()
        all('.resultImg')[0].click()
        await browser.wait(50)
        report({{ errors: browser.errors, swiped, clicked: display() }})
    """, items=18)
    assert result == {"errors": [], "swiped": "flex" if opens else "", "clicked": "flex"}
