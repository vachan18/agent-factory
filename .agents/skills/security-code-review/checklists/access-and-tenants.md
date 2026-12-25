# Access and tenants

Open this when the code has records that belong to a user, a team or a customer, or has roles.

A tenant is one customer in a system that serves several, such as one company in a shared application.

## Who owns the record

- Does every read, change and delete by id also check who owns the record? Being signed in is not enough.
- Do all siblings have the same check? Compare list, read, change, delete, export, share, restore and the older API version.
- Is the check on the record that is used? Look for code that checks one id from the URL and then uses another one from the body.
- Do bulk actions check every id, or only the first one?
- When a record moves to another owner or parent, is the new parent checked too?
- Do search, counts, autocomplete, reports and error messages leave out what the user may not see?
- Do files and shared links check access when they are opened, and can a share be taken back?

## Which fields

- Can a user set fields that they should not, such as `role`, `owner_id`, `tenant_id`, `price` or `verified`? Look for code that copies a whole request into a record.
- Does the answer contain fields that the page hides? Hiding them in the browser protects nothing.

## Roles

- Is the role checked on the server, for every admin action? A hidden button is not a check.
- Can a user give themselves or others more rights than they have, for example through invites, groups or API keys?
- When a person loses a role or leaves, do sessions, tokens, caches and running jobs lose it too?
- If the check itself fails, times out or finds no rule, is the answer no?

## Several customers

- Does the tenant come from the session, and never from a header, URL or body that the user can change?
- Does every query filter by tenant, including raw SQL, joins, background jobs and admin tools? If the database enforces it, can the application's account switch that off?
- Do cache keys, file paths, search indexes, queues and locks contain the tenant?
- Is per-request state cleared, so that a reused connection or worker does not keep the last customer?
- Do exports, backups, logs and deleted accounts keep data apart and remove what they promise to remove?

## Not a finding

- Data that is public on purpose, when the code or its documents show the intent.
- An id that can be guessed, when the access check behind it is right.
- An admin who can do what admins are meant to do. It is one if an admin of one customer reaches another customer.
- A missing check in one layer, when another layer that every path goes through has it. Name that line.
