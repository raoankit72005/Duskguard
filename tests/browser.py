from playwright.sync_api import sync_playwright
import os

with sync_playwright() as p:
    b = p.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
    ctx = b.new_context(viewport={"width": 1280, "height": 900})
    ctx.route("https://tile.openstreetmap.org/**", lambda route: route.abort())
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(e))
    page.set_default_timeout(12000)
    page.on("dialog", lambda d: d.accept())
    page.goto("http://127.0.0.1:5173")
    page.get_by_text("Demo mode", exact=True).wait_for(timeout=5000)

    def click(t):
        print(t, flush=True)
        page.get_by_text(t, exact=True).filter(visible=True).first.click()

    def wait(t):
        page.get_by_text(t, exact=True).filter(visible=True).first.wait_for()

    try:
        wait("Plan your walk")
        page.get_by_role("button", name="Sign out").click()
        click("Try the simulator")
        wait("Plan your walk")
        click("Safety")
        page.locator("select").first.select_option("8")
        click("Save settings")
        click("Contacts")
        page.locator("input[name=name]").fill("Demo")
        page.locator("input[name=email]").fill("example@example.com")
        page.locator("input[type=checkbox]").check()
        click("Add sample contact")
        wait("Demo")
        page.get_by_label("Remove Demo").click()
        page.get_by_text("Demo", exact=True).wait_for(state="hidden")
        click("Walk")
        click("Nearby help")
        wait("Sample clinic")
        click("Walk")
        page.get_by_label("Start", exact=True).fill("BIT")
        click("BIT Mesra, Main gate")
        click("Compare routes")
        page.locator("input[type=checkbox]").check()

        click("Start escort")
        click("Smart pause")
        click("5 min")
        wait("Walk paused")
        click("Resume walk")
        click("Share live walk")
        with page.expect_popup() as popup:
            click("Preview ↗")
        viewer = popup.value
        viewer.get_by_text("Walk in progress").wait_for(timeout=8000)
        click("Revoke")
        viewer.get_by_text("Link expired or revoked").wait_for(timeout=9000)
        viewer.close()
        click("Hazard")
        wait("Accept new route")

        click("Accept new route")
        wait("Route updated")
        page.set_viewport_size({"width": 390, "height": 850})
        page.get_by_role("button", name="Toggle theme").click()
        click("Safety")
        wait("Safety settings")
        page.evaluate(
            """async()=>{await fetch('/demo/journey',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({action:'simulate',case:'Stop'})})}"""
        )
        wait("Are you safe?")

        click("Missed check")
        click("No acknowledgement")
        wait("Backup alert simulated")
        with page.expect_popup() as popup:
            click("Open contact dashboard ↗")
        c = popup.value
        c.get_by_text("Acknowledge alert").click(timeout=8000)
        c.get_by_text("Acknowledged", exact=True).wait_for(timeout=8000)
        c.close()
        click("I'm safe · end journey")
        wait("Plan your walk")
        click("Updates")
        wait("Safe arrival confirmed")
        assert not errors, errors
        print("browser passed")
    finally:
        print(page.locator("body").inner_text()[-1250:])
        ctx.unroute_all(behavior="wait")
        ctx.close()
        b.close()
