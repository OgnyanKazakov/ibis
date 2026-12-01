# Prompts

Seed versions of the LLM system prompts:

- `epics.md`: Pass 1, which turns the spec into 2–8 epics plus open questions.
- `tickets.md`: Pass 2, which turns one epic into tickets with sub-tasks plus open questions.

Both are adapted from Atlassian's Apache-2.0 spec-to-backlog skill (see `NOTICE`).

**Editing.** The files are re-read on every proposal, so a change applies to the next run without a restart. Use only these placeholders:

| Placeholder | Filled with | Prompts |
|---|---|---|
| `{{rules}}` | `rules/breakdown.md` | both |
| `{{schema}}` | JSON Schema of the expected response, with field descriptions | both |
| `{{extra_instructions}}` | the TL's extra instructions, or "(none)" | both |
| `{{epic}}` | the target epic as JSON | tickets |
| `{{other_epics}}` | the other epics' IDs and summaries | tickets |

An unknown placeholder fails the request. `<!-- HTML comments -->` are stripped before sending. The spec text is never put into the template: it is sent as the user message.

These files are only the **first version**. Once the Settings UI exists (milestone 4), architects edit prompts there, and the edits are versioned in SQLite.
