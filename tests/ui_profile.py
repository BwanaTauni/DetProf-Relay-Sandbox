"""Run from repository root: python tests/ui_profile.py [full|ui] [--list].

Default full is unchanged unittest discovery. UI is an explicit development check
against the last reviewed full baseline, never a release or geometry check.
Requires Playwright and Chromium (optionally CHROMIUM=/path/to/browser).
"""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
BASE = "24b45279537f7dabaffc7036e25f864818fcdd32"
UI = {"docs/app.js", "docs/editor.js", "docs/canvas_render.js", "docs/index.html", "docs/style.css"}
META = {"MAP.md", "HEATMAP.md", "STATUS.md", "tests/ui_profile.py"}
# One compound silhouette, the only retained stroke, 12 holes, 109 fill overlaps.
SAMPLES = ("phoenix.svg", "silk-svgrepo-com.svg", "coffee-drink-svgrepo-com.svg", "vim.svg")
# Exact names, so new regression tests are included automatically.
FULL_ONLY = {
    "test_bug_hunt": {"test_showcase_batch_has_no_long_air_stitches_or_white_artifacts"},
    "test_coordinate_contract": {
        "test_a_noop_without_frame_is_clean", "test_c_repeated_edits_adopting_responses",
        "test_d_physical_invariance_across_resolutions", "test_e_disconnected_piece_mapping",
        "test_e_fragment_edit_still_rejected", "test_f_missing_frame_edit_rejected",
        "test_f_malformed_frame_rejected", "test_f_mismatched_frame_rejected",
        "test_f_stale_rid_rejected_geometry_preserved",
    },
    "test_e2e_stress": {"test_five_svg_cycles"},
    "test_rail_satin": {"test_transform_machine_grid", "test_turns_and_reflections", "test_explicit_direction"},
}


def git_paths(*args):
    raw = subprocess.check_output(["git", *args], cwd=ROOT)
    return {os.fsdecode(p) for p in raw.split(b"\0") if p}


def guard():
    subprocess.run(["git", "merge-base", "--is-ancestor", BASE, "HEAD"], check=True)
    paths = git_paths("diff", "--no-renames", "--name-only", "-z", BASE, "--")
    paths |= git_paths("diff", "--cached", "--no-renames", "--name-only", "-z", BASE, "--")
    paths |= git_paths("ls-files", "--others", "-z", "--exclude-standard")
    # Only the reviewed Q4.T policy blob may differ from the old full baseline.
    approved = b"0584d8a6ab4cc9a95866293a91e1033231143767"
    if "AGENTS.md" in paths:
        work = subprocess.check_output(["git", "hash-object", "AGENTS.md"]).strip()
        index = subprocess.check_output(["git", "rev-parse", ":AGENTS.md"]).strip()
        if work == index == approved:
            paths.remove("AGENTS.md")
    blocked = sorted(p for p in paths - UI - META if not p.startswith(("docs/relay/", "detprof/reports/")))
    if blocked:
        raise SystemExit(f"UI refused, run full. Outside UI since {BASE}: {blocked}")
    print("UI baseline", BASE, "changed UI", sorted(paths & UI), flush=True)


def cases(suite):
    for case in suite:
        if isinstance(case, unittest.TestSuite):
            yield from cases(case)
        else:
            yield case


class UiSmoke(unittest.TestCase):
    def test_four_exports(self):
        from test_bug_hunt import export_dst, load_svg, plan_embroidery, stitch_audit
        with tempfile.TemporaryDirectory() as folder:
            for name in SAMPLES:
                with self.subTest(svg=name):
                    text = (ROOT / "fixtures/showcase_batch" / name).read_text(encoding="utf-8")
                    doc = load_svg(text)
                    self.assertNotIn((255, 255, 255), [s.rgb for s in doc.shapes if s.is_stroke])
                    path = Path(folder) / (name + ".dst")
                    export_dst(plan_embroidery(text), path)
                    self.assertEqual(stitch_audit(path), [])

    def test_browser(self):
        from playwright.sync_api import sync_playwright
        from src.web.server import Handler, ThreadingHTTPServer
        with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server, sync_playwright() as pw:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM"))
                print("Chromium", browser.version, flush=True)
                try:
                    self.verify_page(browser.new_page(), server.server_port)
                finally:
                    browser.close()
            finally:
                server.shutdown()
                thread.join(timeout=3)

    def verify_page(self, page, port):
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.goto(f"http://127.0.0.1:{port}/")
        page.wait_for_function("S.server")
        svg = (b'<svg xmlns="http://www.w3.org/2000/svg" width="20mm" height="20mm" viewBox="0 0 20 20">'
               b'<path fill="#c22" d="M3 3 H17 V17 H3 Z"/></svg>')
        page.locator("#fileInput").set_input_files(dict(name="ui.svg", mimeType="image/svg+xml", buffer=svg))
        page.wait_for_function("S.regions.length && document.querySelector('#progressOverlay').hidden")
        canvas = page.locator("#previewCanvas")
        box = canvas.bounding_box()
        page.mouse.click(box["x"] + box["width"]/2, box["y"] + box["height"]/2)
        self.assertTrue(page.evaluate("S.group.length===1 && S.group[0].id===S.selected"))
        before = page.evaluate("renderer.getView().scale")
        page.mouse.wheel(0, -95)
        page.wait_for_function("scale => renderer.getView().scale > scale", arg=before)
        page.locator("#renderNow").click()
        page.wait_for_function("!S.renderAbort && S.machineKey && S.plan.machine_events.length>0")
        # Display handles must not become machine endpoints without a gesture.
        self.assertTrue(page.evaluate("""() => {
          const r=S.regions[0], sent=()=>requestData().regions[r.id];
          if ('entry' in sent() || 'exit' in sent()) return false;
          try {
            r.entry=r.thumbnail[0][0];
            return JSON.stringify(sent().entry)===JSON.stringify(r.entry) && !('exit' in sent());
          } finally { delete r.entry; }
        }"""))
        self.assertEqual(errors, [])


def select(discovered):
    guard()
    keep, deferred = [], set()
    for case in cases(discovered):
        module, _, method = case.id().split(".", 2)
        if method in FULL_ONLY.get(module, ()):
            deferred.add((module, method))
        else:
            keep.append(case)
    if deferred != {(m, t) for m, names in FULL_ONLY.items() for t in names}:
        raise SystemExit("Test inventory changed, review full profile")
    print("UI only. Deferred to full:", sorted(deferred), "DST samples:", SAMPLES, flush=True)
    suite = unittest.TestSuite(keep)
    suite.addTests(unittest.defaultTestLoader.loadTestsFromTestCase(UiSmoke))
    return suite


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", choices=("ui", "full"), nargs="?", default="full")
    parser.add_argument("--list", action="store_true", help="inventory only, does not run checks")
    args = parser.parse_args()
    os.chdir(ROOT)
    suite = unittest.defaultTestLoader.discover("tests")
    if args.profile == "ui":
        suite = select(suite)
    print(args.profile, suite.countTestCases(), "inventory only" if args.list else "running", flush=True)
    if args.list:
        for case in cases(suite):
            print(case.id())
        return 0
    return int(not unittest.TextTestRunner().run(suite).wasSuccessful())


if __name__ == "__main__":
    sys.exit(main())
