"""Optional local browser acceptance (Chromium + Playwright). Uses only synthetic fixture."""
import json, os, tempfile, threading, unittest
from pathlib import Path
from unittest.mock import patch
import bridge
from quantlab.store import Store
class BrowserSmoke(unittest.TestCase):
    def test_desktop_and_mobile_flow(self):
        import importlib.util
        exe=os.environ.get("TMF_CHROMIUM","/usr/bin/chromium")
        if not importlib.util.find_spec("playwright") or not Path(exe).is_file() or (exe=="/usr/bin/chromium" and not Path("/usr/lib/chromium/chromium").is_file()):
            self.skipTest("Chromium executable / Playwright unavailable; browser not verified")
        from playwright.sync_api import sync_playwright
        with tempfile.TemporaryDirectory() as d:
            old=bridge.QUANT_STORE; oldport=bridge.PORT
            bridge.QUANT_STORE=Store(Path(d)/"browser.sqlite3")
            # Actual UI intentionally requires the documented fixed local port.
            httpd=bridge.ThreadingHTTPServer(("127.0.0.1",8765),bridge.Handler)
            bridge.PORT=8765
            thread=threading.Thread(target=httpd.serve_forever,daemon=True);thread.start()
            try:
                with sync_playwright() as p:
                    browser=p.chromium.launch(executable_path=os.environ.get("TMF_CHROMIUM","/usr/bin/chromium"),headless=True,args=["--no-sandbox"])
                    ctx=browser.new_context(viewport={"width":1280,"height":850})
                    page=ctx.new_page();errors=[]
                    page.on("pageerror",lambda e:errors.append(str(e)))
                    # Block upstream public requests for test; original market still handles offline.
                    page.route("https://**/*",lambda route:route.abort())
                    page.goto("http://127.0.0.1:8765/index.html")
                    page.locator('button[data-goto="replay"]').first.click()
                    page.wait_for_url("**/quant.html#replay")
                    page.locator("#health").wait_for()
                    page.wait_for_function("document.querySelector('#health').textContent.includes('已連線')")
                    page.locator("#demo").click()
                    page.wait_for_function("document.querySelector('#source').textContent.includes('3600')||document.querySelector('#source').textContent.includes('3,600')")
                    page.locator("#create").click();page.wait_for_function("document.querySelector('#replayStatus').textContent.includes('READY')")
                    page.locator("#five").click();page.wait_for_function("document.querySelector('#cursor').textContent==='5 / 300'")
                    page.locator("#sync").click();page.wait_for_function("document.querySelector('#notice').textContent.includes('權威快照')")
                    page.locator("#batch").click();page.wait_for_function("document.querySelector('#replayStatus').textContent.includes('exploratory')")
                    page.locator("#history").click();page.wait_for_function("document.querySelector('#historyList').textContent.includes('exploratory')")
                    page.set_viewport_size({"width":390,"height":844})
                    self.assertTrue(page.evaluate("document.documentElement.scrollWidth<=window.innerWidth+1"))
                    page.locator("#historyList button").first.click()
                    page.wait_for_function("document.querySelector('#cursor').textContent==='5 / 300'")
                    self.assertEqual(errors,[])
                    ctx.close();browser.close()
            finally:
                httpd.shutdown();httpd.server_close();thread.join();bridge.QUANT_STORE=old;bridge.PORT=oldport
if __name__=="__main__":unittest.main()
