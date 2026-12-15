# Submission

**Project:** Operator Uplift Proof Market

**Track:** 3, Build with Bittensor Subnets

**One line:** One model decides if your day counts. This market makes reviewers compete for that decision.

## Paste-ready description

Operator Uplift is a goal accountability app with 7,150 accounts. People pick a commitment, send a daily photo, and a reviewer checks it against the rules. Free challenges are live. Funded challenges can start at 5 USDC, which this project calls a commitment deposit. Finish and it is returned. Miss the commitment and it is not returned. Public mainnet participation is not open.

This hackathon repository is the new reviewer. Subnet 34 (Yugos) turns the goal text into a rubric and never receives the photo. Subnet 64 (Chutes) looks at the photo and returns pass or fail, a confidence, and a reason. The service stores the subnet, the netuid, a sha256 of the raw response, and a verdict hash. If the vision call times out or the body cannot be read, a central reviewer answers. With no central key, that answer fails closed, so a missed host does not become a pass.

On top of those two calls, a local validator market scores competing miners the way a subnet should. A Brier score rewards a calibrated probability. An exact copy scores zero, so a sybil clone does not multiply the reward. A cluster that agrees and is wrong takes a penalty. A new miner has no emission weight until three confirmed reviews. A confidently wrong report reduces a commitment deposit. A validator commits weights and is dropped for the epoch if the vector was copied onto miners they were not assigned. Review fees are split between the miners who did the task and the validators who scored it, so the loop does not depend on emissions alone.

The epoch in the demo is scripted, labeled as scripted, and is not a judgment of the uploaded photo. Mock subnet answers stay labeled mock. No accuracy, latency, or cost number is claimed. A public testnet subnet was not registered: the faucet is disabled, and this environment has no test TAO. No netuid is claimed. The chain read from 8 December 2026 is in `evidence/testnet-2026-12-08.json`.

## Why this track

Track 3 asks for a product that uses subnet commodities in the core loop. The rubric and the vision verdict are those commodities, and they are different jobs. Track 1 asks for a live testnet netuid. That registration was not possible here, so the subnet design ships as tested local runtime instead of a pretended netuid. The design is written so a later registration uses the same rules.

A third subnet was not added. BitMind image detection is a surface of subnet 34, the same subnet as Yugos, and the detect call requires a key. A public health check is not a review.

## Demo

`demo/hackathon-demo.mp4` is about two to three minutes. The first line is the hook. The console shows the mock review, the hashes, the fail-closed fallback, the epoch (honest miner leads, copier scores zero, copied validator is dropped), and light and dark.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
pytest
python -m uplift_verifier serve
```

Open http://127.0.0.1:8765. `python -m uplift_verifier epoch` prints the same board.

## Go to market

Distribution is the app people already open. The subnet path ships first on a small set of real photos, beside the current reviewer, then on a few visual goals in free challenges, with the fallback kept on. Circle is listed at $29.99 per month and is not open for purchase yet. No revenue figure is claimed. The longer note is `GTM.md`.

## What existed before

The app, the photo flow, and the original reviewer existed. This repository is the hackathon work: both subnet clients, the hashes, the fallback, the market, the console, the tests, and the video. The product repository stays private.

## Team

Matt Sim, solo founder. App: https://operatoruplift.com. X: https://x.com/OperatorUplift.

## Links for the form

- Repository: this repo, MIT, private until the team chooses otherwise
- Video: `demo/hackathon-demo.mp4`
- Track: 3
- Testnet netuid: none. Do not enter a placeholder.
