# Wallet2Home: Handbuch

**Deutsch** · [English](MANUAL.en.md) · [Kurzanleitung und Installation](README.md) · [Webseite](https://tccflash.github.io/wallet2home/)

Alle Funktionen und Einstellungen zum Nachschlagen. Stand: Version 0.16.0.

1. [Überblick](#1-überblick)
2. [Wallet einrichten](#2-wallet-einrichten)
3. [Was mit einer Zahlung passiert](#3-was-mit-einer-zahlung-passiert)
4. [Einstellungen der Wallet](#4-einstellungen-der-wallet)
5. [Artikel](#5-artikel)
6. [Preise in Euro und Dollar](#6-preise-in-euro-und-dollar)
7. [Timer](#7-timer)
8. [Pause](#8-pause)
9. [Entitäten](#9-entitäten)
10. [Ereignisse und Aktionen für Automationen](#10-ereignisse-und-aktionen-für-automationen)
11. [Dashboard-Karte](#11-dashboard-karte)
12. [QR-Codes](#12-qr-codes)
13. [Beispiele zum Nachbauen](#13-beispiele-zum-nachbauen)
14. [Fehlersuche](#14-fehlersuche)
15. [Grenzen und Sicherheit](#15-grenzen-und-sicherheit)

## 1. Überblick

Wallet2Home liest eine Wallet über ihre **öffentliche Adresse** und meldet Zahlungen an Home
Assistant. Es kann nichts senden und braucht niemals Seed-Phrase oder privaten Schlüssel.

| Begriff | Bedeutung |
|---|---|
| Wallet | Eine Adresse auf einem Netzwerk. Jede Wallet hat eigene Einstellungen, Artikel, Timer und Entitäten. |
| Coin des Netzwerks | IOTA, SUI, SOL oder XRP |
| Stablecoin | USDC (Sui, Solana) oder RLUSD (XRP Ledger), ungefähr 1 US-Dollar wert |
| Zahlung | Coins, die eine andere Adresse an die Wallet geschickt hat |
| Artikel | Ein Preis mit Namen, zum Beispiel „Kaffee“ für 1,99 $ |
| Kauf | Was eine Zahlung laut Artikelliste gekauft hat |
| Timer | Läuft für die bezahlte Zeit. Automationen schalten damit Geräte. |

**Zwei Arten, Wallet2Home zu nutzen**, auch gemischt:

- **Zeit verkaufen, Betrag frei:** Jede Zahlung startet einen Timer, mehr Geld ergibt mehr Zeit.
  Eingestellt wird das in den [Einstellungen der Wallet](#4-einstellungen-der-wallet).
- **Artikel verkaufen:** Der Betrag entscheidet, was gekauft wurde. Eingestellt wird das auf der
  [Artikelliste](#5-artikel).

## 2. Wallet einrichten

Einstellungen → Geräte & Dienste → **Integration hinzufügen** → Wallet2Home. Die Installation
steht in der [Kurzanleitung](README.md#installation).

| Feld | Pflicht | Bedeutung |
|---|---|---|
| Netzwerk | ja | IOTA, Sui, XRP Ledger oder Solana. Lässt sich später nicht ändern. |
| Wallet-Adresse oder Wallet-Name | ja | Die öffentliche Adresse, bei IOTA und Sui auch ein Name wie `name.iota`, `name.sui` oder `@name` |
| Name | nein | Name der Wallet in Home Assistant |

| | IOTA | Sui | Solana | XRP Ledger |
|---|---|---|---|---|
| Bezahlen mit | IOTA | SUI, USDC | SOL, USDC | XRP, RLUSD |
| Adresse | `0x` und 64 Zeichen | `0x` und 64 Zeichen | 32 bis 44 Zeichen | beginnt mit `r` |
| Name statt Adresse | ja | ja | nein | nein |
| Gestaktes Guthaben | ja | ja | ja | gibt es nicht |
| Nachkommastellen | 9 | 9, USDC 6 | 9, USDC 6 | 6, RLUSD 6 |
| Node (Standard) | `api.mainnet.iota.cafe` | `graphql.mainnet.sui.io` | `api.mainnet.solana.com` | `xrplcluster.com` |

- **IOTA- und Sui-Adressen sehen gleich aus.** Bei falschem Netzwerk werden Zahlungen nicht
  erkannt.
- Bei einem Namen zeigt Wallet2Home die gefundene Adresse zur Kontrolle. Gespeichert wird nur die
  Adresse.
- Nie die Einzahlungsadresse einer Börse verwenden, denn die teilen sich viele Kunden.
- Dieselbe Adresse lässt sich je Netzwerk nur einmal einrichten.
- Was beim Einrichten schon in der Wallet liegt, zählt nicht als Zahlung.
- Wird eine Wallet gelöscht, sind auch ihre Artikel, Timer und Einnahmen weg.

Besonderheiten der Netzwerke: [Solana](README.md#besonderheiten-bei-solana),
[XRP Ledger](README.md#besonderheiten-beim-xrp-ledger),
[USDC und RLUSD](README.md#usdc-und-rlusd).

## 3. Was mit einer Zahlung passiert

Wallet2Home fragt jede Wallet im eingestellten Abstand ab. Jede neue Zahlung läuft einmal durch
diesen Ablauf:

```mermaid
flowchart TD
    A["Zahlung gefunden"] --> B["Zählt zu den Einnahmen<br>Ereignis „Zahlung“"]
    B --> P{"Pause an?"}
    P -- ja --> P1["„Kauf“ meldet „Pausiert“<br>kein Timer"]
    P -- nein --> C{"Passt ein Artikel?"}
    C -- ja --> D["„Kauf“ meldet den Artikel"]
    D --> E{"Art „Timer“?"}
    E -- ja --> F["Timer läuft:<br>Laufzeit × Anzahl"]
    E -- nein --> G["Fertig, der Rest ist<br>Sache deiner Automation"]
    C -- nein --> H["„Kauf“ meldet<br>„Unbekannter Betrag“"]
    H --> I{"Nicht auf der Liste:<br>Timer starten?"}
    I -- nein --> J["Kein Timer"]
    I -- ja --> K{"Coin zählt und<br>Mindestbetrag erreicht?"}
    K -- nein --> J
    K -- ja --> L["Timer läuft<br>anteilig zum Betrag"]
```

**So wird der Artikel gesucht.** Der erste Treffer gilt, der Coin muss immer stimmen:

1. Der Artikel, der auf der [Dashboard-Karte angetippt](#auswahl-auf-der-karte) wurde, wenn der
   Betrag zu Preis und Stückzahl passt.
2. Ein Artikel, der genau diesen Betrag kostet.
3. Ein genaues Vielfaches, soweit beim Artikel erlaubt. Passen mehrere, gilt die kleinste Anzahl.
4. Nur bei Preisen in Euro und Dollar: ein Betrag innerhalb der erlaubten Abweichung, auch als
   Vielfaches. Passen mehrere, gilt der nächste Preis.
5. Sonst: „Unbekannter Betrag“. Das gilt auch, wenn ohne Auswahl mehrere Artikel gleich gut passen.

- Eine Zahlung wird nie auf verschiedene Artikel aufgeteilt.
- Was gekauft wurde, wird einmal beim Eingang entschieden. Ereignis, „Letzter Kauf“ und Timer
  richten sich danach, auch wenn die Liste später geändert wird.
- Jede Zahlung zählt genau einmal, auch nach einem Neustart.
- Zahlungen, während Home Assistant aus war, werden nachgeholt. Ihr Timer startet dann.
- „Zahlung“ und „Kauf“ werden immer gemeldet, auch unter dem Mindestbetrag.

**Nicht als Zahlung zählen** eigene Überweisungen an sich selbst, Tausch (Swap) in der eigenen
Wallet, Unstaking, andere Token und Gebühren-Rückerstattungen. Einzelheiten stehen unter
[Was als Zahlung zählt](README.md#was-als-zahlung-zählt).

## 4. Einstellungen der Wallet

Geräte & Dienste → Wallet2Home → bei der Wallet auf das Zahnrad (**Konfigurieren**). Gilt für
diese eine Wallet, ein Neustart ist nicht nötig. Laufende Timer ändern sich dadurch nicht.

### Zahlungen ohne Artikel

Diese sieben Einstellungen gelten nur für Zahlungen, die zu keinem Artikel passen.
Ausnahme: „Zahlung bei laufendem Timer“ gilt auch für Artikel der Art „Timer“.

| Einstellung | Standard | Möglich | Bedeutung |
|---|---|---|---|
| Zahlungen, die nicht auf der Liste stehen | ohne Artikel: Timer starten, mit Artikeln: Nichts | Timer starten / Nichts (nur melden) | Ob ein unbekannter Betrag einen Timer startet. Der Standard gilt nur, bis die Einstellungen das erste Mal gespeichert werden. |
| Timer auslösen nach | Coin des Netzwerks | Coin (feste Menge), Euro, US-Dollar | Ob die Menge der Coins zählt oder ihr Wert |
| Betrag in dieser Währung | 1 | 0,0001 bis 1.000.000 | Für so viel … |
| Laufzeit für diesen Betrag | 1 | 0,001 bis 86.400.000 | … läuft der Timer so lange. Andere Beträge anteilig. |
| Einheit der Laufzeit | Minuten | Millisekunden, Sekunden, Minuten | Einheit der Laufzeit |
| Mindestbetrag (0 = aus) | 0 | 0 bis 1.000.000 | Kleinere Zahlungen starten keinen Timer. Gilt in der Währung von „Timer auslösen nach“ und für jede Zahlung einzeln. |
| Zahlung bei laufendem Timer | addieren | Zeit addieren / weiteren Timer starten | siehe [Timer](#7-timer) |

> **Wichtig:** Ab Werk gilt **1 Coin = 1 Minute**. Bei Wallets, die vor Version 0.15.1
> hinzugefügt und nie konfiguriert wurden, bleibt es bei **1 Coin = 1 Sekunde**. So ein kurzer
> Timer ist leicht zu übersehen. Stell Betrag und Laufzeit am besten gleich nach dem Einrichten ein.

> **USDC und RLUSD** starten hier nur dann einen Timer, wenn „Timer auslösen nach“ auf Euro oder
> US-Dollar steht.

Rechnung: **Laufzeit = bezahlter Betrag ÷ „Betrag in dieser Währung“ × „Laufzeit für diesen
Betrag“**

| Auslösen nach | Betrag | Laufzeit | Zahlung | Timer |
|---|---|---|---|---|
| SUI | 1 | 30 Minuten | 0,5 SUI | 15 Minuten |
| Euro | 0,10 | 10 Minuten | Coins im Wert von 0,25 € | 25 Minuten |
| US-Dollar | 1 | 10 Minuten | 1 USDC (≈ 1 $) | etwa 10 Minuten |

Bei Euro und Dollar gilt der Kurs in dem Moment, in dem Home Assistant die Zahlung verarbeitet.
Fehlt der Kurs, wartet die Zahlung, und der Timer startet, sobald er wieder da ist.

### Preise von Artikeln

| Einstellung | Standard | Möglich | Bedeutung |
|---|---|---|---|
| Erlaubte Abweichung bei Preisen in Euro und Dollar | 2 % | 0 bis 10 % | So viel darf eine Zahlung vom umgerechneten Preis abweichen. Gilt nicht für feste Coin-Beträge. |
| Gültigkeit angezeigter Beträge | 15 min | 10 bis 120 min | So lange zählt der vorherige Betrag noch, wenn sich der Kurs ändert |

### Anzeige und Abfrage

| Einstellung | Standard | Möglich | Bedeutung |
|---|---|---|---|
| Timer-Namen | Timer 1 bis Timer 10 | frei, alle verschieden | Anzeigename. Die Entitäts-ID bleibt gleich. |
| Name auf dem QR-Code | leer | höchstens 60 Zeichen, keine Emojis | Steht über dem QR-Code der Wallet und als Titel auf der Dashboard-Karte |
| Abfrageintervall | 60 s | 10 bis 3600 s | Abstand der Abfragen. Für Geräte, vor denen jemand wartet, sind 10 s sinnvoll. |
| Dauer „Transaktion eingehend“ | 300 s | 10 bis 86.400 s | So lange bleibt der Sensor nach einer Zahlung an |
| Node-URL | offizieller Node des Netzwerks | http(s)-Adresse | Eigener Node oder Anbieter. Wird beim Speichern geprüft. |

## 5. Artikel

Geräte & Dienste → Wallet2Home → **Artikel hinzufügen** und die Wallet wählen. Ändern und löschen
geht dort auch, ohne Neustart.

| Feld | Pflicht | Standard | Bedeutung |
|---|---|---|---|
| Name | ja | – | Höchstens 60 Zeichen. Automationen reagieren auf genau diesen Namen. |
| Beschreibung | nein | – | Höchstens 100 Zeichen, keine Emojis. Steht auf QR-Code und Karte. |
| Symbol | nein | – | Erscheint auf der Dashboard-Karte |
| Preis | ja | – | Größer als 0. In Euro und Dollar höchstens 2 Nachkommastellen. |
| Preis in | ja | Coins (fester Betrag) | Coins, Euro oder US-Dollar |
| Bezahlen mit | ja | Coin des Netzwerks | Coin des Netzwerks, Stablecoin oder „Beides“. „Beides“ geht nur bei Euro und Dollar. |
| Auch in diesen Wallets | nein | – | Legt den Artikel gleichzeitig in weiteren Wallets an. Erscheint nur, wenn es mehrere gibt. |
| Art | ja | Fest | **Fest:** nur melden. **Timer:** melden und einen Timer starten. |
| Laufzeit | bei „Timer“ | – | Laufzeit für ein Stück |
| Höchstens so viele auf einmal | ja | 1 | 1 bis 100. Bei 3 zählt auch der doppelte und dreifache Preis. |

**Regeln**

- Mehrere Artikel dürfen denselben Preis haben. Unterschieden werden sie nur durch die
  [Auswahl auf der Dashboard-Karte](#auswahl-auf-der-karte). Ohne Auswahl, etwa beim ausgedruckten
  QR-Code, wird „Unbekannter Betrag“ gemeldet.
- Denselben Namen mit demselben Preis und Coin gibt es je Wallet nur einmal.
- Derselbe Name darf mehrere Preise haben, zum Beispiel „Kaffee“ für 2 SUI und für 1 USDC.
- Ein fester Coin-Betrag muss **genau** stimmen, die erlaubte Abweichung gilt dort nicht.
- Der Mindestbetrag gilt für Artikel nicht.
- Ein geänderter Preis gilt sofort, der alte zählt dann nicht mehr.
- Nach dem Umbenennen den Namen auch in Automationen und auf der Dashboard-Karte anpassen.

**Mehrere Stück:** Kaffee für 2 SUI, höchstens 5 auf einmal:

| Zahlung | Meldung |
|---|---|
| 2 SUI | Kaffee, Anzahl 1 |
| 6 SUI | Kaffee, Anzahl 3 |
| 12 SUI | Unbekannter Betrag, denn das wären 6 |

**Mengenrabatt:** „3 × Kaffee“ als eigenen Artikel anlegen. Ein genauer Preis geht einem
Vielfachen immer vor.

**Mehrere Wallets:** Angekreuzte Wallets sind danach verbunden und beim nächsten Ändern schon
ausgewählt. Ohne Häkchen bleibt der Artikel dort unverändert und ist nicht mehr verbunden.
Gelöscht wird in jeder Wallet einzeln. Ein fester Coin-Betrag geht nur in Wallets mit demselben
Coin.

## 6. Preise in Euro und Dollar

Wallet2Home rechnet solche Preise mit dem Kurs von CoinGecko in Coins um. Den aktuellen Betrag
zeigt die [Dashboard-Karte](#11-dashboard-karte).

| Regel | Wert |
|---|---|
| Neuer Kurs | alle 5 Minuten, eine Abfrage für alle Wallets |
| Betrag ändert sich erst ab | 0,5 % Kursänderung |
| Rundung | 3 Stellen (3,32 SUI oder 24,7 XRP), Stablecoins immer mit mindestens 2 Nachkommastellen |
| Alter Betrag zählt weiter | 15 Minuten, einstellbar. Es gilt die Zeit der Zahlung. |
| Erlaubte Abweichung | 2 %, einstellbar |
| Dollar-Preis in USDC/RLUSD | immer 1:1, ohne Kurs |
| Kein neuer Kurs | 6 Stunden gilt der letzte. Danach ist der Artikel in diesem Coin nicht kaufbar, Dollar-Preise in USDC/RLUSD schon. |

### Wie nah dürfen Preise beieinanderliegen?

Wird immer über die Dashboard-Karte gekauft, spielt der Abstand keine Rolle, die Preise dürfen sogar
gleich sein. Ohne Auswahl auf der Karte gilt:

Liegen zwei Preise so nah, dass eine Zahlung zu beiden passen könnte, warnt Wallet2Home beim
Anlegen. Speichern ist trotzdem möglich. Abstand, ab dem keine Warnung mehr kommt:

| Abweichung | Mindestabstand | Bei 2 $ |
|---|---|---|
| 0 % | in USDC/RLUSD 1 Cent, sonst etwa 1 % wegen der Rundung | 1 bis 2 Cent |
| 1 % | etwa 2 % | 5 Cent |
| 2 % | etwa 4 % | 9 Cent |
| 5 % | etwa 11 % | 22 Cent |

- Wer genau den angezeigten Betrag zahlt, bekommt auch bei engeren Preisen normalerweise den
  richtigen Artikel. Unsicher wird es, wenn jemand rundet oder sich der Kurs gerade geändert hat.
- **Nicht gewarnt** wird bei Vielfachen: 2 × 1,99 $ liegt sehr nah an einem Artikel für 3,99 $.

## 7. Timer

Jede Wallet hat zehn Timer. Eine Zahlung startet sie nach „Zahlung bei laufendem Timer“:

| Verhalten | Was passiert |
|---|---|
| Zeit zum laufenden Timer addieren | Es läuft nur Timer 1, jede Zahlung verlängert ihn |
| Weiteren Timer mit anderem Namen starten | Jede Zahlung startet den ersten freien Timer. Laufen alle zehn, wird der verlängert, der zuerst endet. |

- Ein Timer läuft mindestens 1 Sekunde und höchstens 365 Tage.
- Er startet, sobald Home Assistant die Zahlung sieht, also bis zu ein Abfrageintervall später.
- Timer überstehen Neustarts und laufen dabei weiter. Sie enden auch pünktlich, wenn der Node nicht
  erreichbar ist.

**Von Hand**, zum Beispiel bei Barzahlung:

| Bedienung | Wirkung |
|---|---|
| Laufzeit für „Timer starten“ | 1 bis 1440 Minuten, Standard 10 |
| Timer starten | Wirkt wie eine Zahlung über diese Zeit |
| Alle Timer stoppen | Beendet alle Timer der Wallet, die Restzeit verfällt |
| Aktionen `wallet2home.start_timer` und `wallet2home.stop_timer` | Für einen bestimmten Timer, siehe [Aktionen](#aktionen) |

Von Hand gestartete Zeit zählt nicht als Zahlung, Kauf oder Einnahme.

## 8. Pause

Der Schalter **Pause** sperrt eine Wallet, etwa wenn die Maschine defekt ist.

| Solange Pause an ist | |
|---|---|
| Neue Zahlungen | starten und verlängern keinen Timer |
| Laufende Timer | laufen weiter |
| „Kauf“ und „Letzter Kauf“ | melden „Pausiert“ (`paused`), der Artikel steht im Attribut |
| „Zahlung“ und Einnahmen | wie immer |
| Dashboard-Karte | bietet diese Wallet nicht an |
| Timer von Hand | möglich |

Das Geld kommt trotzdem an, denn Zahlungen lassen sich nicht ablehnen. Was in der Pause bezahlt
wurde, wird nicht nachgeholt. Die Pause übersteht Neustarts.

## 9. Entitäten

Die Namen gelten für eine IOTA-Wallet. Sonst steht dort SUI, SOL oder XRP. In Klammern steht der
Name des Attributs für Automationen.

### Guthaben und Transaktionen

| Entität | Wert | Attribute |
|---|---|---|
| Guthaben | frei verfügbare Coins | – |
| Guthaben in USDC | nur Sui und Solana, beim XRP Ledger in RLUSD | – |
| Gestaktes Guthaben | nicht beim XRP Ledger | aktiv (`active`), ausstehend (`pending`), je nach Netzwerk davon zeitgesperrt (`timelocked`) und geschätzte Belohnung (`estimated_reward`) |
| Letzte Transaktion eingehend | Betrag, auch in USDC oder RLUSD | Zeitpunkt (`timestamp`), Absender (`counterparties`), ID (`digest`), Explorer-Link (`explorer_url`) |
| Letzte Transaktion abgehend | Betrag ohne Gebühr, nur Coin des Netzwerks | wie oben, dazu Gebühr (`fee`), Staking (`is_stake`), Tausch (`is_swap`) |
| Transaktion eingehend | an, für die eingestellte Dauer nach einer Zahlung | – |

### Preise, Werte und Einnahmen

| Entität | Wert |
|---|---|
| IOTA-Preis in Euro, IOTA-Preis in Dollar | Preis für 1 Coin |
| IOTA-Preis Änderung 24 h | Prozent, bezogen auf den Euro-Preis |
| Wert in Euro, Wert in Dollar | Guthaben, gestaktes Guthaben und Stablecoin zusammen |
| Einnahmen heute in IOTA, Einnahmen heute in USDC, Einnahmen heute in Euro, Einnahmen heute in Dollar | Zahlungen seit Mitternacht |
| Einnahmen dieser Monat in IOTA, Einnahmen dieser Monat in USDC, Einnahmen dieser Monat in Euro, Einnahmen dieser Monat in Dollar | Zahlungen im laufenden Monat |
| Einnahmen dieses Jahr in IOTA, Einnahmen dieses Jahr in USDC, Einnahmen dieses Jahr in Euro, Einnahmen dieses Jahr in Dollar | Zahlungen im laufenden Jahr |

- Euro und Dollar enthalten alle Coins der Wallet, umgerechnet beim Eingang der Zahlung. Spätere
  Kursänderungen ändern die Summe nicht.
- Alle Zahlungen zählen, auch unter dem Mindestbetrag, während der Pause und von eigenen anderen
  Wallets.
- Die Summen sind eine Übersicht und kein Beleg für die Steuer.

### Käufe, Timer und Bedienung

| Entität | Wert | Attribute |
|---|---|---|
| Zahlung | Ereignis, eines je Zahlung | siehe [Ereignisse](#ereignisse) |
| Kauf | Ereignis, eines je Zahlung | siehe [Ereignisse](#ereignisse) |
| Letzter Kauf | Name des Artikels, „Unbekannter Betrag“ (`unlisted`) oder „Pausiert“ (`paused`) | Artikel (`item`), Anzahl (`quantity`), Betrag (`amount`), Währung (`coin`), Zeitpunkt (`timestamp`) |
| Letzter Kauf Anzahl | Anzahl beim letzten Kauf, „unbekannt“ bei unbekanntem Betrag oder Pause | – |
| Timer 1 bis Timer 10 | läuft / läuft nicht | Ende (`ends`), Gesamtdauer in Sekunden (`duration`), bezahlte Coins (`amount`), bezahlte Stablecoins (`token_amount`) |
| Timer 1 Ende bis Timer 10 Ende | Endzeitpunkt, sonst „unbekannt“ | – |
| Timer starten, Alle Timer stoppen | Knöpfe | – |
| Laufzeit für „Timer starten“ | Minuten | – |
| Pause | an/aus | – |
| QR-Code zum Bezahlen | Bild | Adresse, Netzwerk, Name auf dem QR-Code |
| QR-Code je Artikel, zum Beispiel „QR-Code Kaffee“ | Bild | Adresse, Netzwerk, Artikel, Beschreibung, Preis (`amount`), Coin, bei Euro und Dollar die Währung |

Ist der Node nicht erreichbar, sind Guthaben und Transaktionen „nicht verfügbar“. Timer, Pause,
Käufe und die Bedienung funktionieren weiter.

## 10. Ereignisse und Aktionen für Automationen

### Ereignisse

**„Kauf“ ist der richtige Auslöser für Artikel**, denn das Ereignis löst bei jeder Zahlung aus.
„Letzter Kauf“ ändert sich nicht, wenn zweimal dasselbe gekauft wird, und zeigt bei mehreren
Zahlungen auf einmal nur die letzte. Nimm es nur für die Anzeige. Dasselbe gilt
für „Letzter Kauf Anzahl“. Im Ereignis steht die Anzahl im Attribut `quantity`.

| Ereignis | Typ (`event_type`) |
|---|---|
| Zahlung | immer `payment` |
| Kauf | Name des Artikels, `unlisted` (Unbekannter Betrag) oder `paused` (Pausiert) |

| Attribut | Zahlung | Kauf | Bedeutung |
|---|---|---|---|
| `amount`, `coin` | ja | ja | Betrag und Coin |
| `value_eur`, `value_usd` | ja | ja | Wert beim Eingang, leer ohne Kurs |
| `sender`, `timestamp` | ja | ja | Absender und Zeit der Zahlung |
| `digest`, `explorer_url` | ja | ja | ID und Link zum Blockexplorer |
| `below_minimum` | ja | – | unter dem Mindestbetrag |
| `paused` | ja | – | während einer Pause |
| `item`, `quantity` | – | ja | Artikel und Anzahl |
| `kind` | – | ja | `fixed` oder `timer` |
| `selected` | – | ja | auf der Dashboard-Karte gewählt |

```yaml
alias: Wallet2Home Kaffee ausgeben
description: Gibt je bezahltem Kaffee einen Kaffee aus.
triggers:
  - trigger: event.received
    target:
      entity_id: event.wallet2home_kauf  # eigene Entitäts-ID eintragen
    options:
      event_type:
        - Kaffee
actions:
  - repeat:
      count: "{{ trigger.to_state.attributes.quantity }}"
      sequence:
        - action: button.press
          target:
            entity_id: button.kaffeemaschine  # dein Gerät
mode: queued
max: 50
```

`mode: queued` ist wichtig, damit bei zwei Käufen kurz hintereinander keiner verloren geht.

### Aktionen

| Aktion | Ziel | Felder |
|---|---|---|
| `wallet2home.start_timer` | ein Timer | `duration`, mindestens 1 Sekunde. Läuft der Timer schon, wird er verlängert. |
| `wallet2home.stop_timer` | ein Timer | keine |

### Vorlagen (Blueprints)

| Vorlage | Wofür |
|---|---|
| [Gerät nach Zahlung einschalten](README.md#gerät-nach-zahlung-einschalten-vorlage) | Gerät ist an, solange ein Timer läuft. Auch mit Timern mehrerer Wallets. |
| [Aktion nach einem Kauf](README.md#aktion-nach-einem-kauf-vorlage) | Aktion je gekauftem Artikel, auf Wunsch je Stück. Zu alte Zahlungen (Standard 5 Minuten) lösen nichts mehr aus. |

Der Marketplace aktualisiert Vorlagen nicht. Nach einem Update bei Bedarf **erneut importieren**.

## 11. Dashboard-Karte

Dashboard bearbeiten → **Karte hinzufügen** → **Wallet2Home**. Nach einem Update die Seite neu laden
(Strg + F5) oder die App ganz schließen.

| Einstellung | Bedeutung |
|---|---|
| Wallets | Eine oder mehrere |
| Titel | Leer: Name auf dem QR-Code oder Name der Wallet |
| Artikel | Leer: alle, sonst nur die gewählten |

**Ablauf:** Artikel antippen → Coin wählen, falls es mehrere gibt → QR-Code scannen und den Betrag
senden → „Bezahlt“ oder die Restzeit.

| Anzeige | Wie lange |
|---|---|
| QR-Code | 5 Minuten, dann zurück zur Liste. Der Betrag bleibt dabei stehen. |
| „Bezahlt“ | 10 Sekunden |
| Falscher Betrag oder Pause | 20 Sekunden |
| Restzeit | bis der Timer endet |

- Gleichnamige Artikel aus mehreren Wallets stehen nur einmal in der Liste.
- Plus und Minus erscheinen, wenn beim Artikel mehrere Stück erlaubt sind.
- Ohne Artikel zeigt die Karte den QR-Code der Wallet und den Preis für den Timer.
- Guthaben und Einnahmen zeigt die Karte nicht, denn vor dem Tablet kann jeder stehen.

### Auswahl auf der Karte

Sobald der QR-Code eines Artikels zu sehen ist, merkt sich Wallet2Home Artikel, Stückzahl und Coin. Die
nächste passende Zahlung kauft genau das. So dürfen sieben Kaffeesorten denselben Preis haben.

| Frage | Antwort |
|---|---|
| Wie lange gilt die Auswahl? | 5 Minuten. Eine Zahlung bis zu 1 Minute danach zählt noch. |
| Wann ist sie weg? | Nach einer passenden Zahlung, bei „Zurück“ oder einer neuen Auswahl auf demselben Tablet |
| Und wenn vorher schon bezahlt wurde? | Entscheidend ist, wann bezahlt wurde, nicht wann Home Assistant es sieht. |
| Falscher Betrag? | Dann entscheidet der Betrag wie ohne Auswahl. Die Auswahl bleibt bis zum Ablauf. |
| Zwei Tablets, gleicher Preis? | Die ältere Auswahl bekommt die erste Zahlung. Bei verschiedenen Preisen gilt der passende. |
| Neustart von Home Assistant? | Die Auswahl bleibt erhalten. |
| Dashboard geschlossen oder Seite neu geladen? | Die Auswahl gilt weiter, bis sie abläuft. |

- Bei zwei Tablets mit gleichen Preisen lässt sich nicht erkennen, wer bezahlt hat. Zahlt der Zweite
  zuerst, werden die beiden Käufe vertauscht gemeldet. Geht der Erste ohne zu bezahlen weg, bekommt der
  Zweite dessen Artikel. Wer das ausschließen will, nimmt je Tablet eine eigene Wallet.
- Ob ein Kauf auf der Karte gewählt wurde, steht im Ereignis „Kauf“ im Attribut `selected`.
- Ohne Artikel gibt es nichts auszuwählen. Dann zählt nur der Betrag.

## 12. QR-Codes

| Bild | Inhalt | Text auf dem Bild |
|---|---|---|
| QR-Code zum Bezahlen | nur die Adresse | Netzwerk, auf Wunsch ein Name |
| QR-Code je Artikel | nur die Adresse | Name, Beschreibung, Preis, Netzwerk |

- **Der Betrag steckt nicht im Code.** Der Zahlende gibt ihn selbst ein.
- Alle Codes einer Wallet führen zur selben Adresse.
- Bei Euro- und Dollar-Preisen steht nur dieser Preis auf dem Bild. Wie viele Coins das sind, zeigt
  die Dashboard-Karte.
- Zum Ausdrucken mindestens 3 × 3 cm, mit weißem Rand. Vor dem Aushängen einmal selbst testen.

## 13. Beispiele zum Nachbauen

### Steckdose: 10 Minuten für 0,50 €, mehr Geld gibt mehr Zeit

| Wo | Einstellung |
|---|---|
| Konfigurieren | Zahlungen, die nicht auf der Liste stehen: **Timer starten** |
| | Timer auslösen nach: **Euro**, Betrag: **0,50**, Laufzeit: **10**, Einheit: **Minuten** |
| | Mindestbetrag: **0,45** (etwas niedriger als der Preis, weil der Kurs schwankt) |
| | Abfrageintervall: **10 s** |
| Automation | Vorlage „Gerät nach Zahlung einschalten“ mit Timer 1 |

### Kaffeemaschine: Kaffee für 1,99 $ in mehreren Wallets

| Wo | Einstellung |
|---|---|
| Artikel hinzufügen | Name: **Kaffee**, Preis: **1,99**, Preis in: **US-Dollar**, Bezahlen mit: **Beides** |
| | Auch in diesen Wallets: alle ankreuzen, Art: **Fest**, Höchstens: **3** |
| Dashboard | Karte mit allen Wallets |
| Automation | Vorlage „Aktion nach einem Kauf“, bei Kauf alle Wallets, Artikel `Kaffee` |

### Waschmaschine: 90 Minuten für 5 SUI, zwei Maschinen

| Wo | Einstellung |
|---|---|
| Konfigurieren | Zahlung bei laufendem Timer: **Weiteren Timer starten** |
| | Zahlungen, die nicht auf der Liste stehen: **Nichts** |
| Artikel hinzufügen | Name: **Waschmaschine**, Preis: **5** Coins, Bezahlen mit: **SUI**, Art: **Timer**, Laufzeit: **1:30:00** |
| Automation | je Maschine eine: Timer 1 für die erste, Timer 2 für die zweite |

Die erste Zahlung startet Timer 1, die zweite Timer 2, solange Timer 1 noch läuft. Welche Maschine
gemeint ist, lässt sich so nicht auswählen. Dafür je Maschine eine eigene Wallet anlegen und beide auf
eine Dashboard-Karte nehmen.

## 14. Fehlersuche

Zuerst bei „Zahlung“ und „Kauf“ nachsehen: Dort steht, ob die Zahlung ankam und wie sie erkannt
wurde.

| Problem | Ursache und Lösung |
|---|---|
| Kein Timer, obwohl die Zahlung ankam | Bei älteren, nie konfigurierten Wallets läuft er nur 1 Sekunde je Coin: Betrag und Laufzeit einstellen. Oder „Zahlungen, die nicht auf der Liste stehen“ steht auf „Nichts“, was mit Artikeln der Standard ist. |
| Kein Timer bei USDC oder RLUSD | „Timer auslösen nach“ auf Euro oder US-Dollar stellen oder einen Artikel anlegen |
| „Unbekannter Betrag“ statt Artikel | Falscher Coin, Betrag nicht genau, zu viele Stück, Anzeige älter als die Gültigkeit oder kein Kurs |
| „Unbekannter Betrag“, obwohl der Preis stimmt | Mehrere Artikel kosten gleich viel, und auf der Karte wurde nichts gewählt oder die Auswahl war abgelaufen |
| Falscher Artikel | Preise liegen zu nah beieinander, siehe [Mindestabstand](#wie-nah-dürfen-preise-beieinanderliegen) |
| „Pausiert“ | Der Schalter „Pause“ ist an |
| Zahlung kommt gar nicht an | Netzwerk und Adresse vergleichen. Bei RLUSD die Trust Line freischalten. Explorer-Link der Wallet öffnen („Besuchen“ auf der Geräteseite). |
| Zahlung kommt spät | Abfrageintervall verkleinern. Solana braucht zusätzlich bis zu einer halben Minute. |
| Automation reagiert nur einmal bei zwei Käufen | „Kauf“ statt „Letzter Kauf“ als Auslöser nehmen und `mode: queued` setzen |
| Preise „nicht verfügbar“ | CoinGecko ist seit über 6 Stunden nicht erreichbar. Kommt von selbst wieder. |
| Karte fehlt oder sieht alt aus, interne Namen in den Einstellungen | Seite neu laden (Strg + F5) oder App ganz schließen |

**Meldungen beim Anlegen eines Artikels**

| Meldung | Lösung |
|---|---|
| Diesen Artikel gibt es zu diesem Preis schon. | Anderen Namen oder Preis wählen oder den vorhandenen Artikel ändern |
| „Beides“ geht nur bei einem Preis in Euro oder Dollar. | „Preis in“ umstellen oder einen Coin wählen |
| Mit diesem Coin kann die Wallet … nicht bezahlt werden. | Häkchen entfernen oder einen Preis in Euro oder Dollar mit passendem Coin wählen. IOTA hat keinen Stablecoin. |
| Gleicher oder fast gleicher Preis | Nur ein Hinweis, siehe [Mindestabstand](#wie-nah-dürfen-preise-beieinanderliegen) |

## 15. Grenzen und Sicherheit

- **Nur lesen:** Wallet2Home kann kein Geld senden, zurückgeben oder ablehnen.
- **Betrag und Auswahl entscheiden.** Wer den richtigen Betrag sendet, löst den Artikel aus, egal wo er
  steht.
- **Öffentlich:** Wer die Adresse kennt, sieht Guthaben und alle Zahlungen der Wallet.
- **Was andere sehen:** Der Node sieht Adresse und IP, CoinGecko nur die IP.
- **Gemerkt** werden Timer, Pause, Einnahmen, letzter Kauf, Auswahl auf der Karte und wartende Zahlungen, auch über einen
  Neustart. Sie sind im Backup von Home Assistant enthalten.
- **Nicht für Sicherheit gedacht:** Türen, Heizgeräte oder andere kritische Dinge nicht allein von
  einer Zahlung abhängig machen.
- Öffentliche Nodes und CoinGecko sind fremde Dienste ohne Garantie. Fällt ein Node aus, werden
  Zahlungen danach nachgeholt.
