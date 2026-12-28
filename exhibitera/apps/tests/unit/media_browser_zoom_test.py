"""Verify that zooming in the Media Browser lightbox follows the visitor's fingers.

Pinching must zoom into the place being pinched, not the center of the media. The media must also stay within the
lightbox: its edges can't be dragged inside the container, and zooming back out always leaves it centered.
"""

# Standard modules
import json

# Third-party modules
import pytest

# Exhibitera modules
from exhibitera.common.tests import page_scripts

CONTAINER = {"width": 1000, "height": 600}


@page_scripts.needs_jsdom
class TestGestures:
    """Touch the real page. The container is 1000 x 600, starting at (100, 50), so its center is (600, 350)."""

    @staticmethod
    def touch(script: str, natural: tuple[int, int] = (2000, 1200), video: bool = False) -> dict:
        """Open the lightbox, run script, and report how the media is zoomed.

        In script, send('touchmove', [x, y], ...) sends a touch event with a finger at each position. `outside` is
        a finger resting on the caption.
        """

        element = "mediaLightboxVideo" if video else "mediaLightboxImage"
        sizes = ("videoWidth", "videoHeight") if video else ("naturalWidth", "naturalHeight")
        configuration = {"app": {"definition": ""}, "system": {"standalone": True, "remote_display": True}}
        return page_scripts.run(f"""
            globalThis.server = (method, url) => {{
              const {{ pathname }} = new URL(url)
              if (pathname === '/internal/system/configuration') return {{ body: {json.dumps(configuration)} }}
              return {{ body: {{ success: true }} }}
            }}
            console.log = () => {{}}
            const window = await browser.openPage('apps', 'media_browser/index.html')
            await browser.wait(200)
            const byID = (id) => window.document.getElementById(id)
            const define = (el, values) => {{
              for (const [name, value] of Object.entries(values)) {{
                Object.defineProperty(el, name, {{ value, configurable: true }})
              }}
            }}
            const container = byID('zoomContainer')
            const media = byID('{element}')
            define(container, {{ clientWidth: 1000, clientHeight: 600 }})
            container.getBoundingClientRect = () => ({{ left: 100, top: 50, width: 1000, height: 600 }})
            define(media, {{ {sizes[0]}: {natural[0]}, {sizes[1]}: {natural[1]} }})
            media.style.display = 'block'

            const finger = ([clientX, clientY], target = media) => ({{ clientX, clientY, target }})
            const outside = finger([600, 900], byID('mediaLightboxCaption'))
            const send = (type, ...fingers) => {{
              const event = new window.Event(type, {{ bubbles: true, cancelable: true }})
              event.touches = fingers.map((f) => Array.isArray(f) ? finger(f) : f)
              media.dispatchEvent(event)
            }}
            const view = () => {{
              const [x, y, scale] = media.style.transform.match(/-?[\\d.]+(e-\\d+)?/g).map(Number)
              return {{ x, y, scale }}
            }}
            {script}
            const box = byID('zoomIndicatorBox').style
            report({{
              errors: browser.errors,
              ...view(),
              indicator: byID('zoomIndicator').style.display,
              box: [box.left, box.top, box.width, box.height].map(parseFloat)
            }})
        """, browser="page")

    @pytest.mark.parametrize("video", [False, True])
    def test_pinching_zooms_into_the_pinched_place(self, video):
        # The fingers are centered 200 px right of and 100 px above the middle, and spread to twice as far apart
        result = self.touch("""
            send('touchstart', [750, 250], [850, 250])
            send('touchmove', [750, 250], [850, 250])
            send('touchmove', [725, 250], [875, 250])
            send('touchmove', [700, 250], [900, 250])
        """, video=video)

        assert result["errors"] == []
        assert (result["scale"], result["x"], result["y"]) == (2, -200, 100)
        assert result["indicator"] == "block"
        assert result["box"] == pytest.approx([35, 100 / 6, 50, 50])

    def test_two_fingers_can_pan(self):
        result = self.touch("""
            send('touchstart', [550, 350], [650, 350])
            send('touchmove', [550, 350], [650, 350])
            send('touchmove', [500, 350], [700, 350])
            send('touchmove', [580, 390], [780, 390])
        """)

        assert (result["scale"], result["x"], result["y"]) == (2, 80, 40)

    def test_lifting_a_finger_does_not_move_the_media(self):
        result = self.touch("""
            send('touchstart', [550, 350], [650, 350])
            send('touchmove', [550, 350], [650, 350])
            send('touchmove', [500, 350], [700, 350])
            send('touchend', [700, 350])
            send('touchmove', [700, 350])
        """)

        assert (result["scale"], result["x"], result["y"]) == (2, 0, 0)

        moved = self.touch("""
            send('touchstart', [550, 350], [650, 350])
            send('touchmove', [550, 350], [650, 350])
            send('touchmove', [500, 350], [700, 350])
            send('touchend', [700, 350])
            send('touchmove', [700, 350])
            send('touchmove', [730, 340])
        """)

        assert (moved["scale"], moved["x"], moved["y"]) == (2, 30, -10)

    def test_zooming_out_quickly_centers_the_media(self):
        # It used to keep its position when one movement went straight back to a scale of 1
        result = self.touch("""
            send('touchstart', [950, 150], [1050, 150])
            send('touchmove', [950, 150], [1050, 150])
            send('touchmove', [900, 150], [1100, 150])
            send('touchmove', [990, 150], [1010, 150])
        """)

        assert (result["scale"], result["x"], result["y"]) == (1, 0, 0)
        assert result["indicator"] == "none"

    def test_one_finger_does_not_move_media_that_is_not_zoomed(self):
        result = self.touch("send('touchstart', [600, 350]); send('touchmove', [600, 350]); send('touchmove', [700, 400])")

        assert (result["scale"], result["x"], result["y"]) == (1, 0, 0)

    def test_a_finger_outside_the_media_is_ignored(self):
        # Such as a palm resting on the caption
        result = self.touch("send('touchstart', outside, [600, 350]); send('touchmove', outside, [600, 350]); send('touchmove', outside, [700, 400])")

        assert (result["scale"], result["x"], result["y"]) == (1, 0, 0)

    def test_blank_bars_cannot_be_dragged_into_view(self):
        # A 2:1 panorama is 1000 x 500 in the container, so at 2x it can only move 200 px up or down
        result = self.touch("""
            send('touchstart', [550, 350], [650, 350])
            send('touchmove', [550, 350], [650, 350])
            send('touchmove', [500, 350], [700, 350])
            send('touchend', [600, 350])
            send('touchmove', [600, 350])
            send('touchmove', [600, 1000])
            send('touchend')
        """, natural=(4000, 2000))

        assert (result["scale"], result["x"], result["y"]) == (2, 0, 200)
        assert result["box"] == pytest.approx([25, 0, 50, 60])

    @pytest.mark.parametrize("natural", [(2000, 2000), (4000, 1000)])
    def test_the_pinched_place_stays_under_the_fingers_throughout(self, natural):
        # Media used to stay centered until it filled the container, so the place slid away and then caught up
        result = self.touch("""
            send('touchstart', [450, 300], [550, 300])
            send('touchmove', [450, 300], [550, 300])
            const drift = []
            for (let spread = 50; spread <= 200; spread += 5) {
              send('touchmove', [500 - spread, 300], [500 + spread, 300])
              const { x, y, scale } = view()
              // The fingers are 100 px left of and 50 px above the center
              drift.push(Math.hypot(-100 * scale + x + 100, -50 * scale + y + 50))
            }
            browser.errors.push(...drift.filter((d) => d > 0.01))
        """, natural=natural)

        assert result["errors"] == []
        assert result["scale"] == 4

    def test_media_settles_when_the_fingers_are_lifted(self):
        # Square media is 600 px wide, so at 1.5x it doesn't fill the container and belongs in the center
        pinch = """
            send('touchstart', [450, 350], [550, 350])
            send('touchmove', [450, 350], [550, 350])
            send('touchmove', [425, 350], [575, 350])
        """
        held = self.touch(pinch, natural=(2000, 2000))
        lifted = self.touch(pinch + "send('touchend')", natural=(2000, 2000))

        assert (held["scale"], held["x"], held["y"]) == (1.5, 50, 0)
        assert (lifted["scale"], lifted["x"], lifted["y"]) == (1.5, 0, 0)

    def test_fingers_shifting_as_they_land_do_not_zoom(self):
        result = self.touch("send('touchstart', [550, 350], [650, 350]); send('touchmove', [540, 350], [665, 350])"
                            "; send('touchmove', [540, 350], [665, 350])")

        assert (result["scale"], result["x"], result["y"]) == (1, 0, 0)


@page_scripts.needs_node
class TestMath:
    @staticmethod
    def call(expression: str):
        return page_scripts.run(f"""
            const zoom = await import({page_scripts.module_url("apps/media_browser/zoom.js")})
            const container = {json.dumps(CONTAINER)}
            report({expression})
        """)

    @pytest.mark.parametrize("natural, size", [((2000, 1200), (1000, 600)), ((4000, 1000), (1000, 250)),
                                               ((600, 1200), (300, 600)), ((100, 60), (1000, 600)),
                                               ((0, 0), (1000, 600))])  # Not known yet
    def test_fitted_size(self, natural, size):
        result = self.call(f"zoom.fittedSize({{ width: {natural[0]}, height: {natural[1]} }}, container)")

        assert result == {"width": size[0], "height": size[1]}

    @pytest.mark.parametrize("factor, scale", [(0.1, 1), (100, 5)])
    def test_scale_limits_keep_the_pinched_place_still(self, factor, scale):
        view = self.call(f"zoom.moveView({{ scale: 2, x: 0, y: 0 }}, {{ x: 100, y: 50 }}, {{ x: 100, y: 50 }}, {factor})")

        assert view["scale"] == scale
        assert (view["x"], view["y"]) == pytest.approx((100 - 100 * scale / 2, 50 - 50 * scale / 2))

    def test_media_narrower_than_the_container_stays_centered(self):
        view = self.call("zoom.limitPan({ scale: 2, x: 300, y: 9999 }, { width: 300, height: 600 }, container)")

        assert view == {"scale": 2, "x": 0, "y": 300}
