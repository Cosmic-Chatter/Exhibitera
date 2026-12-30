"""Verify that the Media Browser lightbox shows very large images from their tiles.

Loading all of such an image can use more memory than a browser has, so the page must never do that. These tests use a
stand-in for OpenSeadragon that records what it's asked to show, since jsdom can't draw.
"""

# Standard modules
import json

# Third-party modules
import pytest

# Exhibitera modules
from exhibitera.common.tests import page_scripts

READY = {"success": True, "status": "ready", "url": "/thumbnails/tiles/abc", "version": "7", "width": 20000,
         "height": 10000, "tile_size": 510, "overlap": 1, "format": "jpg", "preview": "preview.jpg"}
PENDING = {"success": True, "status": "pending", "width": 20000, "height": 10000}
UNAVAILABLE = {"success": True, "status": "unavailable", "width": 10000, "height": 20000}
NOT_NEEDED = {"success": True, "status": "not_needed"}

DEFINITION = {
    "uuid": "test", "app": "media_browser", "language_order": ["en"],
    "languages": {"en": {"code": "en", "display_name": "English", "content": {}}},
    "content": {name: {"uuid": name, "filename": f"{name}.jpg", "custom_thumbnail": ""} for name in ("a", "b")} |
               {"c": {"uuid": "c", "filename": "c.jpg", "custom_thumbnail": "", "use_original_image": True}},
    "content_order": ["a", "b", "c"],
    "style": {"background": {"mode": "color", "color": "#fff"}, "color": {}, "font": {}, "layout": {}, "text_size": {}},
    "behavior": {}, "attractor": ""
}


@page_scripts.needs_jsdom
class TestLightbox:
    @staticmethod
    def run(script: str, answers: dict) -> dict:
        """Open the page and run script, then report what the lightbox shows.

        answers holds the server's replies about the tiles of each file, in order. The last one is repeated. The
        container is 1000 x 500, starting at (0, 0).
        """

        configuration = {"app": {"definition": "test"}, "system": {"standalone": True, "remote_display": True}}
        return page_scripts.run(f"""
            const answers = {json.dumps(answers)}
            globalThis.server = (method, url) => {{
              const {{ pathname }} = new URL(url)
              if (pathname === '/internal/system/configuration') return {{ body: {json.dumps(configuration)} }}
              if (pathname.startsWith('/internal/definitions/')) {{
                return {{ body: {{ success: true, definition: {json.dumps(DEFINITION)} }} }}
              }}
              const file = pathname.match(/^\\/internal\\/files\\/(.+)\\/tiles$/)?.[1]
              if (file) {{
                const list = answers[file]
                return {{ body: list.length > 1 ? list.shift() : list[0] }}
              }}
              return {{ body: {{ success: true }} }}
            }}
            console.log = () => {{}}
            const window = await browser.openPage('apps', 'media_browser/index.html')
            const opened = []
            let viewer = null
            globalThis.OpenSeadragon = {{
              SUBPIXEL_ROUNDING_OCCURRENCES: {{ NEVER: 0, ONLY_AT_REST: 1, ALWAYS: 2 }},
              Point: class {{ constructor (x, y) {{ this.x = x; this.y = y }} }},
              Viewer: class {{
                constructor (options) {{
                  if (viewer) throw new Error('Only one viewer should be made')
                  viewer = this
                  this.element = options.element
                  this.handlers = {{}}
                  this.source = null
                  this.position = {{}}
                  this.viewport = {{
                    zoomTo: (zoom) => {{ this.position.zoom = zoom }},
                    panTo: ({{ x, y }}) => {{ Object.assign(this.position, {{ x, y }}) }}
                  }}
                  this.item = {{ addOnceHandler: (name, handler) => {{ this.loaded = handler }} }}
                  this.world = {{ getItemAt: () => this.item }}
                }}
                addHandler (name, handler) {{ this.handlers[name] = handler }}
                isOpen () {{ return this.source !== null }}
                open (source) {{ this.source = source; opened.push(source); this.handlers.open() }}
                close () {{ this.source = null }}
              }}
            }}
            globalThis.DOMMatrix = class {{
              constructor (text) {{
                const [e, f, a] = (text.match(/-?[\\d.]+(e-\\d+)?/g) ?? [0, 0, 1]).map(Number)
                Object.assign(this, {{ a, e, f }})
              }}
            }}
            window.HTMLImageElement.prototype.decode = async () => {{}} // jsdom doesn't load images
            const byID = (id) => window.document.getElementById(id)
            const container = byID('zoomContainer')
            const image = byID('mediaLightboxImage')
            for (const [name, value] of [['clientWidth', 1000], ['clientHeight', 500]]) {{
              Object.defineProperty(container, name, {{ value, configurable: true }})
            }}
            container.getBoundingClientRect = () => ({{ left: 0, top: 0, width: 1000, height: 500 }})
            for (let i = 0; i < 40 && window.document.querySelectorAll('.cardCol').length < 2; i++) await browser.wait(50)
            const open = async (index, wait = 50) => {{
              window.document.querySelectorAll('.cardCol')[index].querySelector('img').click()
              await browser.wait(wait)
            }}
            const mouse = (type, x, y, options = {{}}) => {{
              const event = new window.Event(type, {{ bubbles: true, cancelable: true }})
              Object.assign(event, {{ clientX: x, clientY: y, button: 0, deltaMode: 0, ctrlKey: false }}, options)
              container.dispatchEvent(event)
            }}
            const extra = {{}}
            {script}
            const src = image.getAttribute('src')
            report({{
              errors: browser.errors, src: src && src.replace('http://apps.test', ''),
              transform: image.style.transform, visibility: image.style.visibility,
              lightbox: byID('mediaLightbox').style.display, opened: opened.length, open: viewer?.isOpen() ?? false,
              position: viewer?.position, rounding: viewer?.subPixelRoundingForTransparency,
              tile: opened.at(-1)?.getTileUrl(15, 3, 2), extra
            }})
        """, browser="page")

    def test_a_large_image_uses_its_tiles(self):
        result = self.run("await open(0); extra.before = image.style.visibility; viewer.loaded()", {"a.jpg": [READY]})

        assert result["errors"] == []
        assert result["src"] == "/thumbnails/tiles/abc/preview.jpg?v=7"
        assert result["tile"] == "/thumbnails/tiles/abc/tiles/15/3_2.jpg?v=7"
        assert result["position"] == {"zoom": 1, "x": 0.5, "y": 0.25}
        assert result["rounding"] == 0
        # The smaller version can be seen until the tiles cover it
        assert result["extra"]["before"] == ""
        assert result["visibility"] == "hidden"

    @pytest.mark.parametrize("first", ["viewer.loaded()", "image.dispatchEvent(new window.Event('load'))"])
    def test_the_image_and_its_text_appear_together(self, first):
        # The tiles and the smaller version load separately. Blurry tiles used to appear before the text.
        result = self.run(f"""
            const seen = () => ({{
              text: byID('mediaLightboxTitle').style.opacity === '1',
              image: image.style.display === 'block' && image.style.visibility !== 'hidden',
              tiles: byID('mediaLightboxTiles').style.visibility === 'visible'
            }})
            await open(0)
            extra.before = seen()
            {first}
            await browser.wait(20)
            extra.after = seen()
        """, {"a.jpg": [READY]})

        assert result["extra"]["before"] == {"text": False, "image": False, "tiles": False}
        after = result["extra"]["after"]
        assert after["text"] is True
        assert after["image"] or after["tiles"]

    def test_the_lightbox_waits_for_the_image_before_fading_in(self):
        # Otherwise, the page darkens before the image appears, which looks like a flash
        result = self.run("""
            const opacity = () => byID('mediaLightbox').style.opacity
            let decoded
            window.HTMLImageElement.prototype.decode = () => new Promise((resolve) => { decoded = resolve })
            await open(0)
            extra.loading = [opacity(), image.getAttribute('src')]
            decoded()
            await browser.wait(20)
            image.dispatchEvent(new window.Event('load'))
            extra.ready = [opacity(), image.getAttribute('src')]
        """, {"a.jpg": [NOT_NEEDED]})

        assert result["extra"]["loading"] in (["", None], ["0", None])
        assert result["extra"]["ready"] == ["1", "/content/a.jpg"]

    def test_a_slow_image_is_replaced_by_its_thumbnail_until_it_is_ready(self):
        result = self.run("""
            const state = () => {
              // jsdom doesn't load images
              if (image.getAttribute('src')) image.dispatchEvent(new window.Event('load'))
              return [byID('mediaLightbox').style.opacity === '1', byID('mediaLightboxTitle').style.opacity === '1',
                image.src.includes('/thumbnail/')]
            }
            let decoded
            window.HTMLImageElement.prototype.decode = function () {
              if (this.src.includes('/thumbnail/')) return Promise.resolve()
              return new Promise((resolve) => { decoded = resolve })
            }
            await open(0, 300)
            extra.early = state()
            await browser.wait(200)
            extra.slow = state()
            decoded()
            await browser.wait(20)
            extra.ready = state()
        """, {"a.jpg": [NOT_NEEDED]})

        assert result["extra"]["early"] == [False, False, False]
        assert result["extra"]["slow"] == [True, True, True]
        assert result["extra"]["ready"] == [True, True, False]
        assert result["src"] == "/content/a.jpg"

    def test_a_thumbnail_does_not_replace_the_image(self):
        result = self.run("""
            let decoded
            window.HTMLImageElement.prototype.decode = function () {
              if (!this.src.includes('/thumbnail/')) return new Promise((resolve) => { setTimeout(resolve, 450) })
              return new Promise((resolve) => { decoded = resolve })
            }
            await open(0, 550)
            decoded()
            await browser.wait(20)
        """, {"a.jpg": [NOT_NEEDED]})

        assert result["src"] == "/content/a.jpg"

    def test_a_missing_image_still_shows_its_text(self):
        result = self.run("""
            window.HTMLImageElement.prototype.decode = () => Promise.reject(new Error('Missing'))
            await open(0)
            image.dispatchEvent(new window.Event('error'))
            extra.state = [byID('mediaLightbox').style.opacity, byID('mediaLightboxTitle').style.opacity, image.style.display]
        """, {"a.jpg": [NOT_NEEDED]})

        assert result["extra"]["state"] == ["1", "1", "none"]

    def test_an_image_that_loads_late_does_not_reopen_the_lightbox(self):
        result = self.run("""
            await open(0)
            byID('mediaLightboxCaption').click()
            image.dispatchEvent(new window.Event('load'))
            await browser.wait(450)
            extra.opacity = byID('mediaLightbox').style.opacity
        """, {"a.jpg": [READY]})

        assert result["extra"]["opacity"] == "0"

    def test_the_smaller_version_fills_in_for_missing_tiles(self):
        result = self.run("""
            await open(0)
            viewer.handlers['tile-load-failed']()
            viewer.loaded()
            extra.text = byID('mediaLightboxTitle').style.opacity
            image.dispatchEvent(new window.Event('load'))
        """, {"a.jpg": [READY]})

        assert result["visibility"] == ""
        assert result["extra"]["text"] == "0"  # Until the smaller version has loaded

    def test_the_original_can_be_used_instead_of_tiles(self):
        result = self.run("await open(2)", {"c.jpg": [READY]})

        assert result["errors"] == []
        assert (result["src"], result["opened"]) == ("/content/c.jpg", 0)

    def test_transparent_images_have_no_lines_between_tiles(self):
        assert self.run("await open(0)", {"a.jpg": [READY | {"format": "webp"}]})["rounding"] == 2

    def test_other_images_are_loaded_directly(self):
        result = self.run("await open(0)", {"a.jpg": [NOT_NEEDED]})

        assert (result["src"], result["opened"]) == ("/content/a.jpg", 0)

    def test_a_smaller_version_is_shown_until_the_tiles_are_ready(self):
        result = self.run("await open(0); extra.src = image.src; extra.opened = opened.length; await browser.wait(1100)",
                          {"a.jpg": [PENDING, READY]})

        assert "/files/a.jpg/thumbnail/" in result["extra"]["src"]
        assert result["extra"]["opened"] == 0
        assert (result["src"], result["opened"]) == ("/thumbnails/tiles/abc/preview.jpg?v=7", 1)

    def test_a_large_image_without_tiles_uses_a_smaller_version(self):
        result = self.run("await open(0)", {"a.jpg": [UNAVAILABLE]})

        assert "/files/a.jpg/thumbnail/2048?" in result["src"]  # 4,096 pixels tall

    def test_closing_frees_the_image(self):
        result = self.run("await open(0); viewer.loaded(); container.click(); await browser.wait(900)",
                          {"a.jpg": [READY]})

        assert result["lightbox"] == "none"
        assert (result["open"], result["src"], result["visibility"]) == (False, None, "")

    def test_closing_stops_waiting_for_tiles(self):
        result = self.run("await open(0); container.click(); await browser.wait(1500)", {"a.jpg": [PENDING, READY]})

        assert (result["opened"], result["src"]) == (0, None)

    def test_opening_another_image_replaces_the_first(self):
        result = self.run("await open(0, 0); await open(1, 1200)", {"a.jpg": [PENDING, READY], "b.jpg": [NOT_NEEDED]})

        assert (result["src"], result["opened"]) == ("/content/b.jpg", 0)

    def test_reopening_while_the_last_image_fades_out(self):
        # The end of the first fade used to hide the second image
        result = self.run("await open(0); container.click(); await browser.wait(500); await open(1, 600)",
                          {"a.jpg": [READY], "b.jpg": [READY]})

        assert (result["lightbox"], result["open"]) == ("flex", True)

    @pytest.mark.parametrize("reopen_after", [250, 900])  # While it fades out, and afterwards
    def test_media_opens_zoomed_out_even_if_touched_while_closing(self, reopen_after):
        # A touch stops the media from zooming out as the lightbox closes, which used to affect the next media
        result = self.run(f"""
            const touch = (type, ...xs) => {{
              const event = new window.Event(type, {{ bubbles: true, cancelable: true }})
              event.touches = xs.map((clientX) => ({{ clientX, clientY: 250, target: container }}))
              container.dispatchEvent(event)
            }}
            await open(0)
            for (let i = 0; i < 20; i++) mouse('wheel', 700, 200, {{ deltaY: -120 }})
            await browser.wait(700)
            container.click()
            await browser.wait(400) // A single tap closes the lightbox after 300 ms
            extra.ignoresTouches = container.style.pointerEvents
            touch('touchstart', 400, 600)
            touch('touchmove', 400, 600)
            touch('touchmove', 300, 700)
            touch('touchend')
            extra.zoomed = image.style.transform
            await browser.wait({reopen_after})
            await open(0)
            extra.takesTouches = container.style.pointerEvents
        """, {"a.jpg": [READY]})

        assert "scale(1)" not in result["extra"]["zoomed"]
        assert result["transform"] == "translate(0px, 0px) scale(1)"
        assert result["position"] == {"zoom": 1, "x": 0.5, "y": 0.25}
        assert (result["extra"]["ignoresTouches"], result["extra"]["takesTouches"]) == ("none", "")
        assert (result["lightbox"], result["errors"]) == ("flex", [])

    def test_the_mouse_wheel_zooms_into_the_place_under_the_mouse(self):
        result = self.run("""
            await open(0)
            for (let i = 0; i < 60; i++) mouse('wheel', 700, 200, { deltaY: -120 })
        """, {"a.jpg": [READY]})

        # At a scale of 20, all 20,000 pixels are shown at their full size
        assert result["transform"].endswith("scale(20)")
        assert result["position"] == pytest.approx({"zoom": 20, "x": 0.69, "y": 0.2025})

    def test_dragging_with_the_mouse_moves_the_image_without_closing_it(self):
        result = self.run("""
            await open(0)
            mouse('wheel', 500, 250, { deltaY: -200 })
            mouse('mousedown', 500, 250)
            mouse('mousemove', 520, 240)
            mouse('mouseup', 520, 240)
            container.click()
            await browser.wait(900)
        """, {"a.jpg": [READY]})

        assert result["lightbox"] == "flex"
        assert result["transform"].startswith("translate(20px, -10px)")

    def test_turning_the_screen_keeps_the_same_part_in_view(self):
        # The position is in pixels, so it has to change along with the size of the image
        result = self.run("""
            await open(0)
            for (let i = 0; i < 60; i++) mouse('wheel', 700, 200, { deltaY: -120 })
            await browser.wait(700)
            extra.before = { ...viewer.position }
            Object.defineProperty(container, 'clientWidth', { value: 600, configurable: true })
            window.resizeObservers.forEach((callback) => callback())
        """, {"a.jpg": [READY]})

        assert result["errors"] == []
        assert [result["position"][axis] for axis in "xy"] == pytest.approx([result["extra"]["before"][axis] for axis in "xy"])
        assert result["position"]["zoom"] == pytest.approx(20)

    def test_works_without_openseadragon(self):
        # Such as in a browser that is too old for it
        result = self.run("globalThis.OpenSeadragon = undefined; await open(0)", {"a.jpg": [READY]})

        assert result["errors"] == []
        assert result["src"] == "/thumbnails/tiles/abc/preview.jpg?v=7"


@page_scripts.needs_node
class TestMath:
    @staticmethod
    def call(expression: str):
        return page_scripts.run(f"""
            const zoom = await import({page_scripts.module_url("apps/media_browser/zoom.js")})
            report({expression})
        """)

    @pytest.mark.parametrize("natural, expected", [(20000, 20), (2000, 5), (0, 5)])
    def test_large_images_can_be_zoomed_to_their_full_size(self, natural, expected):
        assert self.call(f"zoom.maxScale({{ width: {natural} }}, {{ width: 1000 }})") == expected

    def test_wheels_and_trackpads_zoom_at_similar_speeds(self):
        wheel, lines, pinch, back = self.call("""[
            { deltaY: -100, deltaMode: 0 }, { deltaY: -3, deltaMode: 1 },
            { deltaY: -10, deltaMode: 0, ctrlKey: true }, { deltaY: 100, deltaMode: 0 }].map(zoom.wheelFactor)""")

        assert 1.1 < wheel < 1.4 and 1.1 < lines < 1.4 and 1.05 < pinch < 1.4
        assert wheel * back == pytest.approx(1)
