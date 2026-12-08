# Operator Uplift proof check

Track 3, Build with Bittensor Subnets.

**The photo that proves a goal now gets a scored verdict, and a rubber stamp gets no weight.**

HackQuest: https://www.hackquest.io/hackathons/2026-Bittensor-Global-Hackathon

App: https://operatoruplift.com

X: https://x.com/OperatorUplift

Team: Matt Sim, solo. License: MIT. This repository is private. Visibility was not changed for the submission.

## The problem

Operator Uplift is a goal accountability app. A person chooses a commitment and sends a daily photo as proof. An AI reviewer checks that photo against the rules and returns pass or fail, with a reason.

On a funded challenge, the person sets aside a commitment deposit. Finishing is how they get rewarded. This service does not hold that deposit, and it does not move it.

Until this hackathon build, the check sat on one hosted model. One vendor can be down, can change, or can start passing every photo. The verdict people would rely on was a black box.

## Why Bittensor

A proof verdict is a repeated commodity. Miners can compete to produce it. A validator can reject an answer without trusting the lab that served the model.

Two subnets already sell the two different jobs:

- Subnet 34, Yugos, reads the goal and writes the rubric. The photo is not sent there.
- Subnet 64, Chutes, looks at the photo and returns the verdict.

The validator in this repo then assigns weight. The answer must commit to the image hash, fail a blank control, and not be a copy or a rubber stamp. Weights use the chain's u16 total, 65535. They are computed locally. They are not set on chain, so no miner gets rewarded from this demo.

On 8 December 2026 this environment read Bittensor testnet at `wss://test.finney.opentensor.ai:443`. The node named the chain Bittensor and reported block 8617593. No wallet was created. No subnet was registered. No weights were set. The record is `evidence/testnet-read-2026-12-08.json`.

Track 1 requires a live testnet netuid. This entry stays on track 3 because that netuid was not created. The two subnet calls are the product. The rubber stamp and the replay are local traps, not a third subnet.

## Architecture

```mermaid
flowchart TD
  person[Person sends a photo and the goal rules]
  sn34[Subnet 34 Yugos writes a rubric. The photo is not sent.]
  sn64[Subnet 64 Chutes returns a verdict bound to the image hash]
  control[That miner must also fail a blank control]
  traps[Rubber stamp and replay are local traps, not subnets]
  val[Validator assigns u16 weights that sum to 65535]
  ok{Does the subnet miner clear 0.45?}
  publish[Publish the verdict, the subnet, and both hashes]
  fall[Central reviewer, or fail closed]
  person --> sn34 --> sn64 --> control --> val
  traps --> val
  val --> ok
  ok -->|yes| publish
  ok -->|no| fall
```

The score is specified in `docs/incentive.md`. A clean answer in the tests scores 0.9625. A missing hash, a passed control, a rubber stamp, or a replay scores 0.

## Demo flow

1. `python -m uplift_verifier serve`, then open http://127.0.0.1:8765
2. Use the sample image. It is a generated picture, not a real proof photo.
3. Review. With no API keys the path is `mock`. The page says no miner saw the photo.
4. Chutes, netuid 64, holds u16 weight 65535. The rubber stamp and the replay hold 0.
5. The rubric line names Yugos, netuid 34. The response hash and the verdict hash are both on the page.
6. Switch the theme. The same round is readable in dark.
7. Simulate a subnet timeout. The path becomes `fallback`. With no central key the reviewer fails closed, and no miner gets the weight.

`demo/hackathon-demo.mp4` is that walkthrough. Keys are not required for the mock path. Do not film a `.env` file.

## Impact

The team describes Operator Uplift as having over 2,000 users. This repository does not remeasure that figure, and it does not claim those people have used this verifier.

What is on the public site, checked 8 December 2026:

- Free seven-day challenges are offered. A free challenge needs no deposit.
- An optional membership is listed for when checkout is available.
- A circle plan is listed at $29.99 per month and is marked not available to purchase yet.
- The site says public mainnet is not open yet.

Distribution is the habit the app already has: a person opens it and sends the photo. This verifier is the new check in front of that step. It is not a new consumer destination, and it is not wired into the app yet.

No accuracy, latency, or cost figure is claimed. The only live network results in this repo are the 6 December catalog and unauthenticated responses in `evidence/`, plus the 8 December testnet read above.

## What's next

1. Put keys in a private deployment and run a small set of real photos through this service, with the current reviewer kept beside it.
2. If those verdicts are readable, turn the subnet path on for a few visual goals inside the app. The fallback stays on.
3. Only after that, a validator hotkey can set weights on chain. That is not this build.
4. The commitment deposit stays in the app. This service returns the scored verdict. It does not custody the deposit.

## What existed before this hackathon

The Operator Uplift app, the live photo flow, and the existing reviewer. The main product repository is private and is not in this tree.

Built here, for the hackathon: the Chutes client, the Yugos client, the validator and the anti-gaming gates, the u16 weights, the hashes, the fail-closed fallback, the light and dark proof check, the tests, and the testnet read.

## Run it

Python 3.11 or newer.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
pytest
python -m uplift_verifier serve
```

No keys are required for the tests or the mock demo. Keep the page on localhost if a key is set, because anyone who can open it can spend that key.
