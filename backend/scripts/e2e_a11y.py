"""Accessibility audit of every frontend route with axe-core (development use; needs Playwright).

    python scripts/e2e_a11y.py --ui http://localhost:5173 --api http://127.0.0.1:8000 \\
        [--channel chrome] [--username admin] [--json report.json] [--impact serious] [--theme light]

Signs in like scripts/e2e_route_walk.py, opens the sign-in page and every route in
frontend/src/App.tsx, and runs axe-core (frontend/node_modules/axe-core, a dev
dependency) against WCAG 2.0/2.1/2.2 A and AA rules. Prints each violation with its
impact, rule and the first offending elements. Exit status 0 = no violation at or above
--impact (default: serious). Read-only: it creates no data.

The audit injects axe into the page, so the browser context bypasses the page's CSP;
the application itself is unchanged.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

import httpx
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
from e2e_route_walk import DEFAULT_PASSWORD, detail_url, routes  # noqa: E402

AXE = Path(__file__).resolve().parents[2] / "frontend" / "node_modules" / "axe-core" / "axe.min.js"
IMPACT = {"minor": 0, "moderate": 1, "serious": 2, "critical": 3}
TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"]


def audit(page) -> list[dict]:
    page.add_script_tag(path=str(AXE))
    result = page.evaluate("tags => axe.run(document, {runOnly: {type: 'tag', values: tags}, resultTypes: ['violations']})", TAGS)
    return [{"id": v["id"], "impact": v["impact"], "help": v["help"],
             "nodes": [n["target"][0] if n["target"] else "?" for n in v["nodes"]]} for v in result["violations"]]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ui", default="http://localhost:5173")
    ap.add_argument("--api", default="http://127.0.0.1:8000")
    ap.add_argument("--username", default="admin")
    ap.add_argument("--channel", default=None)
    ap.add_argument("--json", default=None, help="write the full report here")
    ap.add_argument("--impact", default="serious", choices=list(IMPACT))
    ap.add_argument("--width", type=int, default=1280)
    ap.add_argument("--theme", default="dark", choices=["dark", "light"],
                    help="colour theme to audit (stored the way the theme toggle stores it)")
    args = ap.parse_args()
    if not AXE.is_file():
        print(f"axe-core not found at {AXE}; run `npm ci` in frontend/")
        return 2
    password = os.environ.get("AEGIS_E2E_PASSWORD", DEFAULT_PASSWORD)
    api = httpx.Client(base_url=args.api.rstrip("/") + "/api/v1", timeout=30)
    tok = api.post("/auth/login", json={"username_or_email": args.username, "password": password})
    tok.raise_for_status()
    api.headers["Authorization"] = f"Bearer {tok.json()['access_token']}"
    targets = [(r, r if ":" not in r else detail_url(api, r)) for r in routes()]

    report: dict[str, list[dict]] = {}
    threshold = IMPACT[args.impact]
    with sync_playwright() as p:
        browser = p.chromium.launch(channel=args.channel) if args.channel else p.chromium.launch()
        context = browser.new_context(viewport={"width": args.width, "height": 900}, bypass_csp=True)
        if args.theme == "light":
            context.add_init_script("try { localStorage.setItem('aegis-theme', 'light') } catch (e) {}")
        page = context.new_page()
        page.goto(f"{args.ui}/login")
        page.wait_for_load_state("networkidle")
        report["/login"] = audit(page)
        page.locator("input").first.fill(args.username)
        page.locator("input[type=password]").fill(password)
        page.locator("button[type=submit]").click()
        page.wait_for_url(lambda u: "/login" not in u, timeout=20000)
        for route, url in targets:
            if url is None:
                continue
            page.goto(f"{args.ui}{url}")
            try:
                page.wait_for_load_state("networkidle", timeout=15000)
            except Exception:  # noqa: BLE001
                pass
            report[route] = audit(page)
        browser.close()

    failing = 0
    by_rule: dict[str, set[str]] = {}
    for route, violations in report.items():
        bad = [v for v in violations if IMPACT.get(v["impact"] or "minor", 0) >= threshold]
        failing += bool(bad)
        for v in violations:
            by_rule.setdefault(f"{v['impact']:>8} {v['id']}: {v['help']}", set()).add(route)
        print(("FAIL " if bad else "PASS ") + route + "".join(f"\n     {v['impact']} {v['id']} {v['nodes'][:3]}" for v in violations))
    print("\nBy rule:")
    for rule, where in sorted(by_rule.items(), reverse=True):
        print(f"  {rule}  ({len(where)} pages)")
    if args.json:
        Path(args.json).write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"\n{len(report) - failing}/{len(report)} pages without {args.impact}+ violations")
    return 1 if failing else 0


if __name__ == "__main__":
    sys.exit(main())
