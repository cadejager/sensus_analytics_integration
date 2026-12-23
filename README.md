# Sensus Analytics Integration

[![GitHub Release][releases-shield]][releases]
[![GitHub Activity][commits-shield]][commits]
[![License][license-shield]](LICENSE)
[![hacs][hacsbadge]][hacs]
![Project Maintenance][maintenance-shield]

A custom Home Assistant integration that monitors water, electric, and gas usage from Sensus Analytics.

## Features

- Water, electric, and gas meters (add the integration once per meter)
- Today's usage and this month's (billing) usage
- Native and configurable usage units (water: CCF or gallons; electric: kWh; gas: CCF)
- Meter address, ID, latitude, and longitude
- Last read timestamp (the latest hour, or day, with recorded usage)
- Optional estimated monthly cost and daily fee: tiered pricing for water, time-of-day pricing for electric, one price for gas
- Prices can come from the [Los Alamos Utility Rates](https://github.com/cadejager/ha-losalamos-utility-rates) integration, with each hour billed at the rate that applied then
- Hour-by-hour cost in the Energy dashboard for meters with prices
- Last-hour usage and timestamp from the previous day, plus rainfall and temperature for water meters
- Hourly usage in the Energy dashboard, recorded on the correct day and at the correct hour
- UI setup, reconfiguration, reauthentication, and options flow
- Manual `sensus_analytics.reload_data` action
- `sensus_analytics.import_history` action to import older hourly history into the Energy dashboard

**This integration sets up the following platform.**

| Platform | Description                                                                  |
| -------- | ---------------------------------------------------------------------------- |
| `sensor` | Usage, meter details, optional billing estimates, and hourly comparison data |

## Quick Start

### Step 1: Install the Integration

This integration requires [HACS](https://hacs.xyz/) to be installed.

[![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=zestysoft&repository=sensus_analytics_integration&category=integration)

Then:

1. Click **Download** to install the integration.
2. Restart Home Assistant.

<details>
<summary><strong>Manual Installation</strong></summary>

1. Download the `custom_components/sensus_analytics/` folder from this repository.
2. Copy it to your Home Assistant `custom_components/` directory.
3. Restart Home Assistant.

</details>

### Step 2: Add and Configure the Integration

[![Open your Home Assistant instance and start setting up a new integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=sensus_analytics)

The setup flow asks for:

| Name           | Required | Description                                                                             |
| -------------- | -------- | --------------------------------------------------------------------------------------- |
| Base URL       | Yes      | Your Sensus Analytics site URL, for example `https://<your_city>.sensus-analytics.com/` |
| Username       | Yes      | Your Sensus Analytics username                                                          |
| Password       | Yes      | Your Sensus Analytics password                                                          |
| Account Number | Yes      | Your Sensus Analytics account number                                                    |
| Meter Number   | Yes      | The meter to read                                                                       |
| Utility        | Yes      | `Water`, `Electric`, or `Gas`                                                           |

For a water meter, a second step asks for:

| Name         | Required | Description                                                                             |
| ------------ | -------- | --------------------------------------------------------------------------------------- |
| Unit Type    | Yes      | Display usage as `CCF` or `gal`                                                         |
| Billing Day  | Yes      | Day of the month your billing period starts; the tiers and monthly cost start over then |
| Tier 1 Price | No       | Tier 1 price per display unit (per CCF or per gallon); leave empty for no cost sensors  |
| Tier 1 Limit | No       | Usage billed at the tier 1 price before tier 2 starts, in your display unit             |
| Tier 2 Price | No       | Tier 2 price per display unit                                                           |
| Tier 2 Limit | No       | Usage billed at the tier 2 price before tier 3 starts, in your display unit             |
| Tier 3 Price | No       | Tier 3 price per display unit                                                           |
| Service Fee  | No       | Fixed monthly service fee for billing estimates                                         |

Electric meters get an optional time-of-day pricing step, and gas meters an optional price per CCF.
To track several meters, add the integration once for each.

> [!IMPORTANT]
> You need a username and password that work directly on your Sensus Analytics site's own login page. Some cities, such as Houston, have you sign in through the city's water billing website instead, which then passes you on to Sensus (single sign-on). Those logins are not supported yet. To check yours, open your Base URL in a browser: if it sends you to a different website to sign in, your account uses single sign-on.

### Pricing

**In Los Alamos County**, set up the [Los Alamos Utility Rates](https://github.com/cadejager/ha-losalamos-utility-rates) integration and leave the prices here empty. This integration then uses the county's rates, with their dates, for every meter. See [Where prices come from](docs/user/CONFIGURATION.md#where-prices-come-from).

Everywhere else, enter your prices. The monthly cost and daily fee sensors are estimates based on them. They are optional and only exist for water meters with a Tier 1 Price, electric meters with a Low Price and gas meters with a Price; clear the price in the options to remove them. Electric prices can have up to three periods (high, mid and low) and bill weekends at the low price. See the [configuration reference](docs/user/CONFIGURATION.md#electric-time-of-day-pricing) for details.

- **Tier limits and prices use your display unit.** If Unit Type is `CCF`, enter your price per CCF and tier limits in CCF. If it is `gal`, use gallons. Easiest: pick the Unit Type your water bill uses, then copy its numbers as-is.
- **Tier limits are optional.** They are blank by default; leave a limit blank (or 0) when you don't need it.
- **One flat rate:** enter only Tier 1 Price and leave both tier limits blank (or 0).
- **Two tiers:** set Tier 1 Limit, Tier 1 Price, and Tier 2 Price. Leave Tier 2 Limit blank (or 0).
- **Billing Day:** pick the day of the month your water billing period starts. The tiers and the monthly cost start over on that day.
- **CF vs. CCF:** Sensus meters usually report in `CF` (cubic feet), shown by the Native Usage Unit sensor. The integration converts that to your display unit. 1 CCF is 100 cubic feet, or about 748 gallons.

### Step 3: Adjust Options

After setup, use **Settings** -> **Devices & Services** -> **Sensus Analytics** -> **Configure** to update:

- Display unit and billing day (water)
- Pricing and service fee
- Update interval

Use **Reconfigure** to update the URL, credentials, account number, or meter number.

## Sensor Entities

Water meters use the `sensor.sensus_analytics_` prefix; electric and gas meters use `sensor.sensus_analytics_electric_` and `sensor.sensus_analytics_gas_`. Monthly cost and daily fee need prices; rainfall is water-only. Entries created before these sensors were renamed keep their `billing_usage` and `billing_cost` entity IDs.

- `sensor.sensus_analytics_daily_usage`
- `sensor.sensus_analytics_native_usage_unit`
- `sensor.sensus_analytics_meter_address`
- `sensor.sensus_analytics_last_read`
- `sensor.sensus_analytics_meter_longitude`
- `sensor.sensus_analytics_meter_id`
- `sensor.sensus_analytics_meter_latitude`
- `sensor.sensus_analytics_monthly_usage`
- `sensor.sensus_analytics_monthly_cost`
- `sensor.sensus_analytics_daily_fee`
- `sensor.sensus_analytics_last_hour_usage`
- `sensor.sensus_analytics_last_hour_rainfall`
- `sensor.sensus_analytics_last_hour_temperature`
- `sensor.sensus_analytics_last_hour_timestamp`

## Energy Dashboard

The integration imports Sensus hourly usage into Home Assistant's long-term statistics as **Sensus Analytics water usage**, **Sensus Analytics electric usage**, or **Sensus Analytics gas usage**. Each hour's usage is recorded on the **same day and at the same hour it was actually used**, not when Home Assistant received it. For example, water used at 7 AM on Monday shows up in the Energy dashboard **at 7 AM on Monday**, not on Tuesday. It doesn't show up right away: it appears once Sensus publishes it, a few hours to a day later. See [When Does Data Show Up?](#when-does-data-show-up)

To use it (or to switch over after updating from an older version):

1. Go to **Settings** -> **Dashboards** -> **Energy**.
2. Add **Sensus Analytics water usage** under **Water consumption**, **Sensus Analytics electric usage** under **Electricity grid** consumption, and **Sensus Analytics gas usage** under **Gas consumption**.
3. Don't add the **Daily Usage**, **Monthly Usage**, or **Last Hour Usage** sensors, and remove them if they are listed. They show the same usage in other ways, so it would be counted several times.
4. For meters with prices, choose **Use an entity tracking the total costs** and select **Sensus Analytics water cost**, **Sensus Analytics electric cost**, or **Sensus Analytics gas cost**. Home Assistant's static price option doesn't apply to these statistics. See [Cost in the Energy dashboard](docs/user/CONFIGURATION.md#cost-in-the-energy-dashboard).

Good to know:

- **It backfills 30 days.** The first import also fills in the 30 days before yesterday, so the Energy dashboard has history right away. If Home Assistant is offline for a few days, the missing days are filled in when it comes back. To go further back, see [Importing older history](#importing-older-history).
- **The statistic uses your display unit.** Changing Unit Type starts a new statistic (backfilled the same way), so pick **Sensus Analytics water usage** again in the Energy settings afterwards.
- **With more than one meter of the same utility**, each statistic's name ends with its meter number.
- **The Last Hour sensors stay.** They still show the same clock hour from the previous day and remain useful for automations.

### Importing older history

The automatic import only goes back 30 days. To add older history:

1. Go to **Developer Tools** -> **Actions** and pick **Sensus Analytics: Import history**.
2. Choose a **Start date** (up to 3 years ago) and select **Perform action**.

Good to know:

- **It runs in the background.** Home Assistant shows a notification when it finishes, with how many days were imported.
- **It makes one request per day**, so a year of history takes several minutes.
- **Sensus may not keep hourly data that far back.** The import starts from the first day that has data and the notification tells you which day that was.
- **It's safe to run again.** Days already imported are replaced, not added twice, and Energy dashboard totals stay correct. If any day can't be downloaded, nothing is changed; try again later.

## When Does Data Show Up?

Data from Sensus Analytics is not real time, so it is normal for the sensors to lag behind your actual usage.

- **How soon depends on your utility.** Some portals publish hours during the day, a few hours behind. Others release the whole previous day at about local midnight. Small corrections can follow later.
- **The Energy dashboard shows usage up to the latest hour with usage.** The portal reports hours it has no reading for yet as 0, the same as hours without usage. The integration leaves those blank until a later hour has usage, which proves the zeros before it were real. A meter you don't use for days stays at its last use, then the gap is filled with zeros.
- **Usage always lands on the hour it happened,** however late it is published, and corrections to yesterday or today replace the earlier numbers.
- **Sensors record data when it arrives.** Home Assistant can't backdate sensor history, so use the Energy dashboard or a Statistics graph card with the [Sensus Analytics usage statistics](#energy-dashboard) to look at past hours.
- **Daily Usage and Daily Fee describe the previous day; Monthly Usage covers the current calendar month so far.** Monthly Cost runs through the last hour in the Energy dashboard; for water it starts on your Billing Day.
- **The Last Hour sensors show the same clock hour from the previous day.**
- **Reloading won't make data arrive sooner.** The `sensus_analytics.reload_data` action only fetches what Sensus Analytics has already published.

## Actions

### `sensus_analytics.reload_data`

Manually refresh data for all loaded Sensus Analytics entries.

```yaml
action: sensus_analytics.reload_data
```

### `sensus_analytics.import_history`

Import hourly water usage from a start date through yesterday into the **Sensus Analytics water usage** statistic. Runs in the background and shows a notification when done. Add `config_entry_id` to import only one meter. See [Importing older history](#importing-older-history).

```yaml
action: sensus_analytics.import_history
data:
  start_date: "2025-09-01"
```

## Development

This repository follows the current `jpawlowski/hacs.integration_blueprint` structure for development tooling.

Useful commands:

```bash
script/setup/bootstrap
script/lint-check
script/type-check
script/test
script/hassfest
script/check
```

## Support

If you like the integration, how about buying me a coffee?

[![Buy me a coffee!](https://www.buymeacoffee.com/assets/img/custom_images/black_img.png)](https://www.buymeacoffee.com/zestysoft)

## License

[Apache 2.0](LICENSE)

[commits-shield]: https://img.shields.io/github/commit-activity/y/zestysoft/sensus_analytics_integration.svg?style=for-the-badge
[commits]: https://github.com/zestysoft/sensus_analytics_integration/commits/main
[hacs]: https://github.com/hacs/integration
[hacsbadge]: https://img.shields.io/badge/HACS-Custom-orange.svg?style=for-the-badge
[license-shield]: https://img.shields.io/github/license/zestysoft/sensus_analytics_integration.svg?style=for-the-badge
[maintenance-shield]: https://img.shields.io/badge/maintainer-%40zestysoft-blue.svg?style=for-the-badge
[releases-shield]: https://img.shields.io/github/release/zestysoft/sensus_analytics_integration.svg?style=for-the-badge
[releases]: https://github.com/zestysoft/sensus_analytics_integration/releases
