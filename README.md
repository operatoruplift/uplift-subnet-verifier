# Operator Uplift Proof Market

One model decides if your day counts. This market makes reviewers compete for that decision.

HackQuest: [2026 Bittensor Global Hackathon](https://www.hackquest.io/hackathons/2026-Bittensor-Global-Hackathon). Track 3, build with Bittensor subnets. Submission notes are in [SUBMISSION.md](SUBMISSION.md).

## The problem

Operator Uplift is a goal app. A person picks a commitment, sends a daily photo, and a reviewer checks that photo against the rules. The app has over 2,000 users. This repository does not include the app, and it does not remeasure that figure.

Until this hackathon the check depended on one hosted vision model. If that model is down, the day should not silently pass. If it is confidently wrong, nothing in a single API contract pushes the next answer to be better. The only record is whatever the vendor returns.

Funded challenges on the live site can start at 5 USDC. This project calls that sum a commitment deposit. Finish the challenge and the deposit is returned. Miss the commitment and it is not returned. Free challenges need no deposit. Public mainnet participation is not open. Guest progress does not move real money. Those rules are the product's, as listed on [operatoruplift.com](https://operatoruplift.com) on 8 December 2026.

## Why Bittensor

A proof review is a repeated commodity. Miners can compete to produce the verdict. Validators can score them when the app later confirms the day. That is a better fit than one vendor, because the check has to keep working when a host is down, and a bad answer has to cost the miner something.

Subnet 34 (Yugos) writes the rubric from the goal text. The photo is not sent there. Subnet 64 (Chutes) looks at the photo. Those are two different jobs. The local market then scores answers with a Brier score, zeros exact copies, penalizes a cluster that agrees and is wrong, and drops a validator who copies another validator's weights. The miner who is right gets rewarded. A confidently wrong report reduces a commitment deposit.

No latency, cost, or accuracy number is claimed. Those were not measured here. The live calls that were made are listed under Testnet and catalog reads.

## The architecture

```mermaid
flowchart TD
  rules[Goal rules] --> yugos[Subnet 34 Yugos writes the rubric]
  yugos --> rubric[Rubric]
  photo[Proof photo] --> chutes[Subnet 64 Chutes returns a verdict]
  rubric --> chutes
  chutes -->|usable| published[Published verdict and hashes]
  chutes -->|timeout or unusable| central[Central reviewer fails closed]
  central --> published
  rubric --> market[Validator market]
  miners[Competing miner answers] --> market
  confirm[Later confirmation from the app] --> market
  market --> weights[Scores, weights, and commitment deposits]
```

The photo path and the epoch board are separate on purpose. The board is a scripted epoch. It is not a judgment of the uploaded photo. Mock answers stay labeled mock. The scoring rules, and the attacks they resist, are in [docs/incentive.md](docs/incentive.md). Why these two subnets, and which ones were rejected, is in [docs/subnets.md](docs/subnets.md).

`response_sha256` is the sha256 of the raw response bytes. `verdict_sha256` is the sha256 of a canonical JSON object with sorted keys and no extra spaces. The fields are `confidence` (4 decimal places), `image_sha256`, `model`, `netuid` (null for the central reviewer), `outcome`, `reasoning`, `rubric_response_sha256`, and `subnet`.

## Demo flow

1. Install, run the tests, and start the console. No keys are required.
2. Use the sample image. It is a generated PNG, not a real proof photo.
3. Review. The path is `mock`. Subnet 64 is the answerer. Subnet 34 is in the attempts. Both hashes are on the page.
4. Simulate a timeout. The path is `fallback`. With no central key, the reviewer fails closed.
5. Run the epoch. The honest miner leads. The copier scores zero. The validator who copied weights is dropped. A confidently wrong miner loses the commitment deposit.
6. Toggle dark mode, then light mode.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
pytest
python -m uplift_verifier serve
```

Open http://127.0.0.1:8765. The page listens on localhost. Do not expose it while a key is set. Anyone who can open the page can spend that key.

One photo from the command line:

```bash
python -m uplift_verifier review \
  --photo examples/sample-proof.png \
  --goal "morning run" \
  --rule "the person is outside" \
  --mode mock
```

The scripted epoch, without the browser:

```bash
python -m uplift_verifier epoch
```

`demo/hackathon-demo.mp4` is the walkthrough. It runs 2 minutes 37 seconds. The hook is the first line. Rebuild it, with the console already running, by `python3 demo/make_video.py`.

## Impact

The distribution already exists. Operator Uplift has over 2,000 users, and free challenges are live. This reviewer does not replace the current one until a live photo set is readable beside it. The first place it shows up, if that trial holds, is inside the existing check, with the fallback kept on.

An optional membership is listed for when checkout is available. Circle is listed at $29.99 per month and is not open for purchase yet. No revenue figure is claimed.

The go-to-market note is [GTM.md](GTM.md).

## What's next

1. Put a Chutes key and a Yugos key in a private deployment and run a small set of real photos beside the current reviewer. That set is not chosen yet. No accuracy number exists.
2. If those verdicts are readable, turn the subnet path on for a few visual goals in the app. Free challenges first. The fallback stays on.
3. Feed later confirmations from the app into the same score this epoch uses. Miners do not confirm their own tasks.
4. Register a subnet on the public testnet when test TAO is available. This environment did not register one. See the testnet note below. No netuid is claimed.

## What existed before this hackathon

The Operator Uplift app, the live photo flow, the reviewer, and the verdict shape already existed. The main product repository is private. Judges should score only the work in this repository.

Built during the hackathon:

- the Chutes client (subnet 64) and the Yugos client (subnet 34)
- verdict hashes and raw response hashes
- the fail-closed central reviewer
- the validator market: Brier scores, copy detection, collusion penalty, weight-copy drop, commitment deposits, immunity, and review fees
- the console, in light and dark
- the tests, the docs, and the demo video

## Testnet and catalog reads

A public testnet subnet was not created. Official docs say the faucet is disabled, and this environment has no test TAO. `btcli subnet create` was not run. Inventing a netuid would be false.

What did run, on 8 December 2026, against `https://test.finney.opentensor.ai`:

- `system_chain` returned `Bittensor`
- `system_name` returned `Subtensor Node`
- `eth_chainId` returned `0x3b1` (945)
- `chain_getHeader` returned a block number, saved in [evidence/testnet-2026-12-08.json](evidence/testnet-2026-12-08.json)

The same file records a fresh read of the Chutes model list and the unauthenticated Yugos responses. Subnet 34 was still named Yugos. Subnet 64 was still named Chutes. BitMind image detection is another surface on subnet 34, so it is not a third subnet. The detect call requires a key. A health check is not a review, and it was not wired in as one.

`python -m uplift_verifier probe` reads the public Chutes model list and says whether keys are present. It does not print key values, and it does not send a photo.

## Keys

Copy `.env.example` to `.env`. Do not commit real keys.

- `CHUTES_API_KEY` from the Chutes console. Their docs describe keys with the prefix `cpk_`.
- `YUGOS_API_KEY` from the Yugos console. The quickstart uses model id `yugos`.
- Optional central reviewer settings, if the fallback should be a real vision endpoint. Otherwise the fallback fails closed.

`UPLIFT_MODE=auto` calls a subnet only when its key is set. `mock` never calls the network. `live` requires the keys.

## Tests

`pytest` covers the request shapes, the hashes, unusable output, timeouts, the string `"false"` not forcing a timeout, the pluggable reviewer, the console, and the market attacks: copies, sybils, an unconfirmed flood, immunity, a single confident miss, a commitment deposit that is removed only after repeated confident errors, a weight-copy drop, and a mismatched commit. The tests do not call the live APIs.

## License

MIT. See [LICENSE](LICENSE).
