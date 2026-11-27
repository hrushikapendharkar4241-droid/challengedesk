# Building Agents and Processes

> Fictional demo content for ChallengeDesk. Not official documentation of any real company or competition.

## Creating an agent
To create an agent, open the Agents page in the build environment and click New Agent. You describe the agent in plain language by stating its intent, its objective, the tasks it performs and the decisions it is allowed to make. You do not need to write code.

## Tools and permissions
An agent can only use the tools you allow in its profile. For example, an agent that reads shipment records should not be allowed to send emails. Giving each agent the smallest set of tools it needs makes your process safer and easier to judge.

## Connecting agents into a process
A business process connects several agents and people into one flow. Open the Process Designer, add your agents as steps, and connect them in the order the work should happen. Each step passes its output to the next step.

## Human approval steps
Add a human approval step wherever a person must check the work before the process continues, for example before money is spent or a batch is released. The process pauses at the approval step until an assigned user approves or rejects it.

## Business rules
Business rules are fixed conditions that agents must follow, such as "quarantine a shipment if the temperature was above 8 degrees for more than 30 minutes". Rules are checked by the platform, so an agent cannot override them.

## Testing your process
Use the Test Run button in the Process Designer to run your process on sample data. Every test run creates a run log that shows the input and output of each step.
