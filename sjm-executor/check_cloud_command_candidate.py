"""Offline acceptance check. Run manually only after the owner clears the hold.

No HTTP server, network requests, secrets, scheduled execution or real records.
From sjm-executor: python check_cloud_command_candidate.py
"""
import ast
from pathlib import Path

from radar_cloud_continuation_candidate import Work, drain

source = Path(__file__).with_name("api_v2.py")
tree = ast.parse(source.read_text(encoding="utf-8"))
wanted = []
for node in tree.body:
    if isinstance(node, ast.Assign) and any(
        isinstance(t, ast.Name) and t.id == "_COMMAND_PREVIEW_TARGETS" for t in node.targets
    ):
        wanted.append(node)
    if isinstance(node, ast.FunctionDef) and node.name == "preview_cloud_command":
        wanted.append(node)
if len(wanted) != 2:
    raise AssertionError("preview contract not found")
namespace = {}
exec(compile(ast.Module(body=wanted, type_ignores=[]), str(source), "exec"), namespace)
preview = namespace["preview_cloud_command"]

plan = preview({"action": "report", "targets": "all"})
assert plan["target_count"] == 23 and len(set(plan["targets"])) == 23
assert all(f"radar-{i:02}" in plan["targets"] for i in range(1, 19))
assert set(plan["targets"][18:]) == {"supercerebro", "iglesia", "ia-360", "marketing", "traductor"}
assert plan["execution_performed"] is False and plan["schedule_saved"] is False
try:
    preview({"action": "report", "targets": ["auxiliar-01"]})
except ValueError:
    pass
else:
    raise AssertionError("must reject auxiliary destinations")
assert preview({"action":"pause","targets":"all"})["would_require_confirmation"] is True
scheduled = preview({"action":"report","targets":"all",
                     "when":{"mode":"weekly","day":1,"time":"08:00","timezone":"America/Bogota"}})
assert scheduled["would_require_confirmation"] is True and not scheduled["schedule_saved"]

class Fake:
    def __init__(self, commit_ok=True):
        self.queue = [Work("SYN-A", "prepare_internal", "A"),
                      Work("SYN-B", "prepare_internal", "B")]
        self.persisted = []
        self.reserve_count = 0
        self.commit_ok = commit_ok
    def reserve_next(self, worker, exclude):
        assert worker == "radar-01" and exclude == frozenset(self.persisted)
        self.reserve_count += 1
        return self.queue.pop(0) if self.queue else None
    def prepare(self, worker, job, remaining_seconds):
        assert remaining_seconds > 0
        return "Synthetic internal work result"
    def commit_and_release(self, worker, job, evidence):
        if not self.commit_ok:
            return False
        self.persisted.append(job.key)
        return True

success = Fake()
assert drain("radar-01", success, max_jobs=2).saved == ("SYN-A", "SYN-B")
assert success.persisted == ["SYN-A", "SYN-B"] and success.reserve_count == 2
blocked = Fake(False)
assert drain("radar-01", blocked).stop == "commit_uncertain" and blocked.reserve_count == 1
print("PASS: 23 internal destinations, command preview, no dispatch, and two-work handoff")
