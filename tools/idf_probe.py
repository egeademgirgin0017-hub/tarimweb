# Geçici ESP-IDF araç kurulum teşhis betiği (proje köküne göre çalıştırılır).
import os
import sys

sys.path.insert(0, r"C:\esp\v6.0.2\esp-idf\tools")
os.environ.setdefault("IDF_PATH", r"C:\esp\v6.0.2\esp-idf")

import idf_tools  # noqa: E402

idf_tools.g.idf_tools_path = os.environ.get(
    "IDF_TOOLS_PATH", os.path.expanduser(idf_tools.IDF_TOOLS_PATH_DEFAULT)
)
idf_tools.g.tools_json = os.path.join(os.environ["IDF_PATH"], "tools", "tools.json")
print("idf_tools_path =", idf_tools.g.idf_tools_path)

tools = idf_tools.load_tools_info()
if isinstance(tools, dict):
    tools = list(tools.values())
WANT = ("xtensa-esp-elf", "ninja", "cmake", "idf-exe", "esp-rom-elfs")
for t in tools:
    name = t["name"] if isinstance(t, dict) else t.name
    if name in WANT:
        try:
            t.find_installed_versions()
            print(
                t.name,
                "installed:",
                t.versions_installed,
                "in_path:",
                t.version_in_path,
            )
        except Exception as e:  # noqa: BLE001
            print(t.name, "ERROR:", type(e).__name__, e)
