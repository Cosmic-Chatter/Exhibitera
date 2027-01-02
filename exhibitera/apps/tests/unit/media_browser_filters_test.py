"""Test Media Browser's filters, and the message that shows when nothing matches them."""

# Standard modules
import json

# Third-party modules
import pytest

# Exhibitera modules
from exhibitera.common.tests import page_scripts

pytestmark = page_scripts.needs_jsdom

# The artist and decade of each item. The last one doesn't have a file.
ITEMS = [("Monet", "1870s"), ("Monet ", "1880s"), ("Degas", "1870s"), ("", " "), ("Renoir", "1890s")]


def make_definition(lang: str = "en-us", **language_changes) -> dict:
    """Return a definition with two filters. language_changes are made to its only language."""

    uuids = [f"i{number}" for number in range(len(ITEMS))]
    return {
        "uuid": "def-A", "name": "Art", "app": "media_browser", "language_order": [lang],
        "languages": {lang: {"code": lang, "display_name": lang, "content": {uuid: {"title": uuid} for uuid in uuids},
                             "filter_order": ["artist", "decade"],
                             "filters": {"artist": {"uuid": "artist", "display_name": "Artist"},
                                         "decade": {"uuid": "decade", "display_name": "Decade"}}, **language_changes}},
        "content": {uuid: {"uuid": uuid, "filename": "" if uuid == uuids[-1] else f"{uuid}.jpg", "custom_thumbnail": "",
                           "filter_data": {"artist": {"uuid": "artist", "value": artist},
                                           "decade": {"uuid": "decade", "value": decade}}}
                    for uuid, (artist, decade) in zip(uuids, ITEMS)},
        "content_order": uuids, "behavior": {}, "attractor": "",
        "style": {"background": {"mode": "color", "color": "#fff"}, "color": {}, "font": {}, "layout": {},
                  "text_size": {}}
    }


def run(page: str, definition: dict, script: str) -> dict:
    """Open the definition in the app (index) or on the setup page (setup) and run script."""

    configuration = {"app": {"definition": "def-A"}, "system": {"standalone": True, "remote_display": True}}
    return page_scripts.run(f"""
        const definition = {json.dumps(definition)}
        const other = {json.dumps(make_definition() | {"uuid": "def-B"})}
        globalThis.server = (method, url) => {{
          const {{ pathname }} = new URL(url)
          if (pathname === '/internal/system/configuration') return {{ body: {json.dumps(configuration)} }}
          if (pathname.startsWith('/internal/definitions/app/')) {{
            return {{ body: {{ success: true, definitions: {{ 'def-A': definition, 'def-B': other }} }} }}
          }}
          if (pathname.startsWith('/internal/definitions/')) return {{ body: {{ success: true, definition }} }}
          return {{ body: {{ version: {{}}, success: true, content: [] }} }}
        }}
        console.log = () => {{}}
        console.warn = () => {{}}
        const window = await browser.openPage('apps', 'media_browser/{page}.html', {{ search: '?definition=def-A' }})
        const byID = (id) => window.document.getElementById(id)
        const all = (selector) => [...window.document.querySelectorAll(selector)]
        const ready = () => all('{".cardCol" if page == "index" else "#defineFiltersContent .card"}').length > 0
        for (let i = 0; i < 60 && !ready(); i++) await browser.wait(50)
        await browser.wait(100)
        const options = (uuid) => all(`.filter-group[data-uuid="${{uuid}}"] .filter-entry`)
        const names = (uuid) => options(uuid).map((option) => option.textContent)
        const isChosen = (option) => option.getAttribute('aria-pressed') === 'true'
        const chosen = () => all('.filter-entry').filter(isChosen).map((option) => option.textContent)
        const filter = async (uuid, ...values) => {{
          // Press the options of a filter until only these are chosen
          for (const option of options(uuid)) {{
            if (isChosen(option) !== values.includes(option.textContent)) option.click()
          }}
          await browser.wait(350) // The grid fades out first
          return [all('.cardCol').length, byID('noMatchesMessage')?.innerHTML ?? null]
        }}
        const extra = {{}}
        {script}
        report({{ errors: browser.errors, ...extra }})
    """, browser="page")


def test_choices_come_from_the_items_in_the_grid():
    result = run("index", make_definition(), """
        extra.labels = all('.filter-label').map((label) => label.textContent)
        extra.artist = names('artist')
        extra.decade = names('decade')
        extra.monet = await filter('artist', 'Monet')
        extra.all = await filter('artist')
    """)
    assert result == {"errors": [], "labels": ["Artist", "Decade"], "artist": ["Degas", "Monet"],
                      "decade": ["1870s", "1880s"], "monet": [2, None], "all": [4, None]}


def test_several_options_can_be_chosen():
    # Items need one of the options from every filter that is set
    result = run("index", make_definition(), """
        extra.artists = await filter('artist', 'Monet', 'Degas')
        extra.oneDecade = await filter('decade', '1870s')
        extra.bothDecades = await filter('decade', '1870s', '1880s')
        extra.chosen = chosen()
        extra.oneArtist = await filter('artist', 'Degas')
    """)
    assert result == {"errors": [], "artists": [3, None], "oneDecade": [2, None], "bothDecades": [3, None],
                      "chosen": ["Degas", "Monet", "1870s", "1880s"], "oneArtist": [1, None]}


def test_the_menu_shows_how_many_items_match():
    # The total leaves out the item without a file
    result = run("index", make_definition(), """
        const count = () => byID('filterCount').textContent
        extra.counts = [count()]
        await filter('artist', 'Monet', 'Degas')
        extra.counts.push(count())
        await filter('decade', '1880s')
        extra.counts.push(count())
        await filter('artist', 'Degas')
        extra.counts.push(count())
        byID('clearFiltersButton').click()
        extra.counts.push(count())
    """)
    assert result == {"errors": [], "counts": ["4/4", "3/4", "1/4", "0/4", "4/4"]}


def test_the_clear_button_turns_off_every_option():
    result = run("index", make_definition(), """
        const button = byID('clearFiltersButton')
        extra.enabled = [!button.disabled]
        await filter('artist', 'Monet', 'Degas')
        await filter('decade', '1880s')
        extra.enabled.push(!button.disabled)
        button.click()
        await browser.wait(350)
        extra.enabled.push(!button.disabled)
        extra.after = [all('.cardCol').length, chosen()]
    """)
    assert result == {"errors": [], "enabled": [False, True, False], "after": [4, []]}


def test_the_filters_are_cleared_when_the_guest_leaves():
    definition = make_definition() | {"inactivity_timeout": 1}
    result = run("index", definition, """
        const isOpen = () => byID('filterOptions').classList.contains('show')
        byID('filterDropdownButton').click()
        await filter('artist', 'Degas')
        extra.before = [isOpen(), chosen()]
        await browser.wait(1500)
        extra.after = [isOpen(), chosen(), all('.cardCol').length]
    """)
    assert result == {"errors": [], "before": [True, ["Degas"]], "after": [False, [], 4]}


def test_a_filter_without_values_is_not_shown():
    definition = make_definition()
    for item in definition["content"].values():
        item["filter_data"]["decade"]["value"] = ""
    result = run("index", definition, "extra.labels = all('.filter-label').map((label) => label.textContent)")
    assert result == {"errors": [], "labels": ["Artist"]}


def test_an_item_with_several_values_matches_each_of_them():
    definition = make_definition()
    definition["content"]["i0"]["filter_data"]["artist"]["value"] = ["Monet", " Cassatt ", "", "Monet"]
    result = run("index", definition, """
        extra.artist = names('artist')
        extra.monet = await filter('artist', 'Monet')
        extra.cassatt = await filter('artist', 'Cassatt')
        extra.both = await filter('artist', 'Cassatt', 'Monet') // The item isn't shown twice
    """)
    assert result == {"errors": [], "artist": ["Cassatt", "Degas", "Monet"], "monet": [2, None],
                      "cassatt": [1, None], "both": [2, None]}


def test_the_message_shows_only_when_nothing_matches():
    result = run("index", make_definition(no_matches_text="Nothing here"), """
        extra.one = await filter('artist', 'Degas')
        extra.none = await filter('decade', '1880s')
        extra.some = await filter('artist', 'Monet')
    """)
    assert result == {"errors": [], "one": [1, None], "none": [0, "Nothing here"], "some": [1, None]}


@pytest.mark.parametrize("lang, changes, expected", [
    ("en-us", {}, None),
    ("fr", {"no_matches_text": "Aucun *résultat*"}, "Aucun <em>résultat</em>"),
    ("en-us", {"no_matches_text": "Try again"}, "Try again"),
    ("en-us", {"no_matches_text": ""}, None)])
def test_the_message_is_set_for_each_language(lang, changes, expected):
    result = run("index", make_definition(lang, **changes), """
        await filter('artist', 'Degas')
        extra.shown = await filter('decade', '1880s')
    """)
    assert result == {"errors": [], "shown": [0, expected]}


def test_an_empty_exhibit_does_not_blame_the_filters():
    definition = make_definition(no_matches_text="Nothing here")
    result = run("index", definition, """
        definition.content_order.length = 0
        extra.shown = await filter('artist')
    """)
    assert result["shown"][1] is None


STYLE = {"color": {"titleColor": "#111111", "noMatchesColor": "#ffcc00"}, "text_size": {"no_matches": 1.5},
         "font": {"no_matches": {"path": "/_fonts/Noto/NotoSerif-VariableFont_wdth,wght.ttf", "axes": {"wght": 400}}}}


@pytest.mark.parametrize("style, expected", [
    # Definitions made before 6.2
    ({"color": {"titleColor": "#111111"}}, ["var(--titleColor)", "var(--font-stack-sans)", '"wght" 700', "0"]),
    (STYLE, ["#ffcc00", "var(--font-stack-serif)", '"wght" 400', "1.5"])])
def test_the_app_uses_the_message_style(style, expected):
    definition = make_definition()
    definition["style"] |= style
    result = run("index", definition, """
        extra.style = ['--noMatchesColor', '--no_matches-font', '--no_matches-font-axes', '--no_matches-font-adjust']
          .map((name) => window.document.documentElement.style.getPropertyValue(name))
    """)
    assert result == {"errors": [], "style": expected}


@pytest.mark.parametrize("style, expected", [
    ({"color": {"titleColor": "#111111"}}, ["#111111", "0"]), ({}, ["#f5f5f0", "0"]), (STYLE, ["#ffcc00", "1.5"])])
def test_the_setup_page_shows_the_message_style(style, expected):
    definition = make_definition()
    definition["style"] |= style
    result = run("setup", definition, """
        extra.style = [byID('colorPicker_noMatchesColor').value, byID('no_matchesTextSizeSlider').value]
        extra.fonts = all('[data-constAFP-path="style>font>no_matches"] .AFP-dropdown-toggle').length
    """)
    assert result == {"errors": [], "style": expected, "fonts": 1}


@pytest.mark.parametrize("lang, changes, expected", [
    ("en-us", {}, ""), ("fr", {"no_matches_text": "Aucun résultat"}, "Aucun résultat")])
def test_the_setup_page_shows_the_message(lang, changes, expected):
    result = run("setup", make_definition(lang, **changes), f"""
        const editor = byID('noMatchesInput_{lang}')
        extra.text = editor.textContent.trim()
        extra.placeholder = editor.style.getPropertyValue('--placeholder')
    """)
    assert result == {"errors": [], "text": expected, "placeholder": '"Example: No matching items"'}


def test_the_message_can_be_set_only_when_there_are_filters():
    result = run("setup", make_definition(), """
        const remove = () => all('#defineFiltersContent .btn-danger')[0].click()
        const editors = []
        for (let i = 0; i < 2; i++) {
          remove()
          editors.push(byID('noMatchesInput_en-us') !== null)
        }
        extra.editors = editors
    """)
    assert result == {"errors": [], "editors": [True, False]}


def test_text_sizes_are_not_carried_over_to_another_definition():
    definition = make_definition()
    definition["style"]["text_size"] = {"filter_label": 1, "filter_text": 1, "no_matches": 1}
    result = run("setup", definition, """
        const sizes = () => ['filter_label', 'filter_text', 'no_matches'].map((name) => byID(name + 'TextSizeSlider').value)
        extra.before = sizes()
        byID('availableDefinitionSelect').value = 'def-B'
        byID('editDefinitionButton').click()
        await browser.wait(500)
        extra.after = sizes()
    """)
    assert result == {"errors": [], "before": ["1", "1", "1"], "after": ["0", "0", "0"]}
