# Spec-to-Backlog user guide

**For:** tech leads and architects who turn a PRD into a Jira backlog.
**Setting the app up?** See [SETUP.md](SETUP.md).

Spec-to-Backlog reads a PRD, proposes **epics → tickets → sub-tasks**, lets you review and edit everything, shows you exactly what it will send to Jira, and then creates it. The model only proposes. Nothing reaches Jira until you click **Create** and confirm.

**Contents**
1. [The screen at a glance](#1-the-screen-at-a-glance)
2. [From PRD to Jira, step by step](#2-from-prd-to-jira-step-by-step)
3. [When a Jira run stops part-way](#3-when-a-jira-run-stops-part-way)
4. [Drafts: saving, reopening, two tabs](#4-drafts-saving-reopening-two-tabs)
5. [Settings: tuning how backlogs are proposed and created](#5-settings-tuning-how-backlogs-are-proposed-and-created)
6. [Messages you may see](#6-messages-you-may-see)
7. [Tips](#7-tips)

---

## 1. The screen at a glance

- **Header:** **Drafts** (your work), **Settings** (the rules the model and Jira use), and a line such as *Model: qwen-3.8-27b · Jira: cloud*. If it says *Jira: not configured*, you can propose and edit backlogs but not create them.
- **Step bar** on a draft: **1. Spec → 2. Epics → 3. Tickets → 4. Dry-run → 5. Results**. The current step is highlighted. Greyed-out steps are not available yet, or no longer: once a backlog has been created, only Results stays open.
- **Save indicator** next to the draft title: **Saved**, **Unsaved changes** or **Saving…**. Your work saves itself about a second after you stop typing.

## 2. From PRD to Jira, step by step

### Step 1: Spec

1. On **Drafts**, click **New draft**.
2. Paste the PRD into **PRD (markdown or plain text)**. Markdown headings and lists are fine. The draft takes its title from the PRD's first heading.
3. Choose the **Jira project**. If Jira isn't configured, type the **Jira project key** instead, for example `LM`.
4. Optionally add **Extra instructions**, for example *mobile only*, *backend only* or *no Spikes, we already decided the OCR vendor*.
5. Click **Propose epics**. This takes from a few seconds up to a minute.

> **Only the PRD you paste is used.** Nothing is read from Confluence or elsewhere. The PRD goes only to your own model server; only the approved tickets reach Jira.

### Step 2: Review the epics

You get 2–8 epics, and above them **Open questions (N)**: gaps and ambiguities the model found in the PRD. It lists them **instead of inventing requirements**. Take them to the PM. They are not sent to Jira.

For each epic you can edit the **Summary** (at most 120 characters; the counter turns red above that), the **Goal**, **In scope**, **Out of scope** and **Acceptance criteria**. Lists take one item per line. You can also:
- reorder epics with **↑** and **↓**, and **Delete** one (you're asked to confirm if it already has tickets)
- **Add epic** for something the model missed

**Get the epics right before generating tickets.** Each epic's tickets are generated from its summary, goal and scope.

Click **Generate tickets (N epics)**. Each epic is broken down separately, at the same time.

### Step 3: Review the tickets

The backlog appears as a tree: **epic → tickets → sub-tasks**.

**Above it:** a line such as *Generated with rules v4 · epics prompt v2 · tickets prompt v5 · model qwen…* says which Settings versions produced this backlog. It helps when you're comparing how a Settings change performs.

**For each epic:**
- **Epic details** opens the epic's own fields.
- **Regenerate E2** throws away that epic's tickets and asks the model again, after you confirm.
- If one epic's generation failed, it shows the error and a **Retry E2** button. The other epics keep their tickets.
- **Add ticket to E2**.

**For each ticket:**
- **Type:** Story, Task, Spike or Bug. **Points:** 1, 2, 3, 5 or 8, or none.
- **Summary**, **Description**, **Acceptance criteria** (one per line; at least one is required), and **Labels** (comma-separated).
- **Depends on (n):** tick the tickets that must be done first. Each one becomes a Jira *blocks* link: the ticket you tick *blocks* this one.
- **Sub-tasks:** **Add sub-task to E1-T1**, then edit, reorder or delete them.
- **↑ / ↓** reorder within the epic, **Move to** moves the ticket to another epic (it keeps its ID and sub-tasks), and **Delete** removes it. Deleting a ticket also removes it from other tickets' dependencies, and the app tells you how many it removed.

**Two kinds of feedback, below the tree:**

| Box | Meaning | Blocks you? |
|---|---|---|
| **Fix these before the dry-run:** | Things Jira would reject: an empty or overlong summary, a ticket without acceptance criteria. Click a line to jump to the field. | **Yes.** Dry-run stays disabled until they're fixed. |
| **Review warnings (N)** | Things worth a second look: an epic with too many tickets or none, duplicate or near-duplicate summaries, a dependency on a ticket that no longer exists, a dependency cycle (shown as *E1-T1 → E1-T2 → E1-T1*). **Go to E1-T1** jumps to it. | **No.** They're advice only. |

When you're happy, click **Continue to dry-run**.

### Step 4: Dry-run

Nothing has been written yet. This page shows **exactly** what will be sent to Jira, in order:
- **The counts:** epics, tickets, sub-tasks and links, plus the project and the **Jira issue types needed**. Check these exist in your project. If one doesn't, the run stops before creating anything (see [section 3](#3-when-a-jira-run-stops-part-way)).
- **Dependencies that will be skipped:** for example one that points to a ticket you deleted. Go back to Tickets if you want to fix it.
- **Every planned request.** Click one to see its body.
- **The review warnings** again.

Click **Create N issues in KEY**. A confirmation names the project, the number of issues and links, and any open review warnings. Accept it to start.

### Step 5: Results

- **While it runs:** *Creating issues in Jira…* with *Created x of y items*. You can reload the page or close the tab; the run carries on, and reopening the draft brings you back here.
- **When it's done:** *Completed: every item was created.* Every item has a link to its Jira issue.
- **Finding the whole batch in Jira:** every issue carries a run label like `s2b-1a2b3c4d`. Search `labels = s2b-1a2b3c4d`.

Once a run has started, the draft is **locked**, so what you see always matches what was sent. To keep working on the same backlog, for example for a second project, click **Copy into a new draft**.

## 3. When a Jira run stops part-way

Issues are created one at a time, and the run stops at the first problem. **Resume never creates duplicates:** items already created are skipped, and an issue whose creation answer got lost is found again by its run label instead of being created twice.

| Results says | What happened | What to do |
|---|---|---|
| *Nothing was created: the Jira project is not ready for this backlog.* | Before writing anything, the app found a problem, for example 'Project LM has no issue type "Spike" (change Settings → Jira mapping → Spike …)'. | Fix it in **Settings → Jira mapping** (for example Spike → `Task`), then click **Resume**. A run that created nothing always uses the current mapping. |
| *Stopped before the end. …* with an error on one item | Jira rejected that item, for example a field that isn't on the issue type's create screen, or a permission problem. | If you fixed the cause in Jira (a permission or screen), click **Resume**. If you fixed it in **Settings → Jira mapping**, click **Resume with current mapping (vN)**. |
| *Stopped before the end.* after a server restart | The service restarted mid-run. | Click **Resume**. |

**Why are there two Resume buttons?** A run keeps the Jira mapping it started with (the line *Jira mapping: v3* on Results), so that someone else editing Settings can't change a half-finished run by accident. **Resume with current mapping (vN)** appears only when the mapping has changed since. Use it when *you* changed the mapping to fix this run. Results then shows both versions, for example *Jira mapping: v3 → v4*.

## 4. Drafts: saving, reopening, two tabs

- **Saving is automatic.** If you try to leave the page with unsaved changes, the browser warns you.
- **Reopening:** the **Drafts** list shows every draft with its project, step and last change, newest first. Click a title to continue exactly where you were.
- **Deleting a draft** asks for confirmation. Issues already created in Jira are not affected, and neither is the run record.
- **Two tabs, or two people, on one draft:** if your save finds a newer version, autosave stops and you're asked to choose:
  - **Load the newer version (discard my edits)**
  - **Overwrite it with my version**

  Nothing is overwritten silently.

## 5. Settings: tuning how backlogs are proposed and created

**Settings** (in the header) has five tabs:

| Tab | What it controls |
|---|---|
| **Breakdown rules** | Your team's conventions, for example *a story fits one sprint, at most 8 points*, *technical work is a Task*, *unknowns are a Spike*. They go into both prompts. **The first thing to adjust.** |
| **Epics prompt** | The instructions for proposing epics (step 2). |
| **Tickets prompt** | The instructions for breaking one epic into tickets and sub-tasks (step 3). |
| **Jira mapping** | Your Jira's issue type names (Epic, Story, Task, Spike, Bug, Sub-task), the **Story points field**, the **Epic Link** and **Epic Name** fields (Data Center), the **Link type** (usually *Blocks*), and **Default labels** added to every issue. |
| **Review checks** | **Maximum tickets per epic** (default 12) and **Near-duplicate similarity** (0.5–1.0, default 0.85; higher means fewer, closer matches). They only affect warnings. |

**Changing something:**
1. Edit, then fill **Your name**; the browser remembers it. A **Note (optional)** helps others later, for example *stories max 5 points*.
2. Click **Save as version N**. It applies **immediately** to everyone's *next* proposal or run. Running runs keep their mapping, see [section 3](#3-when-a-jira-run-stops-part-way).
3. Changed your mind before saving? **Discard changes**.

**History, compare, undo:** each tab lists every version with its author, time and note.
- **View** shows a version's content.
- **Diff with previous** and **Diff with active** show the changes: added lines marked **+**, removed lines **−**.
- **Restore** makes an old version current again, after you confirm. It's saved as a *new* version, so nothing is ever lost.

**What gets refused (nothing is saved, and your edit stays on the screen):**
- **A prompt missing a required placeholder, or using an unknown one.** The prompt tabs list the allowed placeholders: `{{rules}}`, `{{schema}}` and, for tickets, `{{epic}}` are required. The PRD itself is never put into the prompt; it is sent separately.
- **A malformed field ID.** It must look like `customfield_10016`, or be empty.
- **Someone saved first.** You're shown their version and can load it.

**Tuning tips:**
- Change one thing at a time. Note what you're trying to fix, then try the same PRD again. The *Generated with …* line on the Tickets step tells you which versions you're looking at.
- Change the **breakdown rules** before the prompts. Most "wrong size" or "wrong type" problems are a rule.
- If proposals get worse, **Restore** the previous version.

## 6. Messages you may see

| Message | Meaning and what to do |
|---|---|
| *The PRD is too large for the model's context window.* (with the token numbers) | Shorten the PRD, for example by removing appendices or long tables, or split it into separate drafts by area. |
| *The model returned an answer that does not match the backlog format, even after one retry.* | Click again; it usually works. Extra instructions can help. The model's raw answer is available under **Raw model output** if you're curious. |
| *The model server is unavailable.* | The model server can't be reached or is overloaded. Try again later and tell whoever runs the app. Your draft is safe. |
| *Jira is not configured. Missing settings: …* | Creating isn't possible on this installation. Tell whoever runs the app. |
| *Jira returned an error.* | For example expired credentials or a missing permission. Tell whoever runs the app. |
| *This draft was changed in another tab or by someone else.* | See [section 4](#4-drafts-saving-reopening-two-tabs). |
| *Cannot reach the backend.* (banner) | The service is down or restarting. Click **Retry** in a moment. |
| *Something went wrong on this screen.* | Click **Reload**. Your work is saved on the server. |
| *… Reference: 3f9a1c2b7d10* | Give this reference to whoever runs the app. It identifies the exact request in the logs. |

## 7. Tips

- **Give the model a good PRD.** Clear goals, scope and non-goals produce better epics. Missing information becomes **open questions**: answer them with the PM, update the PRD, and propose again in a fresh draft.
- **Use extra instructions** for one-off steering (*web only*, *split by platform*). Use **breakdown rules** for anything that should always apply.
- **Review in order:** epics first, then tickets. Regenerating an epic replaces its tickets, including your edits to them.
- **Read the warnings, then decide.** A *near-duplicate* is sometimes two genuinely different tickets. A *dependency cycle* is almost always a mistake.
- **Check the dry-run's issue types** against your project before creating. It's the most common cause of a run stopping.
- **Trying things out?** Use a test project first. Issues are easy to find again by their `s2b-…` run label.
