# Go to market

Operator Uplift already asks people for a daily photo and shows them a verdict. The private app is the distribution. This prototype is a new reviewer in front of that step, plus a validator market that scores the kind of answer the reviewer returns.

The founder reports over 2,000 users. This note does not remeasure that, and it does not claim those users have tried this reviewer.

## Who it is for

People who already open the app to prove a visual goal, such as a run, a gym visit, or time spent reading. The second audience is the operator who has to stand behind the verdict when a reviewer is down, or when a user asks why a photo failed.

This is not a new consumer destination. The first place it shows up, if a live trial holds up, is inside the existing check.

## Why a market, not only a second API

Today one hosted reviewer is the whole decision. That is simple, and it is also a single place that can be down, changed, or hard to explain after the fact. Subnet 34 writes the checks. Subnet 64 can look at the photo. If that call fails, the day does not pass. The verdict carries the subnet, the netuid, the raw response hash, and a verdict hash.

The epoch shows the rest of the fit. Miners who copy score zero. A miner who is confidently wrong loses part of a commitment deposit. A validator who copies weights is dropped. Review fees, separate from the emission pool, are how the loop can continue without depending on emissions alone. The fees in the demo are accounting units, not dollars and not TAO.

## How it reaches people

1. Put keys in a private deployment and run a small set of real photos through this service. That set is not chosen yet, and no accuracy number exists for it.
2. On those same photos, keep the current reviewer as the comparison. Do not replace it until the verdicts are readable and the fallback behaves.
3. Turn the subnet path on for a few visual goals inside free challenges. The user still uploads one photo. The screen still shows pass or fail, the reason, and, when useful, which path answered.
4. When the app later confirms a day, score the stored verdict with the same Brier rule. Miners do not confirm their own tasks.
5. If that limited use is dull or wrong, leave the current reviewer in place. A bad subnet day must not become a missed day that the software invented.

No acquisition spend is planned here. The channel is the habit the app already has: a person opens it and sends the photo.

## What the live site already says

Checked on https://operatoruplift.com on 8 December 2026.

- Free challenges are live. They need no deposit and no card.
- When a funded challenge is enabled, it starts at 5 USDC. This note calls that sum a commitment deposit. Finish and it is returned. Miss the commitment and it is not returned. The site describes a 4 percent penalty, with the remaining 96 percent shared by people who finish the same challenge, and a 1 percent enrollment fee on top that is not returned. Some cohorts waive that fee.
- An optional membership is listed for when checkout is available.
- Circle is listed at $29.99 per month and is not available to purchase yet.
- Public mainnet participation is not open. Guest progress does not move real money.
- If the current reviewer is unavailable, the day stays pending rather than being approved. This prototype keeps that posture: the fallback fails closed.

## What has to be true first

- A Chutes key, so subnet 64 can see a photo.
- A Yugos key, and whatever credit that console requires, so subnet 34 can write a rubric.
- A decision about the central fallback. With no central key, a subnet failure fails closed. That is safe for a prototype and harsh for a daily streak, so a production switch needs an explicit central endpoint or an explicit choice to fail closed.
- A look at real photos by a person, because the mock client does not see pixels and the sample payload is not a judgment.
- Test TAO, if the market is later registered as a subnet. The public faucet is disabled. This environment did not register a netuid.

## What this note does not claim

It does not claim a measured accuracy, a measured latency, a cost saving, a conversion rate, or revenue. Provider pages describe their own prices. Those figures are not repeated here as results. The request results recorded in this repo are the catalog reads, the unauthenticated responses, and the public testnet header in `evidence/`.
