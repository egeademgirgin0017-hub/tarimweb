import subprocess

r = subprocess.run(
    ["python", "-m", "pytest", "--collect-only", "-q"], capture_output=True, text=True
)
total = 0
files = 0
for line in r.stdout.strip().split(chr(10)):
    line = line.strip()
    if ":" in line:
        parts = line.rsplit(":", 1)
        if len(parts) == 2 and parts[1].strip().isdigit():
            total += int(parts[1].strip())
            files += 1
print("TEST_DOSYA_SAYISI:", files)
print("TOPLAM_TEST_SAYISI:", total)
