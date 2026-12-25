# telemetry

_daily totals of opt-in usage reports from dactyl windows_

a cloudflare worker for `telemetry.dactyl.fly`. it takes one report a day from each window whose user said yes, adds it to totals, and drops the report.

## what it does

- `POST /v2`: checks the report, then adds 1 to a total for each field
  - one table: day, name, value, count. fields of one report are not kept together
  - a day keeps the first 50 versions it sees of dactyl and of the window app, and counts later ones as `other`
  - a report with any unknown field or value is refused whole
- no install id, no address, no user agent and no logs are stored
  - the caller's address is only the key of a rate limit, 10 requests a minute
- weekly and monthly use: the window says when a report is its first of the week or month

## a report

```json
{
  "v": 2, "dactyl": "0.1.0-beta.1", "app": "0.1.21", "os": "linux", "arch": "x64",
  "counts": { "sessions": "2-5", "panes": "6-20", "agents": "1", "machines": "0" },
  "features": ["glass"], "first": ["week"]
}
```

- counts are ranges: `0`, `1`, `2-5`, `6-20`, `21+`
- built in `clients/linux/shared/dactyl-usage.js`, sent by `dactyl-telemetry.js` beside it

## set it up

1. `wrangler d1 create dactyl-telemetry`, and put the id into `wrangler.toml`
2. `wrangler d1 execute dactyl-telemetry --remote --file schema.sql`
3. `wrangler deploy`
4. put the url into `clients/linux/mods/dactyl-telemetry/endpoint.json`

## read it

```sh
wrangler d1 execute dactyl-telemetry --remote --command "SELECT day, n FROM totals WHERE name = 'reports' ORDER BY day"
```

## tests

- `node services/telemetry/test.mjs`
