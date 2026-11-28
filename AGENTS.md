# AIQuantTradingResearch contributor instructions

Follow repository governance, including `docs/governance/REPOSITORY_LF_LINE_ENDINGS_POLICY.md`.

For every Codex or AI-authored change:
- Write all new and modified text files as UTF-8 with LF (`\n`) line endings, including PowerShell, Markdown, source code, configuration and test files.
- Respect root `.gitattributes`; do not generate CRLF or mixed line endings.
- Run `git diff --check` and separately check changed text files for CRLF before committing or opening a PR.
- Do not reformat unrelated files or change historical artifacts solely to normalize line endings.
- Preserve existing governance, release boundaries, and scoped approval requirements.

## Mandatory GitHub coordination and evidence reporting

This protocol applies to Codex Local, Codex Cloud and other AI-assisted repository work. GitHub is the authoritative coordination and evidence platform; session completion alone does not establish acceptance.

- Before execution, refresh main, record its exact commit SHA, and read the assigned issue, applicable authorization comments, relevant PRs, and governing documents. Verify the authorized scope and dependencies; stop and report conflicting or missing authority.
- For authorized implementation, use a dedicated branch and PR, preserving scoped file ownership. For review-only work, do not modify implementation branches or files.
- Publish complete execution evidence to the corresponding PR or issue. For independent reviews, publish an ordinary comment on each reviewed PR, identifying the reviewed head SHA; do not substitute a formal approval. For work without a PR, use the assigned issue. Avoid duplicate reports and link shared evidence where appropriate.
- Include issue and PR identifiers, baseline and exact implementation or reviewed commit SHAs, scope and governance compliance, findings by severity, PASS/FAIL/BLOCKED recommendation, exact validation commands, exit codes, test counts and results, and remaining blockers, owner decisions and downstream readiness.
- Include root .gitattributes compliance, git diff --check, and an independent byte-level check of changed text for strict UTF-8, CRLF and bare CR, including PowerShell where applicable. Distinguish checks actually executed from checks not executed.
- Clearly distinguish independently verified evidence, reported evidence and unavailable evidence. Do not claim acceptance, successful CI, runtime qualification or infrastructure verification without supporting evidence.
- Verify publication by retrieving the posted evidence and return direct GitHub URLs in the final session response. If GitHub access or publication fails, report the failure explicitly and return the complete evidence in the session response for manual handoff.
- Evidence publication is not authorization to merge, formally approve, close issues, change governance, authorize downstream work, install dependencies or perform infrastructure changes. Existing scoped authority and explicit owner approval requirements remain controlling. Do not publish secrets or sensitive data.
- Before archiving a completed session, preserve material execution and review evidence in GitHub and confirm the relevant acceptance decision. Keep unresolved work available for corrections.
