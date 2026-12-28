"""Tab's navigation bookkeeping, driven by recorded CDP event sequences (no browser)."""

import asyncio
import json
import time

import pytest

from parachute import browser
from parachute.browser import SAME_TAB_JS, ActionError, Tab


class EventBus:
    """Stands in for the CDP connection: keeps the handlers Tab registers so a test can fire events."""

    def __init__(self):
        self.handlers: dict[str, list] = {}

    def on(self, method, fn):
        self.handlers.setdefault(method, []).append(fn)
        return lambda: None

    def fire(self, method, sid="S", **params):
        for fn in self.handlers.get(method, []):
            fn(params, sid)


def tab_on(bus):
    tab = Tab(bus, "T", "S", 1280, 800)
    tab._main_frame = "F"
    return tab


def test_a_new_document_counts_as_loaded_at_dom_content_loaded():
    bus = EventBus()
    tab = tab_on(bus)
    bus.fire("Page.frameStartedNavigating", frameId="F", navigationType="differentDocument")
    assert not tab.loaded.is_set() and tab.nav_count == 1
    bus.fire("Page.domContentEventFired")
    assert tab.loaded.is_set()


def test_a_page_restored_from_the_back_forward_cache_counts_as_loaded():
    # Recorded from Chrome going back to a single-page game: no DOMContentLoaded follows, only a stop.
    bus = EventBus()
    tab = tab_on(bus)
    bus.fire("Page.frameStartedNavigating", frameId="F", navigationType="historyDifferentDocument")
    bus.fire("Page.frameStartedLoading", frameId="F")
    assert not tab.loaded.is_set()
    bus.fire("Page.frameStoppedLoading", frameId="F")
    assert tab.loaded.is_set()


def test_a_subframe_that_stops_loading_does_not_end_the_wait():
    bus = EventBus()
    tab = tab_on(bus)
    bus.fire("Page.frameStartedNavigating", frameId="F", navigationType="differentDocument")
    bus.fire("Page.frameStoppedLoading", frameId="ad-frame")
    assert not tab.loaded.is_set()


def test_a_page_whose_timers_never_fire_still_settles():
    # Recorded on a raw JSON file served as text/plain: Chrome never ran the page's setTimeout, so the quiet-DOM
    # wait never answered and the run ended with an error.
    class Silent(EventBus):
        async def send(self, method, params=None, session=None, timeout=30):
            await asyncio.sleep(timeout)
            raise TimeoutError
    tab = tab_on(Silent())
    t = time.perf_counter()
    asyncio.run(tab.settle(max_ms=300, nav_grace_ms=0))
    assert time.perf_counter() - t < 1.5


def test_a_page_dialog_is_answered_safely_and_shown_in_the_next_read():
    # An alert left open blocks every script call to the page, so the next read timed out and the run ended.
    class Bus(EventBus):
        def __init__(self):
            super().__init__()
            self.sent = []

        async def send(self, method, params=None, session=None, timeout=30):
            self.sent.append((method, params))
            return {}

    async def go():
        bus = Bus()
        tab = tab_on(bus)
        bus.fire("Page.javascriptDialogOpening", type="confirm", message="Delete this list?")
        bus.fire("Page.javascriptDialogOpening", type="alert", message="Saved")
        bus.fire("Page.javascriptDialogOpening", sid="other", type="alert", message="not ours")
        await asyncio.sleep(0)
        return bus.sent, tab.dialogs
    sent, dialogs = asyncio.run(go())
    assert sent == [("Page.handleJavaScriptDialog", {"accept": False}), ("Page.handleJavaScriptDialog", {"accept": True})]
    assert dialogs == ['confirm "Delete this list?" (cancelled)', 'alert "Saved" (closed)']


class RecordingCDP(EventBus):
    """Stands in for the browser connection and keeps every command a tab sends."""

    def __init__(self):
        super().__init__()
        self.sent = []

    async def send(self, method, params=None, session=None, timeout=30):
        self.sent.append((method, params or {}))
        self.by_session = getattr(self, "by_session", [])
        self.by_session.append((session, method))
        if "devicePixelRatio" in (params or {}).get("expression", ""):
            return {"result": {"value": 1}}
        return {"Target.createTarget": {"targetId": "T"}, "Target.attachToTarget": {"sessionId": "S"},
                "Page.getFrameTree": {"frameTree": {"frame": {"id": "F"}}},
                "Page.getLayoutMetrics": {"cssContentSize": {"height": 900}},
                "Page.captureScreenshot": {"data": ""}, "Page.getNavigationHistory": {"currentIndex": 0},
                "Runtime.evaluate": {"result": {"value": {"x": 5, "y": 5, "label": "a", "hit": True}}}}.get(method, {})


def test_a_tab_never_takes_the_focus_of_the_screen():
    # Chrome came to the front of a person's screen while runs worked in the background: a run must never ask for
    # focus, open a tab in front, or let a page open a window or the native file picker.
    async def go():
        cdp = RecordingCDP()
        tab = await Tab.open(cdp)
        await tab.mouse_click(5, 5)
        await tab.key("Enter")
        await tab.scroll("down")
        await tab.screenshot(full_page=True)
        await tab.point(0)
        await tab.close()
        return cdp.sent
    sent = asyncio.run(go())
    methods = [m for m, _ in sent]
    assert "Target.activateTarget" not in methods and "Page.bringToFront" not in methods
    assert all(p.get("background") is True and not p.get("newWindow") for m, p in sent if m == "Target.createTarget")
    assert ("Page.setInterceptFileChooserDialog", {"enabled": True}) in sent
    [script] = [p for m, p in sent if m == "Page.addScriptToEvaluateOnNewDocument"]
    assert "window.open" in script["source"] and script["runImmediately"] is True
    assert ("Target.setAutoAttach", {"autoAttach": True, "waitForDebuggerOnStart": True, "flatten": True}) in sent


def test_no_code_asks_chrome_for_focus():
    from pathlib import Path
    src = Path(__file__).resolve().parents[1] / "src" / "parachute"
    for path in [*src.rglob("*.py"), *src.rglob("*.js")]:
        text = path.read_text()
        assert "activateTarget" not in text and "bringToFront" not in text, path
        assert text.count("Target.createTarget") == text.count('"background": True'), path


def test_a_file_chooser_the_page_opens_is_never_shown_and_is_reported():
    bus = RecordingCDP()
    tab = tab_on(bus)
    bus.fire("Page.fileChooserOpened", frameId="F", mode="selectSingle", backendNodeId=7)
    bus.fire("Page.fileChooserOpened", sid="other", frameId="X", mode="selectSingle", backendNodeId=8)
    assert tab.dialogs == ["file chooser (not shown: the native file picker would take the screen)"]


def test_one_confirm_is_accepted_after_an_approved_click_and_any_in_a_run_that_may_act():
    async def go(*kinds, **state):
        bus = RecordingCDP()
        tab = tab_on(bus)
        for k, v in state.items():
            setattr(tab, k, v)
        for kind in kinds:
            bus.fire("Page.javascriptDialogOpening", type=kind, message=f"{kind}?", defaultPrompt="draft")
        await asyncio.sleep(0)
        return [p["accept"] for _, p in bus.sent], tab.dialogs, tab.accept_next
    accepted, dialogs, _ = asyncio.run(go("confirm"))
    assert accepted == [False] and dialogs == ['confirm "confirm?" (cancelled)']
    accepted, dialogs, armed = asyncio.run(go("confirm", "confirm", accept_next=True))   # armed for one dialog
    assert accepted == [True, False] and dialogs[0] == 'confirm "confirm?" (accepted)' and not armed
    accepted, _, _ = asyncio.run(go("confirm", "confirm", accept_dialogs=True))
    assert accepted == [True, True]
    accepted, dialogs, _ = asyncio.run(go("prompt", accept_next=True, accept_dialogs=True))   # a prompt never is
    assert accepted == [False] and dialogs == ['prompt "prompt?" (cancelled)']


def test_a_cross_origin_frame_gets_the_same_guards_and_is_let_run():
    # A frame from another site (a payment or sign-in widget) runs in its own process, out of reach of the tab's own
    # interception: its file input or window.open would still bring Chrome to the front.
    async def go():
        bus = RecordingCDP()
        tab = tab_on(bus)
        bus.fire("Target.attachedToTarget", sessionId="C", targetInfo={"type": "iframe", "targetId": "I"},
                 waitingForDebugger=True)
        bus.fire("Target.attachedToTarget", sessionId="W", targetInfo={"type": "worker", "targetId": "K"},
                 waitingForDebugger=True)
        bus.fire("Target.attachedToTarget", sid="other", sessionId="X", targetInfo={"type": "iframe"})
        await asyncio.sleep(0.01)
        bus.fire("Page.fileChooserOpened", sid="C", frameId="I", mode="selectSingle", backendNodeId=3)
        return bus.by_session, tab.dialogs
    sent, dialogs = asyncio.run(go())
    frame = [m for s, m in sent if s == "C"]
    assert frame == ["Page.enable", "Page.setInterceptFileChooserDialog", "Page.addScriptToEvaluateOnNewDocument",
                     "Target.setAutoAttach", "Runtime.runIfWaitingForDebugger"]
    assert [m for s, m in sent if s == "W"] == ["Runtime.runIfWaitingForDebugger"]
    assert not any(s == "X" for s, _ in sent) and len(dialogs) == 1


def test_an_upload_sets_the_file_input_or_takes_the_file_chooser_a_button_opens():
    class Bus(RecordingCDP):
        def __init__(self, object_id):
            super().__init__()
            self.object_id = object_id

        async def send(self, method, params=None, session=None, timeout=30):
            await super().send(method, params, session, timeout)
            if method == "Runtime.evaluate" and "returnByValue" not in (params or {}):
                return {"result": {"objectId": self.object_id} if self.object_id else {"type": "object"}}
            if method == "Input.dispatchMouseEvent" and params["type"] == "mouseReleased":
                self.fire("Page.fileChooserOpened", frameId="F", mode="selectSingle", backendNodeId=42)
            return {"Runtime.evaluate": {"result": {"value": {"x": 5, "y": 5, "label": "Upload"}}}}.get(method, {})

    async def go(object_id):
        bus = Bus(object_id)
        tab = tab_on(bus)
        await tab.upload(3, "/files/cv.pdf")
        return [(m, p) for m, p in bus.sent if m == "DOM.setFileInputFiles"], tab.dialogs
    assert asyncio.run(go("obj-1")) == ([("DOM.setFileInputFiles", {"files": ["/files/cv.pdf"], "objectId": "obj-1"})], [])
    sent, dialogs = asyncio.run(go(None))
    assert sent == [("DOM.setFileInputFiles", {"files": ["/files/cv.pdf"], "backendNodeId": 42})] and dialogs == []


def test_downloads_are_tracked_from_the_tabs_own_events_and_found_in_the_download_folder(tmp_path, monkeypatch):
    # Chrome's download folder is never changed (other agents share this Chrome): the tab's own events say what was
    # downloaded, and the file is looked up by name, Chrome's "name (1).ext" for a second copy included.
    import os

    from parachute import browser
    monkeypatch.setattr(browser, "DOWNLOADS", tmp_path)

    async def go():
        bus = RecordingCDP()
        tab = tab_on(bus)
        bus.fire("Page.downloadWillBegin", guid="g1", url="https://a.test/r.pdf", suggestedFilename="r.pdf")
        bus.fire("Page.downloadWillBegin", guid="g2", url="https://a.test/x.zip", suggestedFilename="x.zip")
        bus.fire("Page.downloadWillBegin", sid="other", guid="g3", url="https://b.test/y", suggestedFilename="y")
        (tmp_path / "r.pdf").write_text("old")
        os.utime(tmp_path / "r.pdf", (1, 1))                 # an older file of the same name is not this download
        (tmp_path / "r (1).pdf").write_text("new")
        bus.fire("Page.downloadProgress", guid="g1", state="completed")
        bus.fire("Page.downloadProgress", guid="g2", state="canceled")
        return await tab.finish_downloads(wait=0.1), tab.download_news
    downloads, news = asyncio.run(go())
    assert downloads == [
        {"url": "https://a.test/r.pdf", "name": "r.pdf", "state": "completed", "path": str(tmp_path / "r (1).pdf"),
         "folder": str(tmp_path)},
        {"url": "https://a.test/x.zip", "name": "x.zip", "state": "canceled", "path": None, "folder": str(tmp_path)}]
    assert news == ['"r.pdf" started', '"x.zip" started', '"r.pdf" completed', '"x.zip" canceled']


def test_a_run_waits_briefly_for_a_download_still_going():
    async def go():
        bus = RecordingCDP()
        tab = tab_on(bus)
        bus.fire("Page.downloadWillBegin", guid="g", url="https://a.test/big.iso", suggestedFilename="big.iso")
        asyncio.get_running_loop().call_later(0.05, lambda: bus.fire("Page.downloadProgress", guid="g",
                                                                      state="completed"))
        t = time.perf_counter()
        done = await tab.finish_downloads(wait=3)
        return done[0]["state"], time.perf_counter() - t
    state, waited = asyncio.run(go())
    assert state == "completed" and waited < 1


def test_a_page_that_closes_itself_like_a_finished_sign_in_popup_is_reported():
    # A popup loads in the run's own tab, so when a sign-in page that was meant to be a popup finishes and closes its
    # window, the tab stays on that page: the next read must say so, or the run sits on "you may close this window".
    class Bus(RecordingCDP):
        async def send(self, method, params=None, session=None, timeout=30):
            await super().send(method, params, session, timeout)
            return {"result": {"value": {"url": "https://id.test/done", "title": "Signed in", "text": "You may close this "
                                         "window.", "elements": [], "scroll": {}, "asked": ["close", "print"]}}}
    tab = tab_on(Bus())
    lines = asyncio.run(tab.observe()).text.splitlines()
    assert lines[0].startswith("[page asked to close its window, as a sign-in popup does when it is finished") \
        and "back" in lines[0]
    # A print sheet would take the screen, so window.print does nothing in a run and the page read says so.
    assert lines[1].startswith("[page asked to print: no print dialog opens in a run")
    assert "window.close" in SAME_TAB_JS and "window.print" in SAME_TAB_JS


def test_waiting_for_text_starts_again_on_the_new_page_after_a_navigation():
    from parachute.cdp import CDPError

    class Bus(RecordingCDP):
        calls = 0

        async def send(self, method, params=None, session=None, timeout=30):
            await super().send(method, params, session, timeout)
            if method == "Runtime.evaluate" and "includes(want)" in params["expression"]:
                Bus.calls += 1
                assert timeout > 15 or Bus.calls > 1          # the page's own 15 s limit ends the wait, not CDP's
                if Bus.calls == 1:
                    raise CDPError("Execution context was destroyed.")
                return {"result": {"value": True}}
            return {}
    tab = tab_on(Bus())
    assert asyncio.run(tab.wait_text("Order placed", timeout=15)) is True and Bus.calls == 2


def test_key_combos_carry_modifiers_and_real_key_codes_and_hover_only_moves_the_mouse():
    async def go(*keys):
        bus = RecordingCDP()
        tab = tab_on(bus)
        for k in keys:
            await tab.key(k)
        await tab.hover(40, 60)
        return [p for m, p in bus.sent if m.startswith("Input.")]
    sent = asyncio.run(go("Control+A", "Shift+Tab", "Meta+Enter", "Enter", "x"))
    assert sent[0] == {"type": "rawKeyDown", "key": "a", "code": "KeyA", "windowsVirtualKeyCode": 65, "modifiers": 2,
                       "commands": ["selectAll"]}
    assert sent[2] == {"type": "keyDown", "text": "\t", "key": "Tab", "code": "Tab", "windowsVirtualKeyCode": 9,
                       "modifiers": 8}
    assert sent[4]["modifiers"] == 4 and "text" not in sent[4] and sent[4]["code"] == "Enter"     # Meta+Enter types nothing
    assert sent[6] == {"type": "keyDown", "text": "\r", "key": "Enter", "code": "Enter", "windowsVirtualKeyCode": 13,
                       "modifiers": 0}
    assert sent[8] == {"type": "keyDown", "text": "x", "key": "x", "code": "KeyX", "windowsVirtualKeyCode": 88,
                       "modifiers": 0}
    assert sent[-1] == {"type": "mouseMoved", "x": 40, "y": 60}


def test_a_download_with_no_name_or_an_older_file_of_its_name_gets_no_path(tmp_path, monkeypatch):
    import os

    from parachute import browser
    monkeypatch.setattr(browser, "DOWNLOADS", tmp_path)

    async def go():
        bus = RecordingCDP()
        tab = tab_on(bus)
        bus.fire("Page.downloadWillBegin", guid="g1", url="https://a.test/x", suggestedFilename="")
        bus.fire("Page.downloadWillBegin", guid="g2", url="https://a.test/r.pdf", suggestedFilename="r.pdf")
        (tmp_path / " (1)").write_text("someone else's")
        (tmp_path / "r.pdf").write_text("another agent's, a second earlier")
        os.utime(tmp_path / "r.pdf", (time.time() - 1.5,) * 2)
        bus.fire("Page.downloadProgress", guid="g1", state="completed")
        bus.fire("Page.downloadProgress", guid="g2", state="completed")
        return await tab.finish_downloads(wait=0.1)
    assert [d["path"] for d in asyncio.run(go())] == [None, None]


def test_a_number_written_as_text_names_a_page_link_before_an_element_number():
    # A plan clicked "2" for the second page of an order list and pressed element 2, the cart.
    tab = tab_on(EventBus())
    tab.fresh = True
    calls = []

    async def evaluate(expression, *args, **kw):
        calls.append(args)
        return 7 if args == ("2", "exact") else -1
    tab.evaluate = evaluate
    assert asyncio.run(tab.resolve("2")) == 7
    assert asyncio.run(tab.resolve("3")) == 3 and asyncio.run(tab.resolve(4)) == 4
    assert asyncio.run(tab.resolve("2", fields_only=True)) == 2       # typing into "2" means field 2, not a link


def test_a_frame_from_another_site_is_read_in_place_and_clicked_where_it_stands():
    # A support chat in such a frame was one line of the page's text, with nothing in it to read or press.
    chat = {"url": "https://chat.test/w?id=1", "text": "Mia: hi\n[0] input Message\n[1] button Send\nsee [2] and [note]",
            "elements": [{"at": 8}, {"at": 26}]}
    page = {"url": "https://shop.test", "title": "Help", "text": "[0] link Home\n[frame: https://chat.test/w]\nFooter", "scroll": {},
            "elements": [{"at": 0}, {"at": 43}]}

    class Bus(EventBus):
        async def send(self, method, params=None, session=None, timeout=30):
            if method == "DOM.getFrameOwner":
                return {"backendNodeId": 7}
            if method == "DOM.getBoxModel":
                return {"model": {"content": [100, 200, 500, 200, 500, 600, 100, 600]}}
            code = (params or {}).get("expression", "")
            if "__pcLanded" in code:             # the click never reaches the frame
                return {"result": {"value": False}}
            value = chat["url"] if code == "location.href" else {"x": 10, "y": 20, "goes": True, "label": "Send"} \
                if browser.POINT_JS in code else chat if session == "C" else page
            return {"result": {"value": value}}
    tab = tab_on(Bus())
    tab.frames["C"] = ("CF", "S")

    async def go():
        await tab.read_frames(page)
        p = await tab.point(1001)
        assert await tab.mouse_click(p["x"], p["y"]) is False
        return p
    p = asyncio.run(go())
    tab.frames.clear()                                                   # a page may drop a frame at any moment
    with pytest.raises(ActionError, match="element 1001 is gone"):
        asyncio.run(tab.point(1001))
    assert "[frame: https://chat.test/w]\nMia: hi\n[1000] input Message\n[1001] button Send" in page["text"]
    assert page["text"].endswith("[end of frame]\nFooter") and "[note]" in page["text"]
    assert page["text"][page["elements"][1]["at"]:] == "Footer"          # what follows the frame is still found
    assert (p["x"], p["y"], p["goes"]) == (110, 220, False) and tab.acted_in == "C" and tab.where(1) == ("S", 1)


def test_the_page_keeps_the_screens_scale_and_pictures_are_one_to_one():
    # With the scale forced to 1, a Retina display laid a chat's frame out twice as wide and clicks in it missed.
    sent = []

    class Bus(EventBus):
        async def send(self, method, params=None, session=None, timeout=30):
            sent.append((method, params))
            return {"sessionId": "S", "frameTree": {"frame": {"id": "F"}}, "result": {"value": 2}, "data": "",
                    "cssVisualViewport": {"pageX": 0, "pageY": 0}}

    async def go():
        tab = await Tab.attach(Bus(), "T")
        tab.loaded.set()
        await tab.screenshot()
    asyncio.run(go())
    assert dict(sent)["Emulation.setDeviceMetricsOverride"]["deviceScaleFactor"] == 0
    assert dict(sent)["Page.captureScreenshot"]["clip"]["scale"] == 0.5


@pytest.mark.parametrize(("density", "scale"), [(2, 1.0), (1, 0.6), (2, 0.6)])
def test_a_scaled_picture_is_of_the_part_of_the_page_on_screen(density, scale):
    # Its clip stayed at the top of the page, so every such picture of a scrolled page was blank.
    class Bus(EventBus):
        async def send(self, method, params=None, session=None, timeout=30):
            sent.append((method, params))
            return {"cssVisualViewport": {"pageX": 300, "pageY": 1400}, "cssContentSize": {"height": 4000}, "data": "",
                    "result": {}}

    async def go():
        tab = tab_on(Bus())
        tab.density = density
        tab.loaded.set()
        await tab.screenshot(scale=scale)
        await tab.screenshot(full_page=True)
    sent = []
    asyncio.run(go())
    screen, page = (p["clip"] for m, p in sent if m == "Page.captureScreenshot")
    assert (screen["x"], screen["y"], screen["scale"]) == (300, 1400, scale / density)
    assert (page["x"], page["y"], page["height"]) == (0, 0, 4000)


def test_the_mark_of_a_page_comes_from_the_page_and_a_page_that_cannot_be_read_has_none():
    # The script was sent without being called: every page had the same mark, so an approval outlived any change.
    class Page(EventBus):
        says = "a"

        async def send(self, method, params=None, session=None, timeout=30):
            return {"result": {"value": self.says} if params["expression"].endswith("})()") else {}}
    bus = Page()
    tab = tab_on(bus)
    one = asyncio.run(tab.state())
    bus.says = "b"
    assert asyncio.run(tab.state()) != one
    bus.says = None
    with pytest.raises(browser.CDPError):
        asyncio.run(tab.state())


class LazyPage(RecordingCDP):
    """A list of 50 boxes, each filled only once the viewport has reached it; batches more are added at its end, each when
    the viewport reaches that."""

    def __init__(self, batches=0):
        super().__init__()
        self.view, self.drawn, self.count, self.batches, self.y = 800, 5, 50, batches, 640

    async def send(self, method, params=None, session=None, timeout=30):
        r = await super().send(method, params, session, timeout)
        js = (params or {}).get("expression", "")
        if method == "Emulation.setDeviceMetricsOverride":
            self.view = params["height"]
            self.drawn = max(self.drawn, min(self.count, self.view // 300))
        elif "new Event('scroll')" in js:
            if self.view >= self.count * 300 and self.batches:        # added only when the page hears a scroll
                self.batches, self.count = self.batches - 1, self.count + 50
        elif js.startswith(f"({browser.OBSERVE_JS})"):
            return {"result": {"value": {"url": "u", "title": "t", "elements": [], "text": f"{self.drawn} items", "view": self.view,
                                         "scroll": {"y": self.y, "height": self.count * 300, "viewport": 800}}}}
        elif js.startswith(f"({browser.EXTENT_JS})"):
            return {"result": {"value": [self.count * 300, self.drawn, self.y]}}
        elif "scrollTo" in js:
            self.y = json.loads(js.rsplit("(", 1)[1].rstrip(")"))
        return r


def test_a_whole_read_draws_a_list_that_fills_in_only_where_it_is_on_screen():
    # A page had 49 items in its list and 5 in its text, and a run saved the 5 as the list.
    async def go(page):
        tab = await Tab.open(page)
        part = await tab.observe()
        page.y = 640
        return part, await tab.observe(whole=True), page

    part, whole, page = asyncio.run(go(LazyPage()))
    assert part.text == "5 items" and part.partial
    assert whole.text == "50 items" and not whole.partial and not whole.growing
    assert page.view == 800 and page.y == 640                      # the page is left as it was
    _, whole, _ = asyncio.run(go(LazyPage(batches=2)))             # what reaching the end adds is read too
    assert whole.text == "150 items"
    _, whole, page = asyncio.run(go(LazyPage(batches=1000)))       # a feed without end: read so far, and said so
    assert whole.growing and page.view == 800
