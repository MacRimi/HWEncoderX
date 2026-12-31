# Perzeptueller Modus

Der perzeptuelle Modus passt die Kompression jedes Videos an den Bildschirm, auf dem es angesehen wird, und an den Abstand zum Sofa an. Die GPU kodiert Szenen des Originals mit mehreren Einstellungen. HWEncoderX vergleicht jeden Testausschnitt per VMAF mit dem Original und sucht die Einstellung, die innerhalb der Qualitätsgrenzen am meisten Speicherplatz spart.

<span id="wie-weit-sitzt-du-vom-fernseher-entfernt"></span>

## Wie groß ist der Abstand zum Fernseher?

Den Abstand **D** vom Bildschirm bis zu den Augen auf dem Sofa messen. Die Größe in Zoll gibt die Diagonale an. HWEncoderX berechnet die Höhe **H** des Bildschirms und teilt D durch H. Mit den Reglern lässt sich nachvollziehen, wie das Modell wechselt.

<div class="viewing" data-viewing>
  <div class="diagram">
    <img src="../../assets/viewing-distance.png" alt="Abstand zwischen dem Bildschirm und den Augen einer Person auf dem Sofa" width="2172" height="724">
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
  <p>Beispiel für einen 4K-Bildschirm im Format 16:9. Die Abbildung ist schematisch. Das Ergebnis zeigt das Modell und die Grenzwerte für mittleren Verlust und P95 bei SDR.</p>
</div>

Ein 65-Zoll-Bildschirm ist etwa 81 cm hoch. Bei 3 m entspricht der Abstand 3,71 Bildschirmhöhen, bei 1,5 m sind es 1,85. Aus der Nähe nehmen Details und Bildfehler mehr Platz im Sichtfeld ein. Bei **Benutzerdefiniert** verwendet HWEncoderX unterhalb von 2,25H das 4K-Modell für 1,5H und ab diesem Wert das Modell für 3H. Full HD verwendet 3H.

<span id="wie-wird-der-qualitätsverlust-gemessen"></span>

## So wird der Qualitätsverlust gemessen

**VMAF** (*Video Multi-Method Assessment Fusion*) ist eine Metrik für visuelle Qualität, die Netflix gemeinsam mit Forschenden mehrerer Universitäten entwickelt und als [Open-Source-Projekt auf GitHub](https://github.com/Netflix/vmaf) veröffentlicht hat. Die Modelle kombinieren Bildmesswerte, um zu schätzen, wie Zuschauer die Videoqualität bewerten würden. Trainiert werden sie mit Bewertungen, die unter kontrollierten Bedingungen erhoben wurden. Eine Textur, die Details verliert, oder ein Himmel mit sichtbaren Farbstreifen kann den Punktwert senken.

HWEncoderX wählt das VMAF-Modell passend zum Zielbildschirm und zum Dynamikumfang des Ergebnisses (SDR oder HDR). Konvertiert eine Regel HDR in SDR, gelten das Modell und die Grenzwerte für SDR. Ab 48 Frames pro Sekunde kommt die Variante für hohe Bildraten zum Einsatz.

Bei einem Film von 90 Minuten entnimmt HWEncoderX sechs über das Video verteilte Testausschnitte. Die Frames werden einander zugeordnet, und das Original wird mit sich selbst und mit jeder komprimierten Version verglichen. Für einen 4K-Fernseher werden beide Bilder bei der Analyse mit 3840 × 2160 dargestellt. Bei HDR10+ und Dolby Vision 8.1 wird die kompatible HDR-Schicht gemessen, die Metadaten werden getrennt geprüft.

Der Verlust eines Frames ist der Punktwert der Referenz abzüglich des Punktwerts des Ergebnisses. Ist die Differenz negativ, zählt sie als null. Ein Rückgang von 98 auf 94 bedeutet einen Verlust von 4 Punkten. Der **Mittelwert** fasst die Szene zusammen. Das **95. Perzentil (P95)** hilft, Verluste zu erkennen, die der Mittelwert verdecken kann. Ein P95 von 7 Punkten bedeutet, dass mindestens 95 % der gemessenen Frames höchstens 7 Punkte verloren haben.

<span id="woher-kommen-die-grenzwerte"></span>

## Woher die Grenzwerte stammen

VMAF liefert die Punktwerte. Den zulässigen Verlust legt HWEncoderX anhand von [Kompressionstests mit drei GPUs](validacion-perfiles-gpu.md) fest. In jeder Szene müssen Mittelwert und P95 innerhalb ihres jeweiligen Grenzwerts liegen. Der schlechteste Mittelwert und der schlechteste P95 können in verschiedenen Szenen auftreten. Die Werte sind VMAF-Punkte. Werden sie eingehalten, haben die Testausschnitte die Prüfung bestanden.

| Bildschirm / Modell | SDR-Ziel | HDR-Ziel |
| --- | ---: | ---: |
| Full HD · 3H | 3,5 / 7 | 5 / 9 |
| 4K mit üblichem Abstand · 3H | 6 / 9 | 7,5 / 11 |
| 4K mit geringem Abstand · 1,5H | 3 / 6 | 4 / 8 |

Bei 4K mit üblichem Abstand liegt der Grenzwert für den mittleren Verlust bei SDR bei 6 Punkten. Als mit NVIDIA an Testvideo 1 ein Grenzwert von 4,5 Punkten getestet wurde, sank die Videoeinsparung des Ausschnitts von 94,67 % auf 91,04 %. Der höchste mittlere Verlust ging von 5,95 auf 4,34 Punkte zurück. Der Vergleich zeigt, wie viel Speicherplatz es in diesem Ausschnitt gekostet hat, mehr Details zu erhalten.

<span id="ein-video-auf-drei-bildschirmen"></span>

## Dasselbe Video unter drei Betrachtungsbedingungen

Ein H.264-Testausschnitt mit 1920 × 960 belegte nach der Konvertierung in HEVC mit Intel Quick Sync (ICQ 14) 30,69 % weniger Speicherplatz.

| Bildschirm / Modell | Mittlerer Verlust / P95 | SDR-Grenzwert | Ergebnis |
| --- | ---: | ---: | --- |
| Full HD · 3H | 3,40 / 4,30 | 3,5 / 7 | Hält beide ein |
| 4K mit üblichem Abstand · 3H | 6,52 / 7,63 | 6 / 9 | Überschreitet den Grenzwert für den Mittelwert |
| 4K mit geringem Abstand · 1,5H | 5,89 / 7,16 | 3 / 6 | Überschreitet beide |

Für einen 4K-Fernseher mit üblichem Abstand sucht der perzeptuelle Modus eine andere Einstellung. Für Full HD hält diese Einstellung beide Grenzwerte ein. Die Einsparung der gesamten Datei hängt von den übrigen Szenen sowie von den Audio- und Untertitelspuren ab.

<span id="eine-regel-einrichten"></span>

## Regel einrichten

1. Unter **Konvertierungsprofil** eine Regel mit **Video konvertieren** oder **Video neu komprimieren** öffnen.
2. **Perzeptueller Modus** aktivieren und den **Zielbildschirm** wählen: **Full HD · 1080p**, **4K · Üblicher Abstand**, **4K · Geringer Abstand** oder **Benutzerdefiniert** mit Angabe von Bildschirmauflösung, Zollgröße und Abstand.
3. Bei **Video konvertieren** die **Ausgabeauflösung** auf **Original** belassen. **Video neu komprimieren** zeigt dieses Feld nicht an und behält die Auflösung immer bei. Ein 1080p-Film für einen 4K-Fernseher bleibt in 1080p, und die Analyse simuliert die Wiedergabe in 4K. Beim Konvertieren in SDR kann die Analyse mit **Automatisch · Je nach Betrachtung** auch eine niedrigere Auflösung wählen.
4. Die Regel speichern und mit **Dateien → Einstellungen testen** eine Szene untersuchen, bevor das gesamte Video verarbeitet wird.

Die Analyse dauert bis zu 90 Sekunden pro Video und benötigt [temporären Speicherplatz auf der Festplatte des Containers](guia-hwencoderx.md#freier-speicherplatz).

### Wenn keine Einstellung die Grenzwerte einhält

| Video | Ergebnis |
| --- | --- |
| Einzelnes Video | Es wird übersprungen, das Original bleibt erhalten. |
| **Video neu komprimieren** in H.265 mit einem Audiofilter, der Spuren entfernt | Das Video wird unverändert mit den gewählten Spuren kopiert. Das Ergebnis wird nur gespeichert, wenn es weniger Platz belegt. |
| Titel einer ISO | Die beste gemessene Option wird mit einem Hinweis gespeichert. |

Bei einer ISO wird das kleinste Ergebnis bevorzugt, das die Grenzwerte einhält und Speicherplatz spart. Werden sie nur mit einer größeren Datei eingehalten, wird die kleinste davon gewählt. Hält keine Option sie ein, wird unter den platzsparenden Optionen die mit der besten Qualität gewählt oder, wenn alle größer werden, die mit der besten gemessenen Qualität. Läuft die Zeit für die Analyse ab, wird unter den bereits gemessenen Optionen gewählt. Liegt keine verwertbare Messung vor, gilt **Qualität bevorzugen**.

## Quellen und Messungen

- [Toward a Better Quality Metric for the Video Community · Netflix](https://netflixtechblog.com/toward-a-better-quality-metric-for-the-video-community-7ed94e752a30)
- [VMAF v1 · Netflix](https://netflixtechblog.com/vmaf-v1-good-is-not-good-enough-60d7e4244ea8)
- [VMAF · SDR / HDR · 1080p / 4K](https://github.com/Netflix/vmaf/blob/159f2da61118d3b9f20f0ae39cf6bfa7a6057a82/resource/doc/models_v1.md)
- [HWEncoderX · Perzeptueller Modus](https://github.com/MacRimi/HWEncoderX/blob/main/hwencoderx/perceptual.py#L14-L24) · [D / H](https://github.com/MacRimi/HWEncoderX/blob/main/hwencoderx/profiles.py#L28-L43)
- [Tests mit drei GPUs](validacion-perfiles-gpu.md)
