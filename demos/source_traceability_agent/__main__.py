import json
import sys
from demos.scenarios import source_demo

sys.stdout.reconfigure(encoding="utf-8")
print(json.dumps(source_demo(), ensure_ascii=False, indent=2))
