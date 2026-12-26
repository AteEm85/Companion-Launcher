"""The Companion as a plain folder (26 Dec, the user: Windows Security took the one-file .exe for a trojan).
  python build_package.py <an unpacked or installed Python 3.12 from python.org> <out folder>
-> OutlawsCompanion.zip  the whole app: Python's own signed files as they are, the scripts, Start Companion.cmd, the read-me
   package.txt           "<version> <its sha256> <its size>", for the old .exe's switch to it (botctl\\newapp.py)
   app.zip, app.txt      an update: the scripts alone, and "<version> <sha256> <the Python they need>"
Only what Python's installer put there goes in; every .exe, .dll and .pyd must carry a signature."""
import hashlib, re, struct, sys, zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
APP = HERE / "app"
RUNTIME = 1                     # one more when python\ changes in a way the scripts depend on: updates then ask for a fresh download
SCRIPTS = """botreport bugshot companion companion_app companion_bg darkmode dxpatch flashlight fogfx icewater icon_data launcher lvt modlab
modserver onlinerank prestige_data ranked relay relay_backfill sbview spvpatch teamcolors winter wood_data xmaslights xp""".split()
DATA = ["companion.ico", "teamcolors_game.zip"]
SKIP = {"test", "tests", "idlelib", "turtledemo", "ensurepip", "site-packages", "pydoc_data", "lib2to3", "__pycache__", "demos", "tzdata", "nmake", "tix8.4.3", "venv", "msilib"}
CMD = """@echo off
rem (whole paths, no "cd": Windows' command window can't work inside a network folder)
if not exist "%~dp0python\\pythonw.exe" goto missing
if not exist "%~dp0app\\companion_app.py" goto missing
start "" "%~dp0python\\pythonw.exe" -I "%~dp0app\\companion_app.py"
exit /b 0
:missing
echo Some of the Companion's files aren't here:
echo   %~dp0
echo If you opened this from inside the zip: right-click the zip, choose Extract All, and start it from the new folder.
echo If you did extract it, your antivirus may have removed a file: download the zip and extract it again.
pause
"""


def signed(b):
    """the file carries a signature (its certificate table isn't empty)"""
    pe = struct.unpack_from("<I", b, 60)[0]; opt = pe + 24
    at = opt + (112 if struct.unpack_from("<H", b, opt)[0] == 0x20B else 96) + 4 * 8
    return struct.unpack_from("<I", b, at + 4)[0] > 0


def python_files(py):
    for n in ("pythonw.exe", "python3.dll", "python312.dll", "vcruntime140.dll", "vcruntime140_1.dll", "LICENSE.txt"): yield n, py / n
    for top in ("DLLs", "Lib", "tcl"):
        for p in sorted((py / top).rglob("*")):
            r = p.relative_to(py)
            if not p.is_file() or SKIP & set(r.parts) or p.suffix in (".lib", ".pdb", ".sh", ".ico", ".cat") or p.name.startswith(("_test", "_ctypes_test")): continue
            yield r.as_posix(), p


def main(py, out):
    py, out = Path(py), Path(out); out.mkdir(parents=True, exist_ok=True)
    ver = int(re.search(r"^VERSION = (\d+)", (APP / "companion_app.py").read_text(encoding="utf-8"), re.M)[1]); shown = "v%d.%02d" % divmod(ver, 100)
    app = {**{f"{n}.py": (APP / f"{n}.py").read_bytes() for n in SCRIPTS}, **{n: (APP / n).read_bytes() for n in DATA}}
    crlf = lambda s: s.replace("\r\n", "\n").replace("\n", "\r\n").encode("ascii")
    with zipfile.ZipFile(out / "app.zip", "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for n, b in app.items(): z.writestr(n, b)
    (out / "app.txt").write_text(f"{ver} {hashlib.sha256((out / 'app.zip').read_bytes()).hexdigest()} {RUNTIME}")
    bad, top = [], "Outlaws Companion/"
    with zipfile.ZipFile(out / "OutlawsCompanion.zip", "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        z.writestr(top + "READ ME FIRST.txt", crlf((APP / "package_readme.txt").read_text(encoding="utf-8").replace("{ver}", shown)))
        z.writestr(top + "Start Companion.cmd", crlf(CMD))
        for n, b in app.items(): z.writestr(top + "app/" + n, b)
        z.writestr(top + "python/runtime.txt", str(RUNTIME))
        for n, p in python_files(py):
            b = p.read_bytes()
            if p.suffix.lower() in (".exe", ".dll", ".pyd") and not signed(b): bad.append(n)
            z.writestr(top + "python/" + n, b)
    whole = (out / "OutlawsCompanion.zip").read_bytes()
    (out / "package.txt").write_text(f"{ver} {hashlib.sha256(whole).hexdigest()} {len(whole)}")
    print(shown, {p.name: p.stat().st_size for p in out.iterdir()}, "not signed:", bad or "none")
    return 1 if [b for b in bad] else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]))
