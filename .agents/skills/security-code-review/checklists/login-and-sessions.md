# Login and sessions

Open this when the code signs people or programs in, keeps sessions, resets passwords, or accepts tokens.

## Which routes need a login

- Is a new route protected unless someone says otherwise? If there is a list of public paths, can a path such as `/public/../admin`, another letter case or a trailing slash match it by mistake?
- Do the proxy and the application read the path, host and method in the same way?
- Does the application trust a header such as `X-User-Id` or `X-Forwarded-For`, and can an outsider send it?

## Sessions

- Does the session id change at login, and stop working at logout, after a password change and when the account is closed?
- Are cookies `HttpOnly`, `Secure`, with a fitting `SameSite`, and not shared with subdomains that others control?
- Do requests that change something need a CSRF token or an equal protection when the browser signs in with a cookie? Look for changes made by GET too.
- Do websockets check the login and the origin when they open, and the rights on each message?

## Tokens

- Does the code check the signature of a JWT with a fixed algorithm and key, and then the issuer, the audience and the expiry? Look for code that only decodes it.
- Can the token choose its own key, through `kid`, `jku` or `x5u`?
- Is a token for one purpose, such as email confirmation, refused for another one, such as login?
- Are API keys stored as hashes, limited to what they need, and possible to revoke?

## Login through another service

- For OAuth and OpenID Connect, are `state`, `nonce` and PKCE checked, and is the return address compared exactly?
- Are accounts linked by the provider's own user id? An email address is safe only if the provider confirmed it.
- For SAML, is the signed part the same part that is read, and are the audience, time and reuse checked?

## Passwords, codes and invites

- Are reset links and codes random, short-lived, used once, tied to one account, and never written to a log?
- Is the address in a reset email built from a fixed setting, and not from the `Host` header?
- Can the second factor be skipped, through an older API, a "remember me" cookie, a reset, or by calling the next step directly?
- Are guesses limited per account and per address, for passwords, codes and invites?
- Does changing the email address or removing the second factor ask for the password again?

## Not a finding

- A missing cookie flag or header alone, with no way to use it. Report it when it is a step in a real path.
- An error that shows whether an account exists, when sign-up shows the same thing on purpose.
- CSRF on a request that is signed in only by a header that a browser does not add by itself.
- A long session with no other weakness, unless the project's rules forbid it.
