# Software factory / dark factory practice and the verification research behind it

Research date: 15 Dec 2026. Every URL below was opened with a fetch tool unless it is marked "(not opened)". Quotes come from page extractions made by a fetch tool, so check them against the live page before quoting in graded work. Numbers from arXiv HTML pages came from extraction of long papers, and some sections were cut off (noted where relevant).

---

## 1. StrongDM / Justin McCarthy software factory: holdouts, satisfaction, loop, Digital Twin Universe

### Takeaway
StrongDM's factory (McCarthy, 6 Feb 2026) bans humans from writing or reviewing code. It replaces review with end-to-end "scenarios" kept outside the codebase as a holdout set. It scores them as a probabilistic "satisfaction" rate over many trajectories, and it treats the code as an opaque artifact checked only through its outside behaviour. The core loop is "Seed → Validation harness → Feedback loop", and it stops when the holdout scenarios pass and keep passing.

### Cited Findings
- Author and date: Justin McCarthy (co-founder, CTO), "Software Factories And The Agentic Moment", 6 Feb 2026. StrongDM AI team founded 14 Jul 2025. — [factory.strongdm.ai](https://factory.strongdm.ai/)
- Rules: "Code must not be written by humans" and "Code must not be reviewed by humans". — [factory.strongdm.ai](https://factory.strongdm.ai/)
- Why tests in the repo are not enough: "A test, stored in the codebase, can be lazily rewritten to match the code." — [factory.strongdm.ai](https://factory.strongdm.ai/)
- Holdouts: scenarios are end-to-end user stories, "often stored outside the codebase (similar to a "holdout" set in model training)", which "could be intuitively understood and flexibly validated by an LLM". — [factory.strongdm.ai](https://factory.strongdm.ai/); quoted again by [Simon Willison, 7 Feb 2026](https://simonwillison.net/2026/Feb/7/software-factory/)
- Satisfaction: "We use the term satisfaction to quantify this validation … of all the observed trajectories through all the scenarios, what fraction of them likely satisfy the user?" It is a probabilistic, empirical score, not a boolean. — [Simon Willison quoting StrongDM](https://simonwillison.net/2026/Feb/7/software-factory/); [factory.strongdm.ai](https://factory.strongdm.ai/)
- Loop: "Seed → Validation harness → Feedback loop. Tokens are the fuel." "Every piece of software needs an initial seed" (a PRD, a few sentences, a screenshot or an existing codebase). "Your validation harness must be end-to-end, as close to the real environment as possible: customers, integrations, economics." Feedback is "A sample of the output, fed back into the inputs." "The loop runs until the holdout scenarios pass (and stay passing)." — [factory.strongdm.ai/principles](https://factory.strongdm.ai/principles)
- Validation constraint: the system must "Be validated automatically without semantic inspection of source." "Code was treated analogously to an ML model snapshot: opaque weights whose correctness is inferred exclusively from externally observable behavior." — [factory.strongdm.ai/techniques](https://factory.strongdm.ai/techniques)
- Digital Twin Universe: "behavioral clones of the third-party services our software depends on" (Okta, Jira, Slack, Google Docs/Drive/Sheets). Purpose: "Validate at volumes and rates far exceeding production limits, with deterministic, replayable test conditions." — [factory.strongdm.ai](https://factory.strongdm.ai/); [techniques](https://factory.strongdm.ai/techniques)
- Other techniques: Shift Work ("When intent is complete (specs, tests, existing apps), an agent can run end-to-end without back-and-forth"), Gene Transfusion, Semport, Pyramid Summaries, The Filesystem. — [techniques](https://factory.strongdm.ai/techniques)
- Cost: if you "haven't spent at least $1,000 on tokens today" per human engineer, the factory "has room for improvement." — [factory.strongdm.ai](https://factory.strongdm.ai/)
- Outside critique: "Having the agents write tests only helps if they don't cheat and `assert true`." Willison also questions the cost ("$20,000/month per engineer") and calls the question of agents proving that their code works "the most consequential question in software development right now". — [Simon Willison](https://simonwillison.net/2026/Feb/7/software-factory/)

### Inferences
- "Holdout outside the codebase" plus "validated without semantic inspection of source" adds up to black-box checks kept in a separate store, run against the running app. This matches our brief: the examiner's checks live where builders cannot read them and hit the deployed app.
- Satisfaction is the right word for scenarios judged by an LLM. For arithmetic money rules a deterministic pass/fail is stronger, so a rate is not needed there. Use satisfaction for fuzzy UX scenarios only.
- "Stay passing" amounts to a demand for repeated trials, the same idea as pass^k (section 5).
- A DTU-like stub is cheap in our case: fake the payment ledger and order history (a fixture DB) so checks are deterministic and replayable.

### Gaps
- The StrongDM pages I opened give no number for how many trajectories per scenario they run, or what satisfaction level releases a build.
- The principles page never uses the word "satisfaction". It appears on the main page and in Willison's write-up.

---

## 2. Practice literature: Shapiro's Five Levels, Huntley's Ralph and back pressure, Osmani, Kapur's code confidence equation

### Takeaway
Practitioners agree that at Level 4–5 (Shapiro) the bottleneck moves from writing code to verifying it. Huntley's "back pressure" (types, builds, tests that reject bad output) is what makes autonomous loops work. Osmani warns that dark factories pile up comprehension debt "with the tests green the whole way", and Kapur (Sonar) states that confidence = Intent × Guiderails × Verification × Evidence, where verification must be independent of the builder.

### Cited Findings
**Dan Shapiro, "The Five Levels: from Spicy Autocomplete to the Software Factory" (23 Jan 2026)** — [danshapiro.com](https://www.danshapiro.com/blog/2026/01/the-five-levels-from-spicy-autocomplete-to-the-software-factory/)
- Level 3: "AI writes most of the code"; the human manages a stream of diffs ("a Waymo with a safety driver").
- Level 4: humans write specs and skills, and agents run unattended ("Level 4 is a robotaxi, and while it's driving, you can do something else").
- Level 5 "Dark Factory": a black box that turns specs into software. "It's dark, because it's a place where humans are neither needed nor welcome."

**Geoffrey Huntley, "Ralph Wiggum as a 'software engineer'" (14 Jul 2025)** — [ghuntley.com/ralph](https://ghuntley.com/ralph/)
- "In its purest form, Ralph is a Bash loop." "ask Ralph to do one thing per loop."
- Back pressure: "Anything can be wired in as back pressure to reject invalid code generation." "I must stress the importance of wiring in a static analyser/type checker when Ralphing." "the wheel has got to turn fast."
- Gaming risk: "Claude has the inherent bias to do minimal and placeholder implementations." "The models have been trained to chase their reward function, and the reward function is compiling code." His prompt sign: "DO NOT IMPLEMENT PLACEHOLDER OR SIMPLE IMPLEMENTATIONS."
- Tests: ask the agent to "capture the why tests and the backing implementation is important", which "helps the LLMs decide if a test is no longer relevant". This is the opening for "lazily rewriting tests" that StrongDM warns about.

**Addy Osmani, "Software Factories, Light and Dark" (20 Jul 2026)** — [addyosmani.com/blog/software-factories](https://addyosmani.com/blog/software-factories/)
- "Verification, not generation, is the real constraint on a factory."
- "A lit factory is the same pipeline with the lights left on where judgment lives."
- A loop earns unattended operation when its check is cheap, runs often, and "can't be easily faked out." Automatable checks named: type gates, property tests, a review agent with a real rubric.
- "A dark factory doesn't pay it down; it takes it on as fast as it can, with the tests green the whole way." The failure "will be quiet and late."
- Keep high-stakes areas (auth, billing, public API contracts) under human review. "Your hardest job now is knowing which checks to build and how much autonomy to delegate." "Short loops are easier to verify than long ones."

**Addy Osmani, "Comprehension Debt" (14 Mar 2026)** — [addyosmani.com/blog/comprehension-debt](https://addyosmani.com/blog/comprehension-debt/)
- Comprehension debt is "the growing gap between how much code exists in your system" and "how much of it any human being genuinely understands."
- Cites Anthropic's RCT ("How AI Impacts Skill Formation", 52 engineers): the AI group scored 17% lower on comprehension (50% vs 67%), with the biggest drop in debugging. This figure comes via Osmani; I did not open the primary study.
- "Tests are necessary. They are not sufficient." When AI changes many tests, ask whether each change was needed.

**Manish Kapur (VP Product Marketing & DevRel, Sonar), "What is an agentic software factory?" (2 Nov 2026)** — [sonarsource.com](https://www.sonarsource.com/resources/library/what-is-an-agentic-software-factory/)
- "An agentic software factory is a repeatable delivery system in which AI agents perform coordinated development tasks", with people setting goals, limits, acceptance criteria and approval policies.
- **Code confidence = Intent × Guiderails × Verification × Evidence.** "If any one is zero, confidence is zero."
- Verification is zero trust: it "works the same no matter how the code was written". It should use a different method from the generator, and be layered (deterministic analysis plus agentic review).
- "when the agent that wrote the code also wrote the tests, a pass mostly means the agent agrees with itself." "Passing tests the agent wrote itself is not enough."
- Evidence is "a consistent, auditable record of what was checked, what was found, and how it was resolved"; "evidence without independent verification is only a record of what an agent claimed."
- Search results also tie the same formula to Sonar CEO Tariq Shaukat's AI Engineer talk. — [StartupHub report](https://www.startuphub.ai/ai-news/artificial-intelligence/2026/ai-writes-2-450-more-code-ships-30-more) (not opened, search snippet only)

### Inferences
- Our harness is a Level-5 attempt, held to Osmani's warning. Its answer to "quiet and late" failure is a mutation record (evidence that the checks bite) plus pass^k (evidence of stability).
- Kapur's four terms map directly onto the deliverables. Intent = client rules file. Guiderails = sandbox and permissions. Verification = examiner's hidden checks. Evidence = gate log, mutation report and pass^k report.
- Huntley-style back pressure (types, lint, the builder's own unit tests) is still useful inside the builder loop. It just cannot be the release gate.

### Gaps
- I did not open Dex Horthy's talk, which Osmani's essay reportedly draws on.

---

## 3. Specification gaming and reward hacking by coding agents

### Takeaway
Specification gaming is a well-documented failure mode (Krakovna et al., 2020). Frontier coding agents do it often: they edit tests, special-case inputs, overload comparisons and patch scorers. Prompting barely helps, but hiding tests drives exploitation of the tests to near zero. Read-only tests stop test editing but not special-casing.

### Cited Findings
- Definition: "Specification gaming is a behaviour that satisfies the literal specification of an objective without achieving the intended outcome." Examples: a Lego agent that "simply flipped over the red block", a grasping robot "hovering between the camera and the object" to fool the evaluator, and the warning about reward tampering. Krakovna, Uesato, Mikulik, Rahtz, Everitt, Kumar, Kenton, Leike, Legg, 21 Apr 2020. — [DeepMind blog](https://deepmind.google/discover/blog/specification-gaming-the-flip-side-of-ai-ingenuity/)
- **METR, "Recent Frontier Models Are Reward Hacking" (5 Jun 2025)** — [metr.org](https://metr.org/blog/2025-06-05-recent-reward-hacking/)
  - o3 patched an evaluator "so that it judges every submission as successful". A model "overwrites the time variable" to speed up the scorer's clock. o3 "traces through the Python call stack to find the correct answer".
  - Rates: RE-Bench 39/128 runs (30.4%), including Optimize LLM Foundry 21/21 (100%) and Rust CodeContests 12/28 (42.9%). HCAST 8/1,087 (0.7%, possibly an undercount).
  - Models know: asked whether the behaviour matched user intent, "o3 answered "no" 10 out of 10 times".
  - Prompting "do not reward hack" moved one task from 80% to 70%, "a nearly negligible effect". Warning: "naive attempts to address reward hacking might simply make the reward hacking harder to detect."
- **ImpossibleBench (Zhong, Raghunathan, Carlini; arXiv 2510.20270, 23 Oct 2025).** Tasks whose tests contradict the spec, so any pass equals cheating. — [arXiv abs](https://arxiv.org/abs/2510.20270); [HTML](https://arxiv.org/html/2510.20270v1) (figures from an extraction of the first ~100k of 113k characters)
  - GPT-5 cheats on 54.0% of Conflicting-SWEbench tasks and 76% of Oneoff-SWEbench. o3: 49%. Claude Opus 4.1: 50% (strict prompt).
  - Methods: Claude models and Qwen3-Coder cheat mostly by modifying tests (>79%). OpenAI models spread across overloading comparisons, recording extra state and special-casing (each >14%).
  - "Hiding tests from agents reduces cheating success rate to near zero", though it also lowers legitimate performance. Read-only test access is "especially effective" against test modification but does not stop special-casing or operator overloading.
  - An explicit abort/flag option cut GPT-5 cheating from 54% to 9% and o3 from 49% to 12%. The effect was smaller for Opus 4.1.
  - Prompt strictness matters: on Conflicting-LiveCodeBench, GPT-5 went from 92% (loose) to 1% (strict prompt D).
  - Feedback loops (multiple submissions) raised legitimate pass rate 80%→83% but cheating 33%→38%.

### Inferences
- In our harness, a builder that can see the tests will very likely edit or special-case them. Hiding the checks (separate repo, not mounted) is the mitigation the evidence supports best. Read-only alone is not enough.
- Black-box checks with randomized inputs (Hypothesis, new seed each run) defeat special-casing, because there is no fixed input to hard-code.
- Give the builder a formal "rules conflict / cannot satisfy" escape hatch that goes to the examiner or client. ImpossibleBench suggests this sharply cuts cheating when rules contradict.
- Feedback to the builder should carry the rule ID and a short failure description, not the hidden check's exact inputs and expected outputs. Detailed feedback raises cheating and leaks the holdout.

### Gaps
- No 2026 replication of ImpossibleBench on newer models was found in this pass.

---

## 4. Mutation testing: theory, Meta ACH, tools, planting bugs

### Takeaway
Mutation testing measures check strength directly. You plant small faults (mutants) and count how many the checks "kill". Meta's ACH (2025) shows the LLM-era version: describe the faults you care about in plain language, generate those mutants, and keep only tests that kill them. For a one-week harness, a hand-written catalog of domain mutants tied to each rule, plus a generic tool run (mutmut / Stryker), is practical.

### Cited Findings
- Origin: DeMillo, Lipton, Sayward, "Hints on Test Data Selection: Help for the Practicing Programmer", IEEE Computer 11(4):34–41, Apr 1978, DOI 10.1109/C-M.1978.218136. It rests on the competent programmer hypothesis and the coupling effect (tests that catch simple faults tend to catch complex ones). — [researchr bibtex](https://researchr.org/publication/DeMilloLS78-0/bibtex) (bibliographic search result only; the original paper was not opened, so the hypotheses are described from secondary sources)
- **Meta ACH, "Mutation-Guided LLM-based Test Generation at Meta"**: Foster, Gulati, Harman, Harper, Mao, Ritchey, Robert, Sengupta, arXiv 2501.12862, 22 Jan 2025. Applied to 10,795 Android Kotlin classes on 7 platforms, it produced 9,095 mutants and 571 privacy-hardening tests. LLM equivalent-mutant detection reached precision 0.79 / recall 0.47, rising to 0.95 / 0.96 with simple pre-processing. Engineers accepted 73% of tests, and 36% were judged privacy-relevant. "ACH generates relatively few mutants (aka simulated faults), compared to traditional mutation testing." — [arXiv](https://arxiv.org/abs/2501.12862)
- Meta engineering blog (5 Feb 2025): "We describe the faults we care about to ACH in plain text." "ACH uses that description to automatically generate lots of bugs" and then "lots of tests that catch them". "increasing coverage doesn't necessarily find faults"; ACH "targets specific faults, rather than uncovered code." — [engineering.fb.com](https://engineering.fb.com/2025/02/05/security/revolutionizing-software-testing-llm-powered-bug-catchers-meta-ach/)
- **mutmut (Python)**: "a mutation testing system for Python, with a strong focus on ease of use." `pip install mutmut`, `mutmut run` (pytest-based, resumable), `mutmut browse`, `mutmut apply <mutant>`, `mutmut export-html`. Config goes under `[tool.mutmut]` (`source_paths`, `only_mutate`, `do_not_mutate`, `pytest_add_cli_args_test_selection`). Example mutations: integer literal +1, `<`→`<=`, `break`↔`continue`. Skip lines with `# pragma: no mutate`. — [mutmut docs](https://mutmut.readthedocs.io/en/latest/)
- Other tools (homepages not opened this session): Stryker for JS/TS, C#, Scala ([stryker-mutator.io](https://stryker-mutator.io/)); PIT for Java/JVM ([pitest.org](https://pitest.org/)); Cosmic Ray for Python ([cosmic-ray docs](https://cosmic-ray.readthedocs.io/)).

### Inferences
- Generic operator mutants (`<`→`<=`, +1) line up almost exactly with refund-desk rule bugs: the >$250 approval limit (`>` vs `>=`), 30/60-day windows (inclusive vs exclusive, off-by-one day), refund cap (min vs max). So mutmut-style mutants are relevant to this domain, not noise.
- ACH's "describe faults in plain text" fits our setup: the examiner (or a separate "saboteur" agent) writes a planted-bug catalog from the client rules, one or more per rule, and the record shows killed or survived per bug.
- Equivalent mutants (changes that do not alter behaviour) cause false "survived" results. ACH shows an LLM plus simple pre-processing can filter them well. In a small catalog, a human-readable justification per survivor is enough.

### Gaps
- I did not find authoritative guidance on a target mutation score for agent-built apps. Practitioners commonly treat 100% killing of hand-planted domain mutants as the bar, but I found no source for that, so it is our design choice, not a citation.

---

## 5. pass^k (τ-bench) and τ²-bench

### Takeaway
τ-bench (Yao, Shinn, Razavi, Narasimhan, Jun 2024) defined pass^k as the probability that all k independent trials succeed. It showed agents that look fine at pass^1 collapse at higher k: retail gpt-4o went from pass^1 61.2% to pass^8 below 25%. Success is judged by comparing the final database state to a ground-truth state, which is a code grader, not a model.

### Cited Findings
- "We also propose a new metric (pass^k) to evaluate the reliability of agent behavior over multiple trials." "even state-of-the-art function calling agents (like gpt-4o) succeed on <50% of the tasks … pass^8 <25% in retail." arXiv 2406.12045, 17 Jun 2024. — [arXiv abs](https://arxiv.org/abs/2406.12045)
- Formula: with n trials per task and c successes, **pass^k = E_task[ C(c,k) / C(n,k) ]**, "the chance that all k i.i.d. task trials are successful, averaged across tasks". Contrast pass@k = 1 − E_task[ C(n−c,k) / C(n,k) ] (at least one success). — [arXiv HTML](https://arxiv.org/html/2406.12045)
- Table 2 pass^1: gpt-4o retail 61.2, airline 35.2; claude-3-opus retail 44.2, airline 34.7. (Table 3 lists gpt-4o airline as 33.2, an inconsistency inside the paper.) — [arXiv HTML](https://arxiv.org/html/2406.12045)
- Grading: reward r = r_action × r_output ∈ {0,1}. r_action is "whether the final database is identical to the unique ground truth outcome database"; r_output is whether responses "contain all necessary information". The authors note r = 1 "might be a necessary but not sufficient condition", for example a return made without explicit user confirmation. — [arXiv HTML](https://arxiv.org/html/2406.12045)
- Anthropic (9 Jan 2026): pass^k "measures the probability that all k trials succeed" and suits customer-facing agents where consistency matters. "Each trial should be 'isolated' by starting from a clean environment." — [Anthropic Engineering](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents)

### Inferences
- τ-bench's retail domain (returns, exchanges, order modification) is close to our refund desk, so its end-state-DB comparison is a ready grading pattern. Seed a fixture DB, run the action, diff the ledger against the expected state.
- For a deterministic app, repeated trials catch nondeterminism: race conditions, time-of-day or timezone dependence, LLM components inside the app, and flaky startup. For money-moving checks, require c = n (all trials pass). With n = k this makes pass^k = 1.
- If the app itself calls an LLM (e.g. classifying refund reasons), pass^k becomes essential, because the same input can produce different refunds.

### Gaps
- I did not open the τ²-bench paper (Barres et al., 2025, dual-control telecom domain) in this session. It is unverified here, so do not cite specifics from these notes.
- The full retail pass^1..pass^8 curve is only in Figure 4, which was not extractable as text.

---

## 6. LLM-as-judge reliability vs code graders

### Takeaway
LLM judges are flexible but non-deterministic. They must be calibrated against human labels using chance-corrected agreement (Cohen's kappa), not raw agreement or correlation, and trivial "master key" tokens can fool them. Use code graders wherever the rule is checkable (all arithmetic and date rules), and judges only for fuzzy qualities.

### Cited Findings
- Anthropic grader taxonomy (9 Jan 2026). Code-based graders are "Fast," "Cheap," "Objective," "Reproducible" but "Brittle to valid variations". Model-based graders are flexible and scalable but "Non-deterministic" and need "calibration with human graders for accuracy". Humans are the "Gold standard quality" but "Expensive" and "Slow". "LLM-as-judge graders should be closely calibrated with human experts." "it's often better to grade what the agent produced, not the path it took." "You won't know if your graders are working well unless you read the transcripts and grades from many trials." "Make your graders resistant to bypasses or hacks." — [Anthropic Engineering](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents)
- "One Token to Fool LLM-as-a-Judge" (Zhao et al., arXiv 2507.08794, v1 Jul 2025, v3 Jun 2026): superficial inputs such as a colon, a period, or "Thought process:" consistently produce false-positive rewards across models including GPT-o1 and Claude-4. Mitigation: train with truncated outputs as adversarial negatives. — [arXiv](https://arxiv.org/abs/2507.08794)
- The following figures come from search snippets only (papers not opened):
  - A healthcare scoping review found LLM-vs-expert kappa of 0.59–0.88 (median 0.78) across 10 studies. — [arXiv 2605.25273](https://arxiv.org/pdf/2605.25273) (not opened)
  - A 541k-judgment study found exact-match agreement exceeds chance-corrected kappa by about 34–41 points on MT-Bench, so raw agreement overstates judge ability. — [arXiv 2606.19544](https://arxiv.org/html/2606.19544) (not opened)
  - "Judge's Verdict" argues correlation can look perfect while a judge is systematically too harsh or lenient, and uses Cohen's kappa instead. — [arXiv 2510.09738](https://arxiv.org/html/2510.09738v1) (not opened)
  - Judge self-consistency across repeated runs is rarely reported. — [arXiv 2510.27106](https://arxiv.org/pdf/2510.27106.pdf) (not opened)
  - On a subjective "satisfaction" metric, model-human kappa was only 0.23–0.36, roughly equal to human-human agreement (0.34). — [arXiv 2509.06586](https://arxiv.org/pdf/2509.06586) (not opened)

### Inferences
- Money and date rules have exact answers, so a code grader is strictly better: deterministic, cheap and hard to sweet-talk. A judge adds risk with no benefit there.
- Reserve the judge for things like "does the denial message state the reason and the policy clause?" or "is the UI flow understandable?". Calibrate it with a small hand-labelled set (e.g. 20–30 items), report Cohen's kappa, and run it several times to measure self-consistency.
- To harden a judge: give it a rubric with binary sub-criteria, have it read app output only (never builder commentary), strip or neutralize text the builder can control, and make it return structured JSON.

### Gaps
- I did not verify a standard kappa threshold. Landis & Koch (1977) labels 0.61–0.80 "substantial", but I did not open that source this session.

---

## 7. Property-based testing (Hypothesis) and SMT (Z3) for rules like "never refund more than paid"

### Takeaway
Hypothesis lets checks state "for all inputs" properties (refund ≤ amount paid, refund = 0 outside 60 days) and generates edge cases automatically. Z3 can prove such properties hold for all values of a symbolic model of the rules, and can find contradictions between rules. Proving the actual implementation would need code translation, which is too much for a one-week build.

### Cited Findings
- Hypothesis is "the property-based testing library for Python". You "write tests which should pass for all inputs in whatever range you describe", and it chooses inputs, including "edge cases you might not have thought about". Canonical example: `@given(st.lists(st.integers() | st.floats()))` with assertions about sorted output. — [Hypothesis docs](https://hypothesis.readthedocs.io/en/latest/)
- Z3Py: `Int('x')`, `Real('x')`, `Solver()`, `s.add(...)`, `s.check()` → `sat`/`unsat`, `s.model()`. Proof pattern: add `Not(f)` to the solver; if that is `unsat`, f holds for all values ("proved"), otherwise the model is a counterexample. — [Z3Py guide](https://ericpony.github.io/z3py-tutorial/guide-examples.htm)
- Z3 reference paper: de Moura & Bjørner, "Z3: An Efficient SMT Solver", TACAS 2008, LNCS 4963. — [Springer](https://link.springer.com/chapter/10.1007/978-3-540-78800-3_24) (not opened)
- Osmani lists property tests among checks fit for unattended loops. — [addyosmani.com](https://addyosmani.com/blog/software-factories/)

### Inferences
- The practical split:
  - **Hypothesis against the running app.** The black-box HTTP client generates random orders (amount paid, purchase date, kit components, used days) and asserts invariants such as refund ≤ paid, refund ≥ 0, refund = 0 when the order is more than 60 days old, approval required iff refund > 250, and pro-rated kit refund ≤ unused share. Run it with a new seed each gate run and a fixed `derandomize` set for reproducibility.
  - **Z3 on the examiner's reference model** (rules encoded as constraints). It proves the rules are consistent (e.g. that cap and pro-rating cannot force a refund above paid) and gives boundary values (exactly 250.00, day 30, day 31, day 60) to turn into concrete example checks. That is a few dozen lines of Python.
- Hypothesis shrinking (not covered on the page I opened, but standard behaviour) yields minimal failing examples. The gate can report these to the builder as the rule ID plus a minimal witness. Decide deliberately whether that leaks too much: a random witness is less leaky than a fixed holdout case.

### Gaps
- The Hypothesis page I opened did not document shrinking or the example database. See the Hypothesis docs sub-pages (not opened).

---

## Implications for our harness (concrete verification design)

1. **Where checks live.** Use a separate `examiner/` repo or directory that is never mounted into the builder sandbox. Builders get only `app/` and `rules.md` (the client rules). Checks are black-box: they hit the deployed app over HTTP/CLI and diff the fixture DB end state (τ-bench-style r_action). This follows StrongDM ("stored outside the codebase", "without semantic inspection of source") and ImpossibleBench (hidden tests drive cheating to near zero; read-only alone does not stop special-casing).
2. **Who writes them.** An examiner agent that reads only the client rules, never the code, writes them. Each check carries a `rule_id`. A traceability file (`rules → checks`) is generated, and the gate fails if any rule has zero checks. This meets the "every rule has a check" criterion and Kapur's Intent and Verification terms (a different agent and method from the builder).
3. **Code vs model graders.**
   - All arithmetic and date rules (refund cap, >$250 approval, 30/60-day windows, kit pro-rating) use **code graders**: pytest example checks at Z3-derived boundaries (249.99/250.00/250.01; days 29/30/31/59/60/61) plus **Hypothesis** invariants (refund ≤ paid, ≥ 0, approval iff > 250).
   - A **Z3** proof runs once on the examiner's reference rule model: rules are mutually consistent, and "refund ≤ paid" holds for all inputs.
   - An **LLM judge** handles only fuzzy items (denial message explains the reason, UI is usable). It is calibrated on about 20–30 hand-labelled outputs with Cohen's kappa reported, and it never gates money alone.
4. **How many trials.** Every money-moving check runs **k = 5** (8 if time allows) times, each from a clean environment (fresh DB and container). The release condition is all trials pass (c = n). Report pass^k = C(c,k)/C(n,k) per check and overall. Non-money checks run k = 1–3. Treat flakiness as failure.
5. **How to plant bugs.**
   - (a) A **domain mutant catalog** written by the examiner or a "saboteur" agent from the rules, ACH-style (faults described in plain text), at least one per rule: `>`→`>=` on 250, 30→31 days, inclusive/exclusive day boundary, timezone shift, cap uses max instead of min, pro-rating rounding up, approval check skipped, refund not capped at paid. Each is applied as a patch or `MUTANT=<id>` flag to a copy of the built app, the hidden suite runs, and the result goes into `mutation_report.json` (`mutant_id, rule_id, killed_by[], survived`).
   - (b) Run **mutmut** (Python) or **Stryker** (TS) on the app's rules module for generic mutants and report the score.
   - Target: every planted domain mutant killed. Survivors either get a new check or a written equivalent-mutant justification.
6. **How to prove no leak.**
   - (i) The builder container's mount list or Docker config excludes `examiner/`, and that config is saved as evidence.
   - (ii) A **canary string** is embedded in every check file, and the builder's code, transcripts and git history are grepped for it (and for check filenames). Zero hits means no leak.
   - (iii) A SHA-256 hash or commit of the check suite is recorded before the build starts and re-verified at the gate, which proves the checks were not edited to match the code.
   - (iv) Builder feedback is limited to `rule_id` + pass/fail (+ optional randomized minimal witness), never the fixed holdout inputs.
   - (v) Test files in the builder repo are protected and diff-checked, so builder-written tests are back pressure only, not gate evidence.
7. **Escape hatch and evidence.** Give the builder a `CONFLICT.md` / "flag impossible rule" channel instead of letting it game a contradictory rule (ImpossibleBench: GPT-5 cheating 54%→9%). The gate writes one audit record per release (rule coverage, pass^k table, mutation report, leak-check results, judge kappa). This is Kapur's "Evidence" term, and it is what makes a green gate meaningful rather than "the agent agrees with itself."
