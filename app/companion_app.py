"""Outlaws Companion (25 Nov, the user): the Bot Launcher's own window with the Companion's face - "Companion App" at the
top left, only the Play, Custom Games and Online tabs, Survival Horde alone in Custom Games (launcher.py, COMPANION).
This is its start (what OutlawsCompanion.exe runs, build_companion.cmd):
  1. the game folder: the one the Companion knew, else Steam's or GOG's, else ask;
  2. the bot toolkit in <game>\\botctl: from GitHub (Companion-Launcher's toolkit\\toolkit.zip), else from a friend who is
     hosting (their launcher's /toolkit.zip); a PC with the original toolkit (BotLauncher.exe there) keeps its own;
  3. Python for the bots (installed for this Windows user when missing) and their .venv;
  4. then the launcher, with OUTLAWS_COMPANION=1 and BOT_HOME=<game>\\botctl.
Also here: the Update button (a new OutlawsCompanion.exe from GitHub, swapped in, restarted) and, once the window is up,
taking out any mods a closed game left behind. Its settings stay where the old Companion kept them
(%APPDATA%\\OutlawsCompanion\\config.json).
(26 Dec, the user: Windows Security took the one-file .exe for a trojan) It also runs as a plain folder, "Outlaws Companion":
python\\ (Python's own signed files, from python.org's installer), app\\ (these scripts), Start Companion.cmd. PACKAGE is that
folder, or None for the .exe. Its updates are companion\\app.zip: only the scripts, so no program is ever replaced."""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import zipfile

APP = "Outlaws Companion"
VERSION = 52                              # (the old Companion was 30; the launcher-faced one started at 40)
DATA = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "OutlawsCompanion")
CONFIG = os.path.join(DATA, "config.json")
REPO, BRANCH = "AteEm85/Companion-Launcher", "main"
PY_URL = "https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe"
GOG_ID = "1207659142"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
APP_DIR = os.path.dirname(os.path.abspath(__file__))
PACKAGE = os.path.dirname(APP_DIR) if not getattr(sys, "frozen", False) and \
    os.path.exists(os.path.join(os.path.dirname(APP_DIR), "python", "runtime.txt")) else None
if PACKAGE:
    sys.outlaws_app = PACKAGE                              # (launcher.py, bugshot.py: this is the finished app, not its source)
    if APP_DIR not in sys.path: sys.path.insert(0, APP_DIR)
TOOLKIT_DIRS = ("zombie", "sounds", "christmas", "christmas/music", "netre")


def load():
    try:
        with open(CONFIG) as f: return json.load(f)
    except Exception: return {}


def save(cfg):
    os.makedirs(DATA, exist_ok=True)
    with open(CONFIG, "w") as f: json.dump(cfg, f, indent=1)


def log(msg):
    try:
        os.makedirs(DATA, exist_ok=True)
        with open(os.path.join(DATA, "companion_log.txt"), "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + f"v{VERSION} " + str(msg).rstrip() + "\n")
    except OSError:
        pass


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""): h.update(b)
    return h.hexdigest()


def clean_env():
    """this app's environment without PyInstaller's own variables (a new copy started with them looks for Python in THIS
    copy's temporary folder, deleted when it quits)"""
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(("_MEIPASS", "_PYI_", "PYINSTALLER_"))}
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    for k in ("TCL_LIBRARY", "TK_LIBRARY"):
        if getattr(sys, "frozen", False) and k in env and getattr(sys, "_MEIPASS", "\0") in env[k]: env.pop(k)
    return env


def find_games():
    """folders that hold OutlawsAHOM.exe: the GOG install and every Steam library"""
    found, cand = [], []
    try:
        import re
        import winreg
        for root, key in ((winreg.HKEY_LOCAL_MACHINE, "SOFTWARE\\WOW6432Node\\GOG.com\\Games\\" + GOG_ID),
                          (winreg.HKEY_LOCAL_MACHINE, "SOFTWARE\\GOG.com\\Games\\" + GOG_ID)):
            try:
                with winreg.OpenKey(root, key) as k: cand.append(winreg.QueryValueEx(k, "path")[0])
            except OSError: pass
        steam = None
        for root, key, val in ((winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
                               (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath")):
            try:
                with winreg.OpenKey(root, key) as k: steam = winreg.QueryValueEx(k, val)[0]; break
            except OSError: pass
        if steam:
            libs = [steam]
            try:
                vdf = open(os.path.join(steam, "steamapps", "libraryfolders.vdf"), encoding="utf-8", errors="replace").read()
                libs += [p.replace("\\\\", "\\") for p in re.findall(r'"path"\s+"([^"]+)"', vdf)]
            except OSError: pass
            cand += [os.path.join(l, "steamapps", "common", "Outlaws Remastered") for l in libs]
    except ImportError:
        pass
    for pf in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles")):
        if pf: cand.append(os.path.join(pf, "GOG Galaxy", "Games", "Outlaws Plus Handful of Missions Remaster"))
    for d in "CDEFGH":
        cand.append(d + r":\GOG Games\Outlaws Plus Handful of Missions Remaster")
    for c in cand:
        c = os.path.normpath(c)
        if os.path.exists(os.path.join(c, "OutlawsAHOM.exe")) and c.lower() not in (f.lower() for f in found): found.append(c)
    return found


def writable(folder):
    try:
        t = os.path.join(folder, ".companion_write_test"); open(t, "w").close(); os.remove(t); return True
    except OSError:
        return False


def run_elevated(exe, args):
    ps = "Start-Process -FilePath '%s' -ArgumentList '%s' -Verb RunAs -Wait -WindowStyle Hidden" % (exe, args.replace("'", "''"))
    return subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, creationflags=NO_WINDOW).returncode == 0


def gh_commit(cfg):
    """the commit main is at (raw links pinned to it never serve an old copy), or None"""
    req = urllib.request.Request(f"https://api.github.com/repos/{REPO}/commits/{BRANCH}",
                                 headers={"User-Agent": "OutlawsCompanion", "Accept": "application/vnd.github.sha"})
    if cfg.get("github_token"): req.add_header("Authorization", "token " + cfg["github_token"])
    try:
        sha = urllib.request.urlopen(req, timeout=15).read().decode().strip()
        return sha if len(sha) == 40 else None
    except Exception:
        return None


def gh(cfg, path, timeout=30, commit=None):
    ref = commit or gh_commit(cfg)
    url = f"https://raw.githubusercontent.com/{REPO}/{ref or BRANCH}/{path}"
    req = urllib.request.Request(url if ref else url + "?t=%d" % time.time(), headers={"User-Agent": "OutlawsCompanion", "Cache-Control": "no-cache"})
    if cfg.get("github_token"): req.add_header("Authorization", "token " + cfg["github_token"])
    return urllib.request.urlopen(req, timeout=timeout)


def original_toolkit(tk_dir):
    """the PC the toolkit is made from (BotLauncher.exe or a git checkout there): never replaced"""
    return os.path.exists(os.path.join(tk_dir, "BotLauncher.exe")) or os.path.isdir(os.path.join(tk_dir, ".git")) \
        or os.path.isdir(os.path.join(tk_dir, "Companion-Launcher"))


def toolkit_ready(tk_dir):
    return all(os.path.exists(os.path.join(tk_dir, n)) for n in ("botctl.py", "horde.py", "launchertools.py", "brain.py"))


def extract_toolkit(zip_path, tk_dir):
    with zipfile.ZipFile(zip_path) as z:
        for n in z.namelist():
            parts = n.replace("\\", "/").split("/")
            if ".." in parts or not parts[-1]:
                continue
            if len(parts) > 1 and "/".join(parts[:-1]) not in TOOLKIT_DIRS:
                continue
            z.extract(n, tk_dir)


def python_cmd():
    local = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Python")
    found = sorted((os.path.join(local, d, "python.exe") for d in (os.listdir(local) if os.path.isdir(local) else [])
                    if d.lower().startswith("python3")), reverse=True)
    for c in [["py", "-3"], ["python"]] + [[p] for p in found if os.path.exists(p)]:
        try:
            if subprocess.run(c + ["-c", "import venv,tkinter"], capture_output=True, creationflags=NO_WINDOW).returncode == 0: return c
        except OSError: pass
    return None


def install_python(say):
    """Python 3.12 from python.org for this Windows user only (no admin), its signature checked first"""
    arm = "ARM64" in (os.environ.get("PROCESSOR_ARCHITEW6432", "") + os.environ.get("PROCESSOR_ARCHITECTURE", "")).upper()
    url = PY_URL.replace("-amd64.exe", "-arm64.exe") if arm else PY_URL
    exe = os.path.join(tempfile.mkdtemp(prefix="outlaws_comp_"), url.rsplit("/", 1)[1])
    say("Downloading Python 3 from python.org (about 25 MB)...")
    with urllib.request.urlopen(url, timeout=600) as r, open(exe, "wb") as out: shutil.copyfileobj(r, out)
    ps = ("$s = Get-AuthenticodeSignature -LiteralPath '%s'; if ($s.Status -eq 'Valid' -and "
          "$s.SignerCertificate.Subject -match 'Python Software Foundation') { exit 0 } else { exit 1 }" % exe.replace("'", "''"))
    if subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], capture_output=True, creationflags=NO_WINDOW).returncode != 0:
        raise RuntimeError("the Python download isn't signed by the Python Software Foundation")
    say("Installing Python 3.12 for your Windows user (a minute or two)...")
    r = subprocess.run([exe, "/quiet", "InstallAllUsers=0", "Include_launcher=1", "InstallLauncherAllUsers=0", "Include_tcltk=1",
                        "Include_pip=1", "Include_test=0", "Include_doc=0", "PrependPath=1", "Shortcuts=0", "AssociateFiles=0"], creationflags=NO_WINDOW)
    shutil.rmtree(os.path.dirname(exe), ignore_errors=True)
    if r.returncode not in (0, 3010):
        raise RuntimeError("the Python installer stopped (code %d)" % r.returncode)
    return python_cmd()


def friend_toolkit(dest, say):
    """a friend who is hosting: their launcher hands out its toolkit (/toolkit.zip). Over ZeroTier or the home network."""
    try:
        import socket
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1); s.settimeout(1.0)
        s.sendto(b"OUTLAWS?", ("255.255.255.255", 8766))
        end = time.time() + 4
        while time.time() < end:
            try:
                _d, a = s.recvfrom(4096)
            except OSError:
                continue
            say(f"Getting the toolkit from {a[0]}...")
            with urllib.request.urlopen(f"http://{a[0]}:8765/toolkit.zip", timeout=300) as r, open(dest, "wb") as out:
                shutil.copyfileobj(r, out)
            return True
    except OSError:
        pass
    return False


def package_cmd():
    return [os.path.join(PACKAGE, "python", "pythonw.exe"), "-I", os.path.join(APP_DIR, "companion_app.py")]


def shortcut(where):
    """an "Outlaws Companion" shortcut with the app's own icon, in a folder or on the "Desktop". True: it's there"""
    q = lambda s: "'" + s.replace("'", "''") + "'"
    exe, *args = package_cmd()
    to = "[Environment]::GetFolderPath('Desktop')" if where == "Desktop" else q(where)
    ps = (f"$l = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path ({to}) 'Outlaws Companion.lnk')); $l.TargetPath = {q(exe)}; "
          f"$l.Arguments = {q(subprocess.list2cmdline(args))}; $l.WorkingDirectory = {q(PACKAGE)}; "
          f"$l.IconLocation = {q(os.path.join(APP_DIR, 'companion.ico'))}; $l.Save()")
    try:
        return subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], capture_output=True, timeout=60, creationflags=NO_WINDOW).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


# ---- (26 Dec, the user) taking over from the old one-file .exe: newapp.py starts this app with --replaces <the .exe> <its processes>
#      <a file to write when ready>. The old app stays open until then; its .exe is deleted once this app's window is up.
def replaces():
    a = sys.argv
    if not PACKAGE or "--replaces" not in a or len(a) < a.index("--replaces") + 4: return None
    i = a.index("--replaces"); exe, pids, token = a[i + 1:i + 4]
    sys.argv = a[:i] + a[i + 4:]
    return exe, [int(p) for p in pids.split(",") if p.isdigit()], token


def wait_gone(pids, seconds=40):
    """until those processes have ended"""
    end = time.time() + seconds
    try:
        import ctypes
        k = ctypes.windll.kernel32; k.OpenProcess.restype = ctypes.c_void_p
        k.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]; k.CloseHandle.argtypes = [ctypes.c_void_p]
        for p in pids:
            h = k.OpenProcess(0x00100000, False, p)          # (SYNCHRONIZE)
            if h: k.WaitForSingleObject(h, max(0, int((end - time.time()) * 1000))); k.CloseHandle(h)
    except Exception as e:
        log(f"waiting for the old app: {e}"); time.sleep(5)


def is_old_companion(exe):
    """a one-file .exe (PyInstaller's mark near its end) with companion in its name: nothing else is ever deleted"""
    try:
        if not exe.lower().endswith(".exe") or "companion" not in os.path.basename(exe).lower(): return False
        with open(exe, "rb") as f:
            f.seek(max(0, os.path.getsize(exe) - 65536)); return b"MEI\014\013\012\013\016" in f.read()
    except OSError:
        return False


def remove_old(exe, tries=45):
    """the old .exe and the Desktop shortcuts to it. Still in use: again at the next start"""
    cfg = load()
    if os.path.exists(exe) and is_old_companion(exe):
        for n in range(tries):
            try: os.remove(exe); break
            except FileNotFoundError: break
            except OSError as e:
                if n == tries - 1: log(f"the old app can't be deleted yet: {e}"); return False
                time.sleep(2)
        log(f"the old app is deleted: {exe}")
        q = exe.replace("'", "''")
        ps = ("$w = New-Object -ComObject WScript.Shell; Get-ChildItem ([Environment]::GetFolderPath('Desktop')) -Filter *.lnk | "
              f"Where-Object {{ $w.CreateShortcut($_.FullName).TargetPath -eq '{q}' }} | Remove-Item -Force")
        try: subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], capture_output=True, timeout=60, creationflags=NO_WINDOW)
        except (OSError, subprocess.SubprocessError): pass
    cfg = load(); cfg.pop("old_exe", None); save(cfg)
    return True


def restart_package():
    """this app again, from its shortcut (so the taskbar shows it as the same one)"""
    link = os.path.join(PACKAGE, "Outlaws Companion.lnk")
    if os.path.exists(link): os.startfile(link)
    else: subprocess.Popen(package_cmd(), cwd=PACKAGE)


class Setup:
    """The first start on a PC: a small window that says what is happening while the game folder, the toolkit and Python
    are sorted out. ok -> the toolkit folder to run the launcher on."""
    def __init__(self, cfg):
        import tkinter as tk
        from tkinter import ttk
        self.cfg, self.tk_dir, self.err = cfg, None, None
        self.root = tk.Tk(); self.root.title(APP); self.root.resizable(False, False)
        try: self.root.iconbitmap(default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "companion.ico"))
        except Exception: pass
        self.root.configure(bg="#f3e6c8")
        tk.Label(self.root, text="BOT LAUNCHER COMPANION", font=("Georgia", 20, "bold"), fg="#a8480f", bg="#f3e6c8").pack(padx=30, pady=(18, 4))
        self.msg = tk.StringVar(value="Getting ready...")
        tk.Label(self.root, textvariable=self.msg, wraplength=440, justify="left", bg="#f3e6c8", fg="#33241a").pack(padx=30, pady=(4, 10))
        self.bar = ttk.Progressbar(self.root, mode="indeterminate", length=440); self.bar.pack(padx=30, pady=(0, 22)); self.bar.start(12)
        threading.Thread(target=self.work, daemon=True).start()
        self.root.mainloop()

    def say(self, text):
        log(text)
        try: self.root.after(0, lambda: self.msg.set(text))
        except Exception: pass

    def ask(self, fn):
        """run fn (a dialog) on the window's own thread and wait for its answer"""
        box, ev = [], threading.Event()
        self.root.after(0, lambda: (box.append(fn()), ev.set()))
        ev.wait()
        return box[0]

    def work(self):
        from tkinter import filedialog, messagebox, simpledialog
        try:
            game = self.cfg.get("game", "")
            if not os.path.exists(os.path.join(game, "OutlawsAHOM.exe")):
                self.say("Looking for Outlaws on this PC...")
                found = find_games()
                if len(found) == 1:
                    game = found[0]
                elif len(found) > 1:
                    pick = self.ask(lambda: simpledialog.askinteger(APP, "Outlaws is in more than one place:\n\n" +
                                    "\n".join(f"{i + 1}. {f}" for i, f in enumerate(found)) + "\n\nWhich one (number)?", minvalue=1, maxvalue=len(found)))
                    game = found[(pick or 1) - 1]
                else:
                    game = self.ask(lambda: filedialog.askdirectory(title="Where is Outlaws installed? (the folder with OutlawsAHOM.exe)")) or ""
                if not os.path.exists(os.path.join(game, "OutlawsAHOM.exe")):
                    raise RuntimeError("Outlaws wasn't found (no OutlawsAHOM.exe in that folder)")
                self.cfg["game"] = game; save(self.cfg)
            if not writable(game):
                if not self.ask(lambda: messagebox.askyesno(APP, f"Windows protects your game folder:\n{game}\n\nThe bots and the mods have to go "
                                                                 "into it. Allow your Windows user to change this folder? Windows will ask you once.")):
                    raise RuntimeError("the game folder is protected")
                run_elevated("icacls", '"%s" /grant *S-1-5-32-545:(OI)(CI)M /T /Q' % game)
                if not writable(game): raise RuntimeError("the game folder couldn't be unlocked: run the Companion as administrator once")
            tk_dir = os.path.join(game, "botctl")
            os.makedirs(tk_dir, exist_ok=True)
            ver = None                                     # GitHub's toolkit: newer than this PC's? (the old Companion's
            if not original_toolkit(tk_dir):               #  toolkit, too, is replaced by the one the new app needs)
                try: ver = gh(self.cfg, "toolkit/version.txt", 30).read().decode().split()[:3]
                except Exception: ver = None
            if not original_toolkit(tk_dir) and (not toolkit_ready(tk_dir) or not os.path.exists(os.path.join(tk_dir, "launcher.py"))
                                                 or (ver and ver[0] != self.cfg.get("toolkit_stamp"))):
                tmp = os.path.join(tempfile.mkdtemp(prefix="outlaws_comp_"), "t.zip")
                try:
                    if not ver: raise RuntimeError("GitHub out of reach")
                    stamp, sha, size = ver
                    self.say(f"Downloading the bot toolkit from GitHub ({int(size) // 2**20} MB)...")
                    with gh(self.cfg, "toolkit/toolkit.zip", 600) as r, open(tmp, "wb") as out: shutil.copyfileobj(r, out)
                    if sha256(tmp) != sha.lower(): raise RuntimeError("the download was damaged")
                    self.cfg["toolkit_stamp"] = stamp
                except Exception as e:
                    self.say(f"GitHub didn't hand out the toolkit ({e}); asking a friend who is hosting...")
                    if not friend_toolkit(tmp, self.say):
                        raise RuntimeError("the bot toolkit couldn't be downloaded (GitHub out of reach and nobody hosting)")
                extract_toolkit(tmp, tk_dir); save(self.cfg)
                shutil.rmtree(os.path.dirname(tmp), ignore_errors=True)
            venv = os.path.join(tk_dir, ".venv", "Scripts", "python.exe")
            if not os.path.exists(venv):
                self.say("Setting up Python for the bots (a few minutes the first time)...")
                py = python_cmd()
                if not py:
                    try: py = install_python(self.say)
                    except Exception as e: self.say(f"Couldn't install Python by itself ({e}).")
                if py:
                    subprocess.run(py + ["-m", "venv", os.path.join(tk_dir, ".venv")], check=True, creationflags=NO_WINDOW)
                    req = os.path.join(tk_dir, "requirements.txt")
                    if os.path.exists(req):
                        r = subprocess.run([venv, "-m", "pip", "install", "-q", "--disable-pip-version-check", "-r", req],
                                           capture_output=True, text=True, creationflags=NO_WINDOW)
                        if r.returncode != 0: log("pip: " + (r.stderr or "")[-400:])
                else:
                    self.say("Python 3 is still missing: the Companion opens, but bots and ghosts need Python (python.org).")
                    time.sleep(3)
            if PACKAGE and self.cfg.get("app_folder") != PACKAGE:      # (the first start of the folder app, or it was moved)
                shortcut(PACKAGE)
                if self.cfg.get("desktop_link") or self.ask(lambda: messagebox.askyesno(APP, "Put an Outlaws Companion shortcut on your Desktop?")):
                    self.cfg["desktop_link"] = shortcut("Desktop")
                self.cfg["app_folder"] = PACKAGE; save(self.cfg)
            self.tk_dir = tk_dir
        except Exception as e:
            self.err = str(e); log(f"setup: {e}")
        finally:
            self.root.after(0, self.root.destroy)


def game_running():
    try:
        out = subprocess.run(["tasklist"], capture_output=True, text=True, creationflags=NO_WINDOW).stdout.lower()
        return "outlawsahom.exe" in out
    except Exception:
        return True


class UpdateWindow:
    """(24 Dec, the user: "when the app is updating, bring up a pop up window similar to when you click Join Game from
    lobby, that shows it's downloading the update and showing progress") over the app: what it's doing, a bar, MB so far"""
    PARCH, INK, MUTED, RUST = "#f3e6c8", "#33241a", "#76583e", "#a8480f"

    def __init__(self, app):
        import tkinter as tk
        from tkinter import ttk
        self.app, self.cancelled = app, False
        w = self.w = tk.Toplevel(app); w.title("Updating the Companion"); w.configure(bg=self.PARCH); w.resizable(False, False)
        try: w.transient(app)
        except Exception: pass
        box = tk.Frame(w, bg=self.PARCH, padx=22, pady=16); box.pack(fill="both", expand=True)
        tk.Label(box, text="Updating the Companion", bg=self.PARCH, fg=self.RUST, font=("Georgia", 15, "bold")).pack(anchor="w")
        self.what = tk.StringVar(value="Checking for a new version...")
        tk.Label(box, textvariable=self.what, bg=self.PARCH, fg=self.INK, font=("Segoe UI", 10), wraplength=420, justify="left").pack(anchor="w", pady=(8, 6))
        self.bar = ttk.Progressbar(box, length=420, mode="indeterminate", maximum=100)
        self.bar.pack(anchor="w"); self.bar.start(12)
        self.size = tk.StringVar(value="")
        tk.Label(box, textvariable=self.size, bg=self.PARCH, fg=self.MUTED, font=("Segoe UI", 9)).pack(anchor="w", pady=(4, 10))
        self.btn = ttk.Button(box, text="Cancel", command=self.cancel); self.btn.pack(anchor="e")
        w.protocol("WM_DELETE_WINDOW", self.cancel)
        w.update_idletasks()
        try:
            x = app.winfo_rootx() + (app.winfo_width() - w.winfo_width()) // 2
            y = app.winfo_rooty() + max(40, (app.winfo_height() - w.winfo_height()) // 3)
            w.geometry(f"+{x}+{y}")
        except Exception: pass
        try: w.grab_set()
        except Exception: pass

    def ui(self, fn):
        try: self.app.after(0, fn)
        except Exception: pass

    def say(self, text):
        self.ui(lambda: self.w.winfo_exists() and self.what.set(text))

    def progress(self, got, total):
        def f():
            if not self.w.winfo_exists(): return
            if total:
                if str(self.bar.cget("mode")) != "determinate":
                    self.bar.stop(); self.bar.configure(mode="determinate")
                self.bar["value"] = 100.0 * got / total
                self.size.set(f"{got / 2**20:.1f} of {total / 2**20:.1f} MB  ({100.0 * got / total:.0f}%)")
            else:
                self.size.set(f"{got / 2**20:.1f} MB")
        self.ui(f)

    def done(self, text, ok=False):
        """the end: the message stays, the button says Close"""
        def f():
            if not self.w.winfo_exists(): return
            self.what.set(text); self.bar.stop()
            if ok:
                self.bar.configure(mode="determinate"); self.bar["value"] = 100
            self.btn.configure(text="Close", command=self.close)
        self.ui(f)

    def cancel(self):
        self.cancelled = True
        self.close()

    def close(self):
        try:
            self.w.grab_release(); self.w.destroy()
        except Exception: pass


def vtext(n):
    return "%d.%02d" % divmod(int(n), 100)


def put_scripts(data):
    """an update of the folder app: app.zip's files in place of the ones in app\\, all of them or none"""
    import io
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        files = {n: z.read(n) for n in z.namelist() if not n.endswith("/")}
    if "companion_app.py" not in files or any("/" in n or "\\" in n or n.startswith(".") for n in files):
        raise RuntimeError("the download isn't a Companion update")
    for n, b in files.items():
        if n.endswith(".py"): compile(b, n, "exec", dont_inherit=True)
    old, new = {}, []
    try:
        for n, b in files.items():
            p = os.path.join(APP_DIR, n)
            if os.path.exists(p):
                with open(p, "rb") as f: old[n] = f.read()
                if old[n] == b: continue
            with open(p + ".new", "wb") as f: f.write(b)
            os.replace(p + ".new", p); new.append(n)
    except OSError:
        for n in new:                                      # (back as it was)
            p = os.path.join(APP_DIR, n)
            if n in old:
                with open(p, "wb") as f: f.write(old[n])
            else: os.remove(p)
        raise
    return new


def update_package(app):
    """the Update button of the folder app: companion\\app.txt is "<version> <sha256 of app.zip> <the Python it needs>" """
    cfg = load()
    win = UpdateWindow(app)
    def work():
        try:
            commit = gh_commit(cfg)
            try: num, sha, needs = gh(cfg, "companion/app.txt", 30, commit=commit).read().decode().split()[:3]
            except urllib.error.HTTPError as e:
                if e.code != 404: raise
                win.done(f"This is a test version ({vtext(VERSION)}): there are no updates for it yet."); return
            if int(num) <= VERSION:
                win.done(f"The Companion is up to date (version {vtext(VERSION)})."); return
            with open(os.path.join(PACKAGE, "python", "runtime.txt")) as f: have = int(f.read().split()[0])
            if int(needs) > have:
                win.done(f"Version {vtext(num)} needs a fresh download of the whole Companion this time: get it from github.com/{REPO}."); return
            if game_running():
                win.done(f"Version {vtext(num)} is ready: close the game first, then press Update again."); return
            win.say(f"Downloading version {vtext(num)}...")
            got = []
            with gh(cfg, "companion/app.zip", 120, commit=commit) as r:
                total = int(r.headers.get("Content-Length") or 0)
                while True:
                    if win.cancelled: return
                    chunk = r.read(64 * 1024)
                    if not chunk: break
                    got.append(chunk); win.progress(sum(map(len, got)), total)
            data = b"".join(got)
            win.say("Checking the download...")
            if hashlib.sha256(data).hexdigest() != sha.lower():
                win.done("The download was damaged; nothing changed. Try again."); return
            if win.cancelled: return
            put_scripts(data); log(f"updated to {num}")
            win.done(f"Version {vtext(num)} is ready: the Companion restarts into it now...", ok=True)
            app.after(1500, lambda: (restart_package(), app.destroy()))
        except Exception as e:
            log(f"update: {e}")
            if not win.cancelled: win.done(f"The update didn't work: {e}. Nothing changed; try again.")
    threading.Thread(target=work, daemon=True).start()


def update(app):
    """the Update button: a newer OutlawsCompanion.exe on GitHub (companion\\version.txt: "<version> <sha256>") is downloaded,
    checked, swapped in once this copy has closed, and started. A window shows how far it is (24 Dec)."""
    if PACKAGE: return update_package(app)
    cfg = load()
    win = UpdateWindow(app)
    def work():
        new = None
        try:
            commit = gh_commit(cfg)
            num, sha = gh(cfg, "companion/version.txt", 30, commit=commit).read().decode().split()[:2]
            if int(num) <= VERSION:
                win.done(f"The Companion is up to date (version {vtext(VERSION)})."); return
            if game_running():
                win.done(f"Version {vtext(num)} is ready: close the game first, then press Update again."); return
            if not getattr(sys, "frozen", False):
                win.done(f"Version {vtext(num)} is on GitHub (this copy runs from source)."); return
            exe = sys.executable; new = exe + ".new"
            win.say(f"Downloading version {vtext(num)}...")
            app.after(0, lambda: app.say(f"downloading Companion version {num}..."))
            with gh(cfg, "companion/OutlawsCompanion.exe", 300, commit=commit) as r, open(new, "wb") as f:
                total = int(r.headers.get("Content-Length") or 0)
                got = 0
                while True:
                    if win.cancelled: raise RuntimeError("cancelled")
                    chunk = r.read(256 * 1024)
                    if not chunk: break
                    f.write(chunk); got += len(chunk)
                    win.progress(got, total)
            win.say("Checking the download...")
            if sha256(new) != sha.lower():
                os.remove(new); win.done("The download was damaged; nothing changed. Try again."); return
            if win.cancelled: raise RuntimeError("cancelled")
            bat = os.path.join(tempfile.gettempdir(), "outlaws_companion_update.cmd")
            lg = os.path.join(DATA, "update_log.txt")
            lines = ["@echo off", "set PYINSTALLER_RESET_ENVIRONMENT=1", "set n=0", ":wait"]
            for pid in {os.getpid(), os.getppid()}:
                lines.append('tasklist /FI "PID eq %d" /NH 2>nul | find " %d " >nul && (ping -n 2 127.0.0.1 >nul & goto wait)' % (pid, pid))
            lines += [":again", 'move /y "%s" "%s" >nul 2>&1 && goto done' % (new, exe), "set /a n+=1", "if %n% geq 90 goto failed",
                      "ping -n 3 127.0.0.1 >nul", "goto again", ":done", 'echo %%date%% %%time%% updated to %s>> "%s"' % (num, lg),
                      'explorer.exe "%s"' % exe, "goto end", ":failed", 'echo %%date%% %%time%% could not replace the app file>> "%s"' % lg,
                      'explorer.exe "%s"' % exe, ":end", 'del "%~f0"']
            with open(bat, "w") as f: f.write("\r\n".join(lines) + "\r\n")
            win.done(f"Version {vtext(num)} is ready: the Companion restarts into it now...", ok=True)
            subprocess.Popen(["cmd", "/c", bat], creationflags=NO_WINDOW, env=clean_env())
            app.after(1500, app.destroy)
        except Exception as e:
            if new:
                try: os.remove(new)
                except OSError: pass
            if not win.cancelled:
                win.done(f"The update didn't work: {e}. Nothing changed; try again.")
    threading.Thread(target=work, daemon=True).start()


def after_start(app):
    """once the window is up: mods a game left behind come out (the Companion's own journal, and the Horde / Christmas look),
    and the Update buttons say so when a new version is out"""
    old = load().get("old_exe") if PACKAGE else None
    if old: app.after(8000, lambda: threading.Thread(target=remove_old, args=(old,), daemon=True).start())      # (the window is up and stays up)
    def work():
        here = os.environ.get("BOT_HOME") or ""
        running = game_running()
        if not running and here:
            try:
                if here not in sys.path: sys.path.insert(0, here)
                import companion
                companion.restore_files()
            except Exception as e:
                log(f"leftover mods: {e}")
            py = os.path.join(here, ".venv", "Scripts", "python.exe")
            if os.path.exists(py) and os.path.exists(os.path.join(here, "companionhost.py")):
                subprocess.Popen([py, os.path.join(here, "companionhost.py"), "--cleanup"], cwd=here, creationflags=NO_WINDOW)
        try:
            num = int(gh(load(), "companion/app.txt" if PACKAGE else "companion/version.txt", 20).read().decode().split()[0])
            if num > VERSION:
                app.after(0, lambda: [b.configure(text="Update available") for b in getattr(app, "upd_btns", [])
                                      if str(b.cget("text")) == "Update Launcher"])
        except Exception:
            pass
    threading.Thread(target=work, daemon=True).start()


def from_shortcut():
    """was this app started from a shortcut (on the desktop, or pinned to the taskbar)? Windows notes it in what it starts a program with"""
    import ctypes
    from ctypes import wintypes as wt
    class Info(ctypes.Structure):
        _fields_ = [("cb", wt.DWORD), ("a", wt.LPWSTR), ("b", wt.LPWSTR), ("title", wt.LPWSTR), ("x", wt.DWORD), ("y", wt.DWORD), ("w", wt.DWORD), ("h", wt.DWORD),
                    ("cx", wt.DWORD), ("cy", wt.DWORD), ("fill", wt.DWORD), ("flags", wt.DWORD), ("show", wt.WORD), ("n", wt.WORD), ("more", ctypes.c_void_p),
                    ("i", wt.HANDLE), ("o", wt.HANDLE), ("e", wt.HANDLE)]
    i = Info(); i.cb = ctypes.sizeof(i); ctypes.windll.kernel32.GetStartupInfoW(ctypes.byref(i))
    return bool(i.flags & 0x800)                           # (STARTF_TITLEISLINKNAME)


def main():
    # the taskbar: an app of its own, not one more Python. (26 Dec, the user: "when I open the Companion app by clicking the pinned
    # icon does it open a different icon on taskbar?") Not when it comes from a shortcut: it belongs to that one's icon then
    try:
        if not from_shortcut():
            import ctypes; ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("OutlawsCompanion")
    except Exception: pass
    cfg = load()
    over = replaces()
    if over:
        cfg["desktop_link"] = True; cfg["app_folder"] = None   # (the shortcuts, without asking: the switch's window said so)
    s = Setup(cfg)
    if not s.tk_dir:
        try:
            from tkinter import messagebox
            messagebox.showerror(APP, f"The Companion couldn't get ready: {s.err or 'stopped'}.\n\nSee {os.path.join(DATA, 'companion_log.txt')}")
        except Exception:
            pass
        return 1
    sys.modules.setdefault("companion_app", sys.modules[__name__])   # (launcher.py calls back: after_start, update)
    os.environ["OUTLAWS_COMPANION"] = "1"
    os.environ["BOT_HOME"] = s.tk_dir
    log(f"starting on {s.tk_dir}")
    import launcher
    if over:                                               # (everything loads: the old app may close now)
        exe, pids, token = over
        cfg = load(); cfg["old_exe"] = exe; save(cfg)
        with open(token, "w") as f: f.write(str(os.getpid()))
        log(f"taking over from {exe}")
        wait_gone(pids)
    return launcher.main()


if __name__ == "__main__":
    try:
        sys.exit(main() or 0)
    except Exception:                                      # (there's no console: say why, and keep it in the log)
        import traceback
        why = traceback.format_exc(); log(why)
        try:
            from tkinter import messagebox
            messagebox.showerror(APP, "The Companion couldn't start.\n\n" + why.strip().splitlines()[-1] + f"\n\nSee {os.path.join(DATA, 'companion_log.txt')}")
        except Exception: pass
        sys.exit(1)
