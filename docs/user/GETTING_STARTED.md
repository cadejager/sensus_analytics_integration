# Getting Started

This guide covers installation and first setup for the Sensus Analytics Integration.

## Prerequisites

- Home Assistant 2026.10.0 or newer
- HACS installed
- A Sensus Analytics username and password that work on your Sensus site's own login page (logins that go through a city billing website, known as single sign-on, are not supported yet)
- Your Sensus Analytics account number and meter number

## Installation

### Via HACS

Requires HACS 2.0.5 or newer.

The quickest way is the **Open your Home Assistant instance** button in the [README](../../README.md#step-1-install-the-integration). To add the repository by hand:

1. Open **HACS** in Home Assistant.
2. Open the **⋮** menu in the top right and choose **Custom repositories**.
3. Enter `https://github.com/zestysoft/sensus_analytics_integration`, set the type to **Integration**, and click **Add**.
4. Search HACS for **Sensus Analytics Integration** and open it.
5. Click **Download**.
6. Restart Home Assistant.

### Manual Installation

1. Download the latest release from GitHub.
2. Copy `custom_components/sensus_analytics/` into your Home Assistant `custom_components/` directory.
3. Restart Home Assistant.

## Initial Setup

1. Go to **Settings** -> **Devices & Services**.
2. Click **+ Add Integration**.
3. Search for **Sensus Analytics**.
4. Enter your Sensus Analytics URL, credentials, account number, meter number, and utility (water, electric, or gas). Water meters then ask for a display unit, and every meter for optional pricing.
5. Repeat for each meter you want to track.

The integration validates the credentials and checks that the account has that meter for the selected utility. If authentication fails, check the base URL, username, and password; if the meter isn't found, check the meter number and utility.

## Created Entities

Each entry creates one meter device with sensors for:

- Daily usage (the previous day)
- Native usage unit
- Meter address, ID, latitude, and longitude
- Last read timestamp
- Monthly usage (the current calendar month so far)
- Monthly cost and daily fee (meters with prices only); water's monthly cost follows your billing day
- Last-hour usage and timestamp from the previous day, temperature, and rainfall for water meters

## Options

Use **Configure** on the integration entry to update:

- Display unit (`CCF` or `gal`, water only)
- Billing day (water)
- Tiered price settings and service fee (water, optional)
- Time-of-day prices and service fee (electric, optional)
- Price and service fee (gas, optional)
- Polling interval

Use **Reconfigure** to update the Sensus Analytics URL, credentials, account number, or meter number. Display unit and pricing are changed through **Configure**.

## When Data Shows Up

Sensus Analytics publishes readings a few hours to a day late, so don't expect them in real time. See [When Does Data Show Up?](../../README.md#when-does-data-show-up) for details.

## Troubleshooting

Enable debug logging when investigating setup or update problems:

```yaml
logger:
  default: warning
  logs:
    custom_components.sensus_analytics: debug
```

To download diagnostics, go to **Settings** -> **Devices & Services** -> **Sensus Analytics**, open the **⋮** menu on the integration entry, and choose **Download diagnostics**. Credentials, account number, meter number, address, and meter location are redacted.
