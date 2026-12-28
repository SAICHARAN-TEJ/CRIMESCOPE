# Security design

Checked against OWASP ASVS 5.0 (chapters V6 sign-in and V7 sessions) and NIST SP 800-63B-4.
Report weaknesses privately: GitHub, Security, "Report a vulnerability".

## Ways to sign in

| Way | Strength | Notes |
|---|---|---|
| Passkey | Two factors in one, cannot be phished | The device checks a PIN, face or finger. Recommended |
| Password and authenticator app | Two factors | Each app code works once |
| Password and recovery code | Two factors | Each code works once. For a lost phone |

There is no other way in. E-mail is never a sign-in factor, because both standards forbid it: e-mail
codes only prove that an address is yours, or start a password reset. A reset does not skip the
second step. Text messages are not offered.

## Attacks and answers

| Attack | Answer |
|---|---|
| Trying leaked passwords | At least 12 characters, 46,000 leaked ones refused, a second step for everybody |
| Guessing one account | 10 tries in 15 minutes per address, 20 an hour from unknown devices, sign-in with a password stops after 100 failures in a row |
| Locking somebody out on purpose | Devices that signed in before are counted apart, and a passkey always works |
| Finding out who has an account | Sign-up, reset and sign-in answer the same way and in similar time. A name is checked only after the e-mail address was proven |
| Guessing a code | 6 digits, 5 tries, 10 minutes, tied to one request, used once |
| Replaying an app code | The last used time step is stored and must grow, checked in one database statement |
| Phishing | Passkeys are tied to the site's address |
| Stealing the session cookie | httpOnly, Secure, SameSite. It changes on every use. An old one that comes back ends the session |
| Stealing an access token | 15 minutes, in memory only, refused as soon as its session ends |
| Taking over an open screen | Changing sign-in details and removing people needs a sign-in within the last 10 minutes |
| Reading the database | Passwords: Argon2id. App secrets: AES-256-GCM, key outside the database. Codes, sessions, recovery codes: only hashes |
| Changing the activity log | The app's database account may add and read rows, not change or delete them. Rows are also chained by SHA-256 |
| Flooding with password checks | Each check costs 19 MB of memory, so a process runs only a few at a time and refuses the rest |
| Flooding a mailbox | 3 messages an hour per address, 10 an hour per visitor |

## Sessions

End after 24 hours, or 1 hour without use (NIST's advice for two-factor sign-in). At most 10 per
person; the oldest ends first. People see and end their own, administrators end anybody's.
A new password, a removed second step or a removed account ends all sessions.

## Where account data lives

| Store | Holds | Lost when it is lost |
|---|---|---|
| Postgres | People, password hashes, encrypted app secrets, passkeys, recovery code hashes, activity | Accounts. Back it up |
| Redis | Sessions, codes, limits | Everybody signs in again |
| `DATA_KEY` in `.env` | Key for app secrets | Authenticator apps must be set up again. Back it up apart from the database |

Migrations run once as the owner of the database. The running app has its own account that cannot
change tables.

## Known limits

- An app code is accepted for its own 30 seconds and the 30 after, for slow typists. ASVS 6.5.5 asks for 30.
- Leaked passwords are checked against a list in the program, not an online service, so that nothing
  leaves the server.
- An administrator can reset another person's sign-in. That is recorded, and the person is told by e-mail.
- Whoever controls the server controls the data. Use disk encryption and limit who may log in to it.
