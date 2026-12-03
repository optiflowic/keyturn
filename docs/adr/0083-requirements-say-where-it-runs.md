# 0083. The requirements always say where the deliverable runs, confirmed with the client, and the design chooses the structure from it

- Status: accepted
- Date: 2026-12-03

## Context

In the end-to-end rehearsals, `spec` went on without confirming where the deliverable will run. The rehearsal's requirements said it only in passing ("You will run it on your own small server" in "Background", and "Setting up the server, the domain, or backups" under "Out of scope"), because the request happened to say so. `design` then chose the stack and its structure (one program with a database file next to it) with no confirmed answer about the environment, although that answer decides much of it: a managed database or a file, one server or a container service, what the client has to run and back up. "Easily missed questions" in `skills/spec/SKILL.md` had "Who runs it, and what they can see of other people's data", which is about data, not the environment, and nothing made `spec` ask.

What constrains the answer:

- The client's attention is limited: `spec` proposes the most likely answer as a requirement, and asks a separate question only when no reasonable proposal exists, on one short decision card sent with the requirements ("Client attention budget" in `docs/design/documents.md`).
- Once a version of `requirements.md` is sent, it is never changed (ADR 0008). An answer that changes it needs a new version and a new approval.
- The "Look" section ([ADR 0066](0066-requirements-ask-about-the-look-once.md)) already gives the requirements a required section, confirmed with the client once, with a recommendation the client may leave to keyturn.
- Deployment stays with the human ("Delivery Scope"); keyturn builds a CI/CD setup only when the requirements ask for one. Which cloud provider or which service is used is the client's and the architect's choice, never fixed by keyturn.
- Later work builds on it: the request's scale and the proposal of the framework and structure (#214), and a deployment role (#220).

## Options considered

1. **Leave it to the request.** Nothing changes; a request that says nothing about the environment gets a structure chosen without it, as in the rehearsal.
2. **Ask about it on a card every time.** The answer is always the client's own, but every project gets one more question, also when the request already says it.
3. **A required "Where it runs" section, proposed from the request, and a card only when there is nothing to propose from.** The section is always there; when the request says enough, approving the requirements confirms the proposal; otherwise one card with a recommendation is sent with the requirements.
4. **Let the architect decide the environment in the design.** The client agrees to it with the design summary, but the requirements, which the client approves first, then do not say what the deliverable needs, and a design may be built for an environment the client cannot use.

## Decision

Option 3.

- `templates/client/requirements.md` has a required "Where it runs" section, after "Look", in every version, whether or not the request mentions it. It records:
  - **Where**, sorted by who looks after the server's system and updates, not by where it stands, since that decides what the client operates: only on the client's own computer; on a server the client manages (their own hardware, or one they rent, such as a virtual server); on managed cloud services, whose provider looks after the servers; or, for anything else, `other:` with what it runs on (for example, a device of its own, or phones as an app).
  - **Provider**: who the server is rented from, or the managed cloud provider, and whether the client already uses it (an account, services, people who know it); `not decided`, when the client leaves it to the architect; or none, on the client's own hardware.
  - **Operated by**, after delivery: the client's own people, another company, or nobody (for example, a tool run by hand).
  - **Constraints**: the client's internal rules, where data may be kept (a country or region, an approved provider), and anything else the environment must meet, or that the client named none.
  - **Decided on**: what the client confirmed and where (their request, which approving the requirements confirms, or a card's answer), that they left it to keyturn, or that it is keyturn's proposal and which card decides it.
- `spec` confirms it with the client, as it answers an unclear point: it proposes the most likely answer from the request, and approving the requirements confirms it. When the request gives nothing to propose from (it says neither where the deliverable runs nor who runs it), or when a wrong guess would change the structure a lot (for example, the client's data may have to stay in one country), `spec` asks once, on one decision card with a recommendation, sent with the requirements in the same message. The version sent proposes the recommendation, with the card named in "Decided on", and its answer is handled as the card about the look's ([ADR 0066](0066-requirements-ask-about-the-look-once.md)): the recommendation, or "leave it to you", lets the version stand; another option makes it not approved, and a new version writes the answer in. Until it is confirmed, the requirements are not approved, and nothing is designed.
- A later version keeps a confirmed answer and asks nothing new. A change to it later is a change to the requirements ("Changing requirements"), like any other. Requirements written before the section existed get it with their next version.
- `design` reads the section and chooses the structure from it: the stack, how data is kept, what the client runs, and the CI/CD setup when the requirements ask for one. It never chooses an environment the section does not allow, and says in the design summary how the environment led to the choice. With `Provider: not decided`, the architect chooses the provider with the rest of the stack, and the client agrees to it in the design summary, since it affects what they run and pay. A first design of requirements without the section stops until `spec` adds it.
- Deployment itself is still done by the human ("Delivery Scope"): the section decides what is designed, not who deploys it.

## Reasons

- The section makes the client confirm the environment before anything is designed, and the design has a confirmed input for the choices it decides most.
- Most requests say enough to propose from, as the rehearsal's did, so the common case costs the client nothing more than approving the requirements. A card is asked only where a guess could build the wrong thing.
- A card on every request (option 2) costs a question even when the request already answers it. A design that decides the environment (option 4) asks the client to agree to it only after the requirements are approved, and may be built for an environment the client cannot use.
- The fields name kinds of environment, not tools or providers, so no provider is fixed by keyturn: the client's own answer, or the architect's choice, names it.

## Consequences

- `skills/spec/SKILL.md` writes the section in every version, proposes it or asks once, and records the card's answer as for the look; `skills/design/SKILL.md` reads it in step 3, and the design summary says how it led to the choice (`templates/client/design-summary.md`).
- `docs/design/roles.md` and `docs/design/documents.md` say it.
- The worked example in `evals/requests/task-manager/example/` gets the section, proposed from the request, and its approval is recorded again with the new hashes.
- Not covered: the development environment (#133), and recording the request's scale and proposing a stack without a profile (#214, #135), which build on this section instead of asking again. Building the infrastructure and deploying as a keyturn role is #220.
