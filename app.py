import collections, os, shutil, sys, threading, time
import psutil, comtypes
from PySide6.QtCore import Qt, QTimer, QPointF, QPropertyAnimation
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import *
import core

cfg = {"name": "NEXUS OPTIMIZER", "gpu": "GTX 1650", "caps": {}, "updates": False, "logo": "", "icon": "", "accent": "#8b5cf6", "profile": "Competitive",
       "auto": True, "admute": True, "close": "", "res": ["1440x1080", "1280x960", "1280x1024", "1600x1080", "1720x1080"]}
cfg.update(core.load("config.json", {}))
def persist(): core.save("config.json", cfg)

class Graph(QWidget):
    def __init__(s):
        super().__init__(); s.data = collections.deque(maxlen=120); s.setMinimumHeight(110)
    def paintEvent(s, _):
        p = QPainter(s); p.setRenderHint(QPainter.Antialiasing); p.fillRect(s.rect(), QColor("#12121c"))
        p.setPen(QColor("#aaa")); p.drawText(8, 16, "FPS-Verlauf (2 min)")
        if len(s.data) > 1:
            top = max(s.data) * 1.1 or 1
            p.setPen(QPen(QColor(cfg["accent"]), 2))
            p.drawPolyline(QPolygonF([QPointF(i * s.width() / 119, s.height() * (1 - v / top)) for i, v in enumerate(s.data)]))

class Main(QMainWindow):
    def __init__(s):
        super().__init__(); s.resize(820, 620)
        s.live, s.window10, s.bench, s.results = {}, collections.deque(maxlen=10), None, {}
        s.running = s.muted = False
        s.detected, s.cover = core.detect_gpu(), None
        s.results = core.load("benchmarks.json", {})
        root = QWidget(); s.setCentralWidget(root); v = QVBoxLayout(root)
        head = QHBoxLayout(); s.logo = QLabel(); s.title = QLabel(objectName="title")
        head.addWidget(s.logo); head.addWidget(s.title, 1); v.addLayout(head)
        tabs = QTabWidget(); v.addWidget(tabs)
        def page(name):
            w = QWidget(); tabs.addTab(w, name); return QVBoxLayout(w)
        def button(layout, text, fn):
            b = QPushButton(text); b.clicked.connect(lambda _=False: fn()); layout.addWidget(b); return b

        d = page("Dashboard")
        s.gpubox = QComboBox(); s.gpubox.addItems(core.GPUS); s.gpubox.setCurrentText(cfg["gpu"]); d.addWidget(s.gpubox)
        s.gpuinfo = QLabel(); d.addWidget(s.gpuinfo)
        grid = QGridLayout(); d.addLayout(grid); s.tiles = {}
        for i, n in enumerate(["FPS", "Ø FPS", "1% Low", "Frametime", "CPU", "GPU", "RAM", "RAM frei", "CPU-Temp", "GPU-Temp"]):
            l = QLabel(objectName="tile"); l.setAlignment(Qt.AlignCenter); grid.addWidget(l, i // 5, i % 5); s.tiles[n] = l
        s.graph = Graph(); d.addWidget(s.graph)

        o = page("Profile")
        s.cap = QSpinBox(); s.cap.setRange(60, 360); s.cap.setPrefix("FPS-Limit für diese GPU: "); o.addWidget(s.cap)
        s.cap.valueChanged.connect(lambda x: (cfg["caps"].update({cfg["gpu"]: x}), persist()))
        s.gpubox.currentTextChanged.connect(s.select_gpu); s.select_gpu(cfg["gpu"])
        s.combo = QComboBox(); s.combo.addItems(core.PROFILES); s.combo.setCurrentText(cfg["profile"]); o.addWidget(s.combo)
        button(o, "Profil aktivieren", s.activate)
        button(o, "Alles wiederherstellen", s.restore)
        button(o, "Windows-Autostart verwalten", lambda: os.startfile("ms-settings:startupapps"))
        s.auto = QCheckBox("Bei Fortnite-Start automatisch anwenden"); s.auto.setChecked(cfg["auto"]); o.addWidget(s.auto)
        s.auto.toggled.connect(lambda x: (cfg.update(auto=x), persist()))
        s.log = QPlainTextEdit(readOnly=True); o.addWidget(s.log)
        s.log.setPlainText("Von Hand im Spiel/Treiber: Reflex = Ein + Boost · VSync aus · Performance-Modus · "
                           "NVIDIA: Niedrige Latenz Ein, maximale Leistung · Overlays in Discord/NVIDIA aus.")

        r = page("Stretch")
        r.addWidget(QLabel("Auflösung zuerst in der NVIDIA-Systemsteuerung anlegen, Skalierung: Vollbild, auf GPU.\n"
                           "In Turnieren kann Stretch eingeschränkt sein: vorher die Regeln prüfen."))
        s.reslist = QListWidget(); s.reslist.addItems(cfg["res"]); r.addWidget(s.reslist)
        h = QHBoxLayout(); r.addLayout(h); s.w, s.h = QSpinBox(), QSpinBox()
        for box, val in ((s.w, 1440), (s.h, 1080)):
            box.setRange(640, 3840); box.setValue(val); h.addWidget(box)
        button(h, "Speichern", s.add_res)
        button(r, "Gewählte Auflösung anwenden", s.apply_res)
        button(r, "Originalauflösung wiederherstellen", lambda: (core.reset_resolution(), s.say(core.restore_ini())))

        m = page("Spotify"); s.song = QLabel("Spotify nicht erkannt"); m.addWidget(s.song)
        s.art = QLabel(); m.addWidget(s.art)
        button(m, "Spotify starten", lambda: os.startfile("spotify:"))
        h = QHBoxLayout(); m.addLayout(h)
        for text, vk in (("⏮", 0xB1), ("⏯", 0xB3), ("⏭", 0xB0)):
            button(h, text, lambda k=vk: core.media(k))
        vol = QSlider(Qt.Horizontal); vol.setRange(0, 100); m.addWidget(QLabel("Spotify-Lautstärke")); m.addWidget(vol)
        cur = core.volumes(); vol.setValue(int(cur[0].GetMasterVolume() * 100) if cur else 100)
        vol.valueChanged.connect(lambda x: [a.SetMasterVolume(x / 100, None) for a in core.volumes()])
        ad = QCheckBox("Werbung stummschalten"); ad.setChecked(cfg["admute"]); m.addWidget(ad)
        ad.toggled.connect(lambda x: (cfg.update(admute=x), persist())); m.addStretch()

        b = page("Benchmark")
        b.addWidget(QLabel("Je 60 s unter gleichen Bedingungen spielen (z. B. dieselbe Creative-Map)."))
        button(b, "Messung VORHER", lambda: s.start_bench("Vorher"))
        button(b, "Messung NACHHER", lambda: s.start_bench("Nachher"))
        s.out = QPlainTextEdit(readOnly=True); b.addWidget(s.out)

        e = page("Einstellungen"); f = QFormLayout(); e.addLayout(f)
        name, close = QLineEdit(cfg["name"]), QLineEdit(cfg["close"])
        f.addRow("App-Name", name); f.addRow("Bei Zero Delay schließen (z. B. chrome.exe)", close)
        button(e, "Speichern", lambda: (cfg.update(name=name.text().strip() or cfg["name"], close=close.text()), persist(), s.brand()))
        button(e, "Logo wählen", lambda: s.pick("logo"))
        button(e, "Icon wählen", lambda: s.pick("icon"))
        button(e, "Akzentfarbe wählen", s.color)
        up = QCheckBox("Beim Start nach Updates suchen"); up.setChecked(cfg["updates"]); e.addWidget(up)
        up.toggled.connect(lambda x: (cfg.update(updates=x), persist()))
        button(e, "Jetzt nach Updates suchen", s.update_check); e.addStretch()
        tabs.currentChanged.connect(lambda i: s.fade(tabs.widget(i)))
        if cfg["updates"] and "--selftest" not in sys.argv: QTimer.singleShot(2000, lambda: s.update_check(quiet=True))

        s.pm = core.start_presentmon(); s.brand()
        threading.Thread(target=s.sample, daemon=True).start()
        s.timer = QTimer(s); s.timer.timeout.connect(s.tick); s.timer.start(1000)

    def select_gpu(s, gpu):
        cfg["gpu"] = gpu; persist(); ok = core.gpu_matches(gpu, s.detected)
        s.gpuinfo.setText(f"Eingebaut: {s.detected}\nAusgewählt: {gpu}\n" + ("✔ Passt zur Hardware" if ok else "✖ Passt nicht: Profile sind gesperrt"))
        s.cap.setValue(cfg["caps"].get(gpu, core.GPUS[gpu][1]))
    def fade(s, widget):
        effect = QGraphicsOpacityEffect(widget); widget.setGraphicsEffect(effect)
        s.anim = QPropertyAnimation(effect, b"opacity", s); s.anim.setDuration(250)
        s.anim.setStartValue(0.0); s.anim.setEndValue(1.0)
        s.anim.finished.connect(lambda: widget.setGraphicsEffect(None)); s.anim.start()
    def update_check(s, quiet=False):
        url = core.newer_release()
        if url:
            if QMessageBox.question(s, cfg["name"], "Neue Version verfügbar. Download-Seite öffnen?") == QMessageBox.Yes: os.startfile(url)
        elif not quiet: s.say("Du bist aktuell." if url == "" else "Update-Prüfung nicht möglich.")
    def say(s, text): s.log.appendPlainText(text); QMessageBox.information(s, cfg["name"], text)
    def brand(s):
        s.setWindowTitle(cfg["name"]); s.title.setText(cfg["name"])
        s.logo.setPixmap(QPixmap(cfg["logo"]).scaled(48, 48, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        s.setWindowIcon(QIcon(cfg["icon"]))
        s.setStyleSheet(f"""*{{color:#eee;font-family:'Segoe UI';font-size:14px}} QMainWindow,QDialog,QTabWidget::pane,QStackedWidget>QWidget{{background:#0a0a10}}
        QTabBar::tab{{background:#14141f;padding:9px 16px}} QTabBar::tab:selected{{border-bottom:3px solid {cfg['accent']}}}
        QPushButton{{background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 {cfg['accent']},stop:1 #2563eb);border:0;border-radius:8px;padding:9px}}
        QPushButton:hover{{background:{cfg['accent']}}} QLineEdit,QSpinBox,QComboBox,QListWidget,QPlainTextEdit{{background:#14141f;border:1px solid #2a2a40;padding:4px}}
        #title{{font-size:24px;font-weight:bold;color:{cfg['accent']}}} #tile{{background:#14141f;border-radius:10px;padding:12px}}""")
    def pick(s, key):
        path, _ = QFileDialog.getOpenFileName(s, "Bild wählen", "", "Bilder (*.png *.jpg *.ico)")
        if path:
            target = core.DATA / (key + os.path.splitext(path)[1])
            if os.path.abspath(path) != str(target): shutil.copyfile(path, target)
            cfg[key] = str(target); persist(); s.brand()
    def color(s):
        c = QColorDialog.getColor(QColor(cfg["accent"]), s)
        if c.isValid(): cfg["accent"] = c.name(); persist(); s.brand()

    def activate(s):
        if not core.gpu_matches(cfg["gpu"], s.detected): return s.say("Gewählte GPU passt nicht zur Hardware. Nichts geändert.")
        name = s.combo.currentText(); plan, mouse, low, fps, close = core.PROFILES[name]
        text = ["Spielmodus an, Aufnahme aus", "Höchstleistung" if plan == core.HIGH else "Ausbalanciert"]
        if fps: fps = s.cap.value()
        if mouse: text.append("Mausbeschleunigung aus")
        if low: text.append("Discord/Spotify/OneDrive drosseln")
        if fps is not None: text.append(f"FPS-Limit in Fortnite: {fps or 'unbegrenzt'}")
        if close and cfg["close"]: text.append("Schließen: " + cfg["close"])
        if QMessageBox.question(s, "Änderungen bestätigen", "\n".join(text)) != QMessageBox.Yes: return
        cfg["profile"] = name; persist()
        log = core.apply_system(name, cfg["close"])
        if fps is not None: log.append(core.write_ini({"FrameRateLimit": f"{fps}.000000"}))
        s.log.setPlainText("\n".join(log))
    def restore(s):
        core.restore_system(); core.reset_resolution(); s.say("Windows wiederhergestellt. " + core.restore_ini())
    def add_res(s):
        r = f"{s.w.value()}x{s.h.value()}"
        if r not in cfg["res"]: cfg["res"].append(r); s.reslist.addItem(r); persist()
    def apply_res(s):
        item = s.reslist.currentItem()
        if not item: return
        w, h = map(int, item.text().split("x"))
        if core.game_running(): return s.say("Bitte zuerst Fortnite beenden.")
        if not core.set_resolution(w, h): return s.say("Auflösung nicht verfügbar. Erst in NVIDIA anlegen.")
        box = QMessageBox(QMessageBox.Question, cfg["name"], "Bild behalten? Rücksprung in 15 s.", QMessageBox.Yes | QMessageBox.No, s)
        QTimer.singleShot(15000, box, box.reject)
        if box.exec() != QMessageBox.Yes: return core.reset_resolution()
        keys = {"ResolutionSizeX": w, "ResolutionSizeY": h, "LastUserConfirmedResolutionSizeX": w,
                "LastUserConfirmedResolutionSizeY": h, "FullscreenMode": 0, "LastConfirmedFullscreenMode": 0}
        s.say(core.write_ini(keys))

    def start_bench(s, label):
        if not s.pm: return s.out.setPlainText("PresentMon.exe fehlt neben der App.")
        s.bench = {"label": label, "end": time.time() + 60, "ms": [], "cpu": [], "gpu": []}
        s.out.setPlainText(f"Messung {label} läuft (60 s) …")
    def finish_bench(s):
        b, s.bench = s.bench, None
        st = core.fps_stats(b["ms"])
        if not st: return s.out.setPlainText("Keine Frames gemessen. Lief Fortnite?")
        mean = lambda a: sum(a) / len(a) if a else 0
        s.results[b["label"]] = {"Ø FPS": st[0], "1% Low": st[1], "Frametime ms": st[2], "CPU %": mean(b["cpu"]), "GPU %": mean(b["gpu"])}
        lines = []
        for key in s.results[b["label"]]:
            top = max(r[key] for r in s.results.values()) or 1
            lines.append(key)
            lines += [f"  {n:8} {'█' * int(30 * r[key] / top)} {r[key]:.1f}" for n, r in s.results.items()]
        core.save("benchmarks.json", s.results); s.out.setPlainText("\n".join(lines))

    def sample(s):
        """Hintergrund-Thread, damit die Oberfläche nicht hängt."""
        while True:
            g, t = core.gpu(); m = psutil.virtual_memory()
            s.live = {"CPU": psutil.cpu_percent(), "GPU": g, "GPU-Temp": t, "CPU-Temp": core.cpu_temp(),
                      "RAM": m.percent, "RAM frei": m.available / 2**30, "cover": core.cover(), "game": core.game_running()}
            time.sleep(1)
    def tick(s):
        d = s.live
        new = []
        while core.frames: new.append(core.frames.popleft())
        s.window10.append(new)
        now, long = core.fps_stats(new), core.fps_stats([x for part in s.window10 for x in part])
        values = {"FPS": now and f"{now[0]:.0f}", "Ø FPS": long and f"{long[0]:.0f}", "1% Low": long and f"{long[1]:.0f}",
                  "Frametime": now and f"{now[2]:.1f} ms", "CPU": d.get("CPU") is not None and f"{d['CPU']:.0f} %",
                  "GPU": d.get("GPU") is not None and f"{d['GPU']} %", "RAM": d.get("RAM") and f"{d['RAM']:.0f} %",
                  "RAM frei": d.get("RAM frei") and f"{d['RAM frei']:.1f} GB", "CPU-Temp": d.get("CPU-Temp"),
                  "GPU-Temp": d.get("GPU-Temp") and f"{d['GPU-Temp']} °C"}
        for n, l in s.tiles.items(): l.setText(f"{n}\n{values[n] or '–'}")
        if now: s.graph.data.append(now[0]); s.graph.update()
        if s.bench:
            s.bench["ms"] += new; s.bench["cpu"].append(d.get("CPU") or 0); s.bench["gpu"].append(d.get("GPU") or 0)
            if time.time() >= s.bench["end"]: s.finish_bench()
        # Fortnite-Erkennung
        running = d.get("game", False)
        if running != s.running:
            s.running = running
            if running and cfg["auto"] and core.gpu_matches(cfg["gpu"], s.detected): s.log.setPlainText("\n".join(core.apply_system(cfg["profile"], cfg["close"])))
            elif not running: core.restore_system()
        elif running and core.PROFILES[cfg["profile"]][2] and core.load("backup_sys.json", None): core.throttle()
        # Spotify
        title = core.spotify_title(); s.song.setText(title or "Spotify nicht erkannt (Fenster minimiert im Tray?)")
        art = d.get("cover")
        if art != s.cover:
            s.cover = art; pix = QPixmap(); pix.loadFromData(art or b"")
            s.art.setPixmap(pix.scaled(220, 220, Qt.KeepAspectRatio, Qt.SmoothTransformation) if art else QPixmap())
        ad = cfg["admute"] and core.is_ad(title)
        if ad != s.muted:
            for a in core.volumes(): a.SetMute(ad, None)
            s.muted = ad
    def closeEvent(s, e):
        core.restore_system()
        if s.muted:
            for a in core.volumes(): a.SetMute(False, None)
        if s.pm: s.pm.terminate()
        e.accept()

if __name__ == "__main__":
    if "--restore" in sys.argv:  # wird vom Deinstaller aufgerufen
        core.restore_system(); core.reset_resolution(); core.restore_ini(); sys.exit(0)
    app = QApplication(sys.argv); w = Main(); w.show()
    if "--selftest" in sys.argv: QTimer.singleShot(3000, w.close)
    sys.exit(app.exec())
