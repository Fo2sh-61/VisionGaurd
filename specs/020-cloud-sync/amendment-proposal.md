# Constitution amendment proposal — remote access through a central service

**For**: `.specify/memory/constitution.md` v1.0.0 → **1.1.0** (MINOR: materially expanded obligation)
**Raised by**: spec `020-cloud-sync`, 23 Nov 2026
**Status**: Awaiting owner approval. Nothing in spec 020 is built until this is approved.

## 1. The change

`docs/PLAN.md` (hardware decision, 29 Aug 2026) records "remote access without a child's face
ever leaving the building". The alert system enforces it: `alerts/events.py` lets no face, name
or picture into a message.

Spec 020 changes that. Live video, clips, photographs and enrolment pictures will **pass
through** a central service on their way to an authorised phone outside the building. They
will **not be stored** there.

Proposed text, added to Principle IV after "…erasable through a documented process.":

> Footage, images and biometric data MAY leave the site only in transit, to an authenticated
> user whose access to that site and camera has been checked both centrally and on the site.
> A machine outside the site MUST NOT store them, cache them or write them to disk or logs.
> The central service MAY store event details: kind, camera, time, confidence, review state,
> and the facts an alert message may already carry. It MUST NOT store a student's name, a face,
> an embedding or an image. Each site's remote access MUST be switchable off by its customer
> admin. When it is off, the site behaves exactly as before this amendment.

## 2. Why

The owner needs principals and guards to see and decide alerts when they are not on the school
network, and needs to run many sites from one place. Relaying instead of storing keeps the
footage at the school. The trade-off is that footage now crosses the internet and a third-party
server, encrypted, while a remote user is watching it.

## 3. Impact

| Area | Effect |
|---|---|
| Active specs | 013 (alerts): the push channel joins email under the same allowed facts. 012/015 (phone): gains remote mode. 016 (pilot readiness): runbook gains the central service. |
| Architecture | New central service. New outgoing link on each site. Accounts move to the centre with a site copy. |
| Privacy | Exposure while relayed: TLS end to end, short-lived access, every view audited on the site. The new risk is the central server itself. A breach there exposes live relays and event details, but no stored footage. |
| Tests | Tenant isolation, "nothing stored centrally" (SC-008), offline behaviour (SC-007). |
| Deployment | A server and domain to run. Customers must be told remote access exists, and that their admin can switch it off. |
| Operators | No change on site. A new "remote" label on relayed video. |

## 4. Migration

Remote access ships **off** by default for existing sites. A customer admin turns it on per
site. Turning it off again ends all relays at once, and the site carries on unchanged.

## 5. Decision

- [ ] Approved as written
- [ ] Approved with changes: ____________________
- [ ] Rejected

Owner: ______________  Date: __________
