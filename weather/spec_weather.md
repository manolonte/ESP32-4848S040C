## Architecture
- python3, OO
- integrated in launcher
- app lives in its own directory (`weather/`) with `main.py` entrypoint

## Features
- Connect to a public weather forecast service, for instance openweathermap (api key provided in `.openweathermap_key`)
- show basic weather current parameters (show a symbol for the sunny/cloud/rainy status if possible) on the upper side
- show forecast information below for the next hours
- show a "next days" forecast column in the lower section (daily summary derived from forecast data)
- sun/weather symbols should be visually rounded where practical (sun rays placed on a circle)
- location can be selected in the app (preset cities: Madrid, Tomares, Granada, Chiclana de la Frontera); last selected location is remembered in `weather.cfg`
- location can also be configured manually in `weather.cfg` (e.g. `q=Madrid,ES` or `lat=...&lon=...`); defaults to Madrid
- app syncs NTP time (shared `hw.sync_ntp()`) so update/forecast times are correct
- show a real-time NTP-synced clock (HH:MM:SS) in the upper-right corner of the current-weather card (beside the temperature), updated every second
- weather info refreshes automatically every 5 minutes (and can also be refreshed manually)
