# Configuration examples

These optional examples use five addresses in Amsterdam, Netherlands. They are illustrative only; charging station presence and availability at these addresses have not been verified. Replace all station IDs and helper IDs consistently with your own. Check Developer tools → States for actual entity IDs. The examples are separate from the integration.

## Example stations

| Address | Example entity ID |
| --- | --- |
| Lutmastraat 101, Amsterdam | `sensor.lutmastraat_101_availability` |
| Henrick de Keijserplein 5, Amsterdam | `sensor.henrick_de_keijserplein_5_availability` |
| Willem Passtoorsstraat 139, Amsterdam | `sensor.willem_passtoorsstraat_139_availability` |
| Van Helt Stocadestraat 35, Amsterdam | `sensor.van_helt_stocadestraat_35_availability` |
| Ferdinand Bolstraat 333, Amsterdam | `sensor.ferdinand_bolstraat_333_availability` |

## Notifications

1. Create the five toggle helpers from [notification_helpers.yaml](notification_helpers.yaml) using Settings → Devices & services → Helpers, or merge the mapping under `input_boolean:` in configuration.yaml. Match the entity IDs in the example.
2. Create a script in the UI with the YAML from [notification_toggle_script.yaml](notification_toggle_script.yaml). Set its entity ID to `script.charging_station_notification_toggle`.
3. Create an automation using [notification_automation.yaml](notification_automation.yaml). Replace `notify.mobile_app_your_phone` with your own notification action. Test the notification action first.

The script arms an alert only while a station is occupied and permits cancellation at any time. The automation sends an alert on transition to Available and clears the helper after a successful notification action. A recovery from unknown/unavailable to Available also qualifies if armed.

## Dashboard

Install [Mushroom](https://github.com/piitaya/lovelace-mushroom). Copy [charging_display.jinja](charging_display.jinja) into `/config/custom_templates/` and run `homeassistant.reload_custom_templates` in Developer tools → Actions. Set up notifications as above. Paste [dashboard_section.yaml](dashboard_section.yaml) into the YAML editor for a dashboard section. Replace the hub refresh entity IDs with your own if necessary. Green indicates availability, red occupied, accent color armed, gray unknown. Tap the icon to toggle an alert; tap the card for details. Relative time refers to the source timestamp, not necessarily the time at which occupancy changed.

## Mobile dashboard

Create a hub using a GPS device tracker. Install Auto Entities and Mushroom, then paste [nearby_dashboard.yaml](nearby_dashboard.yaml) into a manual dashboard card. The list automatically includes current mobile search results, sorted by straight-line distance. The integration controls the radius and maximum number of results. To limit a card to one mobile hub, add an Auto Entities `device:` filter matching that hub's device name. Use fixed-station notification helpers only for persistent fixed-station entities.

## Map

Install [Auto Entities](https://github.com/thomasloven/lovelace-auto-entities) and paste [map_card.yaml](map_card.yaml) into a manual dashboard card. The card finds fixed and mobile station sensors that expose coordinates. Enable colored marker pictures in the hub options to use local green, red and gray artwork where the map supports entity pictures. Otherwise the card uses the native plug icon. Stations without exposed coordinates are not plotted. Existing Card Mod configurations can continue to be used with marker pictures disabled. No personal coordinates or home zone are included.

## Tariffs

Enable tariff enrichment in the hub options. Paste [tariff_card.yaml](tariff_card.yaml) into a manual card and change the illustrative entity ID. Prices are published energy components, not guaranteed final charging prices. A simple session estimate is only shown when the data is current and the tariff can be calculated without assumptions about time or parking fees.

## CarPlay

The Home Assistant Companion app supports switches, input booleans, buttons and scripts in CarPlay. Regular sensors are not a supported CarPlay control domain. Use the optional guarded switches in [carplay_templates.yaml](carplay_templates.yaml) to arm/cancel alerts, or add the helpers directly (direct helper controls do not enforce the occupied-only guard). The switch state represents the notification setting, not occupancy. The icon is derived from station status and alert state, but CarPlay may render its own icon; color and secondary text are not guaranteed.

Merge the list in `carplay_templates.yaml` under your existing `template:` configuration, or save it in a directory included via `template: !include_dir_merge_list templates/`. Reload template entities. Create the script from [refresh_script.yaml](refresh_script.yaml) with entity ID `script.charging_stations_refresh` or use the integration's refresh button directly.

On your iPhone, open Home Assistant → Settings → Companion app → CarPlay → Quick access and add the notification switches and refresh script. For spoken availability, use Assist if available, exposing only the relevant station entities and testing the prompt before driving. See the [Companion documentation](https://companion.home-assistant.io/docs/carplay/).

These configurations are illustrative and should be tested in your installation before use.
