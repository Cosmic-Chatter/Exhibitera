"""Verify the viewer for 3D models: that it can read each type of file, and what Media Browser does with models.

The samples all show the same statue, so they should all have the same shape and be the right way up. Drawing needs a
real browser, so how the models look isn't tested. After updating three.js, look at the samples in Media Browser.
"""

# Standard modules
import functools
import http.server
import json
import pathlib
import threading

# Third-party modules
import pytest

# Exhibitera modules
import exhibitera.apps.features.files as apps_files
import exhibitera.common.config as ex_config
import exhibitera.common.files as ex_files
from exhibitera.common.tests import page_scripts

pytestmark = page_scripts.needs_jsdom

SAMPLES_DIR = pathlib.Path(__file__).resolve().parent / "model_samples"
REPO_DIR = page_scripts.EXHIBITERA_DIR.parent
VIEWER = page_scripts.module_url("apps/js/exhibitera_app_model_viewer.js")
TYPES = ["3ds", "3mf", "dae", "fbx", "glb", "gltf", "obj", "ply", "stl", "usdz"]


@pytest.fixture(scope="module")
def samples_url():
    class Handler(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Handler, directory=SAMPLES_DIR))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/"
    server.shutdown()


def test_the_supported_types():
    # The server and the pages have their own lists
    script = f"report((await import({page_scripts.module_url('common/files.js')})).MODEL_TYPES)"
    assert page_scripts.run(script) == TYPES
    assert [ex_files.get_mimetype(f"statue.{extension}") for extension in TYPES] == ["model"] * len(TYPES)
    assert {path.suffix[1:] for path in SAMPLES_DIR.glob("statue*")} - {"bin"} == set(TYPES)


@pytest.mark.parametrize("extension", TYPES)
def test_reading_each_type(samples_url, extension):
    name = "statue_separate.gltf" if extension == "gltf" else f"statue.{extension}"
    result = page_scripts.run(f"""
        for (const name of ['log', 'warn']) console[name] = () => {{}}
        globalThis.server = () => ({{ body: {{ app: {{}}, system: {{ standalone: true }} }} }})
        const window = await browser.openPage('apps', 'media_browser/index.html')
        // jsdom can't load images, so act as if they load right away
        globalThis.createImageBitmap = async () => ({{ width: 64, height: 64, close () {{}} }})
        Object.defineProperty(window.HTMLImageElement.prototype, 'src', {{
          set () {{ setTimeout(() => this.dispatchEvent(new window.Event('load'))) }}
        }})
        const THREE = await import({page_scripts.module_url('apps/js/three/build/three.module.js')})
        const viewer = await import({VIEWER})

        const model = await viewer.load({json.dumps(samples_url + name)}, new THREE.LoadingManager())
        const box = new THREE.Box3().setFromObject(model)
        const size = box.getSize(new THREE.Vector3())
        const scale = 2 / size.z // Each type of file can have its own unit
        // The statue is narrower at the top, and its arm is on the right
        const isUpright = Math.abs(box.max.y) > Math.abs(box.min.y) && Math.abs(box.max.x) > Math.abs(box.min.x)
        let meshes = 0
        model.traverse((object) => {{ if (object.isMesh) meshes++ }})
        report({{ size: [size.x, size.y].map((value) => Math.round(value * scale * 100) / 100), isUpright, meshes: meshes > 0 }})
    """, browser="page")

    assert result == {"size": [3.5, 4], "isUpright": True, "meshes": True}


def test_three_js_is_the_version_in_package_json():
    # Otherwise, run `npm run update-three`
    version = json.loads((REPO_DIR / "package.json").read_text(encoding="utf-8"))["devDependencies"]["three"]
    readme = (page_scripts.EXHIBITERA_DIR / "apps" / "js" / "three" / "README.md").read_text(encoding="utf-8")
    assert readme.startswith(f"# three.js {version}\n")


@pytest.mark.parametrize("force_image", [False, True])
def test_models_have_an_icon_as_their_thumbnail(force_image, monkeypatch):
    # Cards always ask for an image. This used to look for a thumbnail that is never made.
    monkeypatch.setattr(ex_config, "application_path", str(page_scripts.EXHIBITERA_DIR / "apps"))
    path, mimetype = apps_files.get_thumbnail("statue.glb", force_image=force_image)
    assert pathlib.Path(path).name == "model_black.svg"
    assert pathlib.Path(path).exists()
    assert mimetype == "model"


def run_app(script: str, custom_thumbnail: str = "") -> dict:
    """Open Media Browser with a video and a model, with the lightbox buttons turned off, and run script.

    jsdom can't show 3D, as on a computer without a working graphics driver.
    """

    uuids = ["video", "model"]
    definition = {
        "uuid": "test", "app": "media_browser", "language_order": ["en"],
        "languages": {"en": {"code": "en", "display_name": "en", "content": {uuid: {"title": uuid} for uuid in uuids},
                             "filter_order": [], "filters": {}}},
        "content": {"video": {"uuid": "video", "filename": "dig.mp4", "custom_thumbnail": "", "filter_data": {}},
                    "model": {"uuid": "model", "filename": "statue.glb", "custom_thumbnail": custom_thumbnail,
                              "filter_data": {}}},
        "content_order": uuids,
        "style": {"background": {"mode": "color", "color": "#fff"}, "color": {}, "font": {}, "text_size": {},
                  "layout": {"lightbox_buttons": False}},
        "behavior": {}, "attractor": ""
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
        for (const name of ['log', 'warn', 'error']) console[name] = () => {{}}
        const window = await browser.openPage('apps', 'media_browser/index.html')
        for (const name of ['load', 'play', 'pause']) window.HTMLMediaElement.prototype[name] = () => {{}}
        window.HTMLCanvasElement.prototype.getContext = () => null
        const byID = (id) => window.document.getElementById(id)
        const cards = () => [...window.document.querySelectorAll('.resultCard')]
        for (let i = 0; i < 40 && cards().length === 0; i++) await browser.wait(50)
        const extra = {{}}
        {script}
        report({{ errors: browser.errors, ...extra }})
    """, browser="page")


@pytest.mark.parametrize("custom_thumbnail, expected", [("", "statue.glb"), ("photo.jpg", "photo.jpg")])
def test_a_model_that_cannot_be_shown_is_replaced_by_its_thumbnail(custom_thumbnail, expected):
    result = run_app("""
        cards()[1].click()
        extra.loading = byID('mediaLightboxModel').querySelector('.spinner-border') !== null
        const image = byID('mediaLightboxImage')
        for (let i = 0; i < 100 && !image.getAttribute('src'); i++) await browser.wait(50)
        extra.thumbnail = decodeURIComponent(image.src).match(/files\\/(.*)\\/thumbnail/)[1]
        extra.model = byID('mediaLightboxModel').style.display
    """, custom_thumbnail)
    assert result == {"errors": [], "loading": True, "thumbnail": expected, "model": "none"}


def test_the_lightbox_buttons_are_always_shown_for_models():
    # Swiping turns a model, so without them, there would be no way to get to the next item
    result = run_app("""
        const isMarked = () => byID('mediaLightbox').classList.contains('showing-model')
        extra.marked = []
        for (const index of [1, 0]) {
          cards()[index].click()
          extra.marked.push(isMarked())
        }
    """)
    assert result == {"errors": [], "marked": [True, False]}


def test_dragging_a_model_does_not_close_or_swipe_the_lightbox():
    result = run_app("""
        cards()[1].click()
        await browser.wait(600)
        const model = byID('mediaLightboxModel')
        const point = (type, clientX) => {
          const event = new window.MouseEvent(type, { bubbles: true, clientX, clientY: 100 })
          Object.assign(event, { isPrimary: true, pointerId: 1 })
          model.dispatchEvent(event)
        }
        const touch = (type, clientX) => {
          const event = new window.Event(type, { bubbles: true, cancelable: true })
          event.touches = type === 'touchend' ? [] : [{ clientX, clientY: 100, target: model }]
          model.dispatchEvent(event)
        }
        const press = async (...positions) => {
          point('pointerdown', positions[0])
          touch('touchstart', positions[0])
          for (const x of positions) {
            point('pointermove', x)
            touch('touchmove', x)
          }
          touch('touchend')
          point('click', positions.at(-1))
          await browser.wait(400)
          return byID('mediaLightbox').style.opacity === '1' ? byID('mediaLightboxTitle').textContent.trim() : null
        }
        extra.dragged = await press(600, 500, 300)
        extra.tapped = await press(600, 602)
    """)
    assert result == {"errors": [], "dragged": "model", "tapped": None}
