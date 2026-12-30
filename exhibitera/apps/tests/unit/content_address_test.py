"""Verify the addresses that pages use to load the files in the content folder.

A filename can include characters that have a meaning in an address. Everything after a # was dropped, and a % followed
by two hexadecimal digits was decoded into another character, so those files were never found.
"""

# Standard modules
import json
import re

# Third-party modules
import pytest

# Exhibitera modules
from exhibitera.common.tests import page_scripts

APPS = page_scripts.EXHIBITERA_DIR / "apps"
AWKWARD = "Exhibit #3 100%25 (a) \"b\".jpg"
ENCODED = "Exhibit%20%233%20100%2525%20(a)%20%22b%22.jpg"

# Adding a filename to an address without encoding it
UNENCODED = re.compile(r"""content/(['"`]\s*\+|\$\{)|/files/(['"`]\s*\+\s*|\$\{)(?!\s|encodeURIComponent\(|encodedName)""")


def app_scripts() -> list:
    return [path for path in APPS.glob("**/*.js")
            if path.relative_to(APPS).parts[0] not in ("static", "_static", "content", "temp", "tests")
            and "@" not in path.name and ".min." not in path.name]


def test_apps_encode_filenames_in_addresses():
    # Use contentURL() from common/files.js, or encodeURIComponent() for the /files/ endpoints
    found = [f"{path.relative_to(APPS)}:{number}"
             for path in app_scripts()
             for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
             if UNENCODED.search(line) and "not an address" not in line]

    assert found == []


@page_scripts.needs_jsdom
@pytest.mark.parametrize("filename, expected", [
    ("photo.jpg", "/content/photo.jpg"),
    ("My photo, 2.jpg", "/content/My%20photo,%202.jpg"),
    (AWKWARD, "/content/" + ENCODED),
    ("folder/a#b.jpg", "/content/folder/a%23b.jpg"),
    ("folder\\a.jpg", "/content/folder/a.jpg"),  # From Apps on Windows
])
def test_content_url(filename, expected):
    result = page_scripts.run(f"""
        const files = await import({page_scripts.module_url("common/files.js")})
        report(files.contentURL({json.dumps(filename)}))
    """)

    assert result == expected


def run_app_page(page: str, script: str, definition: dict | None = None) -> dict:
    return page_scripts.run(f"""
        const definition = {json.dumps(definition)}
        globalThis.server = (method, url) => {{
          const path = new URL(url).pathname
          if (path === '/internal/system/configuration') return {{ body: {{ app: {{}}, system: {{ standalone: true }} }} }}
          if (path.endsWith('/definitions/def-A/load')) return {{ body: {{ success: true, definition }} }}
          if (path === '/internal/files/availableContent') return {{ body: {{ success: true, content: [] }} }}
          return {{ body: {{ version: {{}}, success: false }} }}
        }}
        console.log = () => {{}}
        console.warn = () => {{}}
        console.error = () => {{}}
        const search = definition == null ? '' : '?standalone=true&definition=def-A'
        const window = await browser.openPage('apps', {json.dumps(page)}, {{ search }})
        await browser.wait(500)
        const extra = {{}}
        {script}
        report({{ errors: browser.errors, ...extra }})
    """, browser="page")


@page_scripts.needs_jsdom
def test_background_images():
    # An unquoted CSS address can't contain spaces or parentheses, and Word Cloud's pages are in a deeper folder
    result = run_app_page("infostation/index.html", f"""
        const common = await import({page_scripts.module_url("apps/js/exhibitera_app_common.js")})
        const root = window.document.documentElement
        common.setBackground({{ mode: 'image', image: {json.dumps(AWKWARD)} }}, root)
        extra.background = root.style.getPropertyValue('--background-color')
    """)

    assert result == {"errors": [], "background": f'url("/content/{ENCODED}")'}


@page_scripts.needs_jsdom
def test_media_browser_image_attractor():
    # This was loaded from /media_browser/content, which doesn't exist
    definition = {"uuid": "def-A", "name": "A", "app": "media_browser", "language_order": ["en"],
                  "languages": {"en": {"code": "en", "display_name": "English", "content": {}, "default": True}},
                  "content": {}, "content_order": [], "attractor": AWKWARD,
                  "style": {"color": {}, "font": {}, "layout": {}, "text_size": {}}}
    result = run_app_page("media_browser/index.html", """
        extra.path = new URL(window.document.getElementById('attractorImage').src).pathname
    """, definition)

    assert result == {"errors": [], "path": "/content/" + ENCODED}


@page_scripts.needs_jsdom
def test_videos_in_text():
    # The name in the address is already encoded. Encoding it again meant a video with a space had no size. The poster
    # was requested from the external API, which doesn't have thumbnails.
    result = run_app_page("infostation/index.html", f"""
        globalThis.IntersectionObserver = class {{ observe () {{}} disconnect () {{}} }}
        const markdown = await import({page_scripts.module_url("apps/js/exhibitera_app_markdown.js")})
        const el = markdown.formatMarkdownImages(markdown.formatText('![left 50%](/content/Dig%20%233.mp4)'))
        const video = el.querySelector('video')
        extra.src = new URL(video.src).pathname
        extra.poster = new URL(video.poster, video.src).pathname.startsWith('/internal/files/Dig%20%233.mp4/thumbnail/')
        await browser.wait(50)
        extra.details = browser.requests.map((r) => new URL(r.url).pathname).filter((p) => p.endsWith('/videoDetails'))
    """)

    assert result == {"errors": [], "src": "/content/Dig%20%233.mp4", "poster": True,
                      "details": ["/internal/files/Dig%20%233.mp4/videoDetails"]}
