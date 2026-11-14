"""Minimal test for ai.services coverage"""

import os
import sys

# Add test file directory
test_dir = os.path.dirname(__file__)
if test_dir not in sys.path:
    sys.path.insert(0, test_dir)

# Add project root (parent of tests)
project_root = os.path.dirname(test_dir)
if project_root not in sys.path:
    sys.path.insert(0, project_root)

# Now try importing
try:
    import ai.services

    print("OK: ai.services imported successfully")
    print("Has IrrigationPredictor:", hasattr(ai.services, "IrrigationPredictor"))
    print("Has MODEL_PATH:", hasattr(ai.services, "MODEL_PATH"))
except Exception as e:
    print("ERROR:", e)
    import traceback

    traceback.print_exc()
