p = r"esp32-s3\esp\toprak_firmware\main\offline_queue.c"
with open(p, "rb") as f:
    data = f.read()
old_crlf = (
    b"    if (!ok) {\r\n        unlink(tmp_path);\r\n        return ESP_FAIL;\r\n    }"
)
new_crlf = b"    if (!ok) {\r\n        unlink(tmp_path);\r\n        return ESP_FAIL;\r\n    }\r\n    return ESP_OK;"
old_lf = b"    if (!ok) {\n        unlink(tmp_path);\n        return ESP_FAIL;\n    }"
new_lf = b"    if (!ok) {\n        unlink(tmp_path);\n        return ESP_FAIL;\n    }\n    return ESP_OK;"
if old_crlf in data:
    data = data.replace(old_crlf, new_crlf, 1)
    with open(p, "wb") as f:
        f.write(data)
    print("DONE (CRLF)")
elif old_lf in data:
    data = data.replace(old_lf, new_lf, 1)
    with open(p, "wb") as f:
        f.write(data)
    print("DONE (LF)")
else:
    print("NOT FOUND")
