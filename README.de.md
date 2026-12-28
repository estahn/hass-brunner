# Brunner Heizung für Home Assistant

🇬🇧 [English version](https://github.com/estahn/hass-brunner/blob/main/README.md)

[![Release](https://img.shields.io/github/v/release/estahn/hass-brunner?style=flat-square)](https://github.com/estahn/hass-brunner/releases/latest)
[![HACS](https://img.shields.io/badge/HACS-custom-41BDF5?style=flat-square)](https://hacs.xyz/)
[![Home Assistant](https://img.shields.io/badge/Home%20Assistant-2024.1%2B-18BCF2?style=flat-square&logo=homeassistant&logoColor=white)](https://www.home-assistant.io/)
[![Validate](https://img.shields.io/github/actions/workflow/status/estahn/hass-brunner/validate.yml?branch=main&style=flat-square&label=validate)](https://github.com/estahn/hass-brunner/actions/workflows/validate.yml)
[![License](https://img.shields.io/github/license/estahn/hass-brunner?style=flat-square)](LICENSE)

Bringen Sie Ihre **BRUNNER**-Heizung in Home Assistant: Wärmepumpe, Kaminofen,
Pufferspeicher, Heizkreis, Warmwasser und Solarwerte, direkt vom Touchdisplay
im lokalen Netzwerk gelesen. Ohne Cloud und ohne das kostenpflichtige
Energiemanager-/Smart-Home-(BSH-)Modbus-Modul.

![Brunner Heizung für Home Assistant](docs/social-preview.png)

## Funktionen

- **34 Entitäten** aus einem Konfigurationseintrag: Temperaturen, Durchflüsse,
  Leistungen, Drücke, COP, Energiezähler, Status/Betriebsart/Abtauung der
  Wärmepumpe und Zustand des Kaminofens.
- **Bereit für das Energie-Dashboard:** der Stromverbrauch der Wärmepumpe als
  `total_increasing`-kWh-Sensor, geschützt gegen OCR-Ausreißer.
- **Komplett lokal:** spricht mit dem eingebauten VNC-Server des Displays.
  Nichts verlässt Ihr Netzwerk, und an der Heizung muss nichts installiert
  werden.
- **Rücksichtsvoll gegenüber Personen am Display:** gelesen wird nur, während
  das Display den Uhr-Bildschirmschoner zeigt. Bedient jemand das Display,
  wartet die Integration.
- **Keine zusätzlichen Systempakete:** die Texterkennung nutzt Pillow und numpy,
  die Home Assistant bereits mitbringt.

## Voraussetzungen

- Eine BRUNNER-Anlage mit **Touchdisplay 2.0/3.0**, das Home Assistant über das
  Netzwerk erreicht. Siehe [Unterstützte Anlagen](#unterstützte-anlagen).
- Der VNC-Server des Displays auf Port 5900 (bei den getesteten Anlagen
  standardmäßig aktiv).
- Home Assistant 2024.1 oder neuer.

## Unterstützte Anlagen

Die Integration liest Werte an festen Positionen auf dem Display. Sie
funktioniert daher dort, wo die Bildschirme so aussehen wie bei der Anlage, an
der sie entwickelt wurde.

| Anlage | Status |
| --- | --- |
| Wärmepumpe BWP 13 green, Kachelofen EOS, BHZ, Solar-PV, ein Heizkreis; Touchdisplay auf Deutsch und Englisch | ✅ Täglich getestet |
| Dunkles Design (Touchdisplay 2.0), BWP 9, ohne Solar-PV, Ölkessel als zweiter Wärmeerzeuger, zwei Heizkreise (der erste wird gelesen) | 🧪 Anhand von Screenshots von Nutzern umgesetzt, noch nicht an einem echten Display bestätigt; Energiewerte der Wärmepumpe fehlen eventuell |
| Andere BWP-Modelle, andere Geräte | ❓ Ungetestet: funktioniert eventuell nur teilweise oder gar nicht |
| Andere Display-Firmware oder andere Sprachen | ❓ Ungetestet: funktioniert eventuell gar nicht |

> [!WARNING]
> Die Integration tippt feste Positionen auf dem Display an. Bei einer anderen
> Anlage kann dort eine andere Schaltfläche liegen, zum Beispiel der Abgastest.
> Deshalb prüft sie jeden Reiter und jedes Menüsymbol vor dem Antippen und lässt
> das Display in Ruhe, wenn die Reiter nicht die bekannten sind. Schaltflächen
> *innerhalb* eines Bildschirms werden nicht geprüft. Weicht Ihre Anlage von der
> getesteten ab, bleiben Sie bei der ersten Abfrage am Display und deaktivieren
> Sie die Integration, falls etwas Unerwartetes passiert.

Werte, die eine Anlage nicht hat oder die auf ihren Bildschirmen an anderer
Stelle stehen, erscheinen als *unbekannt* oder falsch. **Helfen Sie mit, Ihre
Anlage zu unterstützen:** [Nehmen Sie einen Screenshot](#screenshot-aufnehmen) von jedem Bildschirm
auf und
[eröffnen Sie einen Fehlerbericht](https://github.com/estahn/hass-brunner/issues/new?template=bug_report.yml)
mit den PNG-Dateien und dem, was auf jedem Bildschirm stehen sollte. Berichte
auf Deutsch sind willkommen.

## Installation

[![Home Assistant öffnen und dieses Repository in HACS anzeigen.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=estahn&repository=hass-brunner&category=integration)

Oder manuell:

1. Öffnen Sie in Home Assistant **Einstellungen → Marketplace** (vor Home
   Assistant 2026.11 **HACS**), wählen Sie **⋮ → Benutzerdefinierte
   Repositories** und fügen Sie `https://github.com/estahn/hass-brunner` als Typ
   *Integration* hinzu.
2. Installieren Sie **Brunner Heating** und starten Sie Home Assistant neu.
3. Fügen Sie die Integration hinzu:

   [![Home Assistant öffnen und die Einrichtung von Brunner Heating starten.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=brunner)

   oder gehen Sie zu **Einstellungen → Geräte & Dienste → Integration
   hinzufügen → Brunner Heating** und geben Sie die IP-Adresse des
   Touchdisplays ein.

## Konfiguration

Wird bei der Einrichtung festgelegt und lässt sich später unter
**Einstellungen → Geräte & Dienste → Brunner Heating → Konfigurieren** ändern:

| Option | Standard | |
| --- | --- | --- |
| Abfrageintervall | 300 s | Wie oft das Display gelesen wird. Jede Abfrage übernimmt kurz das Display, also lieber langsam (mindestens 30 s). |
| Screenshots jeder Abfrage speichern | aus | Zur Fehlersuche, siehe [unten](#fehlerbehebung). |
| Anzahl aufzubewahrender Abfrage-Ordner | 50 | Wie viele gespeicherte Abfragen behalten werden (etwa 4 Stunden beim Standardintervall). |

## Entitäten

Alle Entitäten gehören zu einem Gerät **Brunner Heating**. Die Namen folgen der
Sprache von Home Assistant. Bei einer Neueinrichtung auf Deutsch entstehen auch
die Entitäts-IDs aus den deutschen Namen (z. B.
`sensor.brunner_heating_aussentemperatur`); bereits eingerichtete Entitäten
behalten ihre IDs. Die Spalte *Bildschirm* zeigt, wo der Wert auf dem
Touchdisplay steht, damit Sie vergleichen können.

<details>
<summary><b>Wärmepumpe (BWP)</b>: 11 Sensoren, 1 Binärsensor</summary>

| Entität | Einheit | Bildschirm |
| --- | --- | --- |
| Wärmepumpe COP | | BWP → Sensoren |
| Wärmepumpe Durchfluss | l/min | BWP → Sensoren |
| Wärmepumpe Vorlauftemperatur | °C | BWP → Sensoren |
| Wärmepumpe Rücklauftemperatur | °C | BWP → Sensoren |
| Wärmepumpe Ansauglufttemperatur | °C | BWP → Sensoren |
| Wärmepumpe Heizleistung | kW | BWP → Sensoren |
| Wärmepumpe Hochdruck | bar | BWP → Sensoren |
| Wärmepumpe Niederdruck | bar | BWP → Sensoren |
| Wärmepumpe Status | Text | BWP → Status |
| Wärmepumpe Betriebsart | Text | BWP → Status |
| Wärmepumpe Abtauung | Text | BWP → Status |
| Wärmepumpe läuft | an/aus | abgeleitet aus Durchfluss und Heizleistung |

</details>

<details>
<summary><b>Energie</b>: 3 Sensoren</summary>

| Entität | Einheit | Bildschirm |
| --- | --- | --- |
| Wärmepumpe Stromverbrauch heute | kWh | Heizung → BWP → Wärmeerträge → ▼ |
| Wärmepumpe Stromverbrauch gesamt | kWh | Heizung → BWP → Wärmeerträge → ▼ |
| Wärmepumpe Wärmeertrag heute | kWh | Heizung → BWP → Wärmeerträge |

</details>

<details>
<summary><b>Anlagenübersicht und Puffer</b>: 7 Sensoren</summary>

| Entität | Einheit | Bildschirm |
| --- | --- | --- |
| Außentemperatur | °C | Heizung → Home |
| PV-Leistung | kW | Heizung → Home |
| Kaminleistung | kW | Heizung → Home |
| Puffertemperatur oben | °C | Heizung → Home |
| Puffertemperatur Mitte | °C | Heizung → Home |
| Puffertemperatur unten | °C | Heizung → Home |
| Pufferdruck | bar | Heizung → Home |

</details>

<details>
<summary><b>Heizkreis 1 und Warmwasser</b>: 5 Sensoren</summary>

| Entität | Einheit | Bildschirm |
| --- | --- | --- |
| Heizkreis 1 Vorlauf-Soll | °C | Heizung → Heizung → HK 1 |
| Heizkreis 1 Vorlauftemperatur | °C | Heizung → Heizung → HK 1 |
| Heizkreis 1 Rücklauftemperatur | °C | Heizung → Heizung → HK 1 |
| Heizkreis 1 Durchfluss | l/min | Heizung → Heizung → HK 1 |
| Warmwasser-Soll | °C | Heizung → Wasser |

</details>

<details>
<summary><b>Kachelofen (EOS)</b>: 6 Sensoren, 1 Binärsensor</summary>

| Entität | Einheit | Bildschirm |
| --- | --- | --- |
| Brennraumtemperatur | °C | EOS → Kachelofen |
| Ofenleistung | kW | EOS → Kachelofen |
| Ofenertrag heute | kWh | EOS → Kachelofen |
| Ofenzustand | Text | EOS → Kachelofen |
| Ofen Vorlauftemperatur | °C | Heizung → Kamin |
| Ofen Rücklauftemperatur | °C | Heizung → Kamin |
| Ofenpumpe | an/aus | abgeleitet aus der Ofenleistung |

</details>

<details>
<summary><b>Diagnose</b>: 1 Taste, 1 Bild</summary>

| Entität | |
| --- | --- |
| Screenshot aufnehmen | Speichert, was das Display gerade zeigt, siehe [unten](#screenshot-aufnehmen) |
| Screenshot | Der letzte mit der Taste aufgenommene Screenshot |

</details>

Text-Sensoren (Status, Betriebsart, Abtauung, Ofenzustand) erkennen nur Zustände,
die bisher erfasst wurden; andere erscheinen als *unbekannt*, bis sie ergänzt
werden. [docs/sensor-map.md](docs/sensor-map.md) listet alle erfassten
Bildschirme und Werte (auf Englisch).

## Energie-Dashboard

Fügen Sie **Wärmepumpe Stromverbrauch heute** unter **Einstellungen →
Energie → Einzelne Geräte** hinzu. Der Sensor hat eine Auflösung von 0,1 kWh
und wird um Mitternacht zurückgesetzt. Der Gesamtzähler zählt nur ganze kWh,
und mit **Wärmepumpe Wärmeertrag heute** erhalten Sie eine echte
Tages-Leistungszahl (Wärmeertrag ÷ Stromverbrauch).

Ein einziger OCR-Lesefehler könnte sonst eine dauerhafte Spitze in der Statistik
hinterlassen. Deshalb werden Werte verworfen, die kein echter Zähler liefern
kann (ein Rückgang außer dem Zurücksetzen um Mitternacht oder ein Anstieg
schneller als 30 kW), und der vorherige Wert bleibt erhalten.

## Funktionsweise

Das Touchdisplay betreibt einen VNC-Server im lokalen Netzwerk. Die App und die
Cloud von BRUNNER (`mybrunner.de`) sind Bildschirmfreigaben über genau dieses
VNC: Dahinter gibt es keine Daten-API, und ohne das Energiemanager-Modul auch
kein Modbus. Diese Integration liest den Bildschirm daher so, wie Sie es tun
würden:

1. Verbindung zum Display über VNC (ein kleiner, reiner Python-Client),
2. alle Bildschirme nacheinander antippen und erfassen, wobei jeder Reiter und
   jedes Menüsymbol vorher geprüft wird,
3. das Display freigeben und dann die Zahlen an bekannten Positionen der
   Aufnahmen mit einer mitgelieferten Ziffernerkennung lesen,
4. als Home-Assistant-Entitäten veröffentlichen.

> [!NOTE]
> Das Lesen der Bildschirme übernimmt das Display für etwa 30 Sekunden. Das
> passiert nur, während das Display den Uhr-Bildschirmschoner zeigt. Bedient
> jemand das Display, wartet die Integration, bis der Bildschirmschoner wieder
> erscheint (sie lernt, wie lange das Display bis dahin braucht). Die Entitäten
> behalten in der Zwischenzeit ihre letzten Werte.
>
> Die BRUNNER-App zeigt und bedient denselben Bildschirm. Zeigt das Display
> während einer Abfrage „Fernzugriff“, bricht die Integration ab und versucht es
> später erneut.

## Fehlerbehebung

**Ein Wert ist falsch oder fehlt.** Schalten Sie in den Optionen **Screenshots
jeder Abfrage speichern** ein. Jede Abfrage schreibt dann einen Ordner nach
`/config/brunner_screenshots/<entry id>/<timestamp>/` mit jedem erfassten Bild
als nummerierte PNG-Datei und einer `run.json` mit dem Ergebnis und den
gelesenen Werten. Abfragen, die übersprungen wurden, weil jemand das Display
bedient hat, werden nicht gespeichert. Bitte
[eröffnen Sie einen Fehlerbericht](https://github.com/estahn/hass-brunner/issues/new?template=bug_report.yml)
mit der PNG-Datei des betroffenen Bildschirms und schalten Sie die Option danach
wieder aus.

### Screenshot aufnehmen

So halten Sie einen beliebigen Bildschirm fest, auch einen, den die Integration
nicht besucht:

1. Öffnen Sie den Bildschirm auf dem Touchdisplay.
2. Drücken Sie, bevor der Bildschirmschoner startet (oft nach einer Minute), in
   Home Assistant auf der Geräteseite **Brunner Heating** die Taste
   **Screenshot aufnehmen** (am besten mit dem Handy).
3. Öffnen Sie die Entität **Screenshot**, um das Bild zu sehen und zu speichern.

Dabei wird nur das Bild kopiert und nie etwas auf dem Display angetippt. Jeder
Screenshot bleibt außerdem als PNG-Datei unter
`/config/brunner_screenshots/<entry id>/manual/` erhalten. Die Taste funktioniert
auch, wenn die Integration Ihr Display nicht erkennt. Während einer Abfrage zeigt
sie stattdessen einen Fehler, weil die Abfrage gerade die Bildschirme wechselt.

**Im Protokoll steht *display layout not recognised*.** Die Reiter Ihres Displays
unterscheiden sich von den bekannten, oder ein Dialog war geöffnet. Die
Integration hat nichts weiter angetippt, und die Entitäten sind nicht verfügbar.
Tritt das dauerhaft auf, wird Ihre Anlage noch nicht unterstützt: siehe
[Unterstützte Anlagen](#unterstützte-anlagen).

**Sensoren zeigen nach einem Neustart *unbekannt*.** Die erste Abfrage wartet,
bis niemand das Display bedient. Die Werte erscheinen nach der ersten
erfolgreichen Abfrage.

## Sicherheit

> [!WARNING]
> Der VNC-Server des Touchdisplays hat **kein Passwort**. So wird das Display
> ausgeliefert, das fügt nicht diese Integration hinzu: Wer Port 5900
> erreichen kann, kann Ihre Heizung sehen und bedienen. Betreiben Sie das
> Display in einem vertrauenswürdigen Netzwerk und geben Sie diesen Port nie
> ins Internet frei. Mehr dazu, und wie Sie eine Schwachstelle melden, steht in
> [SECURITY.md](SECURITY.md) (auf Englisch).

## Entwicklung

Tests, Details zur Texterkennung und den Aufbau des Repositorys finden Sie in
der [englischen README](https://github.com/estahn/hass-brunner/blob/main/README.md#development)
und in [CONTRIBUTING.md](CONTRIBUTING.md).

## Haftungsausschluss

Inoffiziell und nicht mit der Ulrich Brunner GmbH verbunden. Die Integration
liest nur Werte und soll keine Einstellungen ändern, bedient dafür aber das
Display durch Antippen; die Nutzung erfolgt auf eigene Gefahr. „BRUNNER“, „myBRUNNER“, „BWP“, „EOS“ und „BHZ“ sind Marken ihres
Inhabers.
