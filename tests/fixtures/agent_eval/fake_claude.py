"""Stand-in for the claude CLI in tests: replays a recorded transcript, makes no model call."""

import json
import os
import sys
from pathlib import Path

Path("fake_claude_args.json").write_text(json.dumps(sys.argv[1:]), encoding="utf-8")
for name, content in json.loads(os.environ.get("FAKE_FILES", "{}")).items():
    Path(name).write_text(content, encoding="utf-8")
sys.stdout.write(Path(os.environ["FAKE_TRANSCRIPT"]).read_text(encoding="utf-8"))
