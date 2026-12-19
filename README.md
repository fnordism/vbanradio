# VBAN Radio (Enigma2-Plugin)

Empfängt einen VBAN-Audiostream (UDP) auf einer Enigma2-Box, gibt ihn über GStreamer aus
und zeigt ein S-Meter mit Zeigerinstrument. Der S-Meter-Wert kommt von FLRIG
(`rig.get_smeter` per XML-RPC).

## Funktionsweise

Das Plugin stoppt den TV-Sender (damit `dvbaudiosink` frei ist) und startet in einer eigenen
Prozessgruppe:

```
python vban2gst.py <port> <stream> <flrig-host> <flrig-port> | gst-launch-1.0 fdsrc ! rawaudioparse ! audioconvert ! audioresample ! dvbaudiosink sync=false
```

* `vban2gst.py` entfernt den 28-Byte-VBAN-Header, filtert nach Streamname, schreibt die PCM-Daten
  nach stdout und fragt FLRIG ab. Der Wert landet in `/tmp/vbanradio_meter`.
* Das Plugin liest diese Datei per Timer und zeigt die passende von 48 vorgerenderten
  Zeigerstellungen (`meter/meter_00.png` ... `meter_47.png`).
* Enigma2 selbst öffnet keine Sockets und startet keine Threads.

Standardwerte: Port 16980, Stream `affen`, 48 kHz, 16 Bit (S16LE), 2 Kanäle,
FLRIG 172.16.1.58:12345. Alles ist im Plugin unter Grün → Einstellungen änderbar.

## Installation

```
cp -r VBANRadio /usr/lib/enigma2/python/Plugins/Extensions/
killall -9 enigma2
```

Voraussetzungen auf der Box: `gst-launch-1.0` mit `rawaudioparse`, `audioconvert`,
`audioresample` und `dvbaudiosink`; Python (`python` im Pfad); in FLRIG ist der XML-RPC-Server
aktiv (Port 12345).

## Bedienung

Rot: Start/Stop · Grün: Einstellungen · Exit: Beenden (der TV-Sender wird wiederhergestellt).

## Die Zeigerbilder neu erzeugen

`python3 VBANRadio/make_frames.py VBANRadio/meter` (benötigt Pillow und DejaVu-Schriften).

## Hinweis

Nur der Hilfsprozess ist mit simulierten VBAN-Paketen getestet. Die Plugin-Oberfläche wurde
nicht auf jedem Image geprüft.
