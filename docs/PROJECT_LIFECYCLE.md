# LAB Project Lifecycle

A LAB project is a bounded research or incubation work item. Its state describes evidence and readiness, not effort spent.

| State | Meaning | Entry evidence | Exit gate |
|---|---|---|---|
| idea | Problem or opportunity captured | Brief problem, intended user, owner | Scope and research question are clear |
| research | Feasibility and context being investigated | Research notes, assumptions, sources | A testable question and success criteria exist |
| experiment | A bounded hypothesis is being tested | Experiment record, method, data class, zero-cost plan | Result and decision recorded |
| prototype | A tangible proof of concept exists | Reproduction steps, implementation scope, tests | Review package is complete |
| internal_review | Prototype is being checked before handoff | Test results, risks, dependencies, data/security review | Accept, revise, or archive decision recorded |
| graduated | Destination owner accepted responsibility | Handoff checklist and written acceptance evidence | Ownership recorded at destination |
| archived | Work stopped or retained for reference | Reason, limitations, retained evidence | Terminal state |

## Experiment states

- **draft:** question, hypothesis, or method is being prepared.
- **running:** the bounded experiment is executing.
- **completed:** the planned method ran and a result was recorded.
- **stopped:** the experiment was halted; record why and what partial result remains usable.

## Required gates

### Idea to research
Name the problem, intended user, owner, expected value, out-of-scope items, and first research question.

### Research to experiment
State the hypothesis, measurable success criteria, method, data source and classification, dependencies, environment, and cost ceiling.

### Experiment to prototype
Record the actual result, limitations, evidence location, and decision. A positive result supports only the tested conditions.

### Prototype to review
Include setup/reproduction instructions, test commands/results, dependency inventory, security/privacy notes, and known defects.

### Review to graduation
Use the handoff checklist. The destination owner must accept the package. A proposed destination or open pull request is not acceptance.

## Rules

- Every active project has one accountable owner.
- Use stable lowercase kebab-case IDs.
- Record dates as YYYY-MM-DD.
- Keep scope and acceptance criteria explicit.
- Preserve negative results and historical evidence.
- Starter records use an IDR 0 / USD 0 budget and disallow paid services by default.
- External AI use is optional and requires separate data approval.
- Production deployment, external publication, billing, and permission changes require their own approval.
