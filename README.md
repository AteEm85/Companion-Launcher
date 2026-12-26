# Outlaws Companion

Join (or host) Outlaws Remastered LAN games over ZeroTier. Press **Join**: the app finds the host, downloads only the mods
that game needs (zombie skins, Dark Mode map items, custom maps), starts the game and puts the game folder back when it closes.

**Download:** [OutlawsCompanion.zip](https://github.com/AteEm85/companion-launcher/raw/main/companion/OutlawsCompanion.zip) (Windows, about 17 MB)

## Installing
1. Right-click the zip > **Properties** > tick **Unblock** if it's there > **OK**.
2. Right-click the zip > **Extract All**. Put the *Outlaws Companion* folder anywhere you like, such as Documents (not Program Files).
3. Open the folder and double-click **Start Companion.cmd**. If Windows asks whether to open it, choose **Run** (or **More info** > **Run anyway**).
4. Say **Yes** to the Desktop shortcut and use that from then on.

Keep the whole folder together. If you move it, start it once with *Start Companion.cmd* to fix the shortcuts.

## Moving from the old OutlawsCompanion.exe
Up to v0.47 the Companion was a single .exe. Windows Security began calling it a virus by mistake, so from v0.48 it's a normal
folder with Python's own signed files and the app's scripts.

**If your old Companion (v0.40 or newer) still opens**, it can switch by itself: press **Update available**, then **Switch now**.
It puts the new one in your game's `botctl` folder, makes a Desktop shortcut, starts it, and deletes the old .exe once the new
one is running. If you had pinned the old one to your taskbar, unpin it and pin the new shortcut.

**If Windows Security already blocked or removed it**, download the zip as above, then:

1. Close the old Companion.
2. Unpin it from your taskbar or Start menu.
3. Delete `OutlawsCompanion.exe` and any shortcuts to it. If Windows Security already removed the file, only the shortcuts are left.
4. If Windows Security shows a warning about it, choose **Remove**, not Allow.

Your lobby name, settings and maps aren't in that file; the new version finds them by itself. Don't delete the `botctl` folder in
your game folder: the new version uses it too.

## Updates
Press **Update Launcher** in the app (it reads *Update available* when there is one). It downloads the new scripts, checks their
SHA-256 and restarts.

## For developers
A push to `main` that changes `app/` makes GitHub Actions (`.github/workflows/build.yml`) raise `VERSION` if you didn't, pack the
app with python.org's Python 3.12 (`build_package.py`) and publish `companion/OutlawsCompanion.zip` (the whole app), `companion/package.txt`
(its version, SHA-256 and size: `newapp.py` in the toolkit switches old .exe copies to it), `companion/app.zip` (an update) and `companion/app.txt` (`<version> <sha256 of app.zip> <the Python it needs>`).
By hand: `python build_package.py <Python 3.12 folder from python.org> dist`.
`companion/OutlawsCompanion.exe` and `companion/version.txt` are v0.47, the last single-file version, and aren't built any more.

## Hosting toolkit
`toolkit/toolkit.zip` is the bot toolkit a friend's companion installs when they press **Set up hosting** or
**Refresh hosting toolkit** (the bots, map data, zombie skins, zombie death sounds and the Horde's sounds and music).
`toolkit/version.txt` is `<timestamp> <sha256> <size>`; companions with an older timestamp are told to refresh.
