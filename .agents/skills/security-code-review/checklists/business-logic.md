# Business logic

Open this when the code handles money, orders, credits, limits, approvals, or steps that must happen in order.

Write down the rule first, such as "an order is refunded at most once and never for more than was paid". Then look for a way around it.

## Order of steps

- Can someone call a later step directly, such as shipping before payment?
- Does every change of state check the state it comes from? Look for a cancelled order that can be paid, or a closed account that can act.
- Can the person who asked for something also approve it, or change it after it was approved?

## Two at once

- Can two requests at the same moment both pass the check? Look for code that reads, decides and then writes, without a lock, a unique rule or a condition in the update.
- Is an operation that is sent again, by a user, a queue or a payment provider, done only once?
- If a step fails halfway, is the rest undone? Look for money that moves before the record is saved, or the other way round.

## Amounts

- Do the price, discount, currency and total come from the server, and not from the request?
- Are zero, negative, very large, fractional and not-a-number values refused?
- Is rounding in the customer's favour possible many times?

## Payments and refunds

- Is the payment's result asked from the provider or taken from a signed message, and not from the page the customer returns to?
- Do the amount, currency, order and account in that message match what was expected?
- Can refunds together be more than the payment, or go to another account?
- After a refund, chargeback or cancelled plan, does the access end?

## Limits and offers

- Can a coupon, trial, vote or referral be used again, with a new account, in parallel, or together with others?
- Does a limit count every way to do the thing, including the API, imports and bulk actions?
- Can someone make others pay, through messages, storage or paid services that anyone can trigger?

## When something fails

- If the fraud check, the limit counter or the payment service is down, does the code stop, or let the action through?

## Not a finding

- A rule that you think the business should have, but that the code and its documents never state. Ask it as a question.
- A race whose only result is a duplicate log line or a wrong counter that nobody relies on.
- A user who harms only their own account.
- A missing rate limit with no cost or harm that you can name.
