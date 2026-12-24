"""Prepare a temporary Blood consumer of the current checkout."""
from pathlib import Path
import shutil


def prepare_workspace(root):
    (root / "osc").mkdir()
    (root / "probe").mkdir()
    for source in Path(__file__).resolve().parents[1].glob("*.blood"):
        if source.is_file():
            shutil.copy(source, root / "osc")
    (root / "workspace.blood").write_text('Workspace { members: ["osc", "probe"] }')
    (root / "probe/package.blood").write_text(
        'Package { name: "probe", deps: [Dep { name: "osc", caps: [.Net, .Random] }] }')
