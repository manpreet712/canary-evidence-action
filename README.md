# Canary Evidence

Could missing outcomes change your rollout decision? This GitHub Action checks one closed window of canary and control traffic. It reads a JSON plan and exact CSV counts, then reports the smallest and largest possible excess failure rates.

In the bundled example, every one of the 398 observed requests succeeded. Two candidate checkout outcomes are unknown. Those two requests put the possible excess between 0% and 1%. The limit is 0.5%, so the result is **HOLD**.

## Try the example

Save the following workflow in `.github/workflows/canary-example.yml` on your default branch, then run it from the Actions tab. It uses synthetic counts and requires no checkout, credentials or cluster. The example checks for the expected failure and reports success only if the action returns HOLD with exit 3.

```yaml
name: Try Canary Evidence
on: workflow_dispatch
permissions: {}
jobs:
  example:
    runs-on: ubuntu-24.04
    timeout-minutes: 3
    steps:
      - name: Assess the bundled example
        id: evidence
        continue-on-error: true
        uses: manpreet712/canary-evidence-action@98dd091979179af2de20422cf5c808e1b2f19321 # v1.0.0
        with:
          sample: 'true'
      - name: Confirm the expected HOLD
        env:
          OUTCOME: ${{ steps.evidence.outcome }}
          DECISION: ${{ steps.evidence.outputs.decision }}
          CODE: ${{ steps.evidence.outputs.exit-code }}
        run: |
          test "$OUTCOME" = failure
          test "$DECISION" = HOLD
          test "$CODE" = 3
```

Open the job summary for the interval, threshold and number of unresolved requests. The example uses `continue-on-error` to inspect an expected failure. Keep that setting out of a required check.

## Check your own window

Use a Linux runner with Bash and Python 3.10 or later available as `python3`. The evaluator uses the standard library and runs offline. A job may generate both files in its workspace before the action runs. If the files are in your repository, check them out first. For a repeatable workflow, pin the action to the full commit SHA of the release you reviewed.

```yaml
name: Review a closed window
on: workflow_dispatch
permissions:
  contents: read
jobs:
  review:
    runs-on: ubuntu-24.04
    timeout-minutes: 3
    steps:
      - uses: actions/checkout@d23441a48e516b6c34aea4fa41551a30e30af803 # v6.1.0
        with:
          persist-credentials: false
      - name: Check excess failures
        id: evidence
        uses: manpreet712/canary-evidence-action@98dd091979179af2de20422cf5c808e1b2f19321 # v1.0.0
        with:
          config: evidence/config.json
          counts: evidence/window.csv
```

Start with the [sample plan](https://github.com/manpreet712/canary-evidence-action/blob/main/examples/config.json) and [four CSV rows](https://github.com/manpreet712/canary-evidence-action/blob/main/examples/window.csv). In a copy, change only the last row.

| Assigned | Observed | Failed | Possible excess | Decision | Exit |
| ---: | ---: | ---: | --- | --- | ---: |
| 50 | 48 | 0 | 0 to 1/100 | HOLD | 3 |
| 50 | 49 | 0 | 0 to 1/200 | PROMOTE | 0 |
| 50 | 50 | 2 | 1/100 | STOP | 4 |
| 50 | 51 | 0 | No score | INVALID | 2 |

Only PROMOTE passes the step. It means every possible completion meets this one limit, including equality. HOLD means the unknown outcomes could change the answer. STOP means even the best case exceeds the limit. INVALID means the inputs cannot support a decision. Treat any unexpected failure or absent output as an incomplete check. Keep rollout approval, latency checks and sampling requirements separate. The action never changes traffic.

## Inputs

| Input | Default | Purpose |
| --- | --- | --- |
| `config` | Empty | Workspace-relative path to the JSON plan. Required with `counts`. |
| `counts` | Empty | Workspace-relative path to the CSV export. Required with `config`. |
| `sample` | `'false'` | Set to `'true'` to use the bundled example without either file. |
| `summary` | `'true'` | Set to `'false'` to omit the job summary. Step outputs remain available. |

Use files from the same closed window. Freeze assignment totals independently of the outcome log. Keep each request in exactly one arm and route. The JSON specifies `window`, route weights in `mix`, the allowed excess in `threshold` and positive integer assignment totals in `expected`. Express noninteger rates as quoted fractions or decimals.

The CSV header is `window,arm,route,assigned,observed,failed`. Supply one row per arm and route, including routes with zero observations. Each row must satisfy `0 ≤ failed ≤ observed ≤ assigned`. Exclude unknown outcomes from the observed count. Verify deduplication and window boundaries upstream. Avoid rounded rates or extrapolated totals. See the [full counts guide](https://github.com/manpreet712/canary-evidence-toolkit/blob/v0.2.0/examples/counts/README.md).

## Outputs

| Output | Meaning |
| --- | --- |
| `decision` | `PROMOTE`, `HOLD`, `STOP` or `INVALID` |
| `exit-code` | The evaluator's code as a string, including distinct codes for HOLD and STOP |
| `lower`, `upper` | Exact bounds on the route-weighted candidate failure rate minus the control rate |
| `threshold` | Allowed excess in the same rate units |
| `unresolved` | Number of unknown outcomes across both arms |
| `synthetic` | `true` when the built-in sample option was selected. This flag cannot establish where caller-supplied data came from. |

The four numerical evidence fields are empty for INVALID. GitHub also records the step outcome as success or failure. Keep sensitive data out of public workflows. The action reports aggregate values and fixed messages. The runner itself may display input paths.

## Security and privacy

Use a separate check job without deployment credentials. Keep sensitive evidence out of public repositories. The [security policy](https://github.com/manpreet712/canary-evidence-action/security/policy) explains the reporting boundaries and how to contact the maintainer privately.

## Source and support

This action bundles the exact count evaluator from [Canary Evidence Toolkit v0.2.0](https://github.com/manpreet712/canary-evidence-toolkit/tree/81a4fc5ec3125d139d52276ee8da4f429710d293). The toolkit also supports request-level replay and JUnit reports. Run `python3 -B -m unittest discover -v` from the action repository to check the integration locally.

[Report a problem](https://github.com/manpreet712/canary-evidence-action/issues) using only synthetic data. Mention the action version, expected decision and observed result. Leave out operational logs, private links and identifying details.

Apache-2.0 · Manpreet Singh Sachdeva, independent researcher. OpenAI Codex assisted with implementation, testing and documentation.
