# go to market

operator uplift already asks people for a daily photo and shows them a verdict. the private app is the distribution. this prototype is a new reviewer in front of that step: subnet 34 turns the goal rules into a rubric, subnet 64 looks at the photo, and a validator gives that answer weight only when it binds the image and fails a blank control. a central reviewer answers only when the vision call does not clear that bar.

on a funded challenge a person sets aside a commitment deposit. a passing proof is how they get rewarded. this repository does not hold that deposit.

the team describes operator uplift as a goal accountability app with over 2,000 users. this note does not remeasure that, and it does not claim that those users have tried this reviewer.

## who it is for

people who already open the app to prove a visual goal, such as a run, a gym visit, or time spent reading. the second audience is the operator who has to stand behind the verdict when a reviewer is down or when a user asks why a photo failed.

this is not a new consumer destination. the first place it shows up, if a live trial holds up, is inside the existing check.

## why a subnet reviewer

today one hosted reviewer is the whole decision. that is simple, and it is also a single place that can be down, changed, or hard to explain after the fact. the prototype keeps the daily check working when the vision subnet does not answer, and it writes down which subnet answered, the raw response hash, and a verdict hash. a later dispute can point at those fields instead of a screenshot of a chat window.

subnet 34 and subnet 64 do different work. one reads the rules and writes the checks. the other sees the photo. using both is the product, not a second copy of the same call.

## how it would reach people

1. put keys in a private deployment and run a small set of real photos through this service. that set is not chosen yet, and no accuracy number exists for it.
2. on those same photos, keep the current reviewer as the comparison. do not replace it until the verdicts are readable and the fallback behaves.
3. turn the subnet path on for a few visual goals inside the existing app. the user still uploads one photo. the screen still shows pass or fail, the reason, and, when useful, which path answered.
4. if that limited use is dull or wrong, leave the current reviewer in place. the fallback in this repo is there so a bad subnet day does not become a missed day.

no price is set here. no acquisition spend is planned here. the channel is the habit the app already has: a person opens it and sends the photo.

## what has to be true first

- a chutes key, so subnet 64 can see a photo
- a yugos key, and whatever credit that console requires, so subnet 34 can write a rubric
- a decision about the central fallback. with no central key, a subnet failure fails closed. that is safe for a prototype and harsh for a daily streak, so a production switch needs an explicit central endpoint or an explicit choice to fail closed
- a look at real photos by a person, because the mock client does not see pixels and the sample payload is not a judgment

## what's next

1. a private trial on real photos, with the current reviewer kept beside this one. no accuracy number exists until a person reads that set.
2. if the verdicts are readable, turn the subnet path on for a few visual goals inside the app. the fallback stays on.
3. a validator hotkey that sets weights on chain comes after those verdicts. the weights in this repo are local.
4. the commitment deposit stays in the app. this service returns the scored verdict.

## what this note does not claim

it does not claim a measured accuracy, a measured latency, a cost saving, or a conversion rate. provider pages describe their own prices and routing. those figures are not repeated here as results. the only request results recorded in this repo are the catalog read and the unauthenticated 401 responses in `evidence/`, from 6 december 2026.
