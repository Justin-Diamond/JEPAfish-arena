# Community service

GitHub Pages hosts the form and the owner sign-in page. The AWS function checks the admin password on every read. It keeps contact details and traffic counts in a private DynamoDB table. The site sends no replay payloads, game identifiers, paths or referrers to this service.

- `/view` increments a daily UTC page-load count. Reloads count again. Clients with Global Privacy Control or Do Not Track enabled skip it. This measures loads of the main app, not unique people. Offline visits and blocked requests can be missed.
- `/join` requires consent and a valid email address. Name and phone number are optional. A supplied phone number must contain 7–15 digits. Repeating an email address, even with different capitalization or surrounding spaces, leaves the original contact details intact. Earlier phone-only contacts remain visible to the owner. The service sends no messages.
- `/admin` returns the member list and daily totals only to an authenticated owner. The page keeps the password in memory and clears the session after 15 minutes of inactivity. Signup and sign-in throttling use a temporary keyed digest of the request IP in ten-minute intervals. The application does not save raw IPs.

## Traffic controls

Only the Arena app records page loads. The hosted paper and opponent pages open the same signup dialog without recording a view. The downloadable paper contains no signup script. The private dashboard may undercount traffic when a limit is reached.

Each warm Lambda worker rejects bursts before contacting DynamoDB. Short-lived counters use a keyed digest of the source address. Atomic database conditions limit contact submissions to 8 per source and 100 overall per ten minutes, and administrator checks to 30 per source and 120 overall per ten minutes. The daily counter stops at 100,000 loads per UTC day. These controls may also temporarily reject legitimate requests on a busy site or a shared network.

The table targets 50 read and 12 write request units per second. Lambda uses an eight-second timeout and makes one attempt per database operation. Requests still reach Lambda. [On-demand throughput targets](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/on-demand-capacity-mode-max-throughput.html) allow brief bursts. These settings cannot guarantee uptime or impose a dollar limit. The static site and browser chess engines remain independent of this API.

## Development and deployment

Run `python -m unittest community.test_index` for offline tests. The app enables the service only at the configured production origin. Forks should configure their own origin and endpoint before enabling it.

The downloadable [Arena template](https://github.com/Justin-Diamond/JEPAfish-arena/tree/template) omits this service and its connections. The full Arena source includes the public API address and the sign-in form. Only the server verifies the password. Deployment derives a salted PBKDF2-HMAC-SHA256 verifier with 600,000 iterations and passes it as a masked stack parameter. Do not put a password, verifier or contact list into the frontend or repository.

On Windows, `python community/deploy.py --account <expected-account-id>` checks the active AWS CLI account, deploys the usage-billed stack in US East (N. Virginia), and writes the public endpoint to `community-config.js`. Run the official website build after a change to that endpoint. The password is generated once under the Windows user's local application data directory, outside the repository. Keep it in a password manager. To rotate it, move the old file to a protected backup, rerun the deployment, verify the new sign-in and retire the backup. Never publish either password. The database is retained if the stack is removed.
