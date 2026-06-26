# frost-downloader

A Python package and CLI for retrieving meteorological data from the [Frost API](https://frost.met.no/swagger.json).

## Setup

Create a `.env` file with your Frost client ID:

```env
FROST_CLIENT_ID=your-frost-client-id
FROST_BASE_URL=https://frost.met.no
FROST_DEFAULT_FORMAT=jsonld
```

Install the package locally:

```bash
python -m pip install -e .
```

You can also run it without installing by setting `PYTHONPATH=src` and using
`python -m frost_downloader`.

## Current scope

- Discover sources, elements, and available time series
- Export results as JSON and CSV
- Support retries and query validation
- Download from multiple stations at once and combine the result set
- Build one combined CSV from station/element groups, such as wind from one
  station and humidity from another nearby station

## Discovery commands

The CLI should make it easy to find out what each station can actually provide.
This is separate from listing all Frost elements, because not every station has
every measurement.

List all measurements available from one or more stations:

```bash
frost measurements --station SN12345 --station SN67890
```

Expected output:

```text
SN12345
  wind_speed
  wind_from_direction
  max(wind_speed PT1H)

SN67890
  relative_humidity
  air_temperature
  dew_point_temperature
```

The command should use Frost's available time series data so it can show the
measurements that are valid for each requested station. It also supports filters
and alternate output formats:

```bash
frost measurements --station SN12345 --query wind
frost measurements --station SN12345 --valid-on 2024-01-01
frost measurements --station SN12345 --referencetime 2024-01-01/2024-01-31
frost measurements --station SN12345 --timeresolutions PT1H
frost measurements --station SN12345 --format csv --out measurements.csv
```

## Multi-station CSV workflow

The tool should support requests where each station can provide different
elements. For example, a local weather picture may need wind observations from
one station and humidity observations from another.

Example command:

```bash
frost observations \
  --station SN12345:wind_speed,wind_from_direction \
  --station SN67890:relative_humidity \
  --referencetime 2024-01-01/2024-01-31 \
  --out combined.csv
```

The combined CSV should use one tidy row per observation, with columns such as:

- `source_id`
- `reference_time`
- `element_id`
- `value`
- `unit`
- `quality_code`

This preserves which station each value came from while keeping all requested
observations in a single file.

Use `--dry-run` to inspect the Frost request URLs before downloading:

```bash
frost observations \
  --station SN12345:wind_speed \
  --referencetime 2024-01-01/2024-01-31 \
  --timeresolutions PT1H \
  --dry-run
```
