# Spec Delta

## ADDED Requirements

### Requirement: Provenance shown
The Tickets step SHALL show which versions generated the backlog: the rules version, the epics and tickets prompt versions, and the model, taken from the draft's latest proposal records. If later records used different versions for some epics, it SHALL say so.

#### Scenario: Versions on the Tickets step
- **WHEN** a draft's epics were proposed with rules v4 and epics prompt v2, and its tickets with tickets prompt v5, on model "qwen"
- **THEN** the Tickets step reads "Generated with rules v4 · epics prompt v2 · tickets prompt v5 · model qwen"

#### Scenario: Mixed versions
- **WHEN** E2's tickets were regenerated after the tickets prompt changed from v5 to v6
- **THEN** the Tickets step says that the tickets prompt versions differ between epics (v5, v6)

### Requirement: Resume with the current mapping
When a stopped run's mapping version differs from the active Jira mapping version, the Results step SHALL offer, next to Resume, a "Resume with current mapping (vN)" action that resumes using the active mapping. The Results step SHALL show the mapping versions the run used.

#### Scenario: Mapping fixed after a failure
- **WHEN** a run is `partial` with mapping v1 and the active mapping is v3
- **THEN** the Results step shows "Resume" and "Resume with current mapping (v3)", and choosing the second resumes with v3
