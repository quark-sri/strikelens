<!--
Sync Impact Report
- Version change: (template) → 1.0.0
- Modified principles: all placeholders replaced (first ratification)
- Added principles: I. Spec-Driven Development; II. Safety Before Execution;
  III. Configuration Over Code; IV. Test-First With Isolated Tests;
  V. Data Integrity and Reproducibility; VI. Explainable and Auditable Output;
  VII. Pluggable Boundaries and Simplicity; VIII. Simplified Technical English
- Added sections: US Market and Compliance Constraints; Development Workflow and Quality Gates
- Removed sections: none
- Templates checked: plan-template.md reads this file at run time (no edit needed);
  spec-template.md and tasks-template.md need no edit
- Deferred TODOs: none
-->

# StrikeLens Constitution

StrikeLens is an analysis platform for US stocks and listed options. It uses AI to help with
research. It changes market data, company filings, news and option-chain data into ranked
research. Each result shows the reasons for it. One self-directed trader uses the platform.
Features that place orders start in paper mode (simulated trading with no real money).

## Core Principles

### I. Spec-Driven Development

- Each feature MUST start as a specification in `specs/NNN-name/spec.md`.
- The specification states WHAT the feature does and WHY. It has user stories in priority
  order. You MUST be able to test each user story alone.
- Work follows the Spec Kit sequence: specify, clarify, plan, tasks, analyze, implement.
- Do not write production code for a feature when its specification has open
  `[NEEDS CLARIFICATION]` markers.
- Do not write production code for a feature when its plan fails the Constitution Check.
- When behavior changes, change the specification first. Code and specification MUST agree.

Rationale: In trading software, an unclear requirement becomes a financial risk. A written
specification lets the owner review the intent before it becomes code.

### II. Safety Before Execution (NON-NEGOTIABLE)

- Version 1 analyzes options only. No feature may place, change or cancel an options order.
  Only an approved amendment to this constitution can change this rule.
- Options strategies MAY be simulated and backtested. A backtest tests a strategy on past data.
- Each stock order path MUST start in paper mode.
- A live order needs two things: a live setting in the configuration AND a separate human
  confirmation flag in the environment.
- Each order intent MUST go through the risk engine. The risk engine checks size, exposure,
  loss limits and the pattern-day-trader rule.
- The system MUST save each order intent before it sends the order to a broker.
- AI output is advice only. AI can explain, rank, lower a rank or reject an idea. AI MUST NOT
  create an order alone.
- A manual stop command MUST stop all new order intents immediately.

Rationale: A defect can lose real money. The safe state must be the default state.

### III. Configuration Over Code

- Configuration files MUST hold all strategy parameters, screen limits, score weights,
  universes, risk limits, AI model choices and AI budgets. Code MUST NOT contain these values.
- The system MUST check the configuration at start-up. When a value is not valid, the system
  MUST stop. The error message MUST name the file, the field and the reason.
- Secrets MUST come from the environment or a secrets manager. Do not commit, log or print
  secrets.

Rationale: The owner can tune the system without a code change. Each run can be repeated
from its configuration.

### IV. Test-First With Isolated Tests

- Write tests before or together with the code that they test.
- A feature is not complete until tests check each of its acceptance scenarios automatically.
- Tests MUST NOT call real services for market data, brokers, filings, news or AI models.
  Tests use fakes or recorded data. Tests that depend on time use a frozen clock.
- Line coverage of the core package MUST be 80% or more.
- Modules for risk, sizing, the market calendar and option math MUST have tests for edge
  cases. Examples: holidays, early closes, expiration day, no liquidity, stock splits.

Rationale: Market edge cases are rare in live data. But they cause many losses.

### V. Data Integrity and Reproducibility

- Store money as whole cents (integer). Use exact decimal types for quantities and option
  contract math. Use floating point only for derived values, such as indicators, greeks and
  scores.
- Each timestamp MUST include a time zone. Store time in UTC. Show time in US Eastern time.
- Each stored data point MUST record its source and the time the system got it.
- Analyses and backtests MUST be point-in-time. An input MUST NOT use information that was
  not available at the decision time.
- When a data set has survivorship bias, the system MUST show a warning. Survivorship bias
  means that the data contains only companies that still exist today.
- When data fails a quality check, the system MUST put it in quarantine with a reason. The
  system MUST NOT use that data.

Rationale: Bad data gives answers that look certain but are wrong.

### VI. Explainable and Auditable Output

- Each score, rank, signal or AI result MUST show the factors and inputs that made it.
- AI research MUST cite its sources, such as an article, a filing or a data point. AI research
  MUST also state its confidence. The system discards a claim that has no source.
- Each run records a run ID, the configuration version and the data date.
- For each AI call, the system records the model and the prompt version.

Rationale: The owner cannot trust a recommendation that the owner cannot check.

### VII. Pluggable Boundaries and Simplicity

- Each external system has its own interface. Examples: market data, option data, filings,
  news, AI models, brokers and notification channels. You can then replace it or use a fake.
- Types from an external software kit MUST stay inside their adapter.
- Use the simplest design that meets the specification.
- Each new dependency, service or layer needs a reason in the plan's Complexity Tracking table.
- Logs use key-value structure. Do not use print statements in the package.

Rationale: Data vendors and brokers change. The core of the system must not change with them.

### VIII. Simplified Technical English

- Write all project documents in Simplified Technical English (STE), based on ASD-STE100.
  This includes specifications, plans, task lists, READMEs and code comments.
- Use short sentences, common words, active voice and one idea in each sentence.
- Use the same term for the same thing each time. Define a technical term the first time
  you use it.
- Code syntax stays as the language requires. STE applies to the text around the code.

Rationale: Any reader can understand the documents on the first read. This includes AI
agents.

## US Market and Compliance Constraints

- The trading sessions, holidays and early closes come from the official NYSE calendar. This
  includes daylight saving time changes. No code may assume that each day is 09:30 to 16:00.
- The system MUST apply the pattern-day-trader rule before it approves a stock order intent.
  This rule applies to accounts with less than $25,000.
- Reports MUST flag possible wash sales. A wash sale is a re-buy within 30 days of a sale at
  a loss.
- Option analysis MUST use the contract multiplier and the expiration date, including weekly
  and same-day (0-DTE) expirations. It MUST also use the exercise style and the contract
  changes that come from corporate actions.
- The system MUST obey the terms of use and rate limits of each data vendor. Requests to SEC
  EDGAR MUST send the configured user-agent.
- Each report and screen MUST show a "not investment advice" disclaimer.
- The system is for the owner's personal use. It MUST NOT manage or advise on money that
  belongs to other people.

## Development Workflow and Quality Gates

- Use one branch for each feature (`NNN-short-name`). The name matches its folder in `specs/`.
  Make small commits that are easy to review.
- Merge gate: lint and format are clean, type checks are clean, all tests pass, coverage is
  80% or more, and tests check all acceptance scenarios of the feature.
- `/speckit-analyze` MUST show no CRITICAL issues before `/speckit-implement` starts.
- Before a strategy goes to paper trading, it MUST pass an out-of-sample backtest gate. The
  configuration sets the limits for risk-adjusted return, maximum drawdown and minimum
  number of trades. Out-of-sample data is data that was not used to tune the strategy.
- Before any change from paper trading to live trading, the system MUST run in paper mode for
  4 weeks or more. The owner MUST review and sign off the results. The sign-off is recorded
  in the repository.

## Governance

- This constitution has priority over all other project guidance. `CLAUDE.md` and other
  guidance files MUST agree with it.
- To change this constitution, open a pull request that changes this file. The pull request
  states the reason, increases the version and lists the specifications and templates that
  the change affects.
- Versions: MAJOR when you remove or redefine a principle. MINOR when you add a principle or
  section, or add much more guidance. PATCH for wording fixes.
- Each plan MUST have a Constitution Check. When a plan does not obey a principle, the plan
  MUST give the reason in Complexity Tracking. If not, the plan is rejected.

**Version**: 1.0.0 | **Ratified**: 2026-12-14 | **Last Amended**: 2026-12-14
