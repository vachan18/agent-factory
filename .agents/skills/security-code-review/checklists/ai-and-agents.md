# AI and agents

Open this when the code calls a model, retrieves documents for it, gives it tools or memory, or connects to MCP servers.

Treat everything that the model writes as input from whoever could write into its context. Prompt wording is not a check: look for the check in code.

## What gets into the context

- Which text can outsiders put there: web pages, emails, tickets, files, tool results, names of files, tool descriptions?
- What can that text make happen? Follow it from the context to each tool, message and page.
- Is retrieval limited to what this user may see, before the search and not after the answer?
- Are secrets or data of others in the prompt? The user can get the model to repeat them.

## Tools

- Does each tool check the rights of the user it acts for, and not only those of the agent's own account?
- Are the arguments that the model writes checked like any outside input, before a query, command, path or address?
- Can the agent read private data, read text from outsiders, and send something out? All three together are a way to leak data.
- Can a link or an image address in an answer carry data out when the page shows it?

## Approval

- Does the approval cover the exact action, with its arguments, and is it used once? Look for arguments that can change after the person said yes.
- Does the person see what will really happen, and not the model's summary of it?
- Can the agent change its own rules, permissions, tools or list of approved actions?

## Memory and sessions

- Can text from an outsider be saved to memory and steer a later session or another user?
- Are the memory, history, caches and files of each user and customer kept apart?
- When agents hand work to each other, does the next one get only the rights that the user has?

## Servers, models and cost

- Is each MCP server, plugin and skill a fixed version from a known source, and does a changed tool need a new approval?
- Do local MCP servers check who connects, and refuse requests from web pages?
- Does code that the model writes run in a sandbox without secrets, and with limits on the network?
- Is there a limit on steps, tokens, time and money for each user, that holds when the agent calls itself?

## Not a finding

- "The model can be tricked", with nothing it can then do. Name the tool, data or person that is harmed.
- A user who makes the model say something odd only to themselves.
- A system prompt that can be read, when it holds no secret and no check depends on it.
- A tool that does what the user may do anyway, when only that user can write into the context.
