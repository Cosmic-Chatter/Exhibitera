"""Verify that Media Browser gets ready for the next visitor when a visitor leaves, even if a video can't play.

Otherwise, a missing or damaged video would leave the exhibit showing the last visitor's item until someone touched it.
"""

# Standard modules
import json

# Exhibitera modules
from exhibitera.common.tests import page_scripts

pytestmark = page_scripts.needs_jsdom

TIMEOUT = 300  # ms


def run(script: str, attractor: str = "") -> dict:
    """Open an app with a video and an audio file and a short inactivity timeout, and run script."""

    files = {"video": "video.mp4", "audio": "audio.mp3"}
    definition = {
        "uuid": "test", "app": "media_browser", "language_order": ["en"],
        "languages": {"en": {"code": "en", "display_name": "English", "content": {}}},
        "content": {uuid: {"uuid": uuid, "filename": file, "custom_thumbnail": ""} for uuid, file in files.items()},
        "content_order": list(files),
        "style": {"background": {"mode": "color", "color": "#fff"}, "color": {}, "font": {}, "layout": {},
                  "text_size": {}},
        "behavior": {}, "attractor": attractor, "inactivity_timeout": TIMEOUT / 1000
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
        const byID = (id) => window.document.getElementById(id)
        for (let i = 0; i < 40 && window.document.querySelectorAll('.cardCol').length < 2; i++) await browser.wait(50)

        // jsdom can't play media, so say what an element is doing
        const set = (el, state) => {{
          for (const [name, value] of Object.entries(state)) {{
            Object.defineProperty(el, name, {{ configurable: true, writable: true, value }})
          }}
        }}
        const attractor = byID('attractorVideo')
        const overlay = byID('attractorOverlay')
        const touch = () => window.document.body.click()
        const open = (index) => window.document.querySelectorAll('.cardCol')[index].querySelector('img').click()
        const isOpen = () => byID('mediaLightbox').style.opacity === '1'
        const overlayShown = () => overlay.style.display === 'flex' && overlay.style.opacity === '1'
        const leave = () => browser.wait({TIMEOUT} * 1.7) // Long enough for one timeout, but not two
        {script}
    """, browser="page")


def check_stuck_media(index: int, element: str):
    result = run(f"""
        set(byID('{element}'), {{ paused: false, ended: false, currentTime: 0 }}) // As browsers report a broken file
        open({index})
        await browser.wait(50)
        const opened = isOpen()
        await leave()
        report({{ errors: browser.errors, opened, afterTimeout: isOpen() }})
    """)
    assert result == {"errors": [], "opened": True, "afterTimeout": False}


def test_a_video_that_cannot_play_does_not_keep_the_lightbox_open():
    check_stuck_media(0, "mediaLightboxVideo")


def test_audio_that_cannot_play_does_not_keep_the_lightbox_open():
    check_stuck_media(1, "mediaLightboxAudio")


def test_a_playing_video_keeps_the_lightbox_open_until_it_stops():
    result = run(f"""
        const video = byID('mediaLightboxVideo')
        set(video, {{ paused: false, ended: false, currentTime: 0 }})
        const playing = setInterval(() => {{ video.currentTime += 0.05 }}, 50)
        open(0)
        await browser.wait({TIMEOUT} * 3.5)
        const whilePlaying = isOpen()

        clearInterval(playing) // It gets stuck partway through
        await browser.wait({TIMEOUT} * 2.5)
        report({{ errors: browser.errors, whilePlaying, afterStopping: isOpen() }})
    """)
    assert result == {"errors": [], "whilePlaying": True, "afterStopping": False}


def test_an_attractor_video_that_cannot_play_does_not_stop_the_timeout():
    result = run("""
        let reloads = 0
        set(attractor, {
          error: { code: 4 },
          load: () => { reloads += 1 },
          play: () => Promise.reject(new Error('The video is missing'))
        })
        attractor.dispatchEvent(new window.Event('error'))
        const overlayAfterError = overlayShown()
        overlay.style.display = 'none' // As after it fades out
        open(0)
        set(byID('mediaLightboxVideo'), { paused: true })
        await browser.wait(50)
        const opened = isOpen()
        await leave()
        report({ errors: browser.errors, overlayAfterError, opened, afterTimeout: isOpen(), overlay: overlayShown(),
                 triedAgain: reloads === 1 })
    """, attractor="attractor.mp4")
    assert result == {"errors": [], "overlayAfterError": False, "opened": True, "afterTimeout": False,
                      "overlay": False, "triedAgain": True}


def test_a_working_attractor_video_shows_after_the_timeout():
    result = run("""
        overlay.style.display = 'none'
        overlay.style.opacity = 0
        open(0)
        set(byID('mediaLightboxVideo'), { paused: true })
        await leave()
        report({ errors: browser.errors, lightbox: isOpen(), overlay: overlayShown() })
    """, attractor="attractor.mp4")
    assert result == {"errors": [], "lightbox": False, "overlay": True}


def test_a_slow_attractor_video_does_not_cover_a_new_visitor():
    result = run("""
        let start
        let paused = false
        set(attractor, {
          play: () => new Promise((resolve) => { start = resolve }),
          pause: () => { paused = true }
        })
        overlay.style.display = 'none'
        overlay.style.opacity = 0
        touch()
        await leave()
        touch() // A new visitor arrives while the video is still loading
        start()
        await browser.wait(50)
        report({ errors: browser.errors, overlay: overlayShown(), paused })
    """, attractor="attractor.mp4")
    assert result == {"errors": [], "overlay": False, "paused": True}
