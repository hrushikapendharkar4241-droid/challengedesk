# Sample Process: Cold-Chain Temperature Excursion

> Fictional demo content for ChallengeDesk. Not official documentation of any real company or competition.

## The business problem
Many medicines must be shipped between 2 and 8 degrees Celsius. When a shipment's temperature goes outside that range, called a temperature excursion, someone must decide quickly whether the batch can still be used, and every partner in the chain must be informed.

## The agents in this example
A detection agent watches temperature sensor alerts. An investigation agent collects the shipment record, the product's temperature limits and the full temperature log. A decision agent applies the business rules and recommends release or quarantine. A communication agent drafts the notice to the supplier and the wholesaler.

## Rules and human approval
The business rule says: quarantine the batch if the temperature was above 8 degrees for more than 30 minutes. The decision agent cannot override this rule. A quality assurance manager must approve every release or quarantine decision before the communication agent sends anything.

## Why this is a good challenge entry
It is end-to-end, it combines several agents with a human decision, it uses fixed business rules for safety, and its value is easy to measure in hours saved and batches protected.
