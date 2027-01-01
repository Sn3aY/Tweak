import asyncio, collections, csv, ctypes, json, os, re, shutil, subprocess, sys, threading, urllib.request, winreg
from pathlib import Path
import psutil, win32api, win32gui, win32process
from pycaw.pycaw import AudioUtilities

DATA = Path(os.environ["APPDATA"]) / "NexusOptimizer"; DATA.mkdir(exist_ok=True)
APPDIR = Path(sys.executable if getattr(sys, "frozen", False) else __file__).parent
INI = Path(os.environ["LOCALAPPDATA"]) / "FortniteGame/Saved/Config/WindowsClient/GameUserSettings.ini"
GAME = "FortniteClient-Win64-Shipping.exe"
NOWIN = subprocess.CREATE_NO_WINDOW
HIGH, BALANCED = "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c", "381b4222-f694-41f0-9685-ff5bb260df2e"
# Name: (Energieplan, Maus ohne Beschleunigung, Apps drosseln, FPS-Limit, Apps schließen)
PROFILES = {
    "Balanced":      (BALANCED, False, False, None, False),
    "Performance":   (HIGH, False, False, None, False),
    "Competitive":   (HIGH, True, True, 160, False),
    "Maximum FPS":   (HIGH, True, True, 0, False),
    "Zero Delay (Ultra Low Latency)": (HIGH, True, True, 160, True),
}
REG = [(r"Software\Microsoft\GameBar", "AutoGameModeEnabled", 1),
       (r"System\GameConfigStore", "GameDVR_Enabled", 0),
       (r"Software\Microsoft\Windows\CurrentVersion\GameDVR", "AppCaptureEnabled", 0)]

def load(name, default):
    try: return json.loads((DATA / name).read_text("utf-8"))
    except (OSError, ValueError): return default
def save(name, obj): (DATA / name).write_text(json.dumps(obj, indent=1), "utf-8")
def run(*a): return subprocess.run(a, capture_output=True, text=True, errors="ignore", creationflags=NOWIN, timeout=5)
def game_running(): return any(p.info["name"] == GAME for p in psutil.process_iter(["name"]))

# ---------- System-Tweaks (Sitzung) ----------
_prio = {}
def get_mouse():
    a = (ctypes.c_int * 3)(); ctypes.windll.user32.SystemParametersInfoW(3, 0, a, 0); return list(a)
def set_mouse(v): ctypes.windll.user32.SystemParametersInfoW(4, 0, (ctypes.c_int * 3)(*v), 3)
def reg_get(path, name):
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as k: return winreg.QueryValueEx(k, name)[0]
    except OSError: return None
def reg_set(path, name, val):
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, path) as k:
        if val is not None: winreg.SetValueEx(k, name, 0, winreg.REG_DWORD, val)
        else:
            try: winreg.DeleteValue(k, name)
            except FileNotFoundError: pass

def throttle():
    for p in psutil.process_iter(["name"]):
        if (p.info["name"] or "").lower() in ("discord.exe", "spotify.exe", "onedrive.exe"):
            try:
                _prio.setdefault(p.pid, p.nice()); p.nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
            except psutil.Error: pass

def apply_system(profile, close_list):
    plan, mouse, low, _, close = PROFILES[profile]
    restore_system()
    m = re.search(r"[0-9a-f-]{36}", run("powercfg", "/getactivescheme").stdout)
    save("backup_sys.json", {"plan": m and m[0], "mouse": get_mouse(), "reg": [reg_get(p, n) for p, n, _ in REG]})
    for p, n, v in REG: reg_set(p, n, v)
    log = ["Spielmodus an, Hintergrundaufnahme aus"]
    ok = run("powercfg", "/setactive", plan).returncode == 0
    log.append("Energieplan gesetzt" if ok else "Energieplan auf diesem PC nicht verfügbar")
    if mouse: set_mouse([0, 0, 0]); log.append("Mausbeschleunigung aus")
    if low: throttle(); log.append("Discord/Spotify/OneDrive gedrosselt")
    if close:
        names = {x.strip().lower() for x in close_list.split(",") if x.strip()}
        for p in psutil.process_iter(["name"]):
            if (p.info["name"] or "").lower() in names:
                run("taskkill", "/PID", str(p.pid)); log.append("Schließen angefordert: " + p.info["name"])
    return log

def restore_system():
    for pid, nice in list(_prio.items()):
        try: psutil.Process(pid).nice(nice)
        except psutil.Error: pass
    _prio.clear()
    b = load("backup_sys.json", None)
    if not b: return
    for (p, n, _), v in zip(REG, b["reg"]): reg_set(p, n, v)
    set_mouse(b["mouse"])
    if b["plan"]: run("powercfg", "/setactive", b["plan"])
    (DATA / "backup_sys.json").unlink()

# ---------- Fortnite-Konfiguration ----------
def write_ini(values):
    """Ändert nur vorhandene Schlüssel; die erste Originaldatei wird gesichert."""
    if game_running(): return "Fortnite läuft: Spieldatei nicht geändert. Erst beenden."
    if not INI.exists(): return "GameUserSettings.ini fehlt. Fortnite einmal starten."
    bak = DATA / "GameUserSettings.original.ini"
    if not bak.exists(): shutil.copyfile(INI, bak)
    text = INI.read_bytes().decode("latin-1"); done = []
    for key, val in values.items():
        text, n = re.subn(rf"(?m)^{key}=[^\r\n]*", f"{key}={val}", text)
        if n: done.append(key)
    INI.write_bytes(text.encode("latin-1"))
    return "Fortnite geändert: " + (", ".join(done) or "nichts (Schlüssel fehlen)")
def restore_ini():
    bak = DATA / "GameUserSettings.original.ini"
    if not bak.exists(): return "Keine Spieldatei-Änderung vorhanden."
    if game_running(): return "Bitte zuerst Fortnite beenden."
    shutil.copyfile(bak, INI); bak.unlink(); return "Fortnite-Datei wiederhergestellt."

# ---------- Auflösung ----------
def set_resolution(w, h):
    dm = win32api.EnumDisplaySettings(None, -1)
    dm.PelsWidth, dm.PelsHeight = w, h
    dm.Fields = 0x80000 | 0x100000
    if win32api.ChangeDisplaySettings(dm, 2) != 0: return False  # nur testen
    return win32api.ChangeDisplaySettings(dm, 0) == 0
def reset_resolution(): win32api.ChangeDisplaySettings(None, 0)

# ---------- Spotify ----------
def media(vk):
    ctypes.windll.user32.keybd_event(vk, 0, 0, 0); ctypes.windll.user32.keybd_event(vk, 0, 2, 0)
def spotify_title():
    pids = {p.pid for p in psutil.process_iter(["name"]) if p.info["name"] == "Spotify.exe"}
    found = []
    def cb(h, _):
        if win32process.GetWindowThreadProcessId(h)[1] in pids and win32gui.GetClassName(h).startswith("Chrome_WidgetWin"):
            if win32gui.GetWindowText(h): found.append(win32gui.GetWindowText(h))
    if pids: win32gui.EnumWindows(cb, None)
    return found[0] if found else None
def is_ad(t): return bool(t) and " - " not in t and t not in ("Spotify Free", "Spotify Premium")
def volumes():
    try: return [s.SimpleAudioVolume for s in AudioUtilities.GetAllSessions() if s.Process and s.Process.name() == "Spotify.exe"]
    except Exception: return []

# ---------- GPU-Erkennung ----------
GPUS = {"GTX 1650": (r"GTX 1650(?! (Ti|SUPER))", 160), "RTX 5060": (r"RTX 5060(?! Ti)", 240)}  # Muster, Start-FPS-Limit
def detect_gpu():
    try: return run("nvidia-smi", "--query-gpu=name", "--format=csv,noheader").stdout.strip() or "keine NVIDIA-GPU"
    except Exception: return "keine NVIDIA-GPU"
def gpu_matches(selected, detected): return bool(re.search(GPUS[selected][0], detected, re.I))

# ---------- Albumcover über die Windows-Mediensteuerung ----------
async def _media():
    from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionManager as Manager
    from winrt.windows.storage.streams import Buffer, InputStreamOptions
    for s in (await Manager.request_async()).get_sessions():
        if "spotify" in s.source_app_user_model_id.lower():
            p = await s.try_get_media_properties_async()
            if not p.thumbnail: return None
            stream = await p.thumbnail.open_read_async()
            buf = Buffer(stream.size)
            await stream.read_async(buf, buf.capacity, InputStreamOptions.READ_AHEAD)
            return bytes(buf)
def cover():
    try: return asyncio.run(_media())
    except Exception: return None

# ---------- Updates (nur Hinweis, kein automatischer Download) ----------
def newer_release():
    try:
        info = json.loads((Path(getattr(sys, "_MEIPASS", APPDIR)) / "build.json").read_text())
        with urllib.request.urlopen(f"https://api.github.com/repos/{info['repo']}/releases/latest", timeout=5) as r:
            rel = json.load(r)
        return rel["html_url"] if rel["tag_name"] != "v" + info["version"] else ""
    except Exception: return None

# ---------- Messwerte ----------
frames = collections.deque(maxlen=5000)
def start_presentmon():
    exe = APPDIR / "PresentMon.exe"
    if not exe.exists(): return None
    p = subprocess.Popen([str(exe), "--process_name", GAME, "--output_stdout", "--v1_metrics",
        "--stop_existing_session", "--session_name", "FnOpt"], stdout=subprocess.PIPE, text=True, creationflags=NOWIN)
    def reader():
        col = None
        for row in csv.reader(p.stdout):
            if "Application" in row: col = [c.lower() for c in row].index("msbetweenpresents")
            elif col is not None:
                try: frames.append(float(row[col]))
                except (ValueError, IndexError): pass
    threading.Thread(target=reader, daemon=True).start()
    return p
def fps_stats(ms):
    if not ms: return None
    worst = sorted(ms, reverse=True)[:max(1, len(ms) // 100)]
    avg = sum(ms) / len(ms)
    return 1000 / avg, 1000 / (sum(worst) / len(worst)), avg
def gpu():
    try:
        a = run("nvidia-smi", "--query-gpu=utilization.gpu,temperature.gpu", "--format=csv,noheader,nounits").stdout.split(",")
        return int(a[0]), int(a[1])
    except Exception: return None, None
def cpu_temp():
    """Benötigt LibreHardwareMonitor mit Webserver auf Port 8085."""
    try: tree = json.load(urllib.request.urlopen("http://127.0.0.1:8085/data.json", timeout=0.3))
    except Exception: return None
    stack = [tree]
    while stack:
        n = stack.pop(); stack += n.get("Children", [])
        if n.get("Text") == "CPU Package" and "°C" in n.get("Value", ""): return n["Value"]
