# IOTAppuHASS

<img src="custom_components/iotappuhass/brand/logo.png" alt="IOTAppuHASS Logo" width="160">

Verbindet eine IOTA-L1-Wallet mit Home Assistant: Guthaben, Stake und
Transaktionen anzeigen und mit eingehenden Zahlungen Timer starten.

Es genügt die öffentliche Adresse (`0x` und 64 Zeichen). IOTAppuHASS liest nur;
Seed-Phrase oder privater Schlüssel werden nie benötigt.

## Installation

1. Den Ordner `custom_components/iotappuhass` aus dem ZIP nach
   `/config/custom_components/` kopieren.
2. Home Assistant neu starten.
3. Einstellungen → Geräte & Dienste → Integration hinzufügen → **IOTAppuHASS**.

Mehrere Wallets sind möglich. Jede hat eigene Einstellungen und eigene Timer.

## Entitäten

| Entität | Wert | Attribute |
|---|---|---|
| Guthaben | frei verfügbare IOTA | – |
| Gestaktes Guthaben | aktiver und ausstehender Stake, ohne Belohnung | aktiv, ausstehend, davon zeitgesperrt, geschätzte Belohnung |
| Letzte Transaktion abgehend | Betrag ohne Gebühr | Zeitpunkt, Empfänger, Gebühr, Staking ja/nein, ID, Explorer-Link |
| Letzte Transaktion eingehend | Betrag | Zeitpunkt, Absender, ID, Explorer-Link |
| Transaktion eingehend | an/aus | – |
| Timer 1 bis Timer 10 | läuft / läuft nicht | Ende, Gesamtdauer in Sekunden, bezahlte IOTA |
| Timer 1 Ende bis Timer 10 Ende | Endzeitpunkt, sonst „unbekannt“ | – |

## Einstellungen

Geräte & Dienste → IOTAppuHASS → **Konfigurieren**

| Einstellung | Standard | Bedeutung |
|---|---|---|
| Laufzeit pro 1 IOTA | 1 | Zahl, auch mit Nachkommastellen |
| Einheit | Sekunden | Millisekunden oder Sekunden |
| Zahlung bei laufendem Timer | addieren | siehe unten |
| Timer-Namen | Timer 1 … Timer 10 | frei wählbar, aber alle verschieden |
| Abfrageintervall | 60 s | 10 bis 3600 s |
| Dauer „Transaktion eingehend“ | 300 s | so lange bleibt der Sensor an |
| Node-URL | `https://api.mainnet.iota.cafe` | JSON-RPC-Adresse des Nodes |

### Timer

Laufzeit = Betrag × Laufzeit pro IOTA. Bei 500 ms pro IOTA ergeben 200 IOTA
100 Sekunden.

- **Zeit addieren:** Es läuft immer nur Timer 1. Jede weitere Zahlung verlängert ihn.
- **Weiteren Timer starten:** Jede Zahlung startet den ersten freien Timer. Laufen
  alle zehn, wird der verlängert, der zuerst endet. So geht keine Zahlung verloren.

Gut zu wissen:

- Ein Timer startet, wenn Home Assistant die Zahlung sieht, also bis zu ein
  Abfrageintervall später. Für schnellere Reaktion das Intervall verkleinern. Der
  öffentliche Node begrenzt die Anzahl der Anfragen.
- Jede Zahlung zählt genau einmal. Zahlungen vor der Einrichtung starten nichts.
- Zahlungen, während Home Assistant aus war, starten ihren Timer nach dem Start.
- Timer überstehen Neustarts und laufen dabei weiter. Sie laufen auch ab, wenn der
  Node gerade nicht erreichbar ist.
- Geänderte Einstellungen gelten für neue Zahlungen, nicht für laufende Timer.
- Ein umbenannter Timer behält seine Entitäts-ID.
- Ein Timer läuft höchstens 365 Tage.

### Beispiel: Steckdose für die bezahlte Zeit einschalten

```yaml
alias: IOTAppuHASS Steckdose nach Zahlung
description: Schaltet die Steckdose ein, solange Timer 1 läuft.
triggers:
  - trigger: state
    entity_id: binary_sensor.iotappuhass_timer_1  # eigene Entitäts-ID eintragen
    to: ["on", "off"]
actions:
  - if:
      - condition: state
        entity_id: binary_sensor.iotappuhass_timer_1
        state: "on"
    then:
      - action: switch.turn_on
        target:
          entity_id: switch.steckdose
    else:
      - action: switch.turn_off
        target:
          entity_id: switch.steckdose
mode: queued
```

## Was als Zahlung zählt

- Nur IOTA, das eine andere Adresse gesendet hat. Eigenes Unstaking, andere Token
  und Gebühren-Rückerstattungen zählen nicht.
- Staking zählt als abgehend und ist im Attribut „Staking“ markiert.
- Zeitgesperrte IOTA, die nicht gestakt sind, werden nicht angezeigt.
- Der offizielle Node kennt nur etwa die letzten 100 Tage. Ältere Transaktionen
  sind bei der Einrichtung „unbekannt“, ebenso wenn unter den letzten 100 je
  Richtung keine Zahlung ist. Danach merkt sich IOTAppuHASS die jeweils letzte.

## Datenschutz

Die Adresse wird an den eingestellten Node gesendet. Der Betreiber sieht damit
Adresse und IP.

## Tests

    pip install pytest-homeassistant-custom-component
    pytest

## Lizenz

Der Code steht unter der [MIT-Lizenz](LICENSE).

Ausgenommen sind Logo und Icon in `custom_components/iotappuhass/brand/`:
© 2026 tccflash, alle Rechte vorbehalten. Sie dürfen unverändert als Teil von
IOTAppuHASS weitergegeben, aber nicht anderweitig verwendet werden.
