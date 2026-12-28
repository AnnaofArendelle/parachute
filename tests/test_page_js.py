"""The scripts Parachute runs in pages parse as JavaScript (with node, when it is installed; no browser)."""

import shutil
import subprocess

import pytest

from parachute import browser


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_every_page_script_parses(tmp_path):
    scripts = {"observe": browser.OBSERVE_JS, "find": browser.FIND_JS, "point": browser.POINT_JS,
               "same_tab": browser.SAME_TAB_JS, "quiet": browser.QUIET_JS, "busy": browser.BUSY_JS, "change": browser.CHANGE_JS, "state": browser.STATE_JS, "wait_text": browser.WAIT_TEXT_JS, "find_any": browser.FIND_ANY_JS, "mask": browser.MASK_JS, "scroll_box": browser.SCROLL_BOX_JS, "pressed": browser.PRESSED_JS,
               "geometry": "(() => {" + browser.GEOMETRY_JS + "})"}
    for name, js in scripts.items():
        path = tmp_path / f"{name}.js"
        path.write_text(f"const f = {js};\n")
        check = subprocess.run(["node", "--check", str(path)], capture_output=True, text=True)
        assert check.returncode == 0, f"{name}: {check.stderr}"


def node(js: str) -> str:
    out = subprocess.run(["node", "-e", js], capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    return out.stdout.strip()


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_a_field_s_autocomplete_names_a_secret_before_any_label_word():
    # "Credit, debit, or gift card number" with autocomplete=cc-number is a card number, whatever "gift" says.
    js = "const window = {};" + browser.SECRET_JS + """;
    const f = (o) => window.__pcSecret({tagName: 'INPUT', type: o.type || 'text', name: '', id: '', placeholder: '',
      getAttribute: (k) => k === 'autocomplete' ? (o.ac || null) : null, labels: o.label ? [{innerText: o.label}] : []});
    console.log(JSON.stringify([f({ac: 'cc-number', label: 'Credit, debit, or gift card number'}),
      f({ac: 'one-time-code', label: 'Promo code'}), f({label: 'Gift card number'}), f({label: 'Promo code'}),
      f({label: 'Card number'}), f({type: 'password'})]));"""
    assert node(js) == '["card-number","one-time-code","","","card-number","password"]'


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_the_focused_element_is_found_inside_frames_and_shadow_roots():
    js = "const window = {}; const document = {};" + """
    const field = {tagName: 'INPUT'};
    const host = {tagName: 'X-FORM', shadowRoot: {activeElement: field}};
    const frame = {tagName: 'IFRAME', contentDocument: {activeElement: host}};
    document.activeElement = frame;
    const focused = (() => {""" + browser.GEOMETRY_JS + """; return focused; })();
    console.log(focused() === field);"""
    assert node(js) == "true"


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_enter_in_a_field_names_the_forms_submit_button_even_one_outside_the_form():
    js = "const window = {}; const document = {};" + """
    const send = {tagName: 'BUTTON', innerText: 'Post', matches: (q) => q.includes('button[type=submit]')};
    const field = {tagName: 'TEXTAREA', isContentEditable: false, matches: () => false, closest: () => null, getAttribute: () => null, placeholder: 'Your post', form: {elements: [field0(), send]}};
    function field0() { return {tagName: 'INPUT', matches: () => false}; }
    const box = {tagName: 'DIV', isContentEditable: true, matches: () => false, closest: () => null, getAttribute: () => 'Search help', form: null};
    const press = """ + browser.PRESSED_JS + """;
    document.activeElement = box;
    console.log(JSON.stringify([press(null), (document.activeElement = field, press(null))]));"""
    assert node(js) == ('[{"label":"","editable":true,"form":false,"search":true,"signin":false},{"label":"Post","editable":true,"form":true,"search":false,"signin":false}]')


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_waiting_for_a_text_finds_it_inside_a_same_origin_frame():
    js = """const frameDoc = {body: {innerText: 'Order placed, thank you'}, querySelectorAll: () => []};
    const document = {body: {innerText: 'Checkout'}, querySelectorAll: () => [{contentDocument: frameDoc}]};
    (""" + browser.WAIT_TEXT_JS + """)('order placed', 100).then((ok) => console.log(ok));"""
    assert node(js) == "true"


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_the_box_to_scroll_is_found_through_a_shadow_root_with_its_own_styles():
    js = """const window = {}; const innerHeight = 800;
    const style = (o) => ({overflowY: o});
    const view = {getComputedStyle: (el) => style(el.overflow)};
    const doc = {defaultView: view};
    const box = {tagName: 'DIV', overflow: 'auto', scrollHeight: 900, clientHeight: 240, ownerDocument: doc,
                 parentElement: null};
    const host = {tagName: 'CHAT-PANE', overflow: 'visible', scrollHeight: 240, clientHeight: 240, ownerDocument: doc,
                  parentElement: null, getRootNode: () => ({})};
    const msg = {tagName: 'P', overflow: 'visible', scrollHeight: 20, clientHeight: 20, ownerDocument: doc,
                 parentElement: null, getRootNode: () => ({host: box})};
    const document = {documentElement: {}, elementFromPoint: () => msg};
    console.log((""" + browser.SCROLL_BOX_JS + """)(10, 10));"""
    assert node(js) == "240"


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_a_picture_is_last_to_match_a_name_a_link_also_has():
    # Pictures with alt text are numbered so one can be hovered by number; a click by name still goes to the link.
    js = """const innerHeight = 800, window = {}, document = {querySelector: () => null};
    const el = (tag, text, alt) => ({tagName: tag, innerText: text, alt, isConnected: true, labels: null,
      ownerDocument: {defaultView: {}}, getAttribute: () => null, getBoundingClientRect: () => ({top: 0, bottom: 10})});
    window.__pc = [el('IMG', '', 'View profile'), el('A', 'View profile'), el('IMG', '', 'User Avatar')];
    const find = """ + browser.FIND_JS + """;
    console.log(JSON.stringify([find('View profile', 'any'), find('User Avatar', 'any'), find('View', 'exact'),
      find('View', 'any')]));"""
    assert node(js) == "[1,2,-1,1]"


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_a_form_aimed_at_a_frame_of_the_page_stays_there_and_one_aimed_at_a_window_opens_here():
    # A tracker's hidden form, posted to its own frame, was sent to the tab and replaced the page being read.
    js = """const window = {}; const navigator = {}; const location = {href: 'https://shop.test/'};
    const addEventListener = () => {}; const sent = [];
    class HTMLFormElement { constructor(t) { this.t = t; } getAttribute() { return this.t; } set target(t) { this.t = t; }
      submit() { sent.push(this.t); } }
    const document = {querySelectorAll: () => [{name: 'fb123'}]};
    """ + browser.SAME_TAB_JS + """;
    for (const t of ['fb123', '_blank', 'popup', null]) new HTMLFormElement(t).submit();
    console.log(JSON.stringify(sent));"""
    assert node(js) == '["fb123","_self","_self","_self"]'


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_the_mark_of_a_page_moves_with_a_field_an_amount_or_a_reload_and_not_with_a_secret():
    js = """const field = (value, secret) => ({tagName: 'INPUT', type: 'text', value, secret, matches: () => true, getAttribute: () => null});
    const mark = (origin, city, card, text) => { globalThis.window = {__pcSecret: (el) => el.secret ? 'card-number' : '', location:
      {href: 'https://shop.test/pay'}, performance: {timeOrigin: origin}, document: {body: {innerText: text},
      querySelectorAll: () => [field(city), field(card, true)]}}; return (""" + browser.STATE_JS + """)(); };
    const was = mark(1, 'Rome', '', 'Total $12.50 in 3 min');
    console.log(JSON.stringify([mark(1, 'Rome', '4242', 'Total $12.50 in 2 min'), mark(2, 'Rome', '', 'Total $12.50'),
      mark(1, '', '', 'Total $12.50'), mark(1, 'Rome', '', 'Total $14.50')].map((m) => m === was)));"""
    assert node(js) == "[true,false,false,false]"


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_a_radio_drawn_by_its_label_and_a_heading_a_script_made_clickable_are_numbered_and_hidden_text_is_left_out():
    # USGS draws its radios with the label's style and gives the input no width: none was listed, so none was clicked.
    # Its "Output Options" heading opens a section and is no button. A shop's closed cart drawer keeps its box: its
    # "Checkout" was read as if one could press it.
    js = """globalThis.innerWidth = 800; globalThis.innerHeight = 600; globalThis.scrollY = 0;
    globalThis.location = {href: 'https://quake.test/'};
    const box = (w) => () => ({x: 0, y: 0, width: w, height: 20});
    const text = (s) => ({nodeType: 3, textContent: s});
    globalThis.getComputedStyle = (e) => ({visibility: 'visible', cursor: 'auto', ...e.css});
    const el = (tagName, o) => ({nodeType: 1, ownerDocument: {}, querySelector: () => null, tagName, className: '', textContent: 'x', childNodes: [], getAttribute: () => null,
      matches: () => false, getBoundingClientRect: box(100), ...o});
    const label = (s, w, checked) => el('LABEL', {control: {type: 'radio', checked, getBoundingClientRect: box(w)}, childNodes: [text(s)]});
    globalThis.window = globalThis; globalThis.document = {title: 'Q', documentElement: {scrollHeight: 600},
      body: el('BODY', {childNodes: [label('World', 0, true), label('U.S.', 0, false), label('Plain', 12, false),
        el('H2', {css: {cursor: 'pointer'}, textContent: 'Output Options', childNodes: [text('Output Options')]}),
        el('DIV', {css: {visibility: 'hidden'}, childNodes: [text('Checkout'), el('P', {childNodes: [text('Shown')]})]})]})};
    const r = (""" + browser.OBSERVE_JS + """)(); console.log(JSON.stringify([r.text, r.elements.length]));"""
    assert node(js) == r'["[0 radio checked]World\n[1 radio]U.S.\nPlain\n## [2]Output Options\nShown\n",3]'


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_a_button_in_a_custom_element_goes_by_the_text_between_its_tags():
    # A shop's "One-Time Purchase": the button is in a shadow root and its text is not, so it had no name.
    js = """const window = {}; const document = {};
    const button = (host) => ({innerText: '', getAttribute: () => null, querySelector: () => null, getRootNode: () => ({host})});
    const nameOf = (() => {""" + browser.GEOMETRY_JS + """; return nameOf; })();
    console.log(JSON.stringify([nameOf(button({innerText: ' One-Time Purchase '})), nameOf(button({innerText: 'x'.repeat(61)})),
      nameOf(button(undefined))]));"""
    assert node(js) == '["One-Time Purchase","",""]'


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_a_click_on_the_box_around_a_hidden_radio_is_no_hit():
    # A shop hides its size radios in a pixel: a size was clicked, nothing changed, and the wrong size went in the cart.
    js = """globalThis.window = globalThis; globalThis.innerWidth = 800; globalThis.innerHeight = 600; let top;
    globalThis.document = {elementFromPoint: () => top}; globalThis.location = {href: 'https://shop.test/'};
    const label = {contains: (e) => e === label}, view = globalThis;
    const el = (type) => ({type, tagName: 'INPUT', labels: [label], isConnected: true, ownerDocument: {defaultView: view}, contains: () => false,
      closest: () => null, matches: () => false, getAttribute: () => null, querySelector: () => null,
      getBoundingClientRect: () => ({x: 5, y: 5, top: 5, left: 5, right: 6, bottom: 6, width: 1, height: 1})});
    const box = {tagName: 'FIELDSET', contains: () => true}, hit = (e, t) => { window.__pc = [e]; top = t; return (""" + browser.POINT_JS + """)(0).hit; };
    const radio = el('radio');
    console.log(JSON.stringify([hit(radio, box), hit(radio, label), hit(radio, radio), hit(el('text'), box)]));"""
    assert node(js) == "[false,true,true,true]"


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_a_button_signs_in_when_the_password_field_is_in_its_form_whatever_its_label_says():
    # Words missed "Einloggen" and "Se connecter", and stopped the link "Zurück zum Login" instead. On Reddit each field
    # sits in a shadow root of its own, whose host is in the form.
    js = """const window = {}, view = {};
    const page = (fields, hosts = []) => ({defaultView: view, querySelectorAll: (q) => q === '*' ? hosts : fields});
    const at = (doc, form, kind = 'button') => ({ownerDocument: doc, checkVisibility: () => true, getRootNode: () => doc,
      closest: () => form, matches: (q) => q.includes(kind)});
    const signsIn = (() => {""" + browser.GEOMETRY_JS + """; return signsIn; })();
    const login = {}, search = {}, out = [];
    const inForm = page([]); inForm.querySelectorAll = page([at(inForm, login)]).querySelectorAll;
    out.push(signsIn(at(inForm, login)), signsIn(at(inForm, search)), signsIn(at(inForm, null)), signsIn(at(inForm, login, 'a[href]')));
    const loose = page([]); loose.querySelectorAll = page([at(loose, null)]).querySelectorAll;
    out.push(signsIn(at(loose, null)), signsIn(at(loose, search)));
    const outer = page([]), host = at(outer, login), shadow = {host};
    shadow.querySelectorAll = page([{...at(outer, null), getRootNode: () => shadow}]).querySelectorAll;
    host.shadowRoot = shadow; outer.querySelectorAll = page([], [host]).querySelectorAll;
    out.push(signsIn(at(outer, login)), signsIn(at(outer, search)), signsIn(at(page([]), login)));
    console.log(JSON.stringify(out));"""
    assert node(js) == "[true,false,false,false,true,false,true,false,false]"
