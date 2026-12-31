# Perzeptueller Modus

Der perzeptuelle Modus von HWEncoderX wählt die Kompression für jedes Video passend zum Bildschirm und zum Sitzabstand. Die GPU testet mehrere Einstellungen an ausgewählten Szenen. HWEncoderX sucht die kleinste Datei innerhalb der Qualitätsgrenzen.

## Wie weit sitzt du vom Fernseher entfernt?

Miss den Abstand **D** vom Bildschirm bis zu deinen Augen auf dem Sofa. Die Zollangabe ist die Diagonale. HWEncoderX berechnet die Höhe **H** und teilt D durch H. Mit den Reglern kannst du den Modellwechsel nachvollziehen.

<div class="viewing" data-viewing>
  <div class="diagram">
    <img src="../../assets/viewing-distance.png" alt="Abstand zwischen dem Fernseher und den Augen einer Person auf dem Sofa" width="2172" height="724">
    <span class="height">H = <b data-height>0,81</b> m</span>
    <span class="distance">D = <b data-distance>3,00</b> m</span>
  </div>
  <div class="controls">
    <label>Bildschirmdiagonale <b><output data-inches>65</output>″</b>
      <input type="range" name="inches" min="10" max="200" value="65" step="1">
    </label>
    <label>Abstand zu den Augen <b><output data-meters>3,00</output> m</b>
      <input type="range" name="distance" min="0.3" max="12" value="3" step="0.1">
    </label>
  </div>
  <output class="result" aria-live="polite">D / H = <b data-ratio>3,71</b> · 4K <b data-model>3H</b> · SDR <b data-target>6 / 9</b></output>
  <p>Beispiel für einen 4K-Bildschirm im Format 16:9. Die Grafik ist schematisch. Das Ergebnis zeigt das Modell und die Grenzen für Mittelwert und P95 bei SDR.</p>
</div>

Ein 65-Zoll-Bildschirm ist etwa 81 cm hoch. Bei 3 m beträgt der Abstand 3,71 Bildschirmhöhen, bei 1,5 m sind es 1,85. Aus der Nähe nehmen Details und Bildfehler einen größeren Teil des Sichtfelds ein. Bei der benutzerdefinierten Einstellung verwendet HWEncoderX für 4K unter 2,25H das Modell 1,5H und ab 2,25H das Modell 3H. Full HD nutzt 3H.

## Wie wird der Qualitätsverlust gemessen?

**VMAF** ist eine von Netflix und Universitäten entwickelte Metrik für die Bildqualität. Die Modelle verknüpfen Bildmessungen mit Bewertungen von Zuschauern unter kontrollierten Bedingungen. Sie erfassen etwa Detailverluste und sichtbare Abstufungen in Farbverläufen. HWEncoderX nutzt separate Modelle für SDR und HDR und ab 48 fps die Variante für hohe Bildraten.

Bei einem Film von 90 Minuten analysiert HWEncoderX sechs verteilte Ausschnitte. Es richtet die Bilder zeitlich aus und vergleicht das Original mit sich selbst und mit jeder komprimierten Version. Für einen 4K-Fernseher werden beide Bilder mit 3840 × 2160 bewertet. Bei HDR10+ und Dolby Vision 8.1 misst die App die kompatible HDR-Basisschicht und prüft Metadaten separat.

Der Verlust pro Bild ist der Referenzwert abzüglich des Ergebniswerts. Negative Unterschiede zählen als null. Von 98 auf 94 sind es 4 Punkte. Der **Mittelwert** beschreibt die Szene. Beim **95. Perzentil (P95)** liegen 95 % der gemessenen Bilder auf oder unter diesem Wert. So werden hohe Verluste sichtbar, die der Mittelwert verdecken kann.

## Woher kommen die Grenzwerte?

HWEncoderX hat die Grenzen anhand von Kompressionstests mit verschiedenen GPUs festgelegt. VMAF liefert die Punktwerte. Das Projekt legt den zulässigen Verlust je Sehbedingung fest. Beide Grenzen gelten für jede Szene. Die höchsten Werte können in verschiedenen Szenen auftreten. VMAF-Punkte sind weder Einsparungsprozente noch eine Garantie für identische Bilder.

| Anzeige / Modell | SDR-Ziel | HDR-Ziel |
| --- | ---: | ---: |
| Full HD · 3H | 3,5 / 7 | 5 / 9 |
| 4K bei normalem Betrachtungsabstand · 3H | 6 / 9 | 7,5 / 11 |
| 4K nah dran · 1,5H | 3 / 6 | 4 / 8 |

Bei normalem 4K-Abstand beträgt die Grenze für den mittleren SDR-Verlust 6 Punkte. Bei Testvideo 1 sank die Videoersparnis des Ausschnitts mit NVIDIA von 94,67 % auf 91,04 %, als die Grenze auf 4,5 Punkte gesenkt wurde. Der höchste Mittelwert sank von 5,95 auf 4,34 Punkte.

## Ein Video auf drei Bildschirmen

Ein H.264-Ausschnitt mit 1920 × 960 wurde mit Intel Quick Sync (ICQ 14) in HEVC umgewandelt und war 30,69 % kleiner.

| Anzeige / Modell | Mittelwert / P95 | SDR | Ergebnis |
| --- | ---: | ---: | --- |
| Full HD · 3H | 3,40 / 4,30 | 3,5 / 7 | Beide erfüllt |
| 4K bei normalem Betrachtungsabstand · 3H | 6,52 / 7,63 | 6 / 9 | Mittelwert zu hoch |
| 4K nah dran · 1,5H | 5,89 / 7,16 | 3 / 6 | Beide überschritten |

## Eine Regel einrichten

Wähle im Konvertierungsprofil Konvertieren oder Neukomprimieren, aktiviere den perzeptuellen Modus und wähle den Bildschirm. Für einen 1080p-Film auf einem 4K-Fernseher wähle deinen Abstand und behalte die Originalauflösung. Die Analyse simuliert 4K, die Datei bleibt bei 1080p.

Die Analyse dauert bis zu 90 Sekunden. Bei einzelnen Videos bleibt das Original erhalten, falls keine Einstellung Platz spart und beide Grenzen einhält. HWEncoderX prüft auch Größe und Bitrate der Ausgabe. Bei ISO-Titeln hat die vollständige Verarbeitung Vorrang. Abweichungen werden angezeigt. Über die Dateien kannst du zuerst eine Szene vergleichen.

Wenn keine Einstellung das H.265-Video innerhalb der Qualitätsgrenzen verkleinert, prüft HWEncoderX den Audiofilter. Entfernt er Spuren, kopiert das Programm das Originalvideo und speichert die gewählten Spuren nur bei einer kleineren Ausgabedatei. Bleiben alle Audiospuren erhalten, wird der Auftrag übersprungen.

## Quellen und Messungen

- [VMAF v1 · Netflix](https://netflixtechblog.com/vmaf-v1-good-is-not-good-enough-60d7e4244ea8)
- [VMAF · SDR / HDR · 1080p / 4K](https://github.com/Netflix/vmaf/blob/159f2da61118d3b9f20f0ae39cf6bfa7a6057a82/resource/doc/models_v1.md)
- [HWEncoderX · Perzeptueller Modus](https://github.com/MacRimi/HWEncoderX/blob/main/hwencoderx/perceptual.py#L14-L24) · [D / H](https://github.com/MacRimi/HWEncoderX/blob/main/hwencoderx/profiles.py#L28-L43)
- [Tests mit drei GPUs](validacion-perfiles-gpu.md)
