# Frohman Command: token-gatekeeper

Strip binary payloads, base64 blobs, ANSI noise, and repetitive logs out of agent output before your model reads it. This plugin connects Grok Build to the hosted Frohman Command token-gatekeeper service and adds one skill describing how to use it.

<!-- launch-status:start -->
> **Not launched yet.** The endpoint `https://api.frohmancommand.example/mcp` is a placeholder (`.example` is reserved). Do not set a key or try to connect until launch. The maintainer must replace it with the real hosted URL before listing this plugin.
<!-- launch-status:end -->

Frohman Command is an independent, paid, hosted third-party service by [Benjamin Frohman](https://github.com/BenFrohman). It is not affiliated with or endorsed by xAI. To process your data yourself for free, use the open-source [token-gatekeeper core](https://github.com/BenFrohman/token-gatekeeper) (MIT).

## What it does

| Tool | Purpose |
|---|---|
| `estimate_savings` | Preview byte, token, and cost savings without storing removed content |
| `filter_context` | Filter content and keep removed payloads as an encrypted, expiring blob |
| `get_blob` | Retrieve an unexpired blob from your workspace |
| `usage_report` | Show requests, savings, and remaining quota |
| `get_team_policy` | Read the active filter policy |
| `update_team_policy` | Change the shared filter policy of a Team workspace |

## Benchmark

Measured by the publisher on the filtering core with five sample agent outputs:

| Sample | Input bytes | Output bytes | Byte reduction | Estimated tokens saved |
|---|---:|---:|---:|---:|
| Build log (ANSI codes and repeats) | 9,988 | 771 | 92.28% | 3,699 |
| HTML report (embedded base64) | 24,173 | 221 | 99.09% | 10,492 |
| Minified JavaScript bundle | 13,791 | 233 | 98.31% | 3,390 |
| Telemetry CSV (500 rows) | 18,030 | 355 | 98.03% | 7,137 |
| Control: clean prose | 76 | 76 | 0.00% | 0 |
| **Total** | **66,058** | **1,656** | **97.49%** | **24,718** |

Token counts are estimates; exact counts depend on the model's tokenizer. Four of the five samples were chosen as noisy output, and the clean prose control was unchanged. Your savings depend on your data. Run `estimate_savings` on your own output to see.

## Pricing

| Plan | Price | Monthly requests | Max input per request | Seats | Removed content kept | Shared team policy |
|---|---:|---:|---:|---:|---|---|
| Solo | $15/month | 10,000 | 5 MB | 1 | 24 hours | No |
| Team | $49/month | 100,000 | 25 MB | 10 | 72 hours (up to 7 days) | Yes |

Both plans include a 14-day trial and use Stripe-hosted Checkout. These are monthly subscriptions; manage or cancel yours through the billing link on your account page. There is no permanent free tier. When a trial expires or a subscription is canceled, requests are refused until the subscription is active.

## Setup

1. After launch, start a trial and get your personal API key (starts with `tgc_live_`, or `tgc_test_` for test mode) from your Frohman Command account page.
2. Put the key in your secret manager as `TGC_API_KEY`, or enter it without echoing in a Bash shell:

```bash
read -rsp "Frohman Command API key: " TGC_API_KEY && echo && export TGC_API_KEY
```

3. Start Grok Build from the same shell and install the plugin:

```bash
grok plugin install BenFrohman/frohman-command-token-gatekeeper-plugin
```

Grok sends the key only to the MCP endpoint in [`.mcp.json`](.mcp.json), in the `Authorization: Bearer` header. The environment variable is the plugin's secret credential setting. Grok Build's interactive plugin setup fields support selection menus only, so this plugin does not add a setup form. No OAuth scopes are used: the key gives access to your own workspace and its plan's tools. Never paste the key into chat, commit it, or put it in a URL. Rotate it from your account page if it leaks.

The [skill](skills/frohman-command-token-gatekeeper/SKILL.md) explains tool usage. Example tool arguments are in [examples/tool_calls.json](examples/tool_calls.json).

## Privacy and network access

- The plugin itself runs no local code, installs no dependencies, and defines no hooks. It reads no environment variable other than `TGC_API_KEY`, which Grok expands for the request.
- **Network:** Grok calls only the HTTPS MCP endpoint configured in `.mcp.json`, when you use the plugin. Signup and billing open the service's web pages and Stripe in your browser.
- **Content:** Text you pass to `filter_context` and `estimate_savings` is sent to Frohman Command for processing. Don't send passwords, keys, or other data you aren't allowed to share; this filter is not a secret-redaction tool.
- **Storage:** The service stores account and usage records and encrypts them at rest, along with removed-content blobs, using AES-256-GCM. Removed content expires after your plan's retention period. Blobs are scoped to your workspace.
- **Credentials and payments:** API keys are stored as salted hashes. Stripe handles card payments; card numbers don't pass through Frohman Command.
- The plugin contains no telemetry of its own.

## Testing

Requires Python 3.9 or newer. No dependencies and no API key are needed.

```bash
git clone https://github.com/BenFrohman/frohman-command-token-gatekeeper-plugin
cd frohman-command-token-gatekeeper-plugin
python3 -m unittest discover -s tests -v
bash examples/dry_run.sh
```

Expected result: 21/21 tests pass, and the dry run prints `Plugin OK`. These tests check the plugin's configuration offline; they don't measure the hosted service or reproduce the benchmark.

## For the maintainer: going live

After the service is deployed, preview the change, then write it:

```bash
python3 scripts/plugin.py set-url https://HOST/mcp
python3 scripts/plugin.py set-url https://HOST/mcp --publish --confirm
python3 scripts/plugin.py check --launch
```

Replace `HOST` with the real domain. The command updates both `.mcp.json` and the status at the top of this README. It changes local files only. Until a real URL is set, `check --launch` fails, as intended.

## License

The files in this repository are [MIT licensed](LICENSE). The hosted service is a separate paid subscription. The core filtering engine remains available under the MIT license in [BenFrohman/token-gatekeeper](https://github.com/BenFrohman/token-gatekeeper).
