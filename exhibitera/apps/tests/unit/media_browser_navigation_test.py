"""Test closing Media Browser's lightbox and moving between its items, with the buttons and by swiping."""

# Standard modules
import json

# Third-party modules
import pytest

# Exhibitera modules
from exhibitera.common.tests import page_scripts

pytestmark = page_scripts.needs_jsdom


def run(script: str, items: int = 8, loop: bool = True, lang: str = "en", layout: dict = None) -> dict:
    """Open the app with the given number of items, three to a page, and run script.

    Odd items have the filter value A and even ones B. In script, open(index) opens an item on the current page, and
    swipe(x, y) drags a finger that far across it. Both return the title of the item that is then in the lightbox.
    """

    uuids = [f"i{number}" for number in range(items)]
    definition = {
        "uuid": "test", "app": "media_browser", "language_order": [lang],
        "languages": {lang: {"code": lang, "display_name": lang, "content": {uuid: {"title": uuid} for uuid in uuids},
                             "filter_order": ["f"], "filters": {"f": {"uuid": "f", "display_name": "Kind"}}}},
        # Videos, since jsdom doesn't load images
        "content": {uuid: {"uuid": uuid, "filename": f"{uuid}.mp4", "custom_thumbnail": "",
                           "filter_data": {"f": {"uuid": "f", "value": "A" if number % 2 else "B"}}}
                    for number, uuid in enumerate(uuids)},
        "content_order": uuids,
        "style": {"background": {"mode": "color", "color": "#fff"}, "color": {}, "font": {}, "text_size": {},
                  "layout": {"items_per_page": 3, "num_columns": 3} | (layout or {})},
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
        for (const name of ['load', 'play', 'pause']) window.HTMLMediaElement.prototype[name] = () => {{}}
        const byID = (id) => window.document.getElementById(id)
        const all = (selector) => [...window.document.querySelectorAll(selector)]
        for (let i = 0; i < 40 && all('.cardCol').length === 0; i++) await browser.wait(50)
        const container = byID('zoomContainer')
        for (const [name, value] of [['clientWidth', 1000], ['clientHeight', 600]]) {{
          Object.defineProperty(container, name, {{ value, configurable: true }})
        }}
        const shown = () => {{
          const lightbox = byID('mediaLightbox')
          return lightbox.style.opacity === '1' ? byID('mediaLightboxTitle').textContent.trim() : null
        }}
        const open = async (index) => {{
          all('.cardCol')[index].querySelector('img').click()
          await browser.wait(50)
          return shown()
        }}
        const press = async (name) => {{
          byID(name).click()
          await browser.wait(300)
          return shown()
        }}
        const buttons = () => ['previousItemButton', 'nextItemButton'].map((id) => !byID(id).classList.contains('hidden'))
        const touch = (type, ...fingers) => {{
          const event = new window.Event(type, {{ bubbles: true, cancelable: true }})
          event.touches = fingers.map(([clientX, clientY]) => ({{ clientX, clientY, target: container }}))
          container.dispatchEvent(event)
        }}
        const close = async () => {{
          container.click()
          await browser.wait(350) // It waits for a second tap
          return shown()
        }}
        const swipe = async (x, y = 0, end = 'touchend') => {{
          touch('touchstart', [500, 300])
          for (const part of [0, 0.2, 0.6, 1]) touch('touchmove', [500 + x * part, 300 + y * part])
          touch(end)
          await browser.wait(300)
          return shown()
        }}
        const grid = () => all('.cardTitle').map((el) => el.textContent.trim())
        const extra = {{}}
        {script}
        report({{ errors: browser.errors, ...extra }})
    """, browser="page")


def test_the_buttons_move_between_items():
    result = run("""
        extra.seen = [await open(1), await press('nextItemButton'), await press('previousItemButton'),
                      await press('previousItemButton'), await close()]
    """)
    assert result == {"errors": [], "seen": ["i1", "i2", "i1", "i0", None]}


@pytest.mark.parametrize("loop, seen, shown", [
    (True, ["i0", "i2", "i0"], [[True, True]] * 3),
    (False, ["i0", "i0", "i1"], [[False, True], [False, True], [True, True]])])
def test_the_ends_follow_the_loop_setting(loop, seen, shown):
    result = run("""
        extra.seen = [await open(0)]
        extra.shown = [buttons()]
        for (const name of ['previousItemButton', 'nextItemButton']) {
          extra.seen.push(await press(name))
          extra.shown.push(buttons())
        }
    """, items=3, loop=loop)
    assert result == {"errors": [], "seen": seen, "shown": shown}


def test_a_single_item_has_no_buttons():
    result = run("extra.seen = [await open(0), buttons(), await swipe(-400), await press('nextItemButton')]", items=1)
    assert result == {"errors": [], "seen": ["i0", [False, False], "i0", "i0"]}


def test_the_grid_follows_to_the_page_of_the_item():
    result = run("""
        await open(2)
        extra.seen = await press('nextItemButton')
        await close()
        await browser.wait(350)
        extra.grid = grid()
    """)
    assert result == {"errors": [], "seen": "i3", "grid": ["i3", "i4", "i5"]}


def test_only_items_that_match_the_filters_are_shown():
    result = run("""
        const select = all('.filter-entry')[0]
        select.value = 'A'
        select.dispatchEvent(new window.Event('change'))
        await browser.wait(350)
        extra.seen = [await open(0), await press('nextItemButton'), await press('nextItemButton'),
                      await press('nextItemButton'), await press('nextItemButton')]
    """)
    assert result == {"errors": [], "seen": ["i1", "i3", "i5", "i7", "i1"]}


def test_quick_presses_skip_ahead():
    result = run("""
        await open(0)
        for (let i = 0; i < 3; i++) byID('nextItemButton').click()
        extra.seen = await press('nextItemButton')
    """)
    assert result == {"errors": [], "seen": "i4"}


def test_the_lightbox_stays_closed_if_it_is_closed_while_changing_items():
    result = run("""
        await open(0)
        byID('nextItemButton').click()
        byID('mediaLightboxTitle').click()
        byID('nextItemButton').click() // While it fades out
        await browser.wait(700)
        extra.seen = [shown(), byID('mediaLightbox').style.display, await open(1)]
    """)
    assert result == {"errors": [], "seen": [None, "none", "i1"]}


@pytest.mark.parametrize("lang, expected", [("en", ["i1", "i2", "i1"]), ("ar-eg", ["i1", "i0", "i1"])])
def test_swiping_moves_between_items(lang, expected):
    result = run("extra.seen = [await open(1), await swipe(-300), await swipe(300)]", lang=lang)
    assert result == {"errors": [], "seen": expected}


@pytest.mark.parametrize("gesture", [
    "swipe(-60)",  # Not far enough
    "swipe(0, 60)",
    "swipe(-120, -300)",  # Mostly up
    "swipe(0, 300, 'touchcancel')",
    "swipe(-300, 0, 'touchcancel')"])
def test_other_touches_do_not_change_items(gesture):
    result = run(f"extra.seen = [await open(1), await {gesture}, byID('mediaLightboxVideo').style.transform]\n"
                 "extra.pane = byID('lightboxPane').style.transform")
    assert result["seen"][:2] == ["i1", "i1"]
    assert result["seen"][2] in ["", "translate(0px, 0px) scale(1)"]  # It's back in the center, if it moved at all
    assert result["pane"] == ""
    assert result["errors"] == []


@pytest.mark.parametrize("items", [1, 8])
def test_swiping_down_closes_the_lightbox(items):
    result = run("""
        extra.seen = [await open(0), await swipe(80, 300)]
        await browser.wait(300)
        extra.seen.push(byID('mediaLightbox').style.display, await open(0))
        extra.pane = byID('lightboxPane').style.transform
    """, items=items)
    assert result == {"errors": [], "seen": ["i0", None, "none", "i0"], "pane": ""}


def test_dragging_zoomed_media_does_not_change_items():
    result = run("""
        await open(1)
        touch('touchstart', [450, 300], [550, 300])
        touch('touchmove', [450, 300], [550, 300])
        touch('touchmove', [400, 300], [600, 300])
        touch('touchend', [400, 300])
        touch('touchend')
        extra.seen = [await swipe(-300), byID('mediaLightboxVideo').style.transform.endsWith('scale(2)')]
    """)
    assert result == {"errors": [], "seen": ["i1", True]}


def test_a_finger_left_after_pinching_does_not_change_items():
    result = run("""
        await open(1)
        touch('touchstart', [500, 300])
        touch('touchstart', [500, 300], [600, 300])
        touch('touchmove', [500, 300], [600, 300])
        touch('touchend', [500, 300])
        for (const x of [500, 400, 200]) touch('touchmove', [x, 300])
        touch('touchend')
        await browser.wait(300)
        extra.seen = shown()
    """)
    assert result == {"errors": [], "seen": "i1"}


@pytest.mark.parametrize("layout, hidden", [({}, False), ({"lightbox_buttons": True}, False),
                                            ({"lightbox_buttons": False}, True)])
def test_the_buttons_can_be_turned_off(layout, hidden):
    result = run("""
        extra.hidden = byID('mediaLightbox').classList.contains('no-buttons')
        await open(1)
        extra.seen = await swipe(-300)
    """, layout=layout)
    assert result == {"errors": [], "hidden": hidden, "seen": "i2"}
