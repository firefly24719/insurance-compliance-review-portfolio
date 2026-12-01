import json
import sys
from demos.scenarios import iteration_demo

sys.stdout.reconfigure(encoding="utf-8")
print(json.dumps(iteration_demo(), ensure_ascii=False, indent=2))
