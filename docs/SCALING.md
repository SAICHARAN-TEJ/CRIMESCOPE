# How many people it can carry

Measured on 27 December 2026 on one laptop (Intel i7-14650HX, 24 threads, 8 GB for Linux), with
Postgres 16, Redis 8, eight API processes and the load generator all on it. The database held
1,020,006 people and 2,000,000 cases. No request failed.

| Work | Per second | Middle | Slowest 5% above |
|---|---|---|---|
| Open the list of cases, signed in | 2,980 | 57 ms | 86 ms |
| Renew a session | 2,950 | 26 ms | 91 ms |
| Sign in with a password (Argon2id, on purpose slow) | 290 | 207 ms | 333 ms |

## A million accounts

Fine on one good server. The number of accounts hardly changes the speed.

## A million people at the same moment

If each of them does something every 10 seconds, that is 100,000 requests a second, about 34 times
what the laptop did. Calculated from the table, not tested:

| Part | Needed | State |
|---|---|---|
| API | About 270 processor cores on many machines | Ready: processes keep nothing in memory that others need |
| Sign-in | If all sign in within 10 minutes: 1,700 a second, about 50 cores more | Ready |
| Redis | About 400,000 commands a second: several servers | **Not ready.** Starting a case touches several keys at once, which a Redis cluster refuses |
| Postgres | One for writing, several copies for reading, and PgBouncer | **Not ready.** All reading goes to one server today |
| Activity log | `ACTIVITY_CHAINS=64`, so writers do not wait for each other | Ready, with weaker proof, see `config.py` |
| Neo4j | The free edition runs on one server only | **Not ready.** Needs the paid edition or another store |
| AI | One case takes minutes of a graphics card. A thousand cases an hour already need about a hundred cards like the laptop's | Money, not code |

The product is made for customers who run it on their own server. The largest organisations have
thousands of people signed in, not a million. This list is for the day somebody runs it as one
service for everybody.
