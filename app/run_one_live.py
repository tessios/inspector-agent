"""한 사건만 실모델로 다시 돌아 eval_items.json의 해당 항목을 갱신한다."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from inspector import evaluate
from inspector.config import default_project_root

ROOT = default_project_root()
RUNS = ROOT / "runs_live"
eid = sys.argv[1]
out = evaluate.run_eval(
    ROOT.parent / "eval" / "labels.jsonl",
    ROOT / "fixtures" / "eval_cases.json",
    runs_root=RUNS / "eval", out_dir=RUNS / "eval_one",
    offline=False, only=[eid],
)
item = out["items"][0]
items = json.loads((RUNS / "eval_items.json").read_text(encoding="utf-8"))
items = [i for i in items if i["event_id"] != eid] + [item]
labels = evaluate.load_labels(ROOT.parent / "eval" / "labels.jsonl")
order = {l["event_id"]: k for k, l in enumerate(labels)}
items.sort(key=lambda i: order.get(i["event_id"], 999))
(RUNS / "eval_items.json").write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
print(eid, item["action"], item["reason_code_pred"], "label", item["label"], item["reason_code"], "llm", item["llm_calls"])
