import os

path = r"C:\Users\egead\PycharmProjects\tarimplatform"
for f in os.listdir(path):
    if "coverage" in f.lower():
        print(f)
