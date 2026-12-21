#!/usr/bin/env python3
"""Render the README banner and screenshots from a running demo server.

    python3 demo/generate.py /tmp/netmap-demo
    NETMAP_CONFIG=/tmp/netmap-demo/config.json python3 ui/server.py &
    pip install playwright && playwright install chromium
    python3 demo/screenshots.py http://127.0.0.1:8088 docs
"""
import asyncio, os, sys
from playwright.async_api import async_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8088"
OUT = sys.argv[2] if len(sys.argv) > 2 else "docs"
HERE = os.path.dirname(os.path.abspath(__file__))
SHOTS = os.path.join(OUT, "screenshots")
os.makedirs(SHOTS, exist_ok=True)


async def session(browser, scheme, w=1440, h=900, scale=2, mobile=False):
    ctx = await browser.new_context(viewport={"width": w, "height": h}, device_scale_factor=scale,
                                    color_scheme=scheme, is_mobile=mobile, has_touch=mobile)
    pg = await ctx.new_page()
    pg.on("pageerror", lambda e: print("pageerror:", e))
    await pg.goto(BASE + "/login", wait_until="networkidle")
    await pg.fill("#username", "demo")
    await pg.fill("#password", "demo1234")
    await pg.click("#submit")
    await pg.wait_for_url("**/")
    await pg.wait_for_timeout(4500)  # layout + fit animation
    return ctx, pg


async def select(pg, query):
    await pg.fill("#search", query)
    await pg.press("#search", "Enter")
    await pg.wait_for_timeout(1400)
    await pg.fill("#search", "")
    await pg.dispatch_event("#search", "input")
    await pg.wait_for_timeout(300)


async def shot(pg, name):
    path = os.path.join(SHOTS, name)
    await pg.screenshot(path=path)
    print("wrote", path)


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()

        ctx = await b.new_context(viewport={"width": 1280, "height": 400}, device_scale_factor=2)
        pg = await ctx.new_page()
        await pg.goto("file://" + os.path.join(HERE, "banner.html"))
        await pg.wait_for_timeout(500)
        await pg.screenshot(path=os.path.join(OUT, "banner.png"))
        print("wrote", os.path.join(OUT, "banner.png"))
        await ctx.close()

        ctx, pg = await session(b, "dark")
        await shot(pg, "map-dark.png")
        await select(pg, "jellyfin")
        await shot(pg, "service-panel.png")
        await select(pg, "nginx-proxy-manager")
        await pg.click("#btn-fit")  # zoom out so every route is visible
        await pg.wait_for_timeout(1200)
        await shot(pg, "reverse-proxy.png")
        await pg.click("#panel-close")
        await pg.click(".kpi[data-open=domains]")
        await pg.wait_for_timeout(900)
        await shot(pg, "domains.png")
        await ctx.close()

        ctx, pg = await session(b, "light")
        await shot(pg, "map-light.png")
        await select(pg, "pve")
        await shot(pg, "proxmox-light.png")
        await ctx.close()

        ctx = await b.new_context(viewport={"width": 1440, "height": 900}, device_scale_factor=2, color_scheme="dark")
        pg = await ctx.new_page()
        await pg.goto(BASE + "/login", wait_until="networkidle")
        await pg.wait_for_timeout(500)
        await shot(pg, "login.png")
        await ctx.close()

        ctx, pg = await session(b, "light", 390, 844, 3, mobile=True)
        await shot(pg, "mobile.png")
        await ctx.close()
        await b.close()


asyncio.run(main())
