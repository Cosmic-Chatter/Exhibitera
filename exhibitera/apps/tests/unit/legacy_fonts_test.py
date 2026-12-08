"""Verify that definitions using the Open Sans fonts bundled before Ex6.1 show in the matching Noto Sans style.

Ex6.1 removed the Open Sans files and maps the old font paths to Noto Sans. Only paths written exactly as Ex6.0 wrote
them ('/_fonts/OpenSans-Bold.ttf') were mapped. Definitions first made in Ex5 store '../_fonts/OpenSans-Bold.ttf',
and the Ex6.0 InfoStation default was spelled 'OpenSans-SemiboldItalic.ttf'. Those were loaded from the removed files
under a font name with no fallback, so they showed in the browser's default serif font.
"""

# Standard modules
import json

# Third-party modules
import pytest

# Exhibitera modules
from exhibitera.common.tests import page_scripts

pytestmark = page_scripts.needs_node

NOTO_SANS = "/_fonts/Noto/NotoSans-VariableFont_wdth,wght.ttf"
NOTO_SANS_ITALIC = "/_fonts/Noto/NotoSans-Italic-VariableFont_wdth,wght.ttf"

# The fonts from a Media Browser definition first made in Ex5 and last saved in Ex6.0
MEDIA_BROWSER_FONTS = {"Lightbox_caption": "../_fonts/OpenSans-Regular.ttf",
                       "Lightbox_credit": "../_fonts/OpenSans-LightItalic.ttf",
                       "Lightbox_title": "../_fonts/OpenSans-Bold.ttf",
                       "Title": "../_fonts/OpenSans-Bold.ttf",
                       "filter_label": "../_fonts/OpenSans-Bold.ttf",
                       "filter_text": "../_fonts/OpenSans-Regular.ttf"}


def run_with_common(script: str) -> dict:
    """Run script with the shared app module imported as `common`. The script can read the root CSS variables
    the module sets from `rootStyle`."""

    return page_scripts.run(f"""
        globalThis.server = () => ({{ body: {{ success: false }} }})
        globalThis.FontFace = class {{ constructor (family, source) {{ this.family = family }} }}
        document.fonts = {{ add () {{}} }}
        const rootStyle = {{}}
        document.documentElement.style.setProperty = (name, value) => {{ rootStyle[name] = value }}
        console.log = () => {{}}
        console.warn = () => {{}}
        const common = await import({page_scripts.module_url("apps/js/exhibitera_app_common.js")})
        {script}
    """)


@pytest.mark.parametrize("font_path, expected", [
    # Ex6.0
    ("/_fonts/OpenSans-Bold.ttf", {"path": NOTO_SANS, "axes": {"wght": 700, "wdth": 100}}),
    # Ex5
    ("../_fonts/OpenSans-Bold.ttf", {"path": NOTO_SANS, "axes": {"wght": 700, "wdth": 100}}),
    ("../../_fonts/OpenSans-LightItalic.ttf", {"path": NOTO_SANS_ITALIC, "axes": {"wght": 300, "wdth": 100}}),
    # The Ex6.0 InfoStation default quote font
    ("/_fonts/OpenSans-SemiboldItalic.ttf", {"path": NOTO_SANS_ITALIC, "axes": {"wght": 600, "wdth": 100}}),
    # Fonts that aren't bundled Open Sans files are kept as they are
    ("/content/OpenSans-Bold.ttf", {"path": "/content/OpenSans-Bold.ttf", "axes": {}}),
    ("../content/MyFont.ttf", {"path": "../content/MyFont.ttf", "axes": {}}),
])
def test_legacy_font_paths_are_mapped_to_noto_sans(font_path, expected):
    result = run_with_common(f"report(common.normalizeFontDefinition({json.dumps(font_path)}))")

    assert result == expected


def test_ex5_media_browser_fonts_use_noto_sans():
    result = run_with_common(f"""
        common.configureFonts({json.dumps(MEDIA_BROWSER_FONTS)})
        const fonts = {{}}
        for (const key of {json.dumps(list(MEDIA_BROWSER_FONTS))}) {{
          fonts[key] = [rootStyle['--' + key + '-font'], rootStyle['--' + key + '-font-axes']]
        }}
        report(fonts)
    """)

    assert result == {"Lightbox_caption": ["var(--font-stack-sans)", '"wght" 400, "wdth" 100'],
                      "Lightbox_credit": ["var(--font-stack-sans)", '"wght" 300, "wdth" 100'],
                      "Lightbox_title": ["var(--font-stack-sans)", '"wght" 700, "wdth" 100'],
                      "Title": ["var(--font-stack-sans)", '"wght" 700, "wdth" 100'],
                      "filter_label": ["var(--font-stack-sans)", '"wght" 700, "wdth" 100'],
                      "filter_text": ["var(--font-stack-sans)", '"wght" 400, "wdth" 100']}


def test_custom_fonts_fall_back_to_noto_sans():
    # If a custom font's file can't be loaded, the text shows in Noto Sans rather than the browser's default font
    result = run_with_common("""
        common.configureFonts({ Title: { path: '/content/MyFont.ttf', axes: {} } })
        report(rootStyle['--Title-font'])
    """)

    assert result == "Title, var(--font-stack-sans)"
