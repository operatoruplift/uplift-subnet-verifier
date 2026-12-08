# Incentive mechanism

This is the scoring runtime behind `python -m uplift_verifier epoch` and `POST /api/epoch`. It is the mechanism a proof-review subnet would run. It does not submit weights to a live chain, it does not reproduce Yuma Consensus, and its units are not TAO.

The commodity is a probability that a proof photo passes, plus reasoning that names the rubric checks. The buyer is Operator Uplift. The confirmation is a later app event, not a miner.

## Scores

A miner reports `P(pass)`. When the app confirms the label `y` as 1 or 0, the Brier score is `1 - (p - y)^2`.

- Certain and right scores 1.
- A report of 0.5 scores 0.75.
- Certain and wrong scores 0.

On a balanced set of days, a calibrated miner outranks someone who always says 0.5, who outranks someone who always says pass at 0.99. That ordering is tested.

Quality on a confirmed task is the Brier score times rubric coverage. Coverage is the fraction of checks whose text appears in the reasoning. Empty reasoning is rejected at submit time.

Unconfirmed work is capped at 0.15, and only when the miner has no confirmed tasks yet. Once a confirmation exists, unconfirmed tasks neither raise nor dilute the score. Flooding open tasks cannot outrank one confirmed record.

A miner has no emission weight until 3 confirmed reviews. Fees for a single good task can still accrue. Emission weight is the track record. The review fee is the task.

## Copies, sybils, and collusion

The canonical answer is the outcome, the probability rounded to 2 decimals, and the reasoning with case and extra spaces removed. On one task, only the earliest sequence with that canonical answer keeps a score. A tie on the earliest sequence zeros every copy. Extra hotkeys that repeat the answer add zero reward. The tests compare one honest miner with that miner plus four clones. The attacker total does not grow.

This is harsh on two independent miners who happen to say the same thing. A short method note makes the canonical answer distinct. The rule is deliberate: exact agreement is cheap to fake.

A reworded copy is not detected. That limit is explicit. A later version can compare reasoning similarity. This one does not claim to.

Collusion is separate from exact copies. If two miners agree on the outcome on at least 4 shared confirmed tasks, at a rate of at least 0.9, and both have a mean Brier score under 0.6, their confirmed scores are multiplied by 0.5. Honest miners who agree because the photo is obvious have a high Brier score, so they are not penalized. A miner who always abstains at 0.5 scores 0.75 and is not pulled into the penalty.

## Commitment deposits

Registration requires a commitment deposit of at least 1. A report with a Brier score under 0.05 is confidently wrong. Each such report multiplies the remaining deposit by 0.9. One miss reduces the deposit and leaves the miner active. If the deposit falls below 0.5, the miner is removed, the remainder moves to the treasury, and it is not returned.

Copying is not a slash. It scores zero. The deposit is for confident false reports.

A miner cannot confirm a task. The confirmer has to be someone else. Residual risk, stated plainly: the app is both the buyer and the source of confirmation. A buyer who confirms every photo as pass could distort the scores. The published check for the user still happens before that confirmation, and miners cannot write it. A production deployment should accept confirmation only from a signed app event.

An active miner with no open submission can release the unused deposit. That path is tested.

## Validator weights

Each validator is assigned a subset of miners. Honest weight on an assigned, eligible miner is that miner's score, from 0 to 1. It is not renormalized inside the validator. A validator who only reviewed one mediocre miner cannot hand them the validator's entire vote.

Consensus is the power-weighted average of those scores. Power is equal in the demo. Emission shares are that average, normalized once. If every score is zero, the owner receives nothing and the emission pool stays in the treasury.

The owner share, when any miner has weight, is 0.18 of a pool of 100. That is this runtime's setting. It is not a claim about mainnet hyperparameters.

A validator commits `sha256` of the epoch, the salt, the validator id, and the weights rounded to 6 decimals. A reveal that does not match the commit is rejected and that validator's vector is discarded.

If more submitted weight sits outside the assignment than inside it, the whole vector is dropped for the epoch. Copying another validator's weights fails that test when the assignments differ. Negative or non-finite weights drop the vector too. A small amount of weight outside the assignment is stripped and the rest is kept, so a one-miner mistake is not treated as a copied vector.

## Fees, separate from emissions

Each confirmed task carries a fee of 1 accounting unit. 80 percent is split across miners with positive quality on that task. 20 percent is split across validators who were accepted. A dropped or rejected validator gets none of it. If a side has no recipient, that slice goes to the treasury.

This is the part of the design that does not need emissions. In the product, the fee is a review the app already needs. The demo does not set a dollar price for it.

## What the scripted epoch is for

Eight alternating labels. Honest, always-pass, an echo with different wording, an abstainer, a copier, a newcomer with two reviews, and a miner who is confidently wrong. Validators alpha and beta score different miners. Validator gamma copies alpha and is dropped.

Expected shape, which the tests lock:

- Honest has the largest emission share and gets rewarded.
- Abstain beats always-pass and the echo.
- Always-pass and the echo carry a collusion penalty.
- The copier scores 0 and earns no fee.
- The newcomer has a high score and zero emission weight.
- The confidently wrong miner is removed and the remainder is not returned.
- Gamma is dropped. Alpha and beta are accepted.

The board on the console says the miners are scripted and that the board is not a judgment of the uploaded photo.
