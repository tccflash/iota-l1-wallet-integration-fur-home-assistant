<div align="center">

<picture>
<source media="(prefers-color-scheme: dark)" srcset="custom_components/wallet2home/brand/dark_logo@2x.png">
<img src="custom_components/wallet2home/brand/logo@2x.png" alt="Wallet2Home Logo" width="260">
</picture>

# Wallet2Home

**Zahlung kommt an, Gerät geht an**

**Deutsch** · [English](https://github.com/tccflash/wallet2home/blob/main/README.en.md)

[![Version](https://img.shields.io/github/v/release/tccflash/wallet2home?label=Version&color=22b8f5)](https://github.com/tccflash/wallet2home/releases)
![Home Assistant ab 2026.10](https://img.shields.io/badge/Home%20Assistant-ab%202026.10-black)
[![Lizenz MIT](https://img.shields.io/badge/Lizenz-MIT-black)](LICENSE)

[Webseite mit Vorführung](https://tccflash.github.io/wallet2home/) · [**Handbuch**](https://github.com/tccflash/wallet2home/blob/main/HANDBUCH.md) · [Installation](#installation) · [Einstellungen](#einstellungen) · [QR-Code](#qr-code-zum-bezahlen) · [Artikelliste](#artikelliste) · [Dashboard-Karte](#dashboard-karte) · [Automations-Vorlage](#gerät-nach-zahlung-einschalten-vorlage)

<a href="https://tccflash.github.io/wallet2home/"><img src="docs/preview.png" alt="Webseite von Wallet2Home: Eine Testzahlung startet den Timer und schaltet die Steckdose ein" width="800"></a>

</div>

Verbindet Wallets auf **IOTA**, **Sui**, **Solana** und dem **XRP Ledger** mit
Home Assistant: Guthaben, Stake und
Transaktionen anzeigen, Preis und Wallet-Wert in Euro und Dollar verfolgen,
Einnahmen zusammenzählen und mit eingehenden Zahlungen Timer und Automationen starten.
Feste Beträge bekommen auf Wunsch einen Namen, zum Beispiel 2 SUI = Kaffee.
Timer lassen sich auch von Hand steuern und Wallets pausieren.
Ein QR-Code zum Bezahlen, eine Dashboard-Karte und fertige Automations-Vorlagen sind dabei.

Es genügt die öffentliche Adresse, bei IOTA und Sui auch ein Name wie
`name.iota` oder `name.sui`. Wallet2Home liest nur;
Seed-Phrase oder privater Schlüssel werden nie benötigt.

**Alle Funktionen und Einstellungen mit Standardwerten, Beispielen und Fehlersuche stehen im
[Handbuch](HANDBUCH.md).**

## Installation

### Über den Marketplace (empfohlen)

Voraussetzung: Der Marketplace ist mit GitHub verbunden. Falls nicht, fordert
Home Assistant beim Hinzufügen dazu auf.

1. Diesen Link kopieren:

   ```
   https://github.com/tccflash/wallet2home
   ```

2. In Home Assistant den **Marketplace** öffnen und **Über Link hinzufügen**
   wählen.
3. Den Link in das Feld **GitHub-Link** einfügen. Falls nach dem **Typ** gefragt
   wird, **Integration** wählen. Dann auf **Hinzufügen** klicken.
4. **Wallet2Home** im Marketplace öffnen und auf **Installieren** klicken. Beim
   ersten Mal erscheint ein Risikohinweis: lesen und bestätigen.
5. Home Assistant neu starten.
6. Einstellungen → Geräte & Dienste → Integration hinzufügen → **Wallet2Home**.
7. Das [Netzwerk](#netzwerke) wählen und die öffentliche Wallet-Adresse oder den
   [Namen](#iota-name-und-sui-name) eintragen. Niemals Seed-Phrase oder privaten Schlüssel
   eingeben.

**Updates** zeigt der Marketplace an. Nach dem Aktualisieren Home Assistant neu
starten. Vorher empfiehlt sich ein Backup.

Stehen danach in den Einstellungen interne Namen wie `rate_amount`, hat der Browser
oder die App noch alte Texte geladen. Die Seite neu laden (Strg + F5) oder die App ganz
schließen und neu öffnen.

**Ältere Versionen ohne Marketplace** (ab Home Assistant 2026.10): In HACS über
das Drei-Punkte-Menü **Benutzerdefinierte Repositories** öffnen, den Link
einfügen, als Typ **Integration** wählen und hinzufügen. Danach Wallet2Home
herunterladen und mit Schritt 5 weitermachen.

### Manuell

1. Auf der GitHub-Seite **Code → Download ZIP** wählen und das ZIP entpacken.
2. Den Ordner `custom_components/wallet2home` nach `/config/custom_components/`
   kopieren.
3. Home Assistant neu starten und mit Schritt 6 oben weitermachen.

### Umstieg von IOTAppuHASS

Bis Version 0.8.0 hieß diese Integration IOTAppuHASS. Home Assistant behandelt den neuen
Namen als eigene Integration, ein normales Update ist deshalb nicht möglich:

1. Ein Backup anlegen und Einstellungen und Artikellisten der Wallets notieren.
2. Unter Einstellungen → Geräte & Dienste alle Wallets von IOTAppuHASS löschen.
3. IOTAppuHASS im Marketplace deinstallieren und Home Assistant neu starten.
4. Wallet2Home wie oben installieren und die Wallets neu einrichten.

Die Einnahmen beginnen danach wieder bei null. Prüfe in deinen Automationen und Dashboards,
ob die IDs der Entitäten noch stimmen, und importiere die Automations-Vorlagen neu.

### Netzwerke

Beim Hinzufügen wird das Netzwerk gewählt. Timer, Artikelliste, Einnahmen, Preise und
QR-Codes gibt es für alle. Das sind die Unterschiede:

| | IOTA | Sui | Solana | XRP Ledger |
|---|---|---|---|---|
| Bezahlen mit | IOTA | SUI, [USDC](#usdc-und-rlusd) | SOL, [USDC](#usdc-und-rlusd) | XRP, [RLUSD](#usdc-und-rlusd) |
| Adresse | `0x` und 64 Zeichen | `0x` und 64 Zeichen | 32 bis 44 Buchstaben und Ziffern | beginnt mit `r` |
| Name statt Adresse | ja | ja | nein | nein |
| Gestaktes Guthaben | mit Belohnung und zeitgesperrten Coins | ja | ja | gibt es nicht |

- **IOTA- und Sui-Adressen sehen gleich aus.** Wallet2Home kann das Netzwerk deshalb nicht
  selbst erkennen. Bei einer falschen Wahl werden Zahlungen nicht bemerkt.
- Das Netzwerk lässt sich später nicht ändern. Dafür die Wallet neu hinzufügen.
- **Für jedes Netzwerk die eigene Adresse verwenden.** Nimm die Adresse, die deine
  Wallet-App für das gewählte Netzwerk anzeigt. Coins, die an eine Adresse eines anderen
  Netzwerks geschickt werden, können verloren sein.
- Jede Wallet wird für sich abgefragt. Ist ein Netzwerk nicht erreichbar, laufen die
  Wallets auf den anderen weiter.

### Besonderheiten bei Solana

- **Die Adresse nehmen, die deine Wallet-App unter „Empfangen“ zeigt.** Adressen von
  Token-Konten und Programmen, auch von gemeinsamen Wallets (Multisig), werden abgelehnt.
- **Einen Mindestbetrag einstellen**, wenn Zahlungen ohne Artikelliste einen Timer starten.
  Auch an Solana-Adressen werden oft winzige Beträge mit Werbung geschickt.
- An eine leere Adresse muss die erste Zahlung in SOL derzeit mindestens etwa 0,0004 SOL
  betragen, sonst lehnt das Netzwerk sie ab.
- Eine Zahlung zählt, sobald sie endgültig ist. Das dauert meist unter einer halben Minute,
  dazu kommt das Abfrageintervall.
- **Der öffentliche Server erlaubt nur wenige Abfragen.** Wallet2Home liest deshalb höchstens
  8 Transaktionen in 10 Sekunden. Einzelne Zahlungen stört das nicht. Nach dem Hinzufügen
  einer Wallet und nach einem Neustart kann es aber bis zu einer Minute dauern, bis die
  Werte da sind, und bei sehr vielen Zahlungen auf
  einmal oder nach einem langen Ausfall geht es langsamer. Nachgeholt werden bis zu 200
  Transaktionen je Wallet. Wer mehr braucht, trägt unter „Node-URL“ einen eigenen Anbieter
  ein.
- Beim gestakten Guthaben ist die Belohnung schon enthalten, denn das Netzwerk schlägt sie
  selbst zu. Es wird alle 10 Minuten aktualisiert.

### Besonderheiten beim XRP Ledger

- **Nur die Adresse deiner eigenen Wallet verwenden**, zum Beispiel aus Xaman. Die
  Einzahlungsadresse einer Börse teilen sich viele Kunden: Wallet2Home würde deren
  Zahlungen als deine zählen.
- **Einen Mindestbetrag einstellen**, wenn Zahlungen ohne Artikelliste einen Timer starten.
  An XRP-Adressen werden oft winzige Beträge mit Werbung geschickt, und jeder davon würde
  sonst einen Timer für mindestens eine Sekunde starten.
- Eine neue Adresse wird erst mit der ersten Zahlung von mindestens 1 XRP aktiv. Bis dahin
  zeigt Wallet2Home 0 XRP.
- Das Guthaben enthält die Reserve, die das Netzwerk einbehält: derzeit 1 XRP und
  0,2 XRP zum Beispiel für die Freischaltung von RLUSD.
- Es zählt nur, was wirklich angekommen ist. Teilzahlungen, die einen hohen Betrag nur
  vortäuschen, werden mit dem echten Betrag gewertet.

### IOTA-Name und Sui-Name

Statt der Adresse geht auch ein Name: `name.iota` oder `name.sui`, kurz `@name`, ebenso
Unternamen wie `kasse.name.iota` oder `kasse@name`. Die Kurzform gilt für das gewählte
Netzwerk. Groß- und Kleinschreibung ist egal.

- Vor dem Speichern zeigt Wallet2Home die gefundene Adresse. Bitte mit der Wallet
  vergleichen, denn ein Tippfehler kann zu einer fremden Wallet führen.
- Gespeichert wird nur die Adresse. Ein Name kann ablaufen und später jemand anderem
  gehören. Dessen Zahlungen sollen hier keine Timer starten.
- Zeigt der Name später auf eine neue Wallet, diese neu hinzufügen.
- Der Name muss mit einer Adresse verknüpft sein. Nur registriert reicht nicht.

### Mehrere Wallets

Mehrere Wallets sind möglich, auch auf verschiedenen Netzwerken. Jede hat eigene Einstellungen
und eigene Timer.

## Entitäten

**Zum Blockexplorer:** „Letzte Transaktion eingehend“ antippen und die Attribute öffnen, dort
ist der Explorer-Link. Alle Transaktionen der Wallet öffnet der Link „Besuchen“ auf der
Geräteseite.

Die Tabelle zeigt eine IOTA-Wallet. Sonst steht überall SUI, SOL oder XRP statt IOTA, zum
Beispiel „SUI-Preis in Euro“.

| Entität | Wert | Attribute |
|---|---|---|
| Guthaben | frei verfügbare IOTA | – |
| Gestaktes Guthaben (nicht bei XRP) | aktiver und ausstehender Stake, ohne Belohnung | aktiv, ausstehend, davon zeitgesperrt, geschätzte Belohnung |
| Letzte Transaktion abgehend | Betrag ohne Gebühr | Zeitpunkt, Empfänger, Gebühr, Staking ja/nein, Tausch ja/nein, ID, Explorer-Link |
| Letzte Transaktion eingehend | Betrag, auch in USDC oder RLUSD | Zeitpunkt, Absender, ID, Explorer-Link |
| Transaktion eingehend | an/aus | – |
| IOTA-Preis in Euro / in Dollar | Preis für 1 IOTA | – |
| IOTA-Preis Änderung 24 h | Prozent, bezogen auf den Euro-Preis | – |
| Wert in Euro / in Dollar | (Guthaben + gestaktes Guthaben) × Preis, dazu USDC oder RLUSD | – |
| Zahlung | Ereignis, eines je Zahlung | Betrag, Währung, Wert in Euro und Dollar, unter Mindestbetrag ja/nein, während einer Pause ja/nein, Absender, Zeitpunkt, ID, Explorer-Link |
| Kauf | Ereignis, eines je Zahlung: Name von der [Artikelliste](#artikelliste) oder „Unbekannter Betrag“ | wie bei „Zahlung“, dazu Artikel, Anzahl und Art |
| Letzter Kauf | derselbe Name als Text | Artikel, Anzahl, Betrag, Währung, Zeitpunkt |
| Letzter Kauf Anzahl | Anzahl beim letzten Kauf, zum Beispiel 2 | – |
| Guthaben in USDC, Einnahmen in USDC | nur bei Sui und Solana, beim XRP Ledger in RLUSD | – |
| Einnahmen heute / dieser Monat / dieses Jahr | Summe, jeweils in IOTA, Euro und Dollar | – |
| QR-Code zum Bezahlen | Bild mit der Wallet-Adresse | Adresse, Netzwerk, Name auf dem QR-Code |
| QR-Code je Artikel, z. B. „QR-Code Kaffee“ | Bild mit Name, Beschreibung, Preis und Netzwerk | Adresse, Netzwerk, Artikel, Beschreibung, Preis, Coin, bei Euro und Dollar die Währung |
| Timer 1 bis Timer 10 | läuft / läuft nicht | Ende, Gesamtdauer in Sekunden, bezahlte IOTA |
| Timer 1 Ende bis Timer 10 Ende | Endzeitpunkt, sonst „unbekannt“ | – |
| Timer starten, Laufzeit für „Timer starten“, Alle Timer stoppen | [Timer von Hand steuern](#timer-von-hand-steuern) | – |
| Pause | [an/aus](#pause) | – |

<p align="center">
  <img src="docs/screenshot-integration.png" alt="Integration mit vier Wallets" width="320">
  &nbsp;&nbsp;
  <img src="docs/screenshot-werte.png" alt="Werte einer Wallet mit laufendem Timer" width="320">
  <br><br>
  <img src="docs/screenshot-kauf.png" alt="Kauf an der Wallbox erkannt" width="320">
</p>

Beträge in IOTA, SUI, SOL und XRP werden mit 4 Nachkommastellen angezeigt. Gespeichert und
gerechnet wird immer genau. Mehr oder weniger Stellen lassen sich in den Einstellungen der jeweiligen
Entität wählen.

## QR-Code zum Bezahlen

Jede Wallet hat ein Bild **QR-Code zum Bezahlen**. Der Code enthält nur die öffentliche
Adresse, genau so wie der QR-Code in der offiziellen IOTA-Wallet.

<p align="center">
  <img src="docs/qr-iota.png" alt="QR-Code mit dem Namen Wallbox Carport und dem Netzwerk IOTA" width="220">
  &nbsp;
  <img src="docs/qr-sui.png" alt="QR-Code mit dem Namen Wallbox Carport und dem Netzwerk Sui" width="220">
</p>

(Beispielbilder: Statt einer Wallet-Adresse führen sie zur Webseite.)

- **Unter dem Code steht immer das Netzwerk**, automatisch passend zur Wallet. So ist klar,
  auf welchem Netzwerk bezahlt wird.
- **Über dem Code steht auf Wunsch ein Name**, zum Beispiel „Wallbox Carport“:
  Geräte & Dienste → Wallet2Home → **Konfigurieren** → **Name auf dem QR-Code**. Höchstens
  60 Zeichen, ohne Emojis. Leer lassen heißt: kein Name.

**Im Dashboard:** Karte hinzufügen → **Bild-Entität** → „QR-Code zum Bezahlen“ wählen. Oder
als YAML:

```yaml
type: picture-entity
entity: image.wallet2home_qr_code_zum_bezahlen  # eigene Entitäts-ID eintragen
name: 1 IOTA = 10 Minuten
show_state: false
```

**Zum Ausdrucken:** Das Bild im Browser öffnen, speichern und mindestens 3 × 3 cm groß
drucken. Den weißen Rand nicht abschneiden, sonst lässt sich der Code schlecht scannen.

Gut zu wissen:

- Den Betrag gibt der Zahlende in seiner Wallet ein. Einen gemeinsamen Standard für
  QR-Codes mit Betrag gibt es bisher nicht. Bei [Artikeln](#qr-code-für-jeden-artikel)
  steht der Preis deshalb im Klartext dabei.
- Den ausgedruckten Code vor dem Aushängen einmal mit der eigenen Wallet scannen, die
  Adresse vergleichen und einen kleinen Betrag senden. Nicht jede Wallet kann QR-Codes
  scannen.
- Wer den falschen Coin an die Adresse sendet, startet keinen Timer. Deshalb das Netzwerk
  auf dem Ausdruck nicht abschneiden.
- An öffentlichen Orten ab und zu prüfen, ob jemand den Code überklebt hat.
- Wer die Adresse kennt, kann Guthaben und Zahlungen der Wallet öffentlich einsehen.

## Artikelliste

Mit der Artikelliste bekommt ein Preis einen Namen. Jede Wallet hat ihre eigene
Liste mit beliebig vielen Einträgen:

| Art | Preis | Bezahlen mit | Name | Was passiert |
|---|---|---|---|---|
| Fest | 1,99 $ | SUI oder USDC | Cappuccino | „Kauf“ meldet „Cappuccino“ |
| Fest | 2 SUI | SUI | Kaffee | „Kauf“ meldet „Kaffee“ |
| Fest | 1 USDC | USDC | Kaffee | „Kauf“ meldet „Kaffee“ |
| Fest | 3 SUI | SUI | Espresso doppelt | „Kauf“ meldet „Espresso doppelt“ |
| Timer | 5 SUI | SUI | Waschmaschine, 90 Minuten | „Kauf“ meldet „Waschmaschine“, ein Timer läuft 90 Minuten |

**Eintragen:** Geräte & Dienste → Wallet2Home → im Menü der Wallet **Artikel hinzufügen**.
Dort lassen sich Artikel auch ändern und löschen. Ein Neustart ist nicht nötig.

- Der Preis steht entweder fest in Coins oder in [Euro oder Dollar](#preise-in-euro-und-dollar).
  Derselbe Name darf mehrere Preise haben.
- **Mehrere Artikel dürfen gleich viel kosten**, wenn sie auf der
  [Dashboard-Karte](#dashboard-karte) ausgewählt werden. Ohne Auswahl, etwa beim ausgedruckten
  QR-Code, lässt sich eine solche Zahlung nicht zuordnen: „Unbekannter Betrag“.
- Bei einem festen Coin-Betrag muss die Zahlung genau stimmen. Ausnahme:
  [mehrere Stück auf einmal](#mehrere-stück-auf-einmal).
- Artikel der Art „Timer“ laufen so lange wie eingetragen. Läuft schon ein Timer, gilt
  „Zahlung bei laufendem Timer“. Der Mindestbetrag gilt für Artikel nicht.
- **„Kauf“** ist ein Ereignis für Automationen. Es löst bei jeder Zahlung aus, auch wenn
  zweimal hintereinander dasselbe gekauft wird. **„Letzter Kauf“** zeigt den Namen im
  Dashboard.

### Preise in Euro und Dollar

Bei **Preis in** lässt sich Euro oder US-Dollar wählen. Wallet2Home rechnet den Preis dann mit
dem Kurs von CoinGecko in Coins um. Ein Cappuccino für 1,99 $ kostet zum Beispiel 3,32 SUI,
wenn 1 SUI 0,60 $ wert ist. Den aktuellen Betrag zeigt die [Dashboard-Karte](#dashboard-karte).

**Bezahlen mit** legt fest, welcher Coin gilt: der Coin des Netzwerks, der Stablecoin (USDC
oder RLUSD) oder beides.

- **Der angezeigte Betrag bleibt 15 Minuten gültig**, auch wenn sich der Kurs inzwischen
  ändert. Entscheidend ist, wann bezahlt wurde.
- **Bis zu 2 % Abweichung** zählen noch, zum Beispiel wenn jemand rundet. Passen zwei Artikel,
  gilt der mit dem näheren Preis. Liegen zwei Preise zu dicht beieinander, warnt Wallet2Home
  schon beim Anlegen.
- Beides lässt sich in den [Einstellungen](#einstellungen) der Wallet ändern.
- Beträge werden auf drei Stellen gerundet, also 3,32 statt 3,31667 SUI. Kursänderungen unter
  0,5 % ändern den Betrag nicht.
- Dollar-Preise in USDC und RLUSD gelten immer 1:1, ganz ohne Kurs.
- Gibt es seit 6 Stunden keinen neuen Kurs, ist der Artikel in diesem Coin vorübergehend nicht
  kaufbar. Dollar-Preise in USDC und RLUSD gehen weiter.
- Artikel aus früheren Versionen behalten ihren festen Coin-Betrag.

### Ein Artikel in mehreren Wallets

Unter **Auch in diesen Wallets** lassen sich weitere Wallets ankreuzen. Der Artikel wird dann
in allen angelegt, mit demselben Namen und Preis.

- **Ändern:** Die verbundenen Wallets sind beim nächsten Ändern schon angekreuzt und bekommen
  die Änderung ebenfalls. Ohne Häkchen bleibt der Artikel dort, wie er ist, und ist nicht mehr
  verbunden.
- **Löschen:** Home Assistant löscht einen Artikel immer nur in einer Wallet. Die anderen
  bitte einzeln löschen.
- Ein fester Coin-Betrag geht nur in Wallets mit demselben Coin. Bei Euro und Dollar wird der
  passende Coin gewählt, zum Beispiel RLUSD statt USDC. IOTA hat keinen Stablecoin: „Beides“
  bedeutet dort nur IOTA.

### Mehrere Stück auf einmal

Mit **Höchstens so viele auf einmal** erkennt ein Artikel auch ein Vielfaches seines Preises.
Bei Kaffee für 2 SUI und der Einstellung 5 gilt:

| Zahlung | Meldung |
|---|---|
| 2 SUI | Kaffee, Anzahl 1 |
| 6 SUI | Kaffee, Anzahl 3 |
| 12 SUI | Unbekannter Betrag, denn das wären 6 |
| 5 SUI | Unbekannter Betrag |

- Voreingestellt ist 1: Nur der einfache Preis zählt. Das gilt auch für Artikel aus früheren
  Versionen.
- Ein Timer läuft entsprechend länger, bei 3 × 90 Minuten also 270 Minuten.
- Die Anzahl steht als Attribut bei „Kauf“ und „Letzter Kauf“ (in Automationen `quantity`).
  Für die Anzeige gibt es zusätzlich den Sensor „Letzter Kauf Anzahl“.
- Steht der Betrag selbst auf der Liste, gilt dieser Artikel. Passen sonst mehrere Artikel,
  gilt der mit der kleinsten Anzahl. Verschiedene Artikel in einer Zahlung werden nicht
  erkannt.

### QR-Code für jeden Artikel

Jeder Artikel bekommt automatisch ein eigenes Bild, zum Beispiel **QR-Code Kaffee**. Über
dem Code stehen Name und Beschreibung, darunter Preis und Netzwerk:

<p align="center">
  <img src="docs/qr-artikel-1.png" alt="QR-Code Kaffee: Großer Becher, mit Milch, Preis 1 SUI, Netzwerk Sui" width="220">
  &nbsp;
  <img src="docs/qr-artikel-2.png" alt="QR-Code Wallbox Carport: 15 Minuten laden, Preis 0,5 USDC, Netzwerk Sui" width="220">
</p>

(Beispielbilder: Statt einer Wallet-Adresse führen sie zur Webseite.)

- Die **Beschreibung** ist freiwillig und wird beim Artikel eingetragen. Höchstens 100
  Zeichen, ohne Emojis. Emojis im Namen werden auf dem Bild weggelassen.
- **Der Zahlende gibt den Betrag selbst ein**, und zwar genau wie angegeben. Der Code
  enthält nur die Adresse, damit ihn jede Wallet lesen kann. Alle Codes einer Wallet führen
  deshalb zur selben Adresse, den Artikel erkennt Wallet2Home am Betrag.
- Bei einem Preis in Euro oder Dollar steht nur dieser auf dem Bild, zum Beispiel
  „1,99 $ (SUI/USDC)“. So bleibt ein Ausdruck gültig. Wie viele Coins das gerade sind, zeigt
  die Dashboard-Karte.
- Ändert sich der Artikel, ändert sich auch das Bild. Ausgedruckte Codes dann neu drucken.
- Wird der Artikel gelöscht, verschwindet auch sein Bild.

Dashboard und Ausdruck funktionieren wie beim [QR-Code der Wallet](#qr-code-zum-bezahlen).

### Zahlungen, die nicht auf der Liste stehen

Diese Einstellung steht unter **Konfigurieren** und gilt je Wallet:

- **Timer starten:** Die Zahlung startet einen Timer nach den Einstellungen für Betrag und
  Laufzeit.
- **Nichts:** Es läuft kein Timer.

„Kauf“ meldet in beiden Fällen „Unbekannter Betrag“ (in Automationen `unlisted`). Die
Zahlung zählt immer zu den Einnahmen. Eine Zahlung wird nie auf verschiedene Artikel
aufgeteilt: 6,054 SUI sind bei der Liste oben ein unbekannter Betrag. Bei „Timer starten“
und 1 SUI = 10 Minuten läuft der Timer gut 60 Minuten.

Solange die Einstellung nie gespeichert wurde, gilt: ohne Artikel „Timer starten“ wie in
früheren Versionen, mit Artikeln „Nichts“. Wer sie vor dem ersten Artikel gespeichert hat,
stellt sie bei Bedarf selbst um.

### Aktion nach einem Kauf (Vorlage)

Mit dieser Vorlage gibt zum Beispiel die Kaffeemaschine nach der Zahlung einen Kaffee aus:

[![Vorlage in Home Assistant importieren](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Ftccflash%2Fwallet2home%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fwallet2home%2Fkauf_ausfuehren.yaml)

```
https://github.com/tccflash/wallet2home/blob/main/blueprints/automation/wallet2home/kauf_ausfuehren.yaml
```

1. Vorlage importieren und bei „Wallet2Home - Aktion nach einem Kauf“ auf **Automation
   erstellen** klicken.
2. Das Ereignis **Kauf** der Wallet wählen, nicht „Zahlung“.
3. Den **Artikel** genau so schreiben wie auf der Liste, zum Beispiel `Kaffee`.
4. Die **Aktion** wählen und speichern.

- Zahlungen, die älter als 5 Minuten sind, lösen die Aktion nicht mehr aus. So startet nach
  einem Ausfall kein Kaffee, auf den niemand mehr wartet. Die Zeit ist einstellbar und muss
  größer als das Abfrageintervall sein. Für diesen Fall lässt sich eine eigene Aktion
  festlegen, etwa eine Nachricht.
- Kauft jemand [mehrere Stück](#mehrere-stück-auf-einmal), läuft die Aktion für jedes einmal.
  Kann die Maschine die Menge selbst einstellen, **Bei mehreren Stück wiederholen**
  ausschalten und in der Aktion die Variable `quantity` verwenden.
- Wer die Vorlage vor Version 0.13.0 importiert hat, muss sie dafür in der Blueprint-Liste
  **erneut importieren**. Sonst läuft die Aktion auch bei drei Kaffee nur einmal.
- Wird ein Artikel umbenannt, den Namen auch in der Automation ändern.

### USDC und RLUSD

Wallets auf Sui und Solana erkennen auch Zahlungen in USDC, Wallets auf dem XRP Ledger auch
in RLUSD. Adresse und QR-Code bleiben gleich.

- Es zählen nur das echte USDC von Circle auf Sui und Solana und das echte RLUSD von Ripple
  auf dem XRP Ledger. Gleichnamige und über Brücken übertragene Token werden nicht beachtet.
- **Der Absender muss dasselbe Netzwerk wählen.** USDC gibt es auf vielen Netzwerken. Auf dem
  falschen gesendet, kommt es nicht bei dieser Wallet an.
- **RLUSD muss in der empfangenden Wallet einmal freigeschaltet werden** („Trust Line“),
  sonst kommt keine Zahlung an. Das geht in der Wallet-App.
- Beide haben eigene Sensoren für Guthaben und Einnahmen. In den Einnahmen und Werten in
  Euro und Dollar sind sie enthalten.
- Beträge in USDC oder RLUSD, die nicht auf der Liste stehen, starten nur dann einen Timer,
  wenn „Timer auslösen nach“ auf Euro oder Dollar steht. Ein Preis in SUI, SOL oder XRP sagt
  nichts über sie aus.
- „Letzte Transaktion eingehend“ zeigt auch USDC und RLUSD, die Einheit wechselt mit. „Letzte
  Transaktion abgehend“ zeigt nur SUI, SOL oder XRP.
- Bei IOTA gibt es keinen solchen Coin.

## Dashboard-Karte

Mit der Karte wird ein Tablet zur Bezahlstation: Artikel antippen, Code scannen, bezahlen.
Sie kommt mit der Integration, es muss nichts zusätzlich installiert werden.

<p align="center">
  <img src="docs/karte-1.png" alt="Karte mit den Artikeln Kaffee für 1,99 $, Espresso doppelt, Wallbox und Waschmaschine" width="195">
  <img src="docs/karte-2.png" alt="Karte fragt, womit der Kaffee für 1,99 $ bezahlt wird: 3,32 SUI, 1,99 USDC oder 79,6 IOTA" width="195">
  <img src="docs/karte-3.png" alt="Karte zeigt den QR-Code und den Preis 6,64 SUI, entspricht 3,98 $, für 2 Stück Kaffee" width="195">
  <img src="docs/karte-4.png" alt="Karte zeigt nach der Zahlung die Restzeit der Wallbox" width="195">
</p>

(Beispielbilder: Der QR-Code führt zur Webseite, nicht zu einer Wallet.)

**Hinzufügen:** Dashboard bearbeiten → **Karte hinzufügen** → nach **Wallet2Home** suchen →
Wallet auswählen. Fehlt die Karte nach einem Update, die Seite neu laden (Strg + F5) oder
die App ganz schließen und neu öffnen.

| Einstellung | Bedeutung |
|---|---|
| Wallets | Eine oder mehrere Wallets |
| Titel | Leer: der Name auf dem QR-Code oder der Name der Wallet |
| Artikel | Leer: alle. Sonst erscheinen nur die gewählten, zum Beispiel nur die Wallbox |

- **Mehrere Netzwerke:** Den Artikel [in mehreren Wallets](#ein-artikel-in-mehreren-wallets)
  anlegen oder in jeder Wallet genau gleich nennen. Er steht dann nur einmal in der Liste, und
  nach dem Antippen wählt man, womit man bezahlt.
- **Preise in Euro und Dollar:** Die Liste zeigt „1,99 $“, nach dem Antippen steht der aktuelle
  Betrag in Coins dabei. Er bleibt stehen, solange der QR-Code zu sehen ist.
- **Die Auswahl zählt:** Die nächste passende Zahlung kauft genau den angetippten Artikel. So dürfen
  alle Kaffeesorten gleich viel kosten. Die Auswahl gilt 5 Minuten und endet mit der Zahlung oder mit
  „Zurück“. Einzelheiten stehen im [Handbuch](HANDBUCH.md#auswahl-auf-der-karte).
- **Nach der Zahlung** erscheint „Bezahlt“, bei Artikeln der Art „Timer“ die Restzeit. Das
  dauert je nach Abfrageintervall etwas. Bei Geräten zum Warten empfehlen sich 10 Sekunden.
- **Ein falscher Betrag** wird angezeigt, ebenso eine Zahlung während der [Pause](#pause).
- **Bei Pause** verschwindet der QR-Code, damit niemand etwas bezahlt, das er nicht bekommt.
- **Stückzahl:** Plus und Minus gibt es bei Artikeln, für die
  [mehrere Stück](#mehrere-stück-auf-einmal) erlaubt sind.
- **Ohne Artikel** zeigt die Karte den QR-Code der Wallet und wie lange der Timer für welchen
  Betrag läuft.
- Das **Symbol** neben dem Artikel wird beim Artikel ausgewählt.
- Den Betrag gibt der Zahlende selbst in seiner Wallet ein, genau wie angezeigt.
- Zahlen zwei Personen fast gleichzeitig, zeigt die Karte die letzte Zahlung. Gezählt werden
  beide.
- Guthaben, Einnahmen und Knöpfe zum Starten oder Stoppen zeigt die Karte absichtlich nicht,
  denn vor dem Tablet kann jeder stehen.

## Einstellungen

Geräte & Dienste → Wallet2Home → **Konfigurieren**

| Einstellung | Standard | Bedeutung |
|---|---|---|
| Zahlungen, die nicht auf der Liste stehen | siehe [Artikelliste](#artikelliste) | Timer starten oder nichts |
| Timer auslösen nach | IOTA, SUI, SOL oder XRP | Coin der Wallet, Euro oder US-Dollar |
| Betrag in dieser Währung | 1 | Zahl, auch mit Nachkommastellen |
| Laufzeit für diesen Betrag | 1 | Zahl, auch mit Nachkommastellen |
| Einheit der Laufzeit | Minuten | Millisekunden, Sekunden oder Minuten. Vor Version 0.15.1 hinzugefügte, nie konfigurierte Wallets: Sekunden |
| Mindestbetrag (0 = aus) | 0 | kleinere Zahlungen starten keinen Timer, 0 = aus |
| Zahlung bei laufendem Timer | addieren | siehe unten |
| Erlaubte Abweichung bei Preisen in Euro und Dollar | 2 % | 0 bis 10 %, siehe [Preise in Euro und Dollar](#preise-in-euro-und-dollar) |
| Gültigkeit angezeigter Beträge | 15 min | 10 bis 120 min, falls sich der Kurs ändert |
| Timer-Namen | Timer 1 … Timer 10 | frei wählbar, aber alle verschieden |
| Name auf dem QR-Code | leer | steht im Klartext über dem [QR-Code](#qr-code-zum-bezahlen) |
| Abfrageintervall | 60 s | 10 bis 3600 s |
| Dauer „Transaktion eingehend“ | 300 s | so lange bleibt der Sensor an |
| Node-URL bei IOTA | `https://api.mainnet.iota.cafe` | JSON-RPC-Adresse des Nodes |
| Node-URL bei Sui | `https://graphql.mainnet.sui.io/graphql` | Adresse des GraphQL-Dienstes |
| Node-URL bei Solana | `https://api.mainnet.solana.com` | JSON-RPC-Adresse des Servers |
| Node-URL beim XRP Ledger | `https://xrplcluster.com` | JSON-RPC-Adresse des Servers |

### Timer

**Timer auslösen nach** legt fest, ob die Menge an Coins zählt oder ihr Wert in Euro
oder Dollar. Betrag und Laufzeit bestimmen, wie lange der Timer läuft. Andere Beträge
ergeben anteilig mehr oder weniger. Beträge von der [Artikelliste](#artikelliste) haben ihre
eigene Laufzeit.

| Auslösen nach | Betrag | Laufzeit | Einheit | Ergebnis |
|---|---|---|---|---|
| IOTA | 1 | 500 | Millisekunden | 200 IOTA ergeben 100 Sekunden |
| SUI | 1 | 30 | Minuten | 0,5 SUI ergeben 15 Minuten |
| Euro | 0,10 | 10 | Minuten | Zahlung im Wert von 0,05 € ergibt 5 Minuten |

Bei Euro und Dollar gilt der Preis in dem Moment, in dem Home Assistant die Zahlung
verarbeitet. Bezahlt wird weiterhin in den Coins der Wallet.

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
- Ist bei Euro oder Dollar kein Preis bekannt, wartet die Zahlung. Der Timer startet,
  sobald der Preis wieder da ist, auch nach einem Neustart.
- Der Mindestbetrag gilt in der Währung von „Timer auslösen nach“ und für jede Zahlung
  einzeln. Zu kleine Zahlungen werden nicht zusammengezählt. Bei Euro und Dollar den
  Mindestbetrag etwas niedriger als den Preis wählen, weil sich der Kurs zwischen
  Bezahlen und Eingang ändern kann.
- Ein umbenannter Timer behält seine Entitäts-ID.
- Auch kleine Beträge wie 0,0001 IOTA lösen einen Timer aus. Er läuft mindestens eine
  Sekunde, damit Automationen ihn bemerken. Ein laufender Timer wird genau um die
  bezahlte Zeit verlängert. Sollen kleine Beträge nichts auslösen, einen Mindestbetrag
  einstellen.
- Ein Timer läuft höchstens 365 Tage.

### Timer von Hand steuern

Zum Beispiel, wenn jemand bar bezahlt oder etwas schiefgeht. Auf der Geräteseite der Wallet:

- **Timer starten** wirkt wie eine Zahlung: Je nach „Zahlung bei laufendem Timer“ wird der
  laufende Timer verlängert oder ein weiterer gestartet. Wie lange, steht in **Laufzeit für
  „Timer starten“**, von 1 bis 1440 Minuten.
- **Alle Timer stoppen** beendet sofort alle Timer der Wallet. Die restliche Zeit verfällt.

Für einen bestimmten Timer gibt es zwei Aktionen, in Automationen oder unter
Entwicklerwerkzeuge → Aktionen:

```yaml
actions:
  - action: wallet2home.start_timer  # startet oder verlängert
    target:
      entity_id: binary_sensor.wallet2home_timer_2  # eigene Entitäts-ID eintragen
    data:
      duration: "00:15:00"
```

`wallet2home.stop_timer` stoppt einen Timer und braucht nur das Ziel.

Von Hand gestartete Zeit zählt nicht als Zahlung, Kauf oder Einnahme. Alles funktioniert
auch, wenn der Node gerade nicht erreichbar ist.

### Pause

Der Schalter **Pause** sperrt eine Wallet, etwa wenn die Kaffeemaschine defekt ist. Er
übersteht Neustarts. Solange er an ist:

- Neue Zahlungen starten und verlängern keinen Timer. Laufende Timer laufen weiter.
- „Kauf“ und „Letzter Kauf“ melden „Pausiert“ (in Automationen `paused`) statt des
  Artikels. Automationen für den Artikel lösen deshalb nicht aus. Was bezahlt wurde, steht in
  den Attributen.
- „Zahlung“ meldet weiterhin jede Zahlung, mit dem Attribut „Während einer Pause“. Die
  Einnahmen zählen weiter.
- Von Hand lassen sich Timer weiterhin starten.

**Wichtig:** Das Geld kommt trotzdem an, denn Zahlungen lassen sich nicht ablehnen. Am besten
den QR-Code währenddessen abdecken. Was in der Pause bezahlt wurde, wird danach nicht
nachgeholt. Bei Bedarf den Timer von Hand starten oder das Geld zurückgeben.

### Gerät nach Zahlung einschalten (Vorlage)

Mit der Vorlage (Blueprint) entsteht die Automation ohne YAML:

[![Vorlage in Home Assistant importieren](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Ftccflash%2Fwallet2home%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fwallet2home%2Fgeraet_nach_zahlung.yaml)

1. Auf den Knopf klicken und den Import bestätigen. Alternativ unter Einstellungen →
   Automationen & Szenen → **Blueprints** → **Blueprint importieren** diesen Link einfügen:

   ```
   https://github.com/tccflash/wallet2home/blob/main/blueprints/automation/wallet2home/geraet_nach_zahlung.yaml
   ```

2. Bei „Wallet2Home - Gerät nach Zahlung einschalten“ auf **Automation erstellen** klicken.
3. **Timer 1** und die Geräte wählen, zum Beispiel eine Steckdose oder Lampe.
4. Speichern.

Die Geräte sind an, solange der Timer läuft, und gehen danach aus. Unter **Zusätzliche
Aktionen** lässt sich zum Beispiel eine Nachricht beim Start oder Ende ergänzen.

- Läuft der Timer nicht, schaltet die Automation die Geräte auch nach einem Neustart von
  Home Assistant aus, und wenn sie nach einem Ausfall wieder erreichbar sind.
- Wird ein Gerät zwischendurch von Hand geschaltet, greift die Automation nicht ein.
- Startet oder endet der Timer, während Home Assistant aus ist, werden die Geräte danach
  richtig geschaltet. Die zusätzlichen Aktionen laufen dann nicht.
- **Ein Gerät auf mehreren Netzwerken bezahlen:** Bei „Timer“ mehrere auswählen, zum Beispiel
  Timer 1 der IOTA-Wallet und Timer 1 der Sui-Wallet. Das Gerät geht erst aus, wenn keiner
  mehr läuft. Die Zeiten laufen gleichzeitig und werden nicht addiert.
- Für verschiedene Geräte je eine Automation anlegen.
- Der Marketplace aktualisiert die Vorlage nicht. Bei einer neuen Version die Vorlage in
  der Blueprint-Liste über das Menü **erneut importieren**. Bestehende Automationen
  funktionieren danach weiter.

### Beispiel: Steckdose ohne Vorlage schalten

```yaml
alias: Wallet2Home Steckdose nach Zahlung
description: Schaltet die Steckdose ein, solange Timer 1 läuft.
triggers:
  - trigger: state
    entity_id: binary_sensor.wallet2home_timer_1  # eigene Entitäts-ID eintragen
    to: ["on", "off"]
  - trigger: homeassistant  # falls der Timer während eines Neustarts begann oder endete
    event: start
actions:
  - if:
      - condition: state
        entity_id: binary_sensor.wallet2home_timer_1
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

### Einnahmen

- Gezählt wird ab der Einrichtung, bei bestehenden Wallets ab Version 0.4.0. Frühere
  Zahlungen fehlen, weil ihr damaliger Preis nicht bekannt ist.
- Jede Zahlung wird mit dem Preis beim Eingang in Euro und Dollar umgerechnet. Spätere
  Kursänderungen ändern die Summe nicht. Fehlt der Preis, wird die Zahlung umgerechnet,
  sobald er wieder da ist.
- Alle Zahlungen zählen, auch solche unter dem Mindestbetrag und Überweisungen von einer
  anderen eigenen Wallet.
- Tag, Monat und Jahr richten sich nach der Zeitzone von Home Assistant. Es zählt der
  Tag, an dem bezahlt wurde.
- Die Summen sind eine Übersicht und kein Beleg für die Steuer.

### Preise

Der Preis kommt alle 5 Minuten von [CoinGecko](https://www.coingecko.com), einmal für
alle Wallets und Coins zusammen und ohne Konto oder Schlüssel. Ist CoinGecko nicht erreichbar,
gilt der letzte Preis bis zu 6 Stunden weiter. Danach sind Preis und Wert „nicht
verfügbar“. Guthaben, Transaktionen und Timer mit Preis in Coins sind davon nicht
betroffen. Artikel siehe [Preise in Euro und Dollar](#preise-in-euro-und-dollar).

### Beispiel: Nachricht bei jeder Zahlung

```yaml
alias: Wallet2Home Zahlung melden
description: Meldet jede eingegangene Zahlung mit Betrag und Wert.
triggers:
  - trigger: event.received
    target:
      entity_id: event.wallet2home_zahlung  # eigene Entitäts-ID eintragen
    options:
      event_type:
        - payment
actions:
  - action: persistent_notification.create
    data:
      title: Zahlung erhalten
      message: >-
        {% set zahlung = trigger.to_state.attributes %}
        {{ zahlung.amount }} {{ zahlung.coin }}
        {% if zahlung.value_eur is not none %}
        ({{ zahlung.value_eur | round(2) }} €)
        {% endif %}
mode: queued
max: 50
```

`mode: queued` ist wichtig, damit bei mehreren Zahlungen kurz hintereinander keine
verloren geht. Der Wert ist leer, wenn der Preis beim Eingang nicht bekannt war.

### Beispiel: Nachricht, wenn der IOTA-Preis steigt

```yaml
alias: Wallet2Home Preisalarm
description: Meldet, wenn 1 IOTA mehr als 0,05 € kostet.
triggers:
  - trigger: numeric_state
    entity_id: sensor.wallet2home_iota_preis_in_euro  # eigene Entitäts-ID eintragen
    above: 0.05
actions:
  - action: persistent_notification.create
    data:
      title: IOTA-Preis
      message: "1 IOTA kostet jetzt {{ trigger.to_state.state }} €."
mode: single
```

## Was als Zahlung zählt

- Nur [Coins des Netzwerks](#netzwerke), die eine andere Adresse gesendet
  hat. Eigenes Unstaking, andere Token und Gebühren-Rückerstattungen zählen nicht.
- Ein Tausch (Swap) in der Wallet zählt nie als Zahlung und startet keinen Timer. Gibst du
  dabei den Coin des Netzwerks ab, zum Beispiel bei SUI → USDC, erscheint er als abgehend und
  ist im Attribut „Tausch“ markiert. Andersherum und zwischen zwei Token erscheint er nicht.
  Hinterlegst du Coins und bekommst dafür einen Token, zum Beispiel bei einem Kredit, sieht
  das genauso aus und ist ebenfalls markiert.
- Zahlt ein anderer das Ergebnis aus, sieht das wie eine Zahlung aus und zählt auch so. Das
  gilt für Bridges, zentrale Börsen und manche Limit-Orders. Am besten tauschst du in einer
  anderen Wallet oder schaltest so lange „Pause“ ein.
- Auf Solana werden nicht erkannt: Wrapped SOL und USDC, das an ein anderes als das übliche
  USDC-Konto deiner Wallet geht. Wallet-Apps senden an das übliche.
- Auf dem XRP Ledger zählen nur direkte Zahlungen, keine eingelösten Schecks, keine
  Treuhand-Auszahlungen und kein Handel an der eingebauten Börse.
- Staking zählt als abgehend und ist im Attribut „Staking“ markiert.
- Bei Sui und Solana zählt nur direktes Staking. Liquid Staking gilt als Tausch, die Token
  dafür werden nicht angezeigt.
- Zeitgesperrte IOTA, die nicht gestakt sind, werden nicht angezeigt.
- Der offizielle IOTA-Node kennt nur etwa die letzten 100 Tage. Ältere Transaktionen
  sind bei der Einrichtung „unbekannt“, ebenso wenn unter den letzten 100 je
  Richtung keine Zahlung ist. Danach merkt sich Wallet2Home die jeweils letzte.

## Datenschutz

Die Adresse wird an den eingestellten Node ihres Netzwerks gesendet, ein Name beim
Einrichten an den offiziellen Node. Der Betreiber sieht damit
Adresse und IP.

Für den Preis wird CoinGecko abgefragt. CoinGecko sieht die IP, aber nicht die
Wallet-Adresse.

## Entwicklung

    pip install pytest-homeassistant-custom-component segno pillow zxing-cpp
    pytest

Die Webseite in `docs/` entsteht aus den Texten in `website/`. Nach einer Änderung:

    python website/build.py

## Lizenz

Wallet2Home ist ein unabhängiges Projekt und gehört nicht zu Home Assistant, IOTA, Sui,
Solana, Circle oder Ripple.
Die genannten Namen und Marken gehören ihren jeweiligen Inhabern.

Der Code steht unter der [MIT-Lizenz](LICENSE).

Ausgenommen sind Logo und Icon in `custom_components/wallet2home/brand/` und `docs/`:
© 2026 tccflash, alle Rechte vorbehalten. Sie dürfen unverändert als Teil von
Wallet2Home weitergegeben, aber nicht anderweitig verwendet werden.

Die Schrift der Webseite (`docs/archivo.woff2`) und der QR-Codes
(`custom_components/wallet2home/fonts/archivo.ttf`) ist Archivo unter der
[SIL Open Font License](docs/archivo-LICENSE.txt).
