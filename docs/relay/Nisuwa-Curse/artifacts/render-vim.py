"""Generate real API plan-data for the native Canvas rendering proof."""
import json, sys
from pathlib import Path
from src.web import api
p = Path("fixtures/showcase_batch/vim.svg")
state = api.ApiState()
loaded = api.load_file(state, {"filename": p.name, "file": p.read_bytes()})
api.render(state, {"width_mm": 35., "height_mm": 35. * loaded["height"] / loaded["width"],
                   "final_quality": True, "regions": {str(r["id"]): r for r in loaded["regions"]},
                   "thumbnail_frame": {"width": loaded["width"], "height": loaded["height"]}})
d = api.plan_data(state)
Path(sys.argv[1]).write_text(json.dumps(d), encoding="utf-8", newline="\n")
print("A", len(d["stitches"]), "B", len(d["machine_events"]), "scale", d["machine_mm_per_px"])
