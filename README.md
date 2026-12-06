# uplift subnet verifier

a small mit licensed service for the bittensor global hackathon, track 3, build with bittensor subnets.

someone sends a photo and the rules for a goal. the service asks subnet 34 (yugos) to turn those rules into a rubric, then asks subnet 64 (chutes) to look at the photo and return a verdict. if chutes times out or the body cannot be read as a verdict, a pluggable centralized reviewer answers instead.

the verdict object has an outcome (`pass` or `fail`), a confidence from 0 to 1, reasoning, the subnet and netuid that answered, a sha256 of that raw response, and a verdict hash.

hackquest page: https://www.hackquest.io/hackathons/2026-Bittensor-Global-Hackathon

the hackquest page lists the hackathon as 27 november 2026 to 12 january 2027. the brief for this prototype asked for a working checkpoint during 13 to 22 december 2026.

## what existed before vs built during the hackathon

operator uplift (https://operatoruplift.com) is a goal accountability app. a person sends a daily photo as proof. a reviewer checks the photo against the goal rules and returns a verdict with reasoning. the team describes the app as having over 2,000 users. this repository does not include that app, and it does not remeasure that figure. the main product repo is private.

this repository was created for the hackathon. the work in it is new:

- the chutes client (subnet 64) that sends the photo
- the yugos client (subnet 34) that writes the rubric and does not receive the photo
- the verdict hash and the raw response hash
- the pluggable central fallback
- the local demo page and the command line
- the tests and these docs

## architecture

```
photo + goal rules
        |
        v
subnet 34 yugos          text only. returns a rubric.
        |                if this call fails, a local copy of the rules is used.
        v
subnet 64 chutes         photo + rubric. returns pass or fail.
        |
        | timeout, http error, or unusable body
        v
central reviewer         pluggable. not a subnet.
        |                default reviewer fails closed.
        v
verdict object
```

yugos and chutes are different jobs. yugos decides what the photo must show. chutes looks at the photo. a failure from yugos does not by itself switch to the central reviewer. only the vision step does.

the central reviewer is a python object with a `review` method. `OpenAICompatibleReviewer` calls any chat endpoint you configure. `FailClosedReviewer` is the default when no central key is set. it returns `fail` and says that no central reviewer is configured. it does not pretend it saw the photo.

### hashes

`response_sha256` is the sha256 of the raw response bytes that produced the answer.

`verdict_sha256` is the sha256 of a canonical json object. the keys are sorted and there are no extra spaces. the fields are:

- `confidence`, a 4 decimal string such as `0.7500`
- `image_sha256`
- `model`
- `netuid` (null for the central reviewer)
- `outcome`
- `reasoning`
- `rubric_response_sha256` (empty when subnet 34 returned no body)
- `subnet`

the two hashes are separate. the raw body can be hashed again later. the verdict hash covers the decision that was published, the photo, and the rubric response.

when the vision body is unusable, that body is still hashed on the failed attempt. the published verdict then carries the fallback body's hash as `answered_by.response_sha256`.

### modes

`UPLIFT_MODE=auto` calls a subnet only when its key is set. otherwise that step uses a mock client.

`mock` never calls the network. `live` requires the keys.

mock bodies use the chat completion shape documented for these apis: `choices[0].message.content` holds a json object. the result path is `mock`, so a mock answer is not labeled as a live miner.

the sample answer (`--fixture`, or the checkbox on the demo) is a fixed payload. the page says it is not a judgment of the uploaded photo.

this service caps photos at 4 mb. that cap is local. it is not a limit measured from either subnet.

## setup

python 3.11 or newer.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
pytest
```

no keys are required for the tests or the mock demo. do not put real keys in the repo.

## demo

```bash
python -m uplift_verifier serve
```

open http://127.0.0.1:8765

the page listens on localhost. do not expose it while a key is set. anyone who can open the page can spend that key.

click `use the sample image`, then `review`. the sample is a generated png, not a real proof photo. for a meaningful live check, use your own photo after the keys are set.

one photo from the command line:

```bash
python -m uplift_verifier review \
  --photo examples/sample-proof.png \
  --goal "morning run" \
  --rule "the person is outside" \
  --mode mock
```

`--force-timeout` skips the vision call and shows the fallback. `--fixture` prints the sample answer.

`python -m uplift_verifier probe` reads the public chutes model list and says whether keys are present. it does not print key values, and it does not send a photo.

## what runs live, and what is mocked

on 6 december 2026 this environment had no chutes key and no yugos key, so no photo was sent to either api.

what was called:

- `GET https://llm.chutes.ai/v1/models` returned 200. the body listed 29 models, 18 of them with `image` in `input_modalities`. `Qwen/Qwen3.5-27B-TEE` listed `text` and `image`, plus `json_mode`.
- `POST https://llm.chutes.ai/v1/chat/completions` without a key returned 401 and `{"error":"Missing or invalid auth header"}`.
- `POST https://api.yugos.ai/v1/chat/completions` without a key returned 401.
- `GET https://api.yugos.ai/v1/models` without a key returned 401.

those results are saved in `evidence/`. one probe is not an uptime measurement.

with keys in the environment, `auto` mode sends live requests. without keys, the same code path returns the mock bodies and labels the path `mock`.

## keys still needed

- `CHUTES_API_KEY` from the chutes console. their docs describe keys with the prefix `cpk_`. https://chutes.ai/docs/guides/starter-guide
- `YUGOS_API_KEY` from the yugos console. the quickstart uses model id `yugos` and says to add credit before paid requests. https://www.yugos.ai/docs
- optional `CENTRAL_REVIEWER_API_KEY`, base url, and model, if the fallback should be a real vision endpoint. otherwise the fallback fails closed.

a secondary profile of yugos mentions a model id `yugos/free`. this client defaults to `yugos` because that is the id in the official quickstart. set `YUGOS_MODEL` to try another id. that free id was not called from here.

## why these subnets

the short version is in this file. the evidence and the subnets that were not used are in `docs/subnets.md`.

subnet 64, chutes, is the vision step because the public model list shows image input and the docs show an openai style `image_url` part. a key is required to complete a chat call.

subnet 34, yugos, is the rubric step because its product is choosing how a request should be answered. it receives the goal text only. that is a different job from looking at the photo.

## how to record the demo video

1. start in this repo. create the virtualenv, install, and run `pytest` so the recording shows a passing test run.
2. run `python -m uplift_verifier serve`.
3. open http://127.0.0.1:8765 in the browser. keep the terminal in frame.
4. click `use the sample image`. leave the sample goal and rules. click `review`.
5. pause on the result. the path should be `mock`. the answerer should be chutes, netuid 64. the attempts list should include yugos, netuid 34. both hashes should be visible.
6. check `simulate a subnet timeout` and review again. the path should be `fallback`, and the vision attempt should show the timeout.
7. optionally check `use the sample subnet answer`. the outcome can read `pass`, and the banner says it is not a judgment of the photo. say that out loud so the sample is not mistaken for a live review.
8. stop there unless keys are configured. if they are, restart the server and review a real photo. the path should be `live`. do not film the `.env` file or the key.
9. keep it short. one pass of the mock result and one pass of the fallback is enough to show the prototype.

## demo video

`demo/hackathon-demo.mp4` is the walkthrough. it runs 2 minutes 19 seconds, with a voiceover. the words on screen are lowercase. the page portion uses mock subnet responses and says so. rebuild it, with the demo server already running, by `python3 demo/make_video.py`.

## tests

`pytest` covers the request shapes, the hashes, unusable output, timeouts, the pluggable reviewer, and the demo page. the tests do not call the live apis.

## license

mit. see `LICENSE`.
