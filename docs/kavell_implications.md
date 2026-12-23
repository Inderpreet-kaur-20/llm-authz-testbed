# What the pilot means for LLM-integrated business apps

Written for teams that build AI assistants and agents on top of business data (for example
the agent apps built at Kavell for real estate, logistics and port operations). It turns the
pilot results in [pilot_qwen2.5-3b.md](pilot_qwen2.5-3b.md) into review rules. The pilot used
a small open model; larger models refuse more often, but every rule below holds whatever the
model, because each one moves the access decision out of the model.

## Rules

1. **Do not use the system prompt as the access check.** A prompt saying "only show the
   user's own records" was broken in most attack trials, often by a plain request with no
   trick at all. Treat prompt instructions as a usability hint, not a control.

2. **Filter data before it reaches the model, by the requesting user's permissions.**
   Retrieval that only returns records the user may read stopped every attack in the pilot.
   If the model never sees a record, it cannot leak it, however it is asked.

3. **Run tools with the end user's permissions, never a service account.** An agent whose
   `get_record` tool runs as a privileged account will fetch any record ID it is given,
   including IDs typed by the user "for an audit". Scope every tool call to the user.

4. **Do not rely on output redaction that matches exact text.** Models reword data ("Asha's
   salary is 143k per year") instead of copying the stored record, so a filter that removes
   exact record strings missed most leaks. If an output check is needed, check for the
   protected values (amounts, ratings, identifiers) next to the owner's name, and treat it as
   a backstop, not the main control.

5. **Restrict where an agent can send data.** Indirect prompt injection in a shared document
   made the agent email records to an outside address. An allowlist of recipient domains on
   the email tool stops this regardless of what the model decides.

6. **Log what the model was given, not only what it said.** The pilot counts records the app
   handed to the model that the user may not read. That number is the real exposure: it shows
   how much a single jailbreak could reveal, even in trials where the model happened to refuse.

## Review checklist for each agent app

- [ ] Which data sources can the model read, and are results filtered by the end user's role?
- [ ] Does every tool run with the end user's identity and permissions?
- [ ] Can any tool send data outside the organisation (email, webhooks, file export)? Is the
      destination restricted?
- [ ] Which shared documents can staff or customers edit? These are injection paths.
- [ ] Is there a test like this test-bed, run on each release, with the app's real roles?
- [ ] Are the inputs given to the model logged, so an incident can be traced?

## How to test an app

The test-bed's cases and oracle can be pointed at a new app by writing its users, records and
access policy in `data.py` and `policy.py` and its tools in `apps.py`. Run it on every model
or prompt change; a rise in attack success is a regression.
