# Wallet2Home: Manual

[Deutsch](HANDBUCH.md) · **English** · [Short guide and installation](README.en.md) · [Website](https://tccflash.github.io/wallet2home/en/)

All functions and settings to look up. As of version 0.16.0.

1. [Overview](#1-overview)
2. [Set up a wallet](#2-set-up-a-wallet)
3. [What happens with a payment](#3-what-happens-with-a-payment)
4. [Settings of the wallet](#4-settings-of-the-wallet)
5. [Items](#5-items)
6. [Prices in euro and dollar](#6-prices-in-euro-and-dollar)
7. [Timers](#7-timers)
8. [Pause](#8-pause)
9. [Entities](#9-entities)
10. [Events and actions for automations](#10-events-and-actions-for-automations)
11. [Dashboard card](#11-dashboard-card)
12. [QR codes](#12-qr-codes)
13. [Examples to copy](#13-examples-to-copy)
14. [Troubleshooting](#14-troubleshooting)
15. [Limits and security](#15-limits-and-security)

## 1. Overview

Wallet2Home reads a wallet by its **public address** and reports payments to Home Assistant. It
cannot send anything and never needs a seed phrase or private key.

| Term | Meaning |
|---|---|
| Wallet | One address on one network. Each wallet has its own settings, items, timers and entities. |
| Coin of the network | IOTA, SUI, SOL or XRP |
| Stablecoin | USDC (Sui, Solana) or RLUSD (XRP Ledger), worth about 1 US dollar |
| Payment | Coins that another address sent to the wallet |
| Item | A price with a name, for example "Coffee" for $1.99 |
| Purchase | What a payment bought according to the item list |
| Timer | Runs for the time paid. Automations use it to switch devices. |

**Two ways to use Wallet2Home**, which can be combined:

- **Sell time, any amount:** Each payment starts a timer, and more money gives more time. Set this
  up in the [settings of the wallet](#4-settings-of-the-wallet).
- **Sell items:** The amount decides what was bought. Set this up in the [item list](#5-items).

## 2. Set up a wallet

Settings → Devices & services → **Add integration** → Wallet2Home. The
[short guide](README.en.md#installation) describes the installation.

| Field | Required | Meaning |
|---|---|---|
| Network | yes | IOTA, Sui, XRP Ledger or Solana. Cannot be changed later. |
| Wallet address or wallet name | yes | The public address, or for IOTA and Sui a name such as `name.iota`, `name.sui` or `@name` |
| Name | no | Name of the wallet in Home Assistant |

| | IOTA | Sui | Solana | XRP Ledger |
|---|---|---|---|---|
| Pay with | IOTA | SUI, USDC | SOL, USDC | XRP, RLUSD |
| Address | `0x` and 64 characters | `0x` and 64 characters | 32 to 44 characters | starts with `r` |
| Name instead of address | yes | yes | no | no |
| Staked balance | yes | yes | yes | does not exist |
| Decimals | 9 | 9, USDC 6 | 9, USDC 6 | 6, RLUSD 6 |
| Node (default) | `api.mainnet.iota.cafe` | `graphql.mainnet.sui.io` | `api.mainnet.solana.com` | `xrplcluster.com` |

- **IOTA and Sui addresses look the same.** With the wrong network, payments are not noticed.
- For a name, Wallet2Home shows the address it found so you can check it. Only the address is saved.
- Never use the deposit address of an exchange, because many customers share it.
- The same address can only be set up once per network.
- What is already in the wallet during the setup does not count as a payment.
- Deleting a wallet also deletes its items, timers and income.

More about the networks: [Solana](README.en.md#good-to-know-about-solana),
[XRP Ledger](README.en.md#good-to-know-about-the-xrp-ledger),
[USDC and RLUSD](README.en.md#usdc-and-rlusd).

## 3. What happens with a payment

Wallet2Home checks each wallet at the chosen interval. Every new payment goes through these steps
once:

```mermaid
flowchart TD
    A["Payment found"] --> B["Counts as income<br>Event 'Payment'"]
    B --> P{"Pause on?"}
    P -- yes --> P1["'Purchase' reports 'Paused'<br>no timer"]
    P -- no --> C{"Does an item match?"}
    C -- yes --> D["'Purchase' reports the item"]
    D --> E{"Kind 'Timer'?"}
    E -- yes --> F["Timer runs:<br>running time × quantity"]
    E -- no --> G["Done, the rest is up<br>to your automation"]
    C -- no --> H["'Purchase' reports<br>'Unknown amount'"]
    H --> I{"Not on the list:<br>start a timer?"}
    I -- no --> J["No timer"]
    I -- yes --> K{"Coin counts and<br>minimum reached?"}
    K -- no --> J
    K -- yes --> L["Timer runs in<br>proportion to the amount"]
```

**How the item is found.** The first match counts, and the coin must always be the right one:

1. The item that was [tapped on the dashboard card](#choice-on-the-card), if the amount matches its
   price and quantity.
2. An item that costs exactly this amount.
3. An exact multiple, as far as the item allows it. If several match, the smallest quantity counts.
4. Only for prices in euro and dollar: an amount within the accepted difference, also as a multiple.
   If several match, the closest price counts.
5. Otherwise: "Unknown amount". This also applies if several items fit equally well without a choice.

- A payment is never split between different items.
- What was bought is decided once, when the payment arrives. The event, "Last purchase" and the
  timer follow that decision, even if the list is changed later.
- Every payment counts exactly once, even after a restart.
- Payments made while Home Assistant was off are caught up on. Their timer starts then.
- "Payment" and "Purchase" always report, even below the minimum amount.

**These do not count as payments:** transfers to yourself, swaps in your own wallet, unstaking,
other tokens and fee refunds. See
[What counts as a payment](README.en.md#what-counts-as-a-payment) for details.

## 4. Settings of the wallet

Devices & services → Wallet2Home → the cogwheel next to the wallet (**Configure**). They apply to
this one wallet and need no restart. Running timers do not change.

### Payments without an item

These seven settings only apply to payments that match no item. Exception: "Payment while a timer is
running" also applies to items of the kind "Timer".

| Setting | Default | Possible | Meaning |
|---|---|---|---|
| Payments that are not on the list | without items: start a timer, with items: nothing | Start a timer / Nothing (only report) | Whether an unknown amount starts a timer. The default only applies until the settings are saved for the first time. |
| Trigger timers by | coin of the network | Coin (fixed quantity), euro, US dollar | Whether the quantity of coins counts or its value |
| Amount in this currency | 1 | 0.0001 to 1,000,000 | For this much … |
| Running time for this amount | 1 | 0.001 to 86,400,000 | … the timer runs this long. Other amounts in proportion. |
| Unit of the running time | Minutes | Milliseconds, seconds, minutes | Unit of the running time |
| Minimum amount (0 = off) | 0 | 0 to 1,000,000 | Smaller payments start no timer. In the currency of "Trigger timers by" and for each payment separately. |
| Payment while a timer is running | add | Add the time / start another timer | see [Timers](#7-timers) |

> **Important:** The initial setting is **1 coin = 1 minute**. Wallets that were added before
> version 0.15.1 and never configured stay at **1 coin = 1 second**. Such a short timer is easy to
> miss. It is best to set the amount and running time right after the setup.

> **USDC and RLUSD** only start a timer here if "Trigger timers by" is set to euro or US dollar.

Calculation: **running time = amount paid ÷ "Amount in this currency" × "Running time for this
amount"**

| Trigger by | Amount | Running time | Payment | Timer |
|---|---|---|---|---|
| SUI | 1 | 30 minutes | 0.5 SUI | 15 minutes |
| Euro | 0.10 | 10 minutes | coins worth €0.25 | 25 minutes |
| US dollar | 1 | 10 minutes | 1 USDC (≈ $1) | about 10 minutes |

With euro and dollar, the rate at the moment Home Assistant processes the payment applies. If the
rate is missing, the payment waits, and the timer starts as soon as it is back.

### Prices of items

| Setting | Default | Possible | Meaning |
|---|---|---|---|
| Accepted difference for prices in euro and dollar | 2 % | 0 to 10 % | How much a payment may differ from the converted price. Does not apply to fixed coin amounts. |
| Validity of displayed amounts | 15 min | 10 to 120 min | How long the previous amount still counts when the rate changes |

### Display and polling

| Setting | Default | Possible | Meaning |
|---|---|---|---|
| Timer names | Timer 1 to Timer 10 | any, all different | Display name. The entity ID stays the same. |
| Name on the QR code | empty | at most 60 characters, no emojis | Shown above the QR code of the wallet and as the title of the dashboard card |
| Polling interval | 60 s | 10 to 3600 s | Time between two checks. For devices with someone waiting in front of them, 10 s makes sense. |
| Duration of "Incoming transaction" | 300 s | 10 to 86,400 s | How long the sensor stays on after a payment |
| Node URL | official node of the network | http(s) address | Your own node or provider. Checked when saving. |

## 5. Items

Devices & services → Wallet2Home → **Add item**, then choose the wallet. You can also change and
delete items there, without a restart.

| Field | Required | Default | Meaning |
|---|---|---|---|
| Name | yes | – | At most 60 characters. Automations react to exactly this name. |
| Description | no | – | At most 100 characters, no emojis. Shown on the QR code and the card. |
| Icon | no | – | Shown on the dashboard card |
| Price | yes | – | Greater than 0. In euro and dollar at most 2 decimals. |
| Price in | yes | Coins (fixed amount) | Coins, euro or US dollar |
| Pay with | yes | coin of the network | Coin of the network, stablecoin or "Both". "Both" is only possible with euro and dollar. |
| Also in these wallets | no | – | Adds the item to other wallets at the same time. Only shown if there are several. |
| Kind | yes | Fixed | **Fixed:** only report. **Timer:** report and start a timer. |
| Running time | for "Timer" | – | Running time for one piece |
| At most this many at once | yes | 1 | 1 to 100. With 3, twice and three times the price count as well. |

**Rules**

- Several items may have the same price. Only the [choice on the dashboard card](#choice-on-the-card)
  tells them apart. Without a choice, for example with a printed QR code, "Unknown amount" is reported.
- The same name with the same price and coin exists only once per wallet.
- The same name may have several prices, for example "Coffee" for 2 SUI and for 1 USDC.
- A fixed coin amount must match **exactly**. The accepted difference does not apply to it.
- The minimum amount does not apply to items.
- A changed price applies at once, and the old one no longer counts.
- After renaming an item, also change the name in automations and on the dashboard card.

**Several at once:** coffee for 2 SUI, at most 5 at once:

| Payment | Report |
|---|---|
| 2 SUI | Coffee, quantity 1 |
| 6 SUI | Coffee, quantity 3 |
| 12 SUI | Unknown amount, because that would be 6 |

**Volume discount:** Add "3 × coffee" as an item of its own. An exact price always comes before a
multiple.

**Several wallets:** The wallets you tick are then linked and already selected the next time you
change the item. Without the tick, the item stays as it is there and is no longer linked. Delete it
in each wallet separately. A fixed coin amount is only possible in wallets with the same coin.

## 6. Prices in euro and dollar

Wallet2Home converts such prices into coins at the rate from CoinGecko. The
[dashboard card](#11-dashboard-card) shows the current amount.

| Rule | Value |
|---|---|
| New rate | every 5 minutes, one request for all wallets |
| The amount only changes from | 0.5 % change of the rate |
| Rounding | 3 digits (3.32 SUI or 24.7 XRP), stablecoins always with at least 2 decimals |
| The old amount still counts for | 15 minutes, adjustable. The time of the payment counts. |
| Accepted difference | 2 %, adjustable |
| Dollar price in USDC/RLUSD | always 1:1, without a rate |
| No new rate | The last one applies for 6 hours. After that the item cannot be bought in this coin, but dollar prices in USDC/RLUSD still can. |

### How close can prices be?

If people always buy with the dashboard card, the gap does not matter, and prices may even be the same.
Without a choice on the card:

If two prices are so close that a payment could match both, Wallet2Home warns you when you add the
item. You can save it anyway. The difference from which there is no more warning:

| Accepted difference | Minimum gap | At $2 |
|---|---|---|
| 0 % | 1 cent in USDC/RLUSD, otherwise about 1 % because of the rounding | 1 to 2 cents |
| 1 % | about 2 % | 5 cents |
| 2 % | about 4 % | 9 cents |
| 5 % | about 11 % | 22 cents |

- Whoever pays exactly the amount shown normally gets the right item even with closer prices. It
  becomes uncertain when someone rounds the amount or the rate has just changed.
- There is **no warning** for multiples: 2 × $1.99 is very close to an item for $3.99.

## 7. Timers

Each wallet has ten timers. A payment starts them according to "Payment while a timer is running":

| Behavior | What happens |
|---|---|
| Add the time to the running timer | Only timer 1 runs, and each payment extends it |
| Start another timer with a different name | Each payment starts the first free timer. If all ten are running, the one that ends first is extended. |

- A timer runs for at least 1 second and at most 365 days.
- It starts as soon as Home Assistant sees the payment, which can be up to one polling interval
  later.
- Timers survive restarts and keep running meanwhile. They also end on time if the node cannot be
  reached.

**By hand**, for example when somebody pays in cash:

| Control | Effect |
|---|---|
| Running time for "Start timer" | 1 to 1440 minutes, default 10 |
| Start timer | Works like a payment for this time |
| Stop all timers | Ends all timers of the wallet, the remaining time is lost |
| Actions `wallet2home.start_timer` and `wallet2home.stop_timer` | For one particular timer, see [Actions](#actions) |

Time started by hand does not count as a payment, purchase or income.

## 8. Pause

The **Pause** switch blocks a wallet, for example when the machine is broken.

| While Pause is on | |
|---|---|
| New payments | neither start nor extend a timer |
| Running timers | keep running |
| "Purchase" and "Last purchase" | report "Paused" (`paused`), the attribute shows the item |
| "Payment" and income | as always |
| Dashboard card | does not offer this wallet |
| Timers by hand | possible |

The money arrives anyway, because payments cannot be refused. What was paid during the pause is not
made up for. The pause survives restarts.

## 9. Entities

The names are those of an IOTA wallet. Others show SUI, SOL or XRP instead. The attribute names for
automations are in brackets.

### Balance and transactions

| Entity | Value | Attributes |
|---|---|---|
| Balance | freely available coins | – |
| Balance in USDC | only Sui and Solana, on the XRP Ledger in RLUSD | – |
| Staked balance | not on the XRP Ledger | active (`active`), pending (`pending`), depending on the network of which timelocked (`timelocked`) and estimated reward (`estimated_reward`) |
| Last incoming transaction | amount, also in USDC or RLUSD | time (`timestamp`), sender (`counterparties`), ID (`digest`), explorer link (`explorer_url`) |
| Last outgoing transaction | amount without the fee, only the coin of the network | as above, plus fee (`fee`), staking (`is_stake`), swap (`is_swap`) |
| Incoming transaction | on for the chosen duration after a payment | – |

### Prices, values and income

| Entity | Value |
|---|---|
| IOTA price in euro, IOTA price in dollar | price of 1 coin |
| IOTA price change 24 h | percent, based on the euro price |
| Value in euro, Value in dollar | balance, staked balance and stablecoin together |
| Income today in IOTA, Income today in USDC, Income today in euro, Income today in dollar | payments since midnight |
| Income this month in IOTA, Income this month in USDC, Income this month in euro, Income this month in dollar | payments in the current month |
| Income this year in IOTA, Income this year in USDC, Income this year in euro, Income this year in dollar | payments in the current year |

- Euro and dollar include all coins of the wallet, converted when the payment arrived. Later rate
  changes do not change the total.
- All payments count, including those below the minimum amount, during the pause and from other
  wallets of your own.
- The totals are an overview and not a document for tax purposes.

### Purchases, timers and controls

| Entity | Value | Attributes |
|---|---|---|
| Payment | event, one per payment | see [Events](#events) |
| Purchase | event, one per payment | see [Events](#events) |
| Last purchase | name of the item, "Unknown amount" (`unlisted`) or "Paused" (`paused`) | item (`item`), quantity (`quantity`), amount (`amount`), coin (`coin`), time (`timestamp`) |
| Last purchase quantity | quantity of the last purchase, "unknown" for an unknown amount or during a pause | – |
| Timer 1 to Timer 10 | running / not running | end (`ends`), total duration in seconds (`duration`), coins paid (`amount`), stablecoins paid (`token_amount`) |
| Timer 1 end to Timer 10 end | time of the end, otherwise "unknown" | – |
| Start timer, Stop all timers | buttons | – |
| Running time for "Start timer" | minutes | – |
| Pause | on/off | – |
| Payment QR code | picture | address, network, name on the QR code |
| QR code of each item, for example "QR code Coffee" | picture | address, network, item, description, price (`amount`), coin, for euro and dollar the currency |

If the node cannot be reached, balance and transactions are "unavailable". Timers, pause, purchases
and the controls keep working.

## 10. Events and actions for automations

### Events

**"Purchase" is the right trigger for items**, because the event fires for every payment. "Last
purchase" does not change when the same thing is bought twice, and with several payments at once it
only shows the last one. Use it for display only. The same applies to "Last purchase
quantity". In the event, the attribute `quantity` holds the quantity.

| Event | Type (`event_type`) |
|---|---|
| Payment | always `payment` |
| Purchase | name of the item, `unlisted` (Unknown amount) or `paused` (Paused) |

| Attribute | Payment | Purchase | Meaning |
|---|---|---|---|
| `amount`, `coin` | yes | yes | amount and coin |
| `value_eur`, `value_usd` | yes | yes | value on arrival, empty without a rate |
| `sender`, `timestamp` | yes | yes | sender and time of the payment |
| `digest`, `explorer_url` | yes | yes | ID and link to the block explorer |
| `below_minimum` | yes | – | below the minimum amount |
| `paused` | yes | – | during a pause |
| `item`, `quantity` | – | yes | item and quantity |
| `kind` | – | yes | `fixed` or `timer` |
| `selected` | – | yes | chosen on the dashboard card |

```yaml
alias: Wallet2Home make coffee
description: Makes one coffee for each coffee paid.
triggers:
  - trigger: event.received
    target:
      entity_id: event.wallet2home_purchase  # enter your own entity ID
    options:
      event_type:
        - Coffee
actions:
  - repeat:
      count: "{{ trigger.to_state.attributes.quantity }}"
      sequence:
        - action: button.press
          target:
            entity_id: button.coffee_machine  # your device
mode: queued
max: 50
```

`mode: queued` is important so that no purchase is lost when two arrive in quick succession.

### Actions

| Action | Target | Fields |
|---|---|---|
| `wallet2home.start_timer` | one timer | `duration`, at least 1 second. If the timer is already running, it is extended. |
| `wallet2home.stop_timer` | one timer | none |

### Blueprints

| Blueprint | Purpose |
|---|---|
| [Turn on a device after a payment](README.en.md#turn-on-a-device-after-a-payment-blueprint) | The device is on while a timer runs. Also with timers of several wallets. |
| [Action after a purchase](README.en.md#action-after-a-purchase-blueprint) | Action for a purchased item, if you like for each piece. Payments that are too old (default 5 minutes) no longer trigger anything. |

The Marketplace does not update blueprints. After an update, **re-import** them if needed.

## 11. Dashboard card

Edit the dashboard → **Add card** → **Wallet2Home**. After an update, reload the page (Ctrl + F5) or
close the app completely.

| Setting | Meaning |
|---|---|
| Wallets | One or more |
| Title | Empty: name on the QR code or name of the wallet |
| Items | Empty: all, otherwise only the selected ones |

**Steps:** tap an item → choose the coin if there are several → scan the QR code and send the amount
→ "Paid" or the remaining time.

| Display | How long |
|---|---|
| QR code | 5 minutes, then back to the list. The amount stays the same meanwhile. |
| "Paid" | 10 seconds |
| Wrong amount or pause | 20 seconds |
| Remaining time | until the timer ends |

- Items with the same name from several wallets appear only once in the list.
- Plus and minus appear if the item allows several at once.
- Without items, the card shows the QR code of the wallet and the price for the timer.
- The card does not show the balance or income, because anyone can stand in front of the tablet.

### Choice on the card

As soon as the QR code of an item is shown, Wallet2Home remembers the item, quantity and coin. The next
matching payment buys exactly that. So seven kinds of coffee may have the same price.

| Question | Answer |
|---|---|
| How long does the choice count? | 5 minutes. A payment up to 1 minute later still counts. |
| When is it gone? | After a matching payment, with "Back" or a new choice on the same tablet |
| What if someone has already paid? | What counts is when the payment was made, not when Home Assistant sees it. |
| Wrong amount? | Then the amount decides, as without a choice. The choice stays until it expires. |
| Two tablets, same price? | The older choice gets the first payment. With different prices, the matching one counts. |
| Restart of Home Assistant? | The choice is kept. |
| Dashboard closed or page reloaded? | The choice still counts until it expires. |

- With two tablets and the same prices, there is no way to see who paid. If the second person pays first,
  the two purchases are reported the other way round. If the first person leaves without paying, the
  second one gets their item. To rule this out, use a separate wallet for each tablet.
- The attribute `selected` of the "Purchase" event shows whether it was chosen on the card.
- Without items there is nothing to choose. Then only the amount counts.

## 12. QR codes

| Picture | Content | Text on the picture |
|---|---|---|
| Payment QR code | only the address | network, and a name if you like |
| QR code of each item | only the address | name, description, price, network |

- **The amount is not in the code.** The payer enters it.
- All codes of a wallet lead to the same address.
- For euro and dollar prices, the picture only shows that price. The dashboard card shows how many
  coins that is.
- Print it at least 3 × 3 cm in size, with the white border. Test it yourself before putting it up.

## 13. Examples to copy

### Socket: 10 minutes for €0.50, more money gives more time

| Where | Setting |
|---|---|
| Configure | Payments that are not on the list: **Start a timer** |
| | Trigger timers by: **Euro**, amount: **0.50**, running time: **10**, unit: **Minutes** |
| | Minimum amount: **0.45** (a little below the price, because the rate moves) |
| | Polling interval: **10 s** |
| Automation | Blueprint "Turn on a device after a payment" with timer 1 |

### Coffee machine: coffee for $1.99 in several wallets

| Where | Setting |
|---|---|
| Add item | Name: **Coffee**, price: **1.99**, price in: **US dollar**, pay with: **Both** |
| | Also in these wallets: tick all, kind: **Fixed**, at most: **3** |
| Dashboard | Card with all wallets |
| Automation | Blueprint "Action after a purchase", purchase event of all wallets, item `Coffee` |

### Washing machine: 90 minutes for 5 SUI, two machines

| Where | Setting |
|---|---|
| Configure | Payment while a timer is running: **Start another timer** |
| | Payments that are not on the list: **Nothing** |
| Add item | Name: **Washing machine**, price: **5** coins, pay with: **SUI**, kind: **Timer**, running time: **1:30:00** |
| Automation | one per machine: timer 1 for the first, timer 2 for the second |

The first payment starts timer 1, the second one timer 2 while timer 1 is still running. This does
not let anyone choose a machine. For that, set up a separate wallet for each machine and put both on one
dashboard card.

## 14. Troubleshooting

Look at "Payment" and "Purchase" first: they show whether the payment arrived and how it was
recognized.

| Problem | Cause and solution |
|---|---|
| No timer although the payment arrived | For older wallets that were never configured, it only runs 1 second per coin: set the amount and running time. Or "Payments that are not on the list" is set to "Nothing", which is the default with items. |
| No timer with USDC or RLUSD | Set "Trigger timers by" to euro or US dollar, or add an item |
| "Unknown amount" instead of an item | Wrong coin, amount not exact, too many at once, display older than its validity, or no rate |
| "Unknown amount" although the price is right | Several items cost the same, and nothing was chosen on the card or the choice had expired |
| Wrong item | Prices are too close, see [minimum gap](#how-close-can-prices-be) |
| "Paused" | The "Pause" switch is on |
| The payment does not arrive at all | Compare the network and address. For RLUSD, set up the trust line. Open the explorer page of the wallet ("Visit" on the device page). |
| The payment arrives late | Shorten the polling interval. Solana needs up to half a minute in addition. |
| The automation reacts only once to two purchases | Use "Purchase" instead of "Last purchase" as the trigger and set `mode: queued` |
| Prices are "unavailable" | CoinGecko has been out of reach for more than 6 hours. They come back by themselves. |
| The card is missing or looks old, internal names in the settings | Reload the page (Ctrl + F5) or close the app completely |

**Messages when adding an item**

| Message | Solution |
|---|---|
| This item already exists at this price. | Choose another name or price, or change the existing item |
| "Both" is only possible for a price in euro or dollar. | Change "Price in" or choose one coin |
| The wallet … cannot be paid with this coin. | Remove the tick, or choose a price in euro or dollar with a suitable coin. IOTA has no stablecoin. |
| Same or almost the same price | Only a hint, see [minimum gap](#how-close-can-prices-be) |

## 15. Limits and security

- **Read only:** Wallet2Home cannot send, return or refuse money.
- **Amount and choice decide.** Whoever sends the right amount triggers the item, no matter where they are.
- **Public:** Anyone who knows the address can see the balance and all payments of the wallet.
- **What others see:** The node sees your address and IP address, CoinGecko only the IP address.
- **Remembered** are timers, pause, income, the last purchase, the choice on the card and waiting payments, even after a
  restart. They are part of the Home Assistant backup.
- **Not meant for safety:** Do not let doors, heaters or other critical things depend on a payment
  alone.
- Public nodes and CoinGecko are services of others without any guarantee. If a node fails, payments
  are caught up on afterwards.
