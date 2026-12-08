# how a miner gets weight

mechanism id: `uplift-proof-v1`.

this is the validator's local score. it is not Yuma consensus. the numbers are not submitted with `set_weights`. a miner does not get rewarded from this repository.

## the commodity

one bound proof verdict:

- `outcome`: `pass` or `fail`
- `confidence`: a number from 0 to 1
- `reasoning`: why, in words a person can read
- `image_sha256`: the sha256 of the photo in that request, copied exactly

the verdict hash published beside it also covers the rubric response hash, the subnet, the netuid, and the model. the formula for that hash is unchanged and is documented in the README.

## who is in a round

| miner | what it is | can it be the published verdict? |
| --- | --- | --- |
| chutes, netuid 64 | the vision subnet | yes, if it clears the bar |
| rubber stamp | a local trap that always passes and says "looks good" | no |
| replay | a local trap bound to a different image hash | no |

the traps are not subnets. they exist so a judge can see the gates fire. subnet 34 is not in this table. it writes the rubric. it never sees the photo, and it does not compete for the vision weight.

## hard gates

any one of these sets the score to 0:

- no answer, including a timeout
- the blank control was not a fail bound to the control image
- no control was run
- the image hash is missing
- the image hash is present and does not match the photo
- reasoning is empty
- outcome is not pass or fail
- rubber stamp: a pass that says "looks good" (or the same short generic phrases in code) or a pass with confidence at least 0.9 that covers less than a third of the checks
- copied reasoning: identical normalized text. a harness copy does not zero the subnet original. two subnet miners with the same text both lose, because the validator cannot tell who did the work
- duplicate response body, with the same rule: a copy does not grief the subnet original

the blank control is a flat frame whose color is mixed from the proof photo. the correct outcome is fail. the generator is in this repository, so the gate catches an always-pass answer. it is not a hidden audit, and the docs say so.

## points, if every gate is clear

| part | weight | what it measures |
| --- | --- | --- |
| coverage | 0.55 | share of rubric checks mentioned in the reason |
| specificity | 0.25 | 0.85 for a reason of 40 to 800 characters that is not a generic pass, 0.25 if shorter, 0.70 if longer, 0 if it is a short generic pass |
| calibration | 0.20 | 1.00 when confidence is from 0.25 to 0.90, lower outside that band, and 0.15 when confidence is at least 0.95 and coverage is under 0.50 |

score = 0.55 * coverage + 0.25 * specificity + 0.20 * calibration, rounded to 4 decimals.

a worked example, locked by `tests/test_incentive.py`: coverage 1, specificity 0.85, calibration 1.

score = 0.55 + 0.2125 + 0.20 = 0.9625.

the bar is 0.45. only a miner whose source is `subnet` and whose score clears the bar can be selected. if none does, the centralized reviewer answers, or the built-in reviewer fails closed. that reviewer is not a miner and receives no weight. giving the operator's own fallback the weight would let the operator rubber-stamp the round.

## weights a chain would understand

positive scores are normalized so they sum to 1. they are then quantized with the largest-remainder method into unsigned 16-bit weights that sum to 65535, the total a Bittensor validator sends. if every score is 0, every weight is 0. the code does not pretend someone won.

## what this score does not know

it does not know whether the pixels match the goal. that is the vision miner's job. a fluent lie that names the checks, echoes the hash, and fails the blank control can still score well. the honest limit is in the README. measured accuracy against real proof photos does not exist yet, so none is claimed.
