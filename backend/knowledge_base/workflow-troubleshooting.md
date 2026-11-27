# Troubleshooting Processes

> Fictional demo content for ChallengeDesk. Not official documentation of any real company or competition.

## My process is failing
When a process fails, open the run log from the Process Designer and find the first step marked as failed. The error message on that step usually explains the cause. Fix that step first, because later steps often fail only because an earlier step failed.

## Common errors
"Missing field mapping" means a step expects a data field that the previous step does not produce; map the field in the step settings. "Rule conflict" means two business rules give opposite results for the same input; review the rule order. "Tool not permitted" means the agent tried to use a tool that is not in its profile. "Step timeout" means a step took longer than 120 seconds; split the work into smaller steps.

## Agent gives wrong answers
If an agent makes poor decisions, make its objective and decision descriptions more specific and add example inputs in the agent profile. Re-run the test and compare the run logs.

## Reporting a bug
If you believe the platform itself has a bug, post on the community portal with the process name, the run ID, the exact error message, what you expected to happen and the steps to reproduce it. Do not include passwords, tokens or personal data in a bug report.
