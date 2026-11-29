# Research: Website sign-in and box list

Written 29 Nov 2026. **Not re-checked on the web today.** Items marked *(memory)* come from the
owner's 25 Nov 2026 notes on hosting; check them before spending money on them.

## R1. Where the directory runs

**Decision**: build it as a Docker package that runs anywhere; the build and every test run on
the dev PC. The first public home is the owner's call and is the **last** task (deploy), so
nothing else waits on it.

**What each choice means**

| Choice | Good | Problem |
|---|---|---|
| Owner's own server (DomServ) | no monthly cost | its domain is internal (`takyeem.mil`); outbound 443 and a public name were never confirmed *(memory)*. A server that reports outages must itself be reachable from the internet. |
| Small rented server | simple, always on, the same Docker package | about 246 EGP per month for an OVH VPS-1 *(memory)*; needs a card |
| Firebase free plan | no card for accounts | the "no report for 5 minutes" timer needs server code that runs on a schedule, which the free plan does not allow *(memory, from general knowledge; not re-checked)* |
| Render free service | no card | files are lost when it sleeps, so accounts would vanish *(memory)* |

**Recommendation**: a small rented server, because the thing that says "your site is down"
must be up, and because it is the one choice that needs no unconfirmed assumption. It is a
recommendation, not a requirement; the plan is the same on any of them.

## R2. Accounts: our own, or a hosted login

**Decision**: our own email + password, in the directory's SQLite file. Customer accounts are
created by the owner (spec assumption), so there is no sign-up, no "sign in with Google", no
password-reset mail in this spec. A forgotten password is a new first-sign-in link from the owner.

**Why**: a handful of accounts; the engine already has the password hashing and the
lockout rules, which are copied. **Rejected**: Google sign-in (adds a dependency and a screen
for a few people); hosted login services (a second place that holds customer identities).

## R3. How the box tells the directory it is alive

**Decision**: the box sends a small report once a minute (outbound, like the relay link). The
directory marks a box offline after 5 minutes with no report.

**Why**: the report also carries version, licence and cameras down, which the list needs.
**Rejected**: a free uptime watcher pinging the relay address: it can tell up from down, and
nothing else; it also cannot tell "box off" from "relay down".

## R4. Opening a site with no second password

**Decision**: a signed **ticket**. The directory signs `{email, site, expiry, id}` with a key
whose public half the box learns when it is linked. The app sends the ticket through the
sealed relay; the box checks the signature itself, rejects a used or expired one, finds its own
account with that email, and starts a normal session for it. See [contracts/ticket.md](contracts/ticket.md).

**Why**: the box never shares a password with the cloud, works the same on the relay, and can
check the ticket with no internet. The role comes from the box's own account, so the box still
decides what the person may do (P0-FR-003).
**Rejected**: giving the directory each box's passwords (secrets in the cloud); asking the
person to sign in a second time (breaks SC-001); an "app key" the directory can use as an
administrator (a single leaked key opens every site).

## R5. How a box is linked to the directory

**Decision**: the owner creates the site in the directory and gets a short **link code** (site
id, secret, ticket key, directory address). An administrator on the box pastes it once in
Settings → Remote access. The box keeps only a hash-checked secret for reports.

**Why**: the same shape as the relay's site link in spec 020 (paste once). **Open for later**:
the developer console could also set it with a signed command, which would be "nothing to
paste". Not needed to meet the spec, so not in this plan.

## R6. How people hear about an outage

**Decision**: email in slice 2; phone push in slice 5.

**Why**: email needs no installed app and satisfies the spec ("one message to the owner and
the customer's alert recipients"). Push needs the public name and a service worker on the app's
address, and can wait. **Trap**: after the directory itself restarts, wait 5 minutes before
judging any box, or every site looks offline at once.

## R7. The pages

**Decision**: three plain pages served by the directory (sign-in, my sites, owner's box list)
using the website's styles. **Not** part of the console: they work with no box at all.
**Rejected**: building them in the React console (the console is served by a box; these pages
must work when every box is off).

## R8. Language

English only in this plan. The website has an Arabic version, so the three pages keep their
words in one file to make Arabic a small follow-up. Asked at hand-over.
