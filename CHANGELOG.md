# Changelog

## [3.0.0](https://github.com/cadejager/sensus_analytics_integration/compare/v2.0.0...v3.0.0) (2026-12-31)


### ⚠ BREAKING CHANGES

* the Meter Odometer sensor is removed because only the dashboard widgets provided it
* Home Assistant 2026.10.0 or newer is now required.

### Features

* add a billing day for water price tiers and monthly cost ([ffe8113](https://github.com/cadejager/sensus_analytics_integration/commit/ffe81130e0f39f2084160fbd1c1dfa514603e035))
* add a billing day for water price tiers and monthly cost ([7f1569c](https://github.com/cadejager/sensus_analytics_integration/commit/7f1569c7e0502cb229d53827ad19341aefc6e3af))
* add electric time-of-day pricing and hourly cost statistics ([340f0d2](https://github.com/cadejager/sensus_analytics_integration/commit/340f0d2e194f77ec8a79620bbc8e362d552ea37a))
* add electric time-of-day pricing and hourly cost statistics ([9133a62](https://github.com/cadejager/sensus_analytics_integration/commit/9133a62f9239b6d351ef97a86542569a7e60a09a))
* add import_history action to backfill older hourly water usage ([#111](https://github.com/cadejager/sensus_analytics_integration/issues/111)) ([20b6e0f](https://github.com/cadejager/sensus_analytics_integration/commit/20b6e0f0407b686aa9ba7cd61dd9085684d55be5))
* import hourly water usage into Energy statistics at the hour it was used ([#107](https://github.com/cadejager/sensus_analytics_integration/issues/107)) ([08fdabd](https://github.com/cadejager/sensus_analytics_integration/commit/08fdabd074102a5fd9121ad2052c0bcc4cf5ecf5))
* import today's usage and accept precise prices ([8460b99](https://github.com/cadejager/sensus_analytics_integration/commit/8460b9967dceeded173c1cd3320b035a90742b92))
* import today's usage and accept precise prices ([435545b](https://github.com/cadejager/sensus_analytics_integration/commit/435545bccf335c0623c8f77ed2363b9237e1a806))
* price each past hour from dated tariffs, and add gas cost ([a3729d5](https://github.com/cadejager/sensus_analytics_integration/commit/a3729d57c3b8065448cbb982325daeb658ca2cae))
* price each past hour from dated tariffs, and add gas cost ([62fb02f](https://github.com/cadejager/sensus_analytics_integration/commit/62fb02f48d78a83688a9407a994389e1fbae30c9))
* read usage history and add electric and gas meters ([5d84794](https://github.com/cadejager/sensus_analytics_integration/commit/5d84794228f94814e57028cce509042c8dd50962))
* require Home Assistant 2026.10 ([#135](https://github.com/cadejager/sensus_analytics_integration/issues/135)) ([f2cc886](https://github.com/cadejager/sensus_analytics_integration/commit/f2cc886a15878674edc8b8a9c6b808736376b523))
* **sensor:** name month sensors monthly, add temperature to all meters ([40b9d5a](https://github.com/cadejager/sensus_analytics_integration/commit/40b9d5aaa2ef2f25abb83b457a73169207ca9170))
* **sensor:** name month sensors monthly, add temperature to all meters ([63f01e6](https://github.com/cadejager/sensus_analytics_integration/commit/63f01e637e05c21b387ba5d358d8b4812a372ca4))
* sync with integration blueprint ([#82](https://github.com/cadejager/sensus_analytics_integration/issues/82)) ([19c6bd7](https://github.com/cadejager/sensus_analytics_integration/commit/19c6bd72b1e8bc586db0bee71cb6be5d09b3b02a))
* update config flow for HA 2025.12+ ([a188ce0](https://github.com/cadejager/sensus_analytics_integration/commit/a188ce04cb0e0b8755e970bcddedb0cbd86b008a))
* update config flow for HA 2025.12+ ([3663bbc](https://github.com/cadejager/sensus_analytics_integration/commit/3663bbc7fe1e879fba0559701f7f2edde7746002))


### Bug Fixes

* add device_class and state_class to billing cost sensors for ene… ([a7c8b76](https://github.com/cadejager/sensus_analytics_integration/commit/a7c8b763168769ba5342d70db6f95663ddba721d))
* add device_class and state_class to billing cost sensors for energy dashboard ([3cd5ee3](https://github.com/cadejager/sensus_analytics_integration/commit/3cd5ee347180527016288226ce7e163ee26d3963))
* address lint issues (unused arg, unnecessary pass) ([31a2cb9](https://github.com/cadejager/sensus_analytics_integration/commit/31a2cb9db41ab1626c736d6a1ffce2b600674e8b))
* keep polling through Sensus outages and tidy config entry lifecycle ([#104](https://github.com/cadejager/sensus_analytics_integration/issues/104)) ([d95a75c](https://github.com/cadejager/sensus_analytics_integration/commit/d95a75cf3f13b1630792b43b98b90c00a65f6a88))
* price tiers in the display unit and handle Sensus no-data responses ([#100](https://github.com/cadejager/sensus_analytics_integration/issues/100)) ([48f8594](https://github.com/cadejager/sensus_analytics_integration/commit/48f8594270df88a645015dc304d089e994f22987))
* remove HA and aiohttp from manifest requirements ([c86ae24](https://github.com/cadejager/sensus_analytics_integration/commit/c86ae24436e20677e0533ead9243a964e9b1d150))
* remove homeassistant and aiohttp from manifest requirements ([fd8ead1](https://github.com/cadejager/sensus_analytics_integration/commit/fd8ead185c4ab02bcbbb8128db01e8b290f86c61))
* report a failed Sensus login as bad credentials ([#114](https://github.com/cadejager/sensus_analytics_integration/issues/114)) ([e9817bd](https://github.com/cadejager/sensus_analytics_integration/commit/e9817bd3d722409ca8d878990faf167bafca6be3)), refs [#113](https://github.com/cadejager/sensus_analytics_integration/issues/113)
* update to HA 2026.3.4 and fix dependabot CI failures ([59b607f](https://github.com/cadejager/sensus_analytics_integration/commit/59b607f669da9b989b6123910523fc89d3ee4233))
* update to HA 2026.3.4 and fix dependabot CI failures ([dadd6f3](https://github.com/cadejager/sensus_analytics_integration/commit/dadd6f342f9e79c4707e2d94ad60c81c8a7dd8af))

## [2.0.0](https://github.com/zestysoft/sensus_analytics_integration/compare/v1.10.1...v2.0.0) (2026-10-22)


### ⚠ BREAKING CHANGES

* Home Assistant 2026.10.0 or newer is now required.

### Features

* require Home Assistant 2026.10 ([#135](https://github.com/zestysoft/sensus_analytics_integration/issues/135)) ([f2cc886](https://github.com/zestysoft/sensus_analytics_integration/commit/f2cc886a15878674edc8b8a9c6b808736376b523))

## [1.10.1](https://github.com/zestysoft/sensus_analytics_integration/compare/v1.10.0...v1.10.1) (2026-09-23)


### Bug Fixes

* report a failed Sensus login as bad credentials ([#114](https://github.com/zestysoft/sensus_analytics_integration/issues/114)) ([e9817bd](https://github.com/zestysoft/sensus_analytics_integration/commit/e9817bd3d722409ca8d878990faf167bafca6be3)), closes [#113](https://github.com/zestysoft/sensus_analytics_integration/issues/113)

## [1.10.0](https://github.com/zestysoft/sensus_analytics_integration/compare/v1.9.0...v1.10.0) (2026-09-23)


### Features

* add import_history action to backfill older hourly water usage ([#111](https://github.com/zestysoft/sensus_analytics_integration/issues/111)) ([20b6e0f](https://github.com/zestysoft/sensus_analytics_integration/commit/20b6e0f0407b686aa9ba7cd61dd9085684d55be5))

## [1.9.0](https://github.com/zestysoft/sensus_analytics_integration/compare/v1.8.2...v1.9.0) (2026-09-23)


### Features

* import hourly water usage into Energy statistics at the hour it was used ([#107](https://github.com/zestysoft/sensus_analytics_integration/issues/107)) ([08fdabd](https://github.com/zestysoft/sensus_analytics_integration/commit/08fdabd074102a5fd9121ad2052c0bcc4cf5ecf5))

## [1.8.2](https://github.com/zestysoft/sensus_analytics_integration/compare/v1.8.1...v1.8.2) (2026-09-23)


### Bug Fixes

* keep polling through Sensus outages and tidy config entry lifecycle ([#104](https://github.com/zestysoft/sensus_analytics_integration/issues/104)) ([d95a75c](https://github.com/zestysoft/sensus_analytics_integration/commit/d95a75cf3f13b1630792b43b98b90c00a65f6a88))

## [1.8.1](https://github.com/zestysoft/sensus_analytics_integration/compare/v1.8.0...v1.8.1) (2026-09-23)


### Bug Fixes

* price tiers in the display unit and handle Sensus no-data responses ([#100](https://github.com/zestysoft/sensus_analytics_integration/issues/100)) ([48f8594](https://github.com/zestysoft/sensus_analytics_integration/commit/48f8594270df88a645015dc304d089e994f22987))

## [1.8.0](https://github.com/zestysoft/sensus_analytics_integration/compare/v1.7.5...v1.8.0) (2026-09-23)

### Features

- sync with integration blueprint ([#82](https://github.com/zestysoft/sensus_analytics_integration/issues/82)) ([19c6bd7](https://github.com/zestysoft/sensus_analytics_integration/commit/19c6bd72b1e8bc586db0bee71cb6be5d09b3b02a))
