import json
import sys
from demos.scenarios import legal_demo

sys.stdout.reconfigure(encoding="utf-8")
print(json.dumps(legal_demo(), ensure_ascii=False, indent=2))
