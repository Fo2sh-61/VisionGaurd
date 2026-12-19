"""List every Python name a PyTorch .pt file would load, WITHOUT loading it.
A .pt file is a zip holding pickles; a pickle can name any function (os.system,
eval, ...) and run it on load. This reads the pickle instructions as data only.
Usage: python -I scan_pickle.py <file.pt>
"""
import pickletools
import sys
import zipfile

SAFE_PREFIXES = ("torch", "ultralytics.", "collections.", "numpy", "_codecs.encode", "builtins.set",
                 "builtins.slice", "builtins.getattr", "argparse.Namespace", "pathlib.")
names = set()
with zipfile.ZipFile(sys.argv[1]) as z:
    for info in z.infolist():
        if not info.filename.endswith(".pkl"):
            continue
        data = z.read(info)
        strings = []
        for op, arg, _ in pickletools.genops(data):
            if op.name in ("SHORT_BINUNICODE", "BINUNICODE", "UNICODE", "BINUNICODE8"):
                strings.append(arg)
            elif op.name == "GLOBAL":
                names.add(arg.replace(" ", "."))
            elif op.name == "STACK_GLOBAL" and len(strings) >= 2:
                names.add(f"{strings[-2]}.{strings[-1]}")
            elif op.name in ("REDUCE", "BUILD", "INST", "OBJ", "NEWOBJ", "NEWOBJ_EX"):
                pass
        print(f"{info.filename}: {len(data)} bytes")
unsafe = sorted(n for n in names if not n.startswith(SAFE_PREFIXES))
print(f"{len(names)} names loaded. Not on the safe list: {unsafe if unsafe else 'none'}")
for n in sorted(names):
    print("  ", n)
