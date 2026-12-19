"""Fill the HACS project links before publishing a fork."""

import json
import re
import sys
from pathlib import Path

repo = sys.argv[1]
if not re.fullmatch(r"[A-Za-z0-9-]+/[A-Za-z0-9_.-]+", repo):
    raise SystemExit("Expected OWNER/REPOSITORY")
path = Path(__file__).resolve().parents[1] / "custom_components/ydkanjia/manifest.json"
obj = json.loads(path.read_text())
obj.update(
    codeowners=["@" + repo.split("/")[0]],
    documentation=f"https://github.com/{repo}",
    issue_tracker=f"https://github.com/{repo}/issues",
)
path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n")
