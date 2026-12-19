# -*- coding: utf-8 -*-
"""
VBAN Radio v2 - Enigma2-Plugin

Architektur (wie das funktionierende Minimal-Plugin):
  Plugin (GUI)  --startet-->  vban2gst.py | gst-launch-1.0 ... dvbaudiosink
Empfang, Pipe und FLRIG-Abfrage laufen komplett in eigenen Prozessen, Enigma2 selbst
oeffnet keine Sockets und startet keine Threads. Das Hilfsprogramm schreibt den
Pegel nach /tmp/vbanradio_meter, das Plugin liest ihn per Timer und zeigt das S-Meter (Quelle: FLRIG, rig.get_smeter).
"""
import os
import signal
import subprocess
import time

try:
    from shlex import quote
except ImportError:  # Python 2
    from pipes import quote

from enigma import eTimer
from Components.ActionMap import ActionMap
from Components.config import (config, ConfigSubsection, ConfigInteger, ConfigText,
                               getConfigListEntry)
from Components.ConfigList import ConfigListScreen
from Components.Label import Label
from Components.Pixmap import Pixmap
from Plugins.Plugin import PluginDescriptor
from Screens.Screen import Screen
from Tools.LoadPixmap import LoadPixmap

PLUGIN_DIR = os.path.dirname(os.path.abspath(__file__))
HELPER = os.path.join(PLUGIN_DIR, "vban2gst.py")
METER_FILE = "/tmp/vbanradio_meter"
NFRAMES = 48

# ------------------------------------------------------------ Einstellungen --
config.plugins.vbanradio = ConfigSubsection()
cfg = config.plugins.vbanradio
cfg.port = ConfigInteger(default=16980, limits=(1024, 65535))
cfg.stream = ConfigText(default="affen", fixed_size=False)
cfg.rate = ConfigInteger(default=48000, limits=(8000, 192000))
cfg.channels = ConfigInteger(default=2, limits=(1, 8))
cfg.sink = ConfigText(default="dvbaudiosink sync=false", fixed_size=False)
cfg.flrig_host = ConfigText(default="172.16.1.58", fixed_size=False)
cfg.flrig_port = ConfigInteger(default=12345, limits=(1, 65535))


def raw_text(raw):
    if raw <= 50:
        return "S%d" % round(raw / 50.0 * 9)
    return "S9+%d dB" % round((raw - 50) / 50.0 * 60)


def read_meter():
    """-> (audio_db, flrig_raw, flrig_ok) oder None, wenn Hilfsprozess nichts liefert."""
    try:
        if time.time() - os.stat(METER_FILE).st_mtime > 1.5:
            return None
        with open(METER_FILE) as f:
            a, b, c = f.read().split()
        return float(a), float(b), c == "1"
    except Exception:
        return None


# ----------------------------------------------------------------- GUI ------
class VBANMain(Screen):
    skin = """
    <screen name="VBANRadio" position="center,center" size="640,430" title="VBAN Radio">
        <widget name="meter" position="140,15" size="360,220" alphatest="on" />
        <widget name="readout" position="20,242" size="600,36" font="Regular;30" halign="center" valign="center" />
        <widget name="status" position="20,284" size="600,32" font="Regular;24" halign="center" valign="center" />
        <widget name="info" position="20,318" size="600,30" font="Regular;20" halign="center" valign="center" foregroundColor="#aaaaaa" />
        <widget name="source" position="20,348" size="600,30" font="Regular;20" halign="center" valign="center" foregroundColor="#aaaaaa" />
        <eLabel text="Rot: Start/Stop    Gruen: Einstellungen    Exit: Beenden"
                position="10,390" size="620,30" font="Regular;18" halign="center" valign="center" />
    </screen>"""

    def __init__(self, session):
        Screen.__init__(self, session)
        self.session = session
        self.proc = None
        self.old_service = None
        self.tv_stopped = False
        self.cleaned = False
        self.pix = []
        self.value = 0.0
        self.last_idx = -1

        self["meter"] = Pixmap()
        self["readout"] = Label("")
        self["status"] = Label("")
        self["info"] = Label("")
        self["source"] = Label("")
        self["actions"] = ActionMap(["OkCancelActions", "ColorActions"], {
            "cancel": self.exitPlugin, "red": self.toggle,
            "green": self.setup}, -1)

        self.timer = eTimer()
        self.timer.callback.append(self.update)
        self.onLayoutFinish.append(self.start)
        self.onClose.append(self.cleanup)

    # --- Start/Stop des Audioprozesses
    def start(self):
        for i in range(NFRAMES):
            self.pix.append(LoadPixmap(os.path.join(PLUGIN_DIR, "meter", "meter_%02d.png" % i)))
        # TV-Sender merken und stoppen, damit dvbaudiosink frei ist
        self.old_service = self.session.nav.getCurrentlyPlayingServiceReference()
        self.session.nav.stopService()
        self.tv_stopped = True
        self.launch()
        self.timer.start(60, False)

    def launch(self):
        self.halt()
        try:
            os.remove(METER_FILE)
        except OSError:
            pass
        flrig_host = cfg.flrig_host.value.strip()
        cmd = ("/usr/bin/env python -u %s %d %s %s %d | "
               "gst-launch-1.0 -q fdsrc do-timestamp=true ! "
               "rawaudioparse use-sink-caps=false format=pcm pcm-format=s16le "
               "sample-rate=%d num-channels=%d ! "
               "audioconvert ! audioresample ! %s") % (
            quote(HELPER), cfg.port.value, quote(cfg.stream.value.strip()),
            quote(flrig_host), cfg.flrig_port.value,
            cfg.rate.value, cfg.channels.value, cfg.sink.value)
        # eigene Prozessgruppe, damit Python UND GStreamer zusammen beendet werden
        self.proc = subprocess.Popen(cmd, shell=True, preexec_fn=os.setsid)

    def halt(self):
        p, self.proc = self.proc, None
        if p is not None:
            try:
                os.killpg(os.getpgid(p.pid), signal.SIGTERM)
            except Exception:
                pass
            try:
                p.wait()
            except Exception:
                pass

    def toggle(self):
        if self.proc is not None:
            self.halt()
        else:
            self.launch()

    def cleanup(self):
        if self.cleaned:
            return
        self.cleaned = True
        self.timer.stop()
        self.halt()
        try:
            os.remove(METER_FILE)
        except OSError:
            pass
        if self.tv_stopped and self.old_service:
            self.session.nav.playService(self.old_service)

    def exitPlugin(self):
        self.cleanup()
        self.close()

    # --- Einstellungen
    def setup(self):
        self.session.openWithCallback(self.setup_done, VBANSetup)

    def setup_done(self, *args):
        if self.proc is not None:
            self.launch()

    # --- Anzeige
    def update(self):
        m = read_meter()
        playing = bool(self.proc is not None and self.proc.poll() is None)
        active = bool(m and m[0] > -119)
        ok = bool(m and m[2])
        target = m[1] if ok else 0.0
        if not cfg.flrig_host.value.strip():
            src = "FLRIG-Host nicht gesetzt (Gruen = Einstellungen)"
        else:
            src = "S-Meter: FLRIG %s:%d%s" % (cfg.flrig_host.value, cfg.flrig_port.value,
                                              "" if ok else " - keine Verbindung")
        # schnell hoch, langsam zurueck - wie ein Drehspulinstrument
        k = 0.45 if target > self.value else 0.12
        self.value += (target - self.value) * k
        idx = int(round(max(0.0, min(100.0, self.value)) / 100.0 * (NFRAMES - 1)))
        if idx != self.last_idx and self.pix and self.pix[idx] is not None:
            self["meter"].instance.setPixmap(self.pix[idx])
            self.last_idx = idx
        self["readout"].setText(raw_text(self.value))
        if self.proc is None:
            self["status"].setText("Gestoppt (Rot = Start)")
        elif not playing:
            self["status"].setText("Audioprozess beendet - Audiosink pruefen (Gruen)")
        elif active:
            self["status"].setText("Empfange VBAN-Stream")
        else:
            self["status"].setText("Warte auf VBAN auf Port %d ..." % cfg.port.value)
        self["info"].setText("Stream '%s', %d Hz, %d Kanaele" % (
            cfg.stream.value or "*", cfg.rate.value, cfg.channels.value))
        self["source"].setText(src)


class VBANSetup(ConfigListScreen, Screen):
    skin = """
    <screen name="VBANRadioSetup" position="center,center" size="640,400" title="VBAN Radio - Einstellungen">
        <widget name="config" position="10,10" size="620,340" scrollbarMode="showOnDemand" />
        <eLabel text="Gruen: Speichern    Rot/Exit: Abbrechen" position="10,360" size="620,30"
                font="Regular;20" halign="center" valign="center" />
    </screen>"""

    def __init__(self, session):
        Screen.__init__(self, session)
        entries = [
            getConfigListEntry("VBAN-Port", cfg.port),
            getConfigListEntry("Streamname (leer = alle)", cfg.stream),
            getConfigListEntry("Samplerate (Hz)", cfg.rate),
            getConfigListEntry("Kanaele", cfg.channels),
            getConfigListEntry("GStreamer-Audiosink", cfg.sink),
            getConfigListEntry("FLRIG-Host", cfg.flrig_host),
            getConfigListEntry("FLRIG-Port", cfg.flrig_port),
        ]
        ConfigListScreen.__init__(self, entries, session=session)
        self["actions"] = ActionMap(["SetupActions", "ColorActions"], {
            "green": self.keySave, "save": self.keySave,
            "red": self.keyCancel, "cancel": self.keyCancel}, -2)


# -------------------------------------------------------------- Einstieg ----
def main(session, **kwargs):
    session.open(VBANMain)


def Plugins(**kwargs):
    return [PluginDescriptor(name="VBAN Radio",
                             description="VBAN-Empfaenger mit FLRIG-S-Meter",
                             where=PluginDescriptor.WHERE_PLUGINMENU,
                             icon="plugin.png", fnc=main)]
