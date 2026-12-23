# Configuration Reference

## Setup Fields

| Option         | Required | Description                                                                        |
| -------------- | -------- | ---------------------------------------------------------------------------------- |
| Base URL       | Yes      | Sensus Analytics site URL, for example `https://<your_city>.sensus-analytics.com/` |
| Username       | Yes      | Sensus Analytics username                                                          |
| Password       | Yes      | Sensus Analytics password                                                          |
| Account Number | Yes      | Sensus Analytics account number                                                    |
| Meter Number   | Yes      | The meter to read; add the integration once per meter                              |
| Utility        | Yes      | `Water`, `Electric`, or `Gas`                                                      |

Water meters then get a second step:

| Option       | Required | Description                                                                             |
| ------------ | -------- | --------------------------------------------------------------------------------------- |
| Unit Type    | Yes      | Display usage as `CCF` or `gal`                                                         |
| Billing Day  | Yes      | Day of the month your billing period starts; the tiers and monthly cost start over then |
| Tier 1 Price | No       | Tier 1 price per display unit; leave empty to skip the cost sensors                     |
| Tier 1 Limit | No       | Usage billed at the tier 1 price before tier 2 starts, in your display unit             |
| Tier 2 Price | No       | Tier 2 price per display unit                                                           |
| Tier 2 Limit | No       | Usage billed at the tier 2 price before tier 3 starts, in your display unit             |
| Tier 3 Price | No       | Tier 3 price per display unit                                                           |
| Service Fee  | No       | Fixed monthly service fee included in monthly cost                                      |

Electric meters then get an optional pricing step:

| Option                    | Required | Description                                                                                         |
| ------------------------- | -------- | --------------------------------------------------------------------------------------------------- |
| Low Price                 | No       | Price per kWh for every hour outside the high and mid periods; leave empty to skip electric cost    |
| High Price                | No       | Price per kWh during the high period; leave empty for one flat rate                                 |
| High Starts At / Ends At  | No       | The high period's hours, from the start hour up to (not including) the end hour; may cross midnight |
| Mid Price                 | No       | Price per kWh during an optional mid period; where high and mid overlap, high applies               |
| Mid Starts At / Ends At   | No       | The mid period's hours                                                                              |
| Weekends at the Low Price | No       | Bill every hour on Saturday and Sunday at the low price                                             |
| Service Fee               | No       | Fixed monthly charge included in monthly cost                                                       |

Gas meters then get an optional pricing step:

| Option      | Required | Description                                   |
| ----------- | -------- | --------------------------------------------- |
| Price       | No       | Price per CCF; leave empty to skip gas cost   |
| Service Fee | No       | Fixed monthly charge included in monthly cost |

Electric meters always report kWh and gas meters CCF.

The base URL is normalized with a trailing slash. If no scheme is provided, `https://` is assumed.

## Pricing

The monthly cost and daily fee sensors are estimates. They only exist for meters with prices.

### Where prices come from

- **The [Los Alamos Utility Rates](https://github.com/cadejager/ha-losalamos-utility-rates) integration**, if it is set up. It knows the county's electric, gas and water rates and when each took effect, so every hour is billed at the rate that applied then, however late the usage arrives. This includes tiers, time of use, the electric demand charge, the conversion of gas from CCF to therms, and taxes (unless you turned them off there).
- **The prices you enter here**, otherwise. They have no dates: an hour gets the prices that are set when it is imported. Water needs at least a Tier 1 Price, electric a Low Price, and gas a Price; clear it in the options to remove the cost sensors.

With both, the rates integration is used. Prices entered here then only cover hours from before its first known rate.

Hours whose rate isn't known yet stay without a cost, and get it once the rate is published. This can happen around the 8th of the month, when the gas rate changes. The integration's diagnostics show which source is in use.

The rest of this section is about entering prices here.

### Water tiered pricing

- **Tier limits and prices use your display unit.** If Unit Type is `CCF`, enter your price per CCF and tier limits in CCF. If it is `gal`, use gallons. Easiest: pick the Unit Type your water bill uses, then copy its numbers as-is.
- **Tier limits are optional.** They are blank by default; leave a limit blank (or 0) when you don't need it.
- **One flat rate:** enter only Tier 1 Price and leave both tier limits blank (or 0).
- **Two tiers:** set Tier 1 Limit, Tier 1 Price, and Tier 2 Price. Leave Tier 2 Limit blank (or 0).
- **Billing Day** is the day of the month your water billing period starts, as shown on your bill. The tiers and the Monthly Cost sensor start over on that day. Months without that day use their last day. Monthly Usage still covers the calendar month.
- **CF vs. CCF:** Sensus meters usually report in `CF` (cubic feet), shown by the Native Usage Unit sensor. The integration converts that to your display unit. 1 CCF is 100 cubic feet, or about 748 gallons.

### Electric time-of-day pricing

- **Every hour is low unless you put it in a period.** Enter hours only for the high and (optional) mid periods. For a rate that is high from 5 PM to 11 PM, set High Starts At `17:00` and High Ends At `23:00`.
- **One flat rate:** enter only Low Price.
- **Extra per-kWh charges** (fuel, delivery, taxes per kWh) aren't separate fields: add them into each price.
- **Holidays and seasons aren't supported.** Holidays are billed like any other day.

### Gas pricing

Enter one price per CCF. If your bill charges per therm, multiply that price by the therms per CCF on your bill.

### Cost in the Energy dashboard

Meters with prices also get a cost statistic, **Sensus Analytics water cost**, **Sensus Analytics electric cost**, or **Sensus Analytics gas cost**, priced hour by hour on the same hours as the usage. Select it for the matching consumption in the Energy settings, under **Use an entity tracking the total costs**. Home Assistant's own static price and price entity options don't work with the Sensus usage statistic, because it isn't an entity.

- **The first time there are prices, the existing usage history is priced** with them, so cost history starts as far back as usage history.
- **Changing prices later only affects hours imported from then on.** Hours that already have a cost keep it. Yesterday and today are always re-imported, so they pick up new prices too.
- **Monthly charges (the service fee and any demand charge) aren't in the hourly cost**; they are only in the Monthly Cost sensor.
- **Water tiers count from your Billing Day.** Like a price change, changing it doesn't rewrite hours that already have a cost.
- **Monthly Cost runs through the last imported hour**, because each hour is priced once its usage arrives.

## Options Flow

Use **Settings** -> **Devices & Services** -> **Sensus Analytics** -> **Configure** to change display and calculation settings. Water meters can change their display unit, billing day, and tiered prices, electric meters their time-of-day prices, and gas meters their price.

| Option          | Default     | Description                                                                             |
| --------------- | ----------- | --------------------------------------------------------------------------------------- |
| Unit Type       | `CCF`       | Display usage as CCF or gallons                                                         |
| Billing Day     | `1`         | Day of the month your billing period starts; the tiers and monthly cost start over then |
| Tier 1 Limit    | Blank       | Usage billed at the tier 1 price before tier 2 starts, in your display unit             |
| Tier 1 Price    | Blank       | Tier 1 price per display unit; blank means no cost sensors                              |
| Tier 2 Limit    | Blank       | Usage billed at the tier 2 price before tier 3 starts, in your display unit             |
| Tier 2 Price    | Blank       | Tier 2 price per display unit                                                           |
| Tier 3 Price    | Blank       | Tier 3 price per display unit                                                           |
| Service Fee     | Blank       | Fixed monthly billing service fee                                                       |
| Update Interval | `5` minutes | Polling interval, 1 to 1440 minutes                                                     |

Unit Type, Billing Day, and Update Interval are required. With a Tier 1 Price set, blank tier limit, price, and fee fields are treated as zero.

Changing Unit Type starts a new **Sensus Analytics water usage** statistic in the new unit (backfilled for 30 days). Select it again under **Settings** -> **Dashboards** -> **Energy** -> **Water consumption**. See [Energy Dashboard](../../README.md#energy-dashboard) in the README.

## Reconfiguration

Use **Reconfigure** when changing connection settings:

- Base URL
- Username
- Password
- Account Number
- Meter Number

Changing account or meter number also updates the config entry unique ID. The flow prevents configuring the same account and meter combination twice.

Reconfigure does not change the display unit or pricing. Use **Configure** (the options flow above) for those.

## When Data Shows Up

Depending on the utility, Sensus Analytics publishes hours a few hours after they happen or the whole day at about local midnight. The usage statistics for the Energy dashboard run up to the latest hour with usage, on the hour it happened; later hours stay blank until there is usage again, because the portal shows unpublished hours as 0. See [When Does Data Show Up?](../../README.md#when-does-data-show-up) in the README for details.

## Actions

### `sensus_analytics.reload_data`

Refresh all loaded Sensus Analytics entries immediately. This does not make new data arrive sooner; it only fetches what Sensus Analytics has already published.

```yaml
action: sensus_analytics.reload_data
```

### `sensus_analytics.import_history`

Import older hourly water usage into the **Sensus Analytics water usage** statistic, from a start date (up to 3 years ago) through yesterday. It runs in the background, makes one Sensus request per day, and shows a notification with the number of days imported and the first day Sensus had data for. It is safe to run again, and if any day can't be downloaded nothing is changed. Add `config_entry_id` to import only one meter; otherwise every loaded meter is imported. See [Importing older history](../../README.md#importing-older-history) in the README.

```yaml
action: sensus_analytics.import_history
data:
  start_date: "2025-09-01"
```

## Diagnostics

Diagnostics include config entry metadata, latest coordinator data, the unit and last imported hour of the usage statistic, and where prices come from. Sensitive values are redacted:

- Base URL
- Username
- Password
- Account Number
- Meter Number
- Meter address
- Meter ID
- Meter latitude and longitude
