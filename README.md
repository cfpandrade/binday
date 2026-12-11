# BinDay

[![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=cfpandrade&repository=binday&category=integration)
[![Open your Home Assistant instance and start setting up a new integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=binday)

<img src="custom_components/binday/brand/icon.png" width="120" align="right" alt="BinDay">

**Know when your bins go out, from your own waste collection account.** BinDay signs in to your
provider's customer portal with your account and brings into Home Assistant when each bin is
collected next, a calendar of collections and, when the provider gives them, how much each lift
weighed, your balance and your last invoice.

## Providers

| Provider | Country | Portal | Collections | Weights | Balance | Invoices |
| --- | --- | --- | :-: | :-: | :-: | :-: |
| Panda | Ireland | [my.panda.ie](https://my.panda.ie) | ✓ | ✓ | ✓ | ✓ |

More providers can be added: see [Adding a provider](#adding-a-provider).

> BinDay is unofficial. It is not made, endorsed or supported by any of the providers.

## What you get

For each account (entity names start with the provider's name, e.g. `panda`):

| Entity | What it shows |
| --- | --- |
| `sensor.<provider>_next_collection` | Date of the next collection, with the bins going out that day |
| `sensor.<provider>_<bin>_collection` | Next collection date of each bin type (one per bin) |
| `binary_sensor.<provider>_collection_tomorrow` | On when a bin is collected tomorrow, with which ones |
| `calendar.<provider>_collections` | Collections to come, and past ones with their weight |
| `sensor.<provider>_last_collection_weight` | Weight of the last lift, in kg, and which bin it was * |
| `sensor.<provider>_<bin>_weight` | Weight of the last lift of each bin, in kg, with its past lifts in the statistics * |
| `sensor.<provider>_balance` | Account balance, in euro * |
| `sensor.<provider>_last_invoice` | Amount of the last invoice, with its date * |

\* Only for providers that give it.

The account is read every 6 hours. When the provider's session expires, BinDay signs in again by
itself; if the provider stops accepting your password, Home Assistant asks you for it again.

## Install

### HACS

1. Click the **Open in HACS** badge above (or in HACS, add `https://github.com/cfpandrade/binday`
   as a custom repository of type *Integration*).
2. Download **BinDay** and restart Home Assistant.

### Manually

Copy `custom_components/binday` into the `custom_components` folder of your Home Assistant
configuration and restart.

## Set up

Click the **Add integration** badge above, or go to **Settings → Devices & services → Add
integration** and search for **BinDay**. Choose your provider and sign in with the account you
use on its website. Each account is added once; you can add several.

Your credentials are stored only in your Home Assistant, like any other integration's, and are
sent only to your provider's own sign-in.

## Example: put the bins out

```yaml
automation:
  - alias: Bins go out tomorrow
    triggers:
      - trigger: time
        at: "20:00:00"
    conditions:
      - condition: state
        entity_id: binary_sensor.panda_collection_tomorrow
        state: "on"
    actions:
      - action: notify.notify
        data:
          message: >-
            Put out: {{ state_attr('binary_sensor.panda_collection_tomorrow', 'bins') | join(', ') }}
```

## Weight history

The provider tells the date and weight of every past lift, so BinDay writes them into Home
Assistant's statistics when it starts: the weight sensor of each bin has its whole history from the
first day, not only from when you installed it. A statistics graph shows it:

```yaml
type: statistics-graph
title: Bin weights
chart_type: line
period: day
stat_types:
  - max
entities:
  - sensor.panda_waste_weight
  - sensor.panda_recycling_weight
  - sensor.panda_compost_weight
days_to_show: 365
```

## Panda (Ireland)

my.panda.ie is a web app that signs you in with Microsoft Azure AD B2C (authorization code with
PKCE) and then reads your account from Panda's API. BinDay does the same with your email and
password, and only **reads**: every call to Panda's API is a GET of these endpoints under
`domestic/Account`:

- the account (balance and last invoice)
- `next-collections`
- `lifts` (collection history, with weights)
- `transactions`
- `calendar-url`

The only POST requests are the two that Microsoft's sign-in itself needs (sending your
credentials and exchanging the sign-in code for a session). The sign-in follows the flow
documented by [panda-waste-data-scraper](https://github.com/colfin22/panda-waste-data-scraper).

## If something is missing

Providers do not publish these APIs, so some answers are read by field name, tolerantly. If a
sensor stays *unknown* on your account, download the diagnostics (**Settings → Devices &
services → BinDay → ⋮ → Download diagnostics**) and attach them to an
[issue](https://github.com/cfpandrade/binday/issues). Names, addresses, account numbers, emails and
links are replaced by `**REDACTED**` in that file, but please have a look at it before you share
it.

## Adding a provider

Each provider lives in `custom_components/binday/providers/`:

1. Create a module or package with a subclass of `Provider` (`providers/base.py`): its `id`,
   `name`, `country`, `website`, the `fields` the setup form asks for (`email` or `username`, and
   `password`) and the `features` it gives (`weights`, `balance`, `invoices`).
2. Implement `validate()` (sign in once, raising `ProviderAuthError` on bad credentials) and
   `fetch(today)`, which returns a `BinDayData` (`models.py`) with the collections from `today` on
   and whatever else the provider gives. Only read: no changes to the customer's account.
3. Add it to `PROVIDERS` in `providers/__init__.py`, and to the table above.
4. Add tests in `tests/` for how its answers are read (see `tests/test_panda_parse.py`).

## License

MIT
