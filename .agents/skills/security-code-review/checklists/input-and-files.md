# Input and files

Open this when the code puts outside input into a query, command, page, file path, request or parser, takes uploads, or uses keys and secrets.

Input includes values that were stored earlier. Text can be safe when it is saved and dangerous when it is used.

## Queries and commands

- Does outside text become part of SQL, a NoSQL filter, a search query or a template? Check names of columns and sort orders too, which parameters cannot protect.
- Does it reach a shell, or the arguments of a program? A value that starts with `-` can be an option even without a shell.
- Can input choose the class, function, module or property that runs, or reach `eval` or a template engine?
- Is untrusted data loaded with something that can run code, such as `pickle`, unsafe YAML or native object formats?

## Files and archives

- Can a path leave its folder, through `..`, an absolute path, a link or a name inside an archive? Is it checked after it is resolved?
- Is an upload limited in size and type by its content, given a new name, and stored where it cannot run?
- Can a small file unpack or parse into something huge, or an XML file load others?

## Requests that the server makes

- Can a user choose the address, or part of it? If so, are internal addresses and the cloud's metadata address blocked after the name is resolved, and again after each redirect?
- Does the server send its own secrets or cookies to an address that the user chose?

## Pages

- Is text from users escaped for the place it goes: HTML, an attribute, a script, a URL? Look for `innerHTML`, `dangerouslySetInnerHTML`, `v-html`, `|safe` and raw Markdown.
- Can a link or redirect be `javascript:` or lead to a foreign site after login?
- Does `postMessage` check who sent the message, and does CORS name its origins when cookies are allowed?
- Can one user's page be cached and shown to another one?

## Webhooks and messages

- Is the signature checked on the raw body, before anything is done, with a comparison that takes constant time?
- Is an old or repeated message refused?

## Keys and secrets

- Are secrets in the code, its history, the browser bundle, logs or error messages?
- Are passwords stored with Argon2, scrypt or bcrypt, and tokens made with a secure random source?
- Is encryption done with a checked mode such as AES-GCM, with a new nonce each time, and with TLS checks left on?

## Not a finding

- A risky function that only gets fixed values, or values from the person who runs the tool on their own computer.
- Output that the framework escapes, when nothing switches that off.
- MD5 or SHA-1 used for something other than security, such as a cache key.
- A key that is meant to be public, such as a publishable payment key.
- Slow input that costs the attacker as much as it costs the server.
