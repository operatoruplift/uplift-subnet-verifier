# The photo that proves a goal now gets a scored verdict.

Subnet 34 writes the rubric. Subnet 64 looks at the photo. A validator gives that answer weight, and it gives none to a rubber stamp or a replay.

Operator Uplift, track 3 of the Bittensor Global Hackathon. HackQuest: https://www.hackquest.io/hackathons/2026-Bittensor-Global-Hackathon

The pitch, the demo flow, and the go-to-market note a judge can lift are in [SUBMISSION.md](SUBMISSION.md).

## The problem

Operator Uplift is a goal accountability app. A person chooses a commitment and sends a daily photo as proof. A reviewer says pass or fail, and it says why.

On a funded challenge, that person sets aside a commitment deposit. A passing proof is how they get rewarded. This service does not hold the deposit.

Until this build, one hosted model was the whole decision. It can be down. It can change. It can start passing photos that should fail. The reason a person would later ask about is a chat window, not a hash.

## Why Bittensor

A proof verdict is a commodity miners can compete to produce. A validator can check the shape of the work without trusting one lab.

Subnet 34, Yugos, is the rubric. It receives the goal and the rules. It does not receive the photo, because a router should not see the proof image.

Subnet 64, Chutes, is the vision step. The public model list shows image input, and the client refuses to send the photo if the chosen model is not on that list as a vision model.

The validator then does the part a single API call does not. The miner must echo the image hash. It must fail a blank control frame. A copied reason does not inherit someone else's weight. A rubber stamp scores zero. The weights are quantized to the u16 total a Bittensor validator would submit, 65535. This build computes them and does not set them on chain. No miner gets rewarded from this page.

On 8 December 2026 this environment opened `wss://test.finney.opentensor.ai:443`. The node reported chain Bittensor at block 8617593. No wallet was used. No subnet was registered. No weights were set. See `evidence/testnet-read-2026-12-08.json`.

Track 1 asks for a live testnet netuid. That netuid was not created, so this entry is track 3. The rubber stamp and the replay are local traps. They are not a third subnet, and they cannot become the published verdict.

There is no measured accuracy, latency, or cost number. None is claimed. Provider prices are not repeated here as results.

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

A clean answer in the tests scores 0.9625. The full gates, the point split, and the worked example are in [docs/incentive.md](docs/incentive.md). Which subnets were considered and not used is in [docs/subnets.md](docs/subnets.md).

Yugos failing does not by itself switch to the central reviewer. The service keeps a local copy of the rules and still asks Chutes. Only the vision step, or a vision answer that fails the bar, takes the fallback.

The central reviewer is any object with a `review` method. `OpenAICompatibleReviewer` calls a chat endpoint you configure. `FailClosedReviewer` is the default. It returns fail and says that no central reviewer is configured. It does not pretend it saw the photo, and it receives no miner weight.

### Hashes

`response_sha256` is the sha256 of the raw response bytes that produced the answer.

`verdict_sha256` is the sha256 of a canonical JSON object. The keys are sorted and there are no extra spaces. The fields are:

- `confidence`, a 4 decimal string such as `0.7500`
- `image_sha256`
- `model`
- `netuid` (null for the central reviewer)
- `outcome`
- `reasoning`
- `rubric_response_sha256` (empty when subnet 34 returned no body)
- `subnet`

When the vision body cannot be read, that body is still hashed on the failed attempt. The published verdict then carries the fallback body's hash.

### Modes

`UPLIFT_MODE=auto` calls a subnet only when its key is set. Otherwise that step uses a mock client.

`mock` never calls the network. `live` requires the keys.

Mock bodies use the chat completion shape these APIs document. The path is `mock`, so a mock answer is not labeled as a live miner. The mock client fails closed and says it did not see the photo. The validator still scores that labeled answer, which is why the demo can show a weight without pretending a miner looked at pixels.

The sample answer (`--fixture`, or the checkbox on the page) is a fixed payload. It is not a miner round, and the page says it is not a judgment of the uploaded photo.

Photos are capped at 4 MB locally. That cap was not measured from either subnet.

## Demo flow

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
pytest
python -m uplift_verifier serve
```

Open http://127.0.0.1:8765

1. Click `use the sample image`, then `review`.
2. Read the banner. On a mock run it says no miner saw the photo.
3. Chutes, netuid 64, should hold u16 `65535`. The rubber stamp failed the blank control. The replay committed to a different image. Both hold `0`.
4. Use the theme control. The same round is in the dark theme.
5. Check `simulate a subnet timeout` and review again. The path is `fallback`. With no central key the photo does not pass, and no miner gets the weight.

One photo from the command line:

```bash
python -m uplift_verifier review \
  --photo examples/sample-proof.png \
  --goal "morning run" \
  --rule "the person is outside" \
  --mode mock
```

`--force-timeout` skips the vision call and shows the fallback. `--fixture` prints the sample answer.

`python -m uplift_verifier probe` reads the public Chutes model list and says whether keys are present. It does not print key values, and it does not send a photo.

The page listens on localhost. Do not expose it while a key is set. Anyone who can open the page can spend that key.

## Impact

The team describes Operator Uplift as having over 2,000 users. This repository does not remeasure that, and those users have not been run through this verifier.

The public site, checked 8 December 2026, offers free seven-day challenges with no deposit. An optional membership is listed for when checkout is available. A circle plan is listed at $29.99 per month and is marked not available to purchase yet. The site says public mainnet is not open yet.

The channel is the app people already open. This check is what would sit in front of the commitment deposit. It is not wired into the app in this repository.

## What's next

1. A private trial: real photos, both keys, the current reviewer kept beside this one. No accuracy number exists until that set is read by a person.
2. If the verdicts are readable, turn the subnet path on for a few visual goals. The fallback stays on.
3. A validator hotkey that sets weights on chain comes after those verdicts, not before.
4. The commitment deposit stays in the product. This service returns the scored verdict.

## What existed before vs built during the hackathon

Operator Uplift (https://operatoruplift.com) already had the app, the photo flow, and a reviewer. The main product repo is private and is not included here.

This repository was created for the hackathon. The work in it is new:

- the Chutes client (subnet 64) and the Yugos client (subnet 34)
- the validator, the blank control, and the anti-gaming gates
- u16 weights that sum to 65535, computed locally and not set on chain
- the verdict hash and the raw response hash
- the pluggable central fallback, which fails closed by default
- the light and dark proof check, the command line, and the tests
- a read-only testnet head at block 8617593, with no registration

## What ran live, and what is mocked

On 6 December 2026 this environment had no Chutes key and no Yugos key, so no photo was sent.

What was called that day:

- `GET https://llm.chutes.ai/v1/models` returned 200. The body listed 29 models, 18 of them with `image` in `input_modalities`. `Qwen/Qwen3.5-27B-TEE` listed `text` and `image`, plus `json_mode`.
- `POST https://llm.chutes.ai/v1/chat/completions` without a key returned 401.
- `POST https://api.yugos.ai/v1/chat/completions` without a key returned 401.
- `GET https://api.yugos.ai/v1/models` without a key returned 401.

Those results are in `evidence/`. One probe is not an uptime measurement.

On 8 December 2026 the testnet read above succeeded. It did not send a photo and it did not register a subnet.

With keys in the environment, `auto` mode sends live requests. Without keys, the same code path returns the mock bodies and labels the path `mock`.

## Keys

- `CHUTES_API_KEY` from the Chutes console. Their docs describe keys with the prefix `cpk_`. https://chutes.ai/docs/guides/starter-guide
- `YUGOS_API_KEY` from the Yugos console. The quickstart uses model id `yugos` and says to add credit before live routing. https://www.yugos.ai/docs
- optional `CENTRAL_REVIEWER_API_KEY`, base URL, and model, if the fallback should be a real vision endpoint. Otherwise the fallback fails closed.

Copy `.env.example` to `.env`. Do not commit real keys.

## Demo video

`demo/hackathon-demo.mp4` is the walkthrough. It runs 2 minutes 22 seconds, with a voiceover. The hook is on screen in the first 10 seconds. The page portion uses mock subnet responses and says so. Rebuild it, with the demo server already running, by `python3 demo/make_video.py`.

## Tests

`pytest` covers the request shapes, the hashes, the validator gates, the u16 weights, unusable output, timeouts, the pluggable reviewer, the blank control, and the proof check page. The tests do not call the live APIs.

## License

MIT. See `LICENSE`.
