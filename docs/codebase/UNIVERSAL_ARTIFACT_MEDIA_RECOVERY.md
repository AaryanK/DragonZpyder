# Universal artifact and inference recovery

Production regression: a request to create a narrated derivatives video and email it yielded standalone narration and multiple silent MP4 versions, then two output-limit errors. The usage ledger establishes two 8,192-token rejections; it does not establish whether the rejected response attempted to serialize binary data.

This change allows selected inputs and immutable generated outputs from the same owner/run to cross the native, media and computer boundaries using artifact IDs. Authorization is checked against trusted run provenance. Existing attachment selection remains required for historical and uploaded artifacts.

The computer media helpers inspect stream durations, reject mismatches rather than silently truncate, produce a new MP4, and decode-check both streams. Structural checks are not semantic synchronization. Render the storyboard against measured narration first. Publish final requested files rather than intermediate variants.

Rejected output repair remains within the configured gateway ceiling and original deadline: two repairs per invocation, three per graph, plus at most one transport retry. No completed tool call is replayed.

## Remaining release gates

- Review actual Gmail/MCP attachment schema and implement provider-specific server-side binary binding through the general capability broker. Do not guess schemas or put file bytes in model arguments.
- Instrument per-tool response/schema sizes and use reference-preserving active-turn compaction; confirm the cause of the production token spike.
- Add adaptive budget escalation within reviewed provider/account ceilings; persistent continuation of incomplete runs must reconcile mutation receipts.
- Distinguish intermediate and final artifact lifecycle in storage/UI; add objective validation for requested output composition and external delivery.
- Qualify a real authorized send to a controlled test recipient, then verify the provider message and attachment digest. Unit and simulated media tests do not establish production email delivery.
- Extend generic durable capability binding and run cross-tool, cross-account, cancellation, concurrency and recovery regression tests.
