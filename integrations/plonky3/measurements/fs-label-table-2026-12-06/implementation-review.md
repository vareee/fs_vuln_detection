# Label-table implementation review

Reviewed locally against transcript.before.rs; no production files changed by this reviewer

## Findings

No correctness or API blocker found in the initial accepted implementation

- ValueOrigin loses only its optional label slot; operation kinds, source IDs, submitted round sets, latest challenge and required boundary remain
- OriginJournal gains a Vec of shared labels, indexed by the preexisting registration index
- Full registration indices are dense: the only increment is a successful registration; local inputs, constants tracked without a name and committed-value bindings do not increment the index; there is no removal or mode transition
- Disabled never receives an OriginJournal at registration and therefore allocates no label-table entries
- Registration validates the name and source before table mutation; add_response creates a new entry for its new registration, leaving the original source and its label untouched
- Registered values resolve their own element index; CommittedValue resolves its registered commitment in one journal lookup, independent of how many arithmetic operations precede it
- The public binding path guarantees that the commitment is an existing registered Commitment; synthetic invalid private records safely fall back to operation #id rather than causing unbounded recursion
- Unary, binary, ternary, list-element and other unregistered operations retain operation #id diagnostics rather than inheriting a source label
- Label lookup happens only on the rejected interaction path, after the unchanged acceptance rules, and uses the existing journal guard
- Existing native callback order and the two separate lock scopes remain unchanged; no new lock is acquired around arithmetic
- map_backend already moves the same Arc-backed journal, retaining labels and lifetime semantics
- OriginJournal test snapshots include the labels Vec through the existing derived Clone/Eq
- Existing journal_storage fixture edits remove only synthetic label payload and preserve edge/content/capacity assertions; bound/response label assertions now use the resolver
- bind_value_to_commitment keeps native computations and validation order and removes only the redundant binding-owned label reference

## Independent text comparisons

The check decision body before diagnostic construction, record_origin lock/callback/append body,
and merge_submitted_rounds implementation are byte-for-byte unchanged

## Validation still required

Run new alias/commitment/fallback/error/snapshot/Disabled regressions and full core / Plonky3 suites
Measure total heap, not just per-record layout, because the new registration table has capacity cost
Retain raw before/after hashes and native proof comparisons; reject changes to native runtime sources
