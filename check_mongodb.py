import re

files_to_check = ["tests/test_optimization.py", "tests/test_coverage_zero_full.py"]

for filepath in files_to_check:
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            content = f.read()
        matches = re.findall(
            r"from\s+pymongo\s+import\s+MongoClient|\s+MongoClient\s+", content
        )
        if matches:
            print(f"{filepath}: Found MongoClient imports")
            for m in matches[:5]:
                print(f"  {m}")
        else:
            print(f"{filepath}: No direct MongoClient import found")
    except Exception as e:
        print(f"{filepath}: Error - {e}")
