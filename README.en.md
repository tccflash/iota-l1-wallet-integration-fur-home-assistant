<div align="center">

<picture>
<source media="(prefers-color-scheme: dark)" srcset="custom_components/wallet2home/brand/dark_logo@2x.png">
<img src="custom_components/wallet2home/brand/logo@2x.png" alt="Wallet2Home logo" width="260">
</picture>

# Wallet2Home

**Payment arrives, device turns on**

[Deutsch](https://github.com/tccflash/wallet2home/blob/main/README.md) · **English**

[![Version](https://img.shields.io/github/v/release/tccflash/wallet2home?label=Version&color=22b8f5)](https://github.com/tccflash/wallet2home/releases)
![Home Assistant 2026.10 or later](https://img.shields.io/badge/Home%20Assistant-2026.10%2B-black)
[![MIT License](https://img.shields.io/badge/License-MIT-black)](LICENSE)

[Website with demo](https://tccflash.github.io/wallet2home/en/) · [**Manual**](https://github.com/tccflash/wallet2home/blob/main/MANUAL.en.md) · [Installation](#installation) · [Settings](#settings) · [QR code](#payment-qr-code) · [Item list](#item-list) · [Dashboard card](#dashboard-card) · [Automation blueprint](#turn-on-a-device-after-a-payment-blueprint)

<a href="https://tccflash.github.io/wallet2home/en/"><img src="docs/en/preview.png" alt="Wallet2Home website: a test payment starts the timer and turns the socket on" width="800"></a>

</div>

Connects **IOTA**, **Sui**, **Solana** and **XRP Ledger** wallets to Home Assistant: show balance, stake and
transactions, follow the price and the value of the wallet in euro and dollar, add up
income, and start timers and automations with incoming payments. Fixed amounts can have a
name, for example 2 SUI = coffee. You can also control timers by hand and pause wallets.
A payment QR code, a dashboard card and ready-made automation blueprints
are included.

All it needs is the public address, or for IOTA and Sui a name such as `name.iota`
or `name.sui`. Wallet2Home only reads. It never needs a seed phrase or private key.

**The [manual](MANUAL.en.md) describes all functions and settings with defaults, examples and
troubleshooting.**

## Installation

### With the Marketplace (recommended)

The Marketplace must be connected to GitHub. If it is not, Home Assistant asks you to
connect it when you add the link.

1. Copy this link:

   ```
   https://github.com/tccflash/wallet2home
   ```

2. In Home Assistant, open the **Marketplace** and choose **Add from link**.
3. Paste the link into the **GitHub link** field. If you are asked for the **Type**, choose
   **Integration**. Then click **Add**.
4. Open **Wallet2Home** in the Marketplace and click **Install**. The first time, a risk
   notice appears: read and confirm it.
5. Restart Home Assistant.
6. Settings → Devices & services → Add integration → **Wallet2Home**.
7. Choose the [network](#networks) and enter the public wallet address or the
   [name](#iota-names-and-sui-names). Never enter a seed phrase or private key.

The Marketplace shows **updates**. Restart Home Assistant after updating. Making a backup
first is a good idea.

If the settings then show internal names such as `rate_amount`, the browser or the app
still has old texts loaded. Reload the page (Ctrl + F5), or close the app completely and
open it again.

**Older versions without the Marketplace** (Home Assistant 2026.10 or later): In HACS, open
**Custom repositories** in the three-dot menu, paste the link, choose the type
**Integration** and add it. Then download Wallet2Home and continue with step 5.

### Manually

1. On the GitHub page, choose **Code → Download ZIP** and unpack the ZIP file.
2. Copy the folder `custom_components/wallet2home` to `/config/custom_components/`.
3. Restart Home Assistant and continue with step 6 above.

### Switching from IOTAppuHASS

Up to version 0.8.0 this integration was called IOTAppuHASS. Home Assistant treats the
new name as a separate integration, so a normal update is not possible:

1. Create a backup and note the settings and item lists of your wallets.
2. Delete all wallets of IOTAppuHASS under Settings → Devices & services.
3. Uninstall IOTAppuHASS in the Marketplace and restart Home Assistant.
4. Install Wallet2Home as described above and set up the wallets again.

Income starts at zero again. Check that the entity IDs in your automations and
dashboards are still right, and import the blueprints again.

### Networks

You choose the network when adding a wallet. Timers, item list, income, prices and QR codes
are available for all of them. These are the differences:

| | IOTA | Sui | Solana | XRP Ledger |
|---|---|---|---|---|
| Pay with | IOTA | SUI, [USDC](#usdc-and-rlusd) | SOL, [USDC](#usdc-and-rlusd) | XRP, [RLUSD](#usdc-and-rlusd) |
| Address | `0x` and 64 characters | `0x` and 64 characters | 32 to 44 letters and digits | starts with `r` |
| Name instead of address | yes | yes | no | no |
| Staked balance | with rewards and timelocked coins | yes | yes | does not exist |

- **IOTA and Sui addresses look the same.** Wallet2Home therefore cannot detect the network
  itself. With the wrong choice, payments are not noticed.
- The network cannot be changed later. Add the wallet again instead.
- **Use the address that belongs to each network.** Take the address your wallet app shows
  for the network you chose. Coins sent to an address of another network may be lost.
- Each wallet is polled separately. If one network cannot be reached, the wallets on the
  others keep working.

### Good to know about Solana

- **Take the address your wallet app shows under "Receive".** Addresses of token accounts and
  programs, including shared wallets (multisig), are not accepted.
- **Set a minimum amount** if payments that are not on the item list start a timer. Tiny
  amounts with advertising are often sent to Solana addresses too.
- The first payment in SOL to an empty address currently has to be at least about 0.0004 SOL,
  otherwise the network rejects it.
- A payment counts once it is final. This usually takes less than half a minute, plus the
  polling interval.
- **The public server allows only a few requests.** Wallet2Home therefore reads no more than 8
  transactions in 10 seconds. Single payments are not affected. After adding a wallet and
  after a restart, it can take up to a minute until the values appear, though, and very many payments at once or a long outage take longer. Up to 200 missed transactions per wallet are caught up on. If you
  need more, enter a provider of your own under "Node URL".
- The staked balance already includes the rewards, because the network adds them itself. It
  is updated every 10 minutes.

### Good to know about the XRP Ledger

- **Only use the address of your own wallet**, for example from Xaman. The deposit address of
  an exchange is shared by many customers: Wallet2Home would count their payments as yours.
- **Set a minimum amount** if payments that are not on the item list start a timer. Tiny
  amounts with advertising are often sent to XRP addresses, and each of them would otherwise
  start a timer for at least one second.
- A new address only becomes active with a first payment of at least 1 XRP. Until then,
  Wallet2Home shows 0 XRP.
- The balance includes the reserve the network holds back: currently 1 XRP, plus 0.2 XRP for
  enabling RLUSD, for example.
- Only what really arrived counts. Partial payments that merely pretend to be a high amount
  are counted with the real amount.

### IOTA names and Sui names

A name works as well as an address: `name.iota` or `name.sui`, `@name` for short, and
subnames such as `shop.name.iota` or `shop@name`. The short form refers to the chosen
network. Upper and lower case make no difference.

- Before saving, Wallet2Home shows the address it found. Please compare it with your
  wallet, because a typo can lead to someone else's wallet.
- Only the address is stored. A name can expire and belong to someone else later, and their
  payments should not start timers here.
- If the name points to a new wallet later, add that wallet again.
- The name must be linked to an address. Registering it is not enough.

### Several wallets

You can add several wallets on different networks. Each has its own settings and timers.

## Entities

**To the block explorer:** tap "Last incoming transaction" and open the attributes, which
include the explorer link. The "Visit" link on the device page opens all transactions of the
wallet.

The table shows an IOTA wallet. Others show SUI, SOL or XRP instead of IOTA everywhere, for
example "SUI price in euro".

| Entity | Value | Attributes |
|---|---|---|
| Balance | available IOTA | – |
| Staked balance (not for XRP) | active and pending stake, without rewards | active, pending, timelocked part, estimated reward |
| Last outgoing transaction | amount without the fee | time, recipient, fee, staking yes/no, swap yes/no, ID, explorer link |
| Last incoming transaction | amount, also in USDC or RLUSD | time, sender, ID, explorer link |
| Incoming transaction | on/off | – |
| IOTA price in euro / in dollar | price of 1 IOTA | – |
| IOTA price change 24 h | percent, based on the euro price | – |
| Value in euro / in dollar | (balance + staked balance) × price, plus USDC or RLUSD | – |
| Payment | event, one per payment | amount, currency, value in euro and dollar, below minimum yes/no, during a pause yes/no, sender, time, ID, explorer link |
| Purchase | event, one per payment: name from the [item list](#item-list) or "Unknown amount" | as for "Payment", plus item, quantity and kind |
| Last purchase quantity | quantity of the last purchase, for example 2 | – |
| Last purchase | the same name as text | item, quantity, amount, currency, time |
| Balance in USDC, income in USDC | Sui and Solana only, in RLUSD on the XRP Ledger | – |
| Income today / this month / this year | total, each in IOTA, euro and dollar | – |
| Payment QR code | picture with the wallet address | address, network, name on the QR code |
| QR code per item, e.g. "QR code Coffee" | picture with name, description, price and network | address, network, item, description, price, coin, for euro and dollar the currency |
| Timer 1 to Timer 10 | running / not running | end, total duration in seconds, IOTA paid |
| Timer 1 end to Timer 10 end | time it ends, otherwise "unknown" | – |
| Start timer, Running time for "Start timer", Stop all timers | [control timers by hand](#control-timers-by-hand) | – |
| Pause | [on/off](#pause) | – |

<p align="center">
  <img src="docs/screenshot-integration.png" alt="Integration with four wallets (in German)" width="320">
  &nbsp;&nbsp;
  <img src="docs/screenshot-werte.png" alt="Values of a wallet with a running timer (in German)" width="320">
  <br><br>
  <img src="docs/screenshot-kauf.png" alt="Purchase at the wall box recognised (in German)" width="320">
</p>

(The screenshots are in German. Home Assistant shows the texts in English if that is your
language.)

Amounts in IOTA, SUI, SOL and XRP are shown with 4 decimal places. They are always stored and
calculated exactly. You can choose more or fewer decimal places in the settings of each
entity.

## Payment QR code

Every wallet has a picture called **Payment QR code**. The code contains only the public
address, exactly like the QR code in the official IOTA wallet.

<p align="center">
  <img src="docs/en/qr-iota.png" alt="QR code with the name Carport charger and the network IOTA" width="220">
  &nbsp;
  <img src="docs/en/qr-sui.png" alt="QR code with the name Carport charger and the network Sui" width="220">
</p>

(Example pictures: they lead to the website instead of a wallet address.)

- **The network is always shown below the code**, automatically matching the wallet. This
  makes it clear which network to pay on.
- **You can add a name above the code**, for example "Carport charger":
  Devices & services → Wallet2Home → **Configure** → **Name on the QR code**. At most
  60 characters, no emojis. Leave it empty for no name.

**On the dashboard:** Add card → **Picture entity** → select "Payment QR code". Or in YAML:

```yaml
type: picture-entity
entity: image.wallet2home_payment_qr_code  # enter your own entity ID
name: 1 IOTA = 10 minutes
show_state: false
```

**To print it:** Open the picture in the browser, save it and print it at least 3 × 3 cm
(1.2 × 1.2 in) in size. Do not cut off the white border, or the code will be hard to scan.

Good to know:

- The payer enters the amount in their own wallet. There is no common standard for QR codes
  with an amount yet.
  For [items](#qr-code-for-every-item), the price is therefore written next to the code.
- Before putting up a printed code, scan it with your own wallet, compare the address and
  send a small amount. Not every wallet can scan QR codes.
- Sending the wrong coin to the address does not start a timer. So do not cut the network
  off the printout.
- In public places, check now and then that nobody has stuck another code over yours.
- Anyone who knows the address can publicly see the balance and payments of the wallet.

## Item list

The item list gives a price a name. Every wallet has its own list with as many
entries as you like:

| Kind | Price | Pay with | Name | What happens |
|---|---|---|---|---|
| Fixed | $1.99 | SUI or USDC | Cappuccino | "Purchase" reports "Cappuccino" |
| Fixed | 2 SUI | SUI | Coffee | "Purchase" reports "Coffee" |
| Fixed | 1 USDC | USDC | Coffee | "Purchase" reports "Coffee" |
| Fixed | 3 SUI | SUI | Double espresso | "Purchase" reports "Double espresso" |
| Timer | 5 SUI | SUI | Washing machine, 90 minutes | "Purchase" reports "Washing machine", a timer runs for 90 minutes |

**Add entries:** Devices & services → Wallet2Home → **Add item** in the menu of the wallet.
You can also change and delete items there. No restart is needed.

- The price is either a fixed amount of coins or in [euro or dollar](#prices-in-euro-and-dollar).
  The same name can have several prices.
- **Several items may cost the same** if they are chosen on the
  [dashboard card](#dashboard-card). Without a choice, for example with a printed QR code, such a
  payment cannot be assigned: "Unknown amount".
- With a fixed amount of coins, the payment must match exactly. Exception:
  [several at once](#several-at-once).
- Items of the kind "Timer" run for the time you enter. If a timer is already running,
  "Payment while a timer is running" applies. The minimum amount does not apply to items.
- **"Purchase"** is an event for automations. It fires for every payment, even if the same
  item is bought twice in a row. **"Last purchase"** shows the name on the dashboard.

### Prices in euro and dollar

**Price in** can be set to euro or US dollar. Wallet2Home then converts the price to coins at
the market price from CoinGecko. For example, a cappuccino for $1.99 costs 3.32 SUI when 1 SUI
is worth $0.60. The [dashboard card](#dashboard-card) shows the current amount.

**Pay with** sets which coin counts: the coin of the network, the stablecoin (USDC or RLUSD)
or both.

- **The amount shown stays valid for 15 minutes**, even if the market price changes in the
  meantime. What counts is when the payment was made.
- **A difference of up to 2 %** still counts, for example if someone rounds. If two items fit,
  the one with the closer price counts. If two prices are too close together, Wallet2Home
  warns you when you add the item.
- You can change both in the [settings](#settings) of the wallet.
- Amounts are rounded to three digits, so 3.32 instead of 3.31667 SUI. Market price changes
  below 0.5 % do not change the amount.
- Dollar prices in USDC and RLUSD are always 1:1, without any market price.
- Without a new market price for 6 hours, the item cannot be bought in that coin for the time
  being. Dollar prices in USDC and RLUSD keep working.
- Items from earlier versions keep their fixed amount of coins.

### One item in several wallets

Under **Also in these wallets** you can tick more wallets. The item is then added to all of
them, with the same name and price.

- **Change:** the next time you change the item, the connected wallets are already ticked and
  get the change as well. Without a check mark, the item there stays as it is and is no longer
  connected.
- **Delete:** Home Assistant only ever deletes an item in one wallet. Please delete the others
  separately.
- A fixed amount of coins is only possible for wallets with the same coin. For euro and dollar
  the matching coin is chosen, for example RLUSD instead of USDC. IOTA has no stablecoin:
  "Both" means only IOTA there.

### Several at once

With **At most this many at once**, an item also recognises a multiple of its price. For
coffee at 2 SUI and the setting 5:

| Payment | Reported as |
|---|---|
| 2 SUI | Coffee, quantity 1 |
| 6 SUI | Coffee, quantity 3 |
| 12 SUI | Unknown amount, because that would be 6 |
| 5 SUI | Unknown amount |

- The default is 1: only the single price counts. This also applies to items from earlier
  versions.
- A timer runs longer accordingly, so 3 × 90 minutes are 270 minutes.
- The quantity is an attribute of "Purchase" and "Last purchase" (`quantity` in automations).
  For display, there is also the sensor "Last purchase quantity".
- If the amount itself is on the list, that item applies. Otherwise, if several items fit,
  the one with the smallest quantity applies. Different items in one payment are not
  recognised.

### QR code for every item

Every item automatically gets its own picture, for example **QR code Coffee**. Name and
description are above the code, price and network below:

<p align="center">
  <img src="docs/en/qr-artikel-1.png" alt="QR code Coffee: large cup, with milk, price 1 SUI, network Sui" width="220">
  &nbsp;
  <img src="docs/en/qr-artikel-2.png" alt="QR code Carport charger: 15 minutes of charging, price 0.5 USDC, network Sui" width="220">
</p>

(Example pictures: they lead to the website instead of a wallet address.)

- The **description** is optional and is entered with the item. At most 100 characters, no
  emojis. Emojis in the name are left out of the picture.
- **The payer enters the amount**, exactly as shown. The code holds only the address, so
  that every wallet can read it. All codes of a wallet therefore lead to the same address,
  and Wallet2Home recognizes the item by the amount.
- For a price in euro or dollar, the picture shows only that, for example "1.99 $ (SUI/USDC)".
  This way a printed code stays valid. The dashboard card shows how many coins that currently
  is.
- If the item changes, the picture changes too. Print the code again then.
- If the item is deleted, its picture disappears as well.

Dashboard and printing work as for the [QR code of the wallet](#payment-qr-code).

### Payments that are not on the list

This setting is under **Configure** and applies to each wallet separately:

- **Start a timer:** The payment starts a timer according to the settings for amount and
  running time.
- **Nothing:** No timer runs.

In both cases "Purchase" reports "Unknown amount" (`unlisted` in automations). The payment
always counts as income. A payment is never split into different items: with the list above,
6.054 SUI is an unknown amount. With "Start a timer" and 1 SUI = 10 minutes, the timer runs
for a little over 60 minutes.

As long as the setting has never been saved, the default is "Start a timer" without items,
as in earlier versions, and "Nothing" with items. If you saved it before adding the first
item, change it yourself if needed.

### Action after a purchase (blueprint)

With this blueprint, a coffee machine can make a coffee after the payment, for example:

[![Import the blueprint into Home Assistant](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Ftccflash%2Fwallet2home%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fwallet2home%2Faction_on_purchase.yaml)

```
https://github.com/tccflash/wallet2home/blob/main/blueprints/automation/wallet2home/action_on_purchase.yaml
```

1. Import the blueprint and click **Create automation** next to "Wallet2Home - Action after
   a purchase".
2. Select the **Purchase** event of the wallet, not "Payment".
3. Write the **item** exactly as on the list, for example `Coffee`.
4. Choose the **action** and save.

- Payments older than 5 minutes no longer run the action. This way, no coffee is made after
  an outage when nobody is waiting for it any more. You can change the time; it must be
  larger than the polling interval. You can set a separate action for this case, such as a
  message.
- If somebody buys [several at once](#several-at-once), the action runs once for each. If the
  machine can set the quantity itself, turn off **Repeat for several items** and use the
  variable `quantity` in the action.
- If you imported the blueprint before version 0.13.0, **re-import** it in the blueprint list
  for this. Otherwise the action runs only once, even for three coffees.
- If you rename an item, change the name in the automation too.

### USDC and RLUSD

Sui and Solana wallets also recognize payments in USDC, and XRP Ledger wallets payments in
RLUSD. The address and the QR code stay the same.

- Only the real USDC issued by Circle on Sui and Solana and the real RLUSD issued by Ripple on
  the XRP Ledger count. Bridged tokens and tokens of the same name are ignored.
- **The sender has to choose the same network.** USDC exists on many networks. Sent on the
  wrong one, it does not arrive in this wallet.
- **RLUSD has to be enabled once in the receiving wallet** ("trust line"), otherwise no
  payment can arrive. This is done in the wallet app.
- Both have their own sensors for balance and income. They are included in the income and
  values in euro and dollar.
- Amounts in USDC or RLUSD that are not on the list only start a timer if "Trigger timers by"
  is set to euro or dollar. A price in SUI, SOL or XRP says nothing about them.
- "Last incoming transaction" also shows USDC and RLUSD, and the unit changes with it. "Last
  outgoing transaction" shows SUI, SOL or XRP only.
- There is no such coin for IOTA wallets.

## Dashboard card

The card turns a tablet into a payment station: tap an item, scan the code, pay. It comes
with the integration, nothing else has to be installed.

<p align="center">
  <img src="docs/en/karte-1.png" alt="Card with the items coffee for $1.99, double espresso, wall box and washing machine" width="195">
  <img src="docs/en/karte-2.png" alt="Card asks what to pay for the coffee for $1.99 with: 3.32 SUI, 1.99 USDC or 79.6 IOTA" width="195">
  <img src="docs/en/karte-3.png" alt="Card shows the QR code and the price of 6.64 SUI, equal to $3.98, for two coffees" width="195">
  <img src="docs/en/karte-4.png" alt="Card shows the remaining time of the wall box after the payment" width="195">
</p>

(Example pictures: the QR code leads to the website, not to a wallet.)

**Add it:** edit the dashboard → **Add card** → search for **Wallet2Home** → choose a wallet.
If the card is missing after an update, reload the page (Ctrl + F5), or close the app
completely and open it again.

| Setting | Meaning |
|---|---|
| Wallets | One or several wallets |
| Title | Empty: the name on the QR code or the name of the wallet |
| Items | Empty: all. Otherwise only the chosen ones are shown, for example only the wall box |

- **Several networks:** add the item [to several wallets](#one-item-in-several-wallets), or give
  it exactly the same name in every wallet. It is then listed once, and after tapping it you
  choose what to pay with.
- **Prices in euro and dollar:** the list shows "$1.99", and after tapping it you see the
  current amount of coins. It stays the same as long as the QR code is shown.
- **The choice counts:** the next matching payment buys exactly the item that was tapped. So all kinds
  of coffee may cost the same. The choice counts for 5 minutes and ends with the payment or with
  "Back". The [manual](MANUAL.en.md#choice-on-the-card) has the details.
- **After the payment** the card shows "Paid", or the remaining time for items of the kind
  "Timer". This takes a moment, depending on the polling interval. Where people wait for a
  device, 10 seconds are a good choice.
- **A wrong amount** is shown, and so is a payment during a [pause](#pause).
- **While paused** the QR code disappears, so nobody pays for something they will not get.
- **Quantity:** plus and minus appear for items that allow
  [several at once](#several-at-once).
- **Without items** the card shows the QR code of the wallet and how long the timer runs for
  which amount.
- The **icon** next to an item is chosen in the item itself.
- The payer enters the amount in their own wallet, exactly as shown.
- If two people pay at almost the same time, the card shows the last payment. Both count.
- The card deliberately shows no balance, no income and no buttons to start or stop, because
  anyone can stand in front of the tablet.

## Settings

Devices & services → Wallet2Home → **Configure**

| Setting | Default | Meaning |
|---|---|---|
| Payments that are not on the list | see [item list](#item-list) | start a timer or nothing |
| Trigger timers by | IOTA, SUI, SOL or XRP | coin of the wallet, euro or US dollar |
| Amount in this currency | 1 | number, decimals allowed |
| Running time for this amount | 1 | number, decimals allowed |
| Unit of the running time | Minutes | milliseconds, seconds or minutes. Wallets added before version 0.15.1 and never configured: seconds |
| Minimum amount (0 = off) | 0 | smaller payments start no timer, 0 = off |
| Payment while a timer is running | add | see below |
| Accepted difference for prices in euro and dollar | 2 % | 0 to 10 %, see [prices in euro and dollar](#prices-in-euro-and-dollar) |
| Validity of displayed amounts | 15 min | 10 to 120 min, if the market price changes |
| Timer names | Timer 1 … Timer 10 | your choice, but all different |
| Name on the QR code | empty | shown in plain text above the [QR code](#payment-qr-code) |
| Polling interval | 60 s | 10 to 3600 s |
| Duration of "Incoming transaction" | 300 s | how long the sensor stays on |
| Node URL for IOTA | `https://api.mainnet.iota.cafe` | JSON-RPC address of the node |
| Node URL for Sui | `https://graphql.mainnet.sui.io/graphql` | address of the GraphQL service |
| Node URL for Solana | `https://api.mainnet.solana.com` | JSON-RPC address of the server |
| Node URL for the XRP Ledger | `https://xrplcluster.com` | JSON-RPC address of the server |

### Timers

**Trigger timers by** sets whether the quantity of coins counts or its value in euro
or dollar. Amount and running time determine how long the timer runs. Other amounts give
proportionally more or less time. Amounts on the [item list](#item-list) have their own
running time.

| Trigger by | Amount | Running time | Unit | Result |
|---|---|---|---|---|
| IOTA | 1 | 500 | Milliseconds | 200 IOTA give 100 seconds |
| SUI | 1 | 30 | Minutes | 0.5 SUI gives 15 minutes |
| Euro | 0.10 | 10 | Minutes | a payment worth €0.05 gives 5 minutes |

With euro and dollar, the price at the moment Home Assistant processes the payment applies.
Payments are still made in the coins of the wallet.

- **Add the time to the running timer:** Only timer 1 ever runs. Each further payment
  extends it.
- **Start another timer:** Each payment starts the first free timer. If all ten are
  running, the one that ends first is extended, so no payment is lost.

Good to know:

- A timer starts when Home Assistant sees the payment, which can be up to one polling
  interval later. Shorten the interval for a faster reaction. The public node limits the
  number of requests.
- Every payment counts exactly once. Payments made before the setup start nothing.
- Payments made while Home Assistant was off start their timer once it is running again.
- Timers survive restarts and keep running meanwhile. They also end on time if the node
  cannot be reached.
- Changed settings apply to new payments, not to running timers.
- If the price is unknown when using euro or dollar, the payment waits. The timer starts as
  soon as the price is back, even after a restart.
- The minimum amount is in the currency of "Trigger timers by" and applies to each payment
  separately. Payments that are too small are not added up. With euro and dollar, set the
  minimum a little below your price, because the rate can change between paying and arrival.
- A renamed timer keeps its entity ID.
- Even small amounts such as 0.0001 IOTA trigger a timer. It runs for at least one
  second so that automations notice it. A running timer is extended by exactly the time
  paid. Set a minimum amount if small payments should not trigger anything.
- A timer runs for at most 365 days.

### Control timers by hand

For example if somebody pays in cash or something goes wrong. On the device page of the
wallet:

- **Start timer** works like a payment: depending on "Payment while a timer is running", it
  extends the running timer or starts another one. **Running time for "Start timer"** sets
  for how long, from 1 to 1440 minutes.
- **Stop all timers** ends all timers of the wallet at once. The remaining time is lost.

For one particular timer there are two actions, in automations or under Developer tools →
Actions:

```yaml
actions:
  - action: wallet2home.start_timer  # starts or extends
    target:
      entity_id: binary_sensor.wallet2home_timer_2  # enter your own entity ID
    data:
      duration: "00:15:00"
```

`wallet2home.stop_timer` stops a timer and only needs the target.

Time started by hand does not count as a payment, purchase or income. All of this also works
while the node cannot be reached.

### Pause

The **Pause** switch blocks a wallet, for example if the coffee machine is broken. It
survives restarts. While it is on:

- New payments neither start nor extend a timer. Running timers keep running.
- "Purchase" and "Last purchase" report "Paused" (`paused` in automations) instead of the
  item, so automations for the item do not run. The attributes show what was paid for.
- "Payment" still reports every payment, with the attribute "During a pause". Income still
  counts.
- You can still start timers by hand.

**Important:** The money arrives anyway, because payments cannot be refused. It is best to
cover the QR code in the meantime. What was paid during the pause is not made up for
afterwards. If needed, start the timer by hand or return the money.

### Turn on a device after a payment (blueprint)

The blueprint creates the automation without any YAML:

[![Import the blueprint into Home Assistant](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Ftccflash%2Fwallet2home%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fwallet2home%2Fdevice_on_payment.yaml)

1. Click the button and confirm the import. Or go to Settings → Automations & scenes →
   **Blueprints** → **Import blueprint** and paste this link:

   ```
   https://github.com/tccflash/wallet2home/blob/main/blueprints/automation/wallet2home/device_on_payment.yaml
   ```

2. Click **Create automation** next to "Wallet2Home - Turn on a device after a payment".
3. Select **Timer 1** and the devices, for example a socket or light.
4. Save.

The devices are on while the timer runs and turn off afterwards. Under **Additional
actions** you can add a message for the start or end, for example.

- If the timer is not running, the automation also turns the devices off after a restart of
  Home Assistant and when they become available again after an outage.
- If someone switches a device by hand in between, the automation does not interfere.
- If the timer starts or ends while Home Assistant is off, the devices are switched
  correctly afterwards. The additional actions do not run in that case.
- **Pay for one device on several networks:** Select several timers under "Timer", for example
  timer 1 of the IOTA wallet and timer 1 of the Sui wallet. The device only turns off when
  none of them is running. The times run in parallel and are not added up.
- Create one automation each for different devices.
- The Marketplace does not update the blueprint. When a new version is released, choose
  **Re-import blueprint** in the menu of the blueprint list. Existing automations keep
  working.

### Example: switch a socket without the blueprint

```yaml
alias: Wallet2Home socket after payment
description: Turns the socket on while timer 1 is running.
triggers:
  - trigger: state
    entity_id: binary_sensor.wallet2home_timer_1  # enter your own entity ID
    to: ["on", "off"]
  - trigger: homeassistant  # in case the timer started or ended during a restart
    event: start
actions:
  - if:
      - condition: state
        entity_id: binary_sensor.wallet2home_timer_1
        state: "on"
    then:
      - action: switch.turn_on
        target:
          entity_id: switch.socket
    else:
      - action: switch.turn_off
        target:
          entity_id: switch.socket
mode: queued
```

### Income

- Counting starts with the setup, or with version 0.4.0 for existing wallets. Earlier
  payments are missing because their price at that time is not known.
- Each payment is converted to euro and dollar at the price when it arrives. Later price
  changes do not change the total. If the price is missing, the payment is converted as
  soon as the price is back.
- All payments count, including those below the minimum amount and transfers from another
  wallet of your own.
- Day, month and year follow the time zone of Home Assistant. The day of the payment
  counts.
- The totals are an overview and not a document for tax purposes.

### Prices

The price comes from [CoinGecko](https://www.coingecko.com) every 5 minutes, in one request
for all wallets and coins, without an account or key. If CoinGecko cannot be reached,
the last price stays valid for up to 6 hours. After that, price and value are
"unavailable". The balance, transactions and timers priced in coins are not affected.

### Example: message for every payment

```yaml
alias: Wallet2Home payment message
description: Reports every incoming payment with its amount and value.
triggers:
  - trigger: event.received
    target:
      entity_id: event.wallet2home_payment  # enter your own entity ID
    options:
      event_type:
        - payment
actions:
  - action: persistent_notification.create
    data:
      title: Payment received
      message: >-
        {% set payment = trigger.to_state.attributes %}
        {{ payment.amount }} {{ payment.coin }}
        {% if payment.value_eur is not none %}
        (€{{ payment.value_eur | round(2) }})
        {% endif %}
mode: queued
max: 50
```

`mode: queued` is important so that no payment is lost when several arrive in quick
succession. The value is empty if the price was not known when the payment arrived.

### Example: message when the IOTA price rises

```yaml
alias: Wallet2Home price alert
description: Reports when 1 IOTA costs more than €0.05.
triggers:
  - trigger: numeric_state
    entity_id: sensor.wallet2home_iota_price_in_euro  # enter your own entity ID
    above: 0.05
actions:
  - action: persistent_notification.create
    data:
      title: IOTA price
      message: "1 IOTA now costs €{{ trigger.to_state.state }}."
mode: single
```

## What counts as a payment

- Only [coins of the network](#networks) sent by another address. Your own
  unstaking, other tokens and fee refunds do not count.
- A swap in the wallet never counts as a payment and starts no timer. If you give away the
  coin of the network, for example SUI → USDC, it appears as outgoing and is marked in the
  "Swap" attribute. The other way round and between two tokens, it does not appear.
  Depositing coins and getting a token for them, for example for a loan, looks the same and
  is marked as well.
- If someone else pays out the result, it looks like a payment and counts as one. This applies
  to bridges, central exchanges and some limit orders. It is best to swap in another wallet,
  or to turn on "Pause" meanwhile.
- On Solana, Wrapped SOL is not recognized, nor is USDC sent to an account other than the usual
  USDC account of your wallet. Wallet apps send to the usual one.
- On the XRP Ledger, only direct payments count, not cashed checks, released escrows or
  trades on the built-in exchange.
- Staking counts as outgoing and is marked in the "Staking" attribute.
- For Sui and Solana, only direct staking counts. Liquid staking is treated as a swap, and its
  tokens are not shown.
- Timelocked IOTA that is not staked is not shown.
- The official IOTA node only knows about the last 100 days. Older transactions are
  "unknown" after the setup, and so is a direction without a payment among its last 100
  transactions. After that, Wallet2Home remembers the last one of each.

## Privacy

The address is sent to the configured node of its network, and a name to the official node
during setup. The operator therefore sees the address and your IP address.

CoinGecko is asked for the price. It sees your IP address, but not the wallet address.

## Development

    pip install pytest-homeassistant-custom-component segno pillow zxing-cpp
    pytest

The website in `docs/` is built from the texts in `website/`. After a change:

    python website/build.py

## License

Wallet2Home is an independent project and not affiliated with Home Assistant, IOTA, Sui,
Solana, Circle or Ripple.
The names and trademarks mentioned belong to their respective owners.

The code is released under the [MIT License](LICENSE).

The logo and icon in `custom_components/wallet2home/brand/` and `docs/` are excluded:
© 2026 tccflash, all rights reserved. They may be passed on unchanged as part of
Wallet2Home, but not used in any other way.

The font of the website (`docs/archivo.woff2`) and of the QR codes
(`custom_components/wallet2home/fonts/archivo.ttf`) is Archivo, released under the
[SIL Open Font License](docs/archivo-LICENSE.txt).
