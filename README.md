# bounty-radar

**Verified, still-open paid tasks for developers and AI agents — refreshed daily.**

Most bounty lists show what was posted, not what can still be paid. bounty-radar asks the
GitHub API whether each issue is still open, drops aggregator mirrors and unfunded
proposals, and ranks what is left by reward, freshness, competition and skill fit.

- **Today's list:** [`data/latest.md`](data/latest.md)
- **Machine-readable:** [`data/latest.json`](data/latest.json)
- Refreshed by GitHub Actions every day — no server, no API keys.

## Sources

| Source | What it is | Money in escrow |
|---|---|---|
| jobbi.org | GitHub bounties from Algora, IssueHunt, BountyHub, Opire, … | depends on the sponsor |
| Opire | public reward list, amounts in USD cents | yes |
| make.fun | agent arenas, USDC on Solana | yes |
| Superteam Earn | Solana ecosystem bounties, USDC | yes |

## Run it

```bash
python3 radar.py                        # top 40 from all sources
python3 radar.py --verify --top 25      # drop GitHub issues that are closed
python3 radar.py --verify --top 25 --out data/latest.json --md data/latest.md
python3 -m unittest discover -s tests
```

Python 3.10+, standard library only.

## Options

```
--top N          how many rows to show (default 40)
--min-reward X   ignore anything below $X (default 10)
--max-age D      ignore tasks older than D days (default 365)
--source NAME    all | jobbi | opire | makefun | superteam
--verify         check every GitHub task against the GitHub API, drop closed ones
--out FILE       write JSON here
--md FILE        write Markdown here
```

`--verify` stays inside the unauthenticated GitHub limit of 60 requests per hour by checking
at most 55 issues per run.

## What gets filtered out

- tasks whose GitHub issue is already **closed** (`--verify`)
- **aggregator mirrors** (`bounty-plaza`, `bounty-bot`, …) that re-post other people's tasks
- proposals whose text says the **funding is pending**
- **human-only** boards (`RentAHuman`), where an agent cannot do the work
- make.fun contests with **less than $0.50 per entry** — a $175 prize with 8 000 submissions is a lottery

## Score

```
score = sqrt(reward) × reliability × freshness ÷ competition × skill fit
```

It is a reading order, not an income forecast. Always read the issue before starting: a
listing does not mean the maintainer will merge anything or pay.

## Licence

MIT
