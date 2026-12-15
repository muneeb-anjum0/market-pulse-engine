"""Rendered UI structure for source telemetry and secondary analytics access."""
from bs4 import BeautifulSoup
from fastapi.testclient import TestClient
from services.api.main import app


def page():
    return BeautifulSoup(TestClient(app).get('/').text,'html.parser')


def test_marquee_has_two_opposing_tracks_and_hidden_duplicate_groups():
    html=page()
    rows=html.select('#landing-sources > .marquee-row')
    assert len(rows)==2
    assert rows[0].select_one('.marquee-left')
    assert rows[1].select_one('.marquee-right')
    for row in rows:
        groups=row.select('.marquee-group')
        assert len(groups)==2
        assert not groups[0].has_attr('aria-hidden')
        assert groups[1]['aria-hidden']=='true'
    assert not html.select('#landing-sources a, #landing-sources button')
    assert html.select_one('#refresh-sources')['aria-label']=='Refresh source counts'


def test_analytics_action_is_inside_the_hardware_popover():
    html=page()
    trigger=html.select_one('#open-trends')
    assert trigger.find_parent(id='hardware-card')
    assert trigger['aria-controls']=='trends-drawer'
    assert trigger['aria-keyshortcuts']=='Shift+T'
    assert trigger.get_text(' ',strip=True).startswith('Open Live Sources & Trends')
    assert html.select_one('header #history-trigger')
    assert html.select_one('header #updated-at')
    assert html.select_one('header #hardware').get_text(strip=True)=='Razer GTX 1060'


def test_history_uses_a_compact_frosted_daylight_vault():
    html = page()
    dialog = html.select_one('#thread-vault[aria-labelledby="vault-title"]')
    css = html.style.get_text()
    assert dialog.select_one('#vault-title').get_text(strip=True) == 'History'
    assert 'Thread Vault' not in dialog.get_text()
    assert 'backdrop-filter: blur(26px) saturate(155%)' in css
    assert 'background: rgba(250,253,251,.78)' in css
    assert 'height: fit-content; max-height: min(76dvh, 720px)' in css
    assert '.vault-row { display: flex; gap: 8px; min-height: 46px' in css
    source = TestClient(app).get('/').text
    assert 'open.append(title);' in source
    assert 'details.append(modeLabel, node("time", "", age));' in source
    assert 'vault-preview' not in source
    assert '.vault-mode.summary' in css
    assert 'No conversations match that search.' in TestClient(app).get('/').text


def test_send_button_uses_an_upright_decorative_svg():
    html=page()
    icon=html.select_one('#send > svg.send-icon')
    assert icon and icon['viewbox']=='0 0 24 24'
    assert icon['aria-hidden']=='true'
    assert icon.select_one('path')['d']=='M12 20V4M5 11l7-7 7 7'
    assert not html.select('#send span')


def test_response_modes_are_an_exclusive_labeled_segmented_control():
    html=page()
    group=html.select_one('.mode-switch[role="group"]')
    assert group['aria-label']=='Response mode'
    assert group['data-mode']=='instant'
    assert group.select_one('#instant-mode')['aria-pressed']=='true'
    assert group.select_one('#mode-toggle')['aria-pressed']=='false'
    assert len(group.select('button'))==2
    assert group.select_one('.mode-slider')['aria-hidden']=='true'
    assert not group.select('.ai-indicator, i')
    assert not html.select('#perspective-menu .perspective-dot, #perspective-menu i')


def test_vantage_browser_title_and_daylight_canvas():
    html = page()
    assert html.title.string == 'Vantage | Local Razer Intelligence'
    assert html.select_one('meta[name="theme-color"]')['content'] == '#FAFAFA'


def test_daylight_theme_sets_the_browser_canvas_color():
    html=page()
    assert html.select_one('meta[name="theme-color"]')['content']=='#FAFAFA'


def test_overview_uses_editorial_type_and_a_hairline_divider():
    html = page()
    css = html.style.get_text()
    assert 'border-bottom: 1px solid #E5E7EB' in css
    assert '.overview-callout p {' in css
    assert 'line-height: 1.65' in css
    assert 'border-left: 3px solid var(--emerald)' not in css


def test_coverage_tone_uses_a_focusable_inline_count_strip():
    source = TestClient(app).get('/').text
    assert 'trigger.tabIndex = 0' in source
    assert 'popup.setAttribute("role", "tooltip")' in source
    assert '.coverage-tone:focus-within .tone-popover' in source
    assert 'max-width 240ms cubic-bezier(0.22,1.15,0.36,1)' in source
    assert 'tone-count-positive { color: #059669; }' in source
    assert 'tone-pip' not in source
    assert 'tone-spectrum' not in source
    assert 'tone-ring' not in source


def test_sources_use_links_and_send_has_no_magnetic_pointer_handler():
    source = TestClient(app).get('/').text
    assert 'node("p", "source-links")' in source
    assert '$("send").onpointermove' not in source


def test_source_links_have_readable_sentiment_colors():
    css = page().style.get_text()
    assert '.source-tone-positive { color: #059669; }' in css
    assert '.source-tone-negative { color: #DC2626; }' in css
    assert '.source-tone-neutral { color: #4B5563; }' in css


def test_summary_header_expands_the_tally_alongside_metadata():
    source = TestClient(app).get('/').text
    assert 'AI Summary' in source
    assert 'AI Synthesis' not in source
    assert 'metadata.append(drawer)' in source
    assert 'max-width 240ms cubic-bezier(0.22,1.15,0.36,1)' in source
    assert 'if (index) element.append(", ");' in source


def test_dock_has_compact_persisted_modes_and_summary_filter():
    html = page()
    assert html.select_one('#mode-toggle').get_text(strip=True) == 'AI Summary'
    assert 'GTX 1060' not in html.select_one('#composer').get_text()
    assert html.select_one('#composer canvas#electric-trace')['aria-hidden'] == 'true'
    source = TestClient(app).get('/').text
    assert 'localStorage.setItem("vantage_query_mode", mode)' in source
    assert 'localStorage.getItem("vantage_query_mode")' in source
