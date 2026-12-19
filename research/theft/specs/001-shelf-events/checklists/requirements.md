# Specification Quality Checklist: Shelf Events

**Purpose**: Validate specification completeness and quality before proceeding to planning
**Created**: 2026-09-22
**Revised**: 2026-09-22 — window added, matching dropped, count split from kind
**Feature**: [spec.md](../spec.md)

## Content Quality

- [x] No implementation details (languages, frameworks, APIs)
- [x] Focused on user value and business needs
- [x] Written for non-technical stakeholders
- [x] All mandatory sections completed

## Requirement Completeness

- [x] No [NEEDS CLARIFICATION] markers remain
- [x] Requirements are testable and unambiguous
- [x] Success criteria are measurable
- [x] Success criteria are technology-agnostic (no implementation details)
- [x] All acceptance scenarios are defined
- [x] Edge cases are identified
- [x] Scope is clearly bounded
- [x] Dependencies and assumptions identified

## Feature Readiness

- [x] All functional requirements have clear acceptance criteria
- [x] User scenarios cover primary flows
- [x] Feature meets measurable outcomes defined in Success Criteria
- [x] No implementation details leak into specification

## Notes

Three items passed with a caveat, recorded rather than waved through. All three
are mechanism decisions Mohamed made himself, so they belong in the spec even
though a strict reading calls them implementation:

- **001-FR-004 (the shot fires on an item in a hand)** picks a trigger. Kept
  because he chose it, and because the alternative he rejected — firing on a
  hand retracting — is measurably wasteful here: 1,621 retractions in MERL,
  only 674 ever holding anything.
- **001-FR-007 (asked with the list and without)** names two prompts rather than
  one outcome. Kept because comparing them is the measurement, not a design
  choice taken on the spec's behalf.
- **001-FR-016 (cache raw responses to disk)** reads as implementation. Kept
  because it is a standing rule in the constitution's Working rules and he asked
  for it by name. A result that cannot be re-scored offline months later is not
  a result.

No `[NEEDS CLARIFICATION]` markers were needed. The one genuinely open number —
where a crop becomes too small to identify — is a measurement (001-FR-008), not
a question, so it falls out of the data rather than being decreed.

### The assumption most likely to be wrong

**That takes and put-backs stay in the spec.** "The end of this spec should be a
GUI" was read as the window being added on top, not as the shelf half being
dropped. Every answer since then has been about the hand — the trigger, the box,
the count, the kind — and none about the shelf. If the shelf half is meant to
go, this spec halves: five scored things become three, and 001-FR-001 and
001-FR-002 go with them. Worth one sentence from him before planning starts.
