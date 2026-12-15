# StrikeLens — Architecture

> **Date:** 2026-12-15 · **Writing standard:** Simplified Technical English (STE)

This document shows the architecture with Mermaid flow diagrams. Part 1 shows what exists now
(spec 001). Part 2 shows the plan for specs 002 to 012.

- The facts of the plan come from `docs/ROADMAP.md` (specs, dependencies, phases) and
  `docs/TECH_NOTES.md` (technology preferences).
- The plan phase of each spec can change these choices. The spec's `plan.md` and
  `research.md` then have priority over this document.
- Legend: a solid box is built. A dashed box is planned.

---

## Part 1 — What exists now (spec 001, market data platform)

### 1.1 System context

```mermaid
flowchart LR
    owner(["Owner"])
    cli["strikelens CLI<br/>data commands"]
    md["Market data platform<br/>spec 001"]
    store[("Market data store<br/>one DuckDB file")]
    later["Later features<br/>specs 002 to 012"]

    alpaca["Alpaca market data<br/>primary: daily and 5-minute bars,<br/>corporate actions, assets"]
    tiingo["Tiingo<br/>fallback daily bars<br/>and cross-check"]
    lists["Index change lists<br/>S&P 500, Nasdaq 100"]
    etf["ETF holdings file<br/>Russell 1000 snapshot"]
    xnys["NYSE calendar<br/>exchange-calendars package"]

    owner --> cli --> md
    md --> store
    alpaca --> md
    tiingo --> md
    lists --> md
    etf --> md
    xnys --> md
    later -. "read API only" .-> md
```

- Later features read data only through the read API. They never call a vendor.
- Secrets stay in `.env`. The repository holds no secret.

### 1.2 Components and layers

```mermaid
flowchart TB
    subgraph entry["Entry"]
        cli["CLI: backfill, refresh, membership,<br/>check, quarantine, status, summary, calendar"]
        cfg["Configuration<br/>YAML and .env"]
    end

    subgraph app["Application"]
        ingest["Ingest runs<br/>backfill, refresh, intraday,<br/>membership, re-check"]
        quality["Quality checks<br/>and quarantine"]
        membership["Point-in-time<br/>membership rules"]
        adjust["Split and dividend<br/>adjustment"]
        status["Status and summary"]
        api["Read API<br/>daily bars, intraday bars, actions,<br/>members, universe, sessions"]
    end

    subgraph ports["Ports (interfaces)"]
        p1["Daily bar source"]
        p2["Intraday bar source"]
        p3["Corporate action source"]
        p4["Asset source"]
        p5["Membership source"]
    end

    subgraph adapters["Adapters (the only code that calls a vendor)"]
        a1["Alpaca"]
        a2["Tiingo"]
        a3["Change list reader"]
        a4["ETF holdings reader"]
        rl["HTTP client<br/>rate limit and retry"]
    end

    subgraph infra["Infrastructure"]
        cal["XNYS calendar"]
        store[("Store and repositories<br/>DuckDB")]
        clock["Clock and time rules<br/>UTC stored, ET shown"]
        log["Structured logs"]
    end

    cli --> cfg
    cli --> ingest
    cli --> status
    cli --> quality
    ingest --> p1 & p2 & p3 & p4 & p5
    p1 --> a1 & a2
    p2 --> a1
    p3 --> a1
    p4 --> a1
    p5 --> a3 & a4
    a1 & a2 --> rl
    ingest --> quality
    ingest --> membership
    ingest --> store
    quality --> store
    status --> store
    api --> store
    api --> adjust
    api --> membership
    ingest & api & status --> cal
    ingest & api --> clock
```

Rules that the code obeys (lint rules check the first two):

- Only adapters use the HTTP client.
- Only the calendar module knows session times.
- Each record keeps its source and its retrieval time.
- Prices are exact decimals. Times are stored in UTC.

### 1.3 Daily refresh flow

```mermaid
flowchart TD
    start(["strikelens data refresh"]) --> lock{"Store lock<br/>free?"}
    lock -- no --> exit4(["Exit 4: locked"])
    lock -- yes --> closed{"Session closed and<br/>15 minutes passed?"}
    closed -- no --> nodata(["Exit 0: no new data"])
    closed -- yes --> plan["Plan: tracked symbols,<br/>missing sessions,<br/>sessions to check again"]
    plan --> fetch["Fetch bars and actions<br/>from the primary source"]
    fetch --> ok{"Source<br/>available?"}
    ok -- no --> fallback["Fetch from the<br/>fallback source"]
    ok -- yes --> checks
    fallback --> checks["Run quality checks<br/>OHLC, gaps, stale, large moves"]
    checks --> bad{"Bad value?"}
    bad -- yes --> quarantine["Store the bar as quarantined<br/>with a reason"]
    bad -- no --> write["Write new and changed bars<br/>keep old values as revisions"]
    quarantine --> run
    write --> cross["Cross-check a sample<br/>of closes"]
    cross --> run["Record the run: ID, config version,<br/>data date, times, counts, result"]
    run --> result(["Exit 0 done, 1 partial, 2 failed"])
```

### 1.4 Read flow (how later features get data)

```mermaid
flowchart LR
    caller["Caller<br/>later spec or owner"] --> req["Read request<br/>symbols, dates,<br/>adjustment (required), as-of"]
    req --> resolve["Resolve tickers<br/>to security IDs by date"]
    resolve --> asof["Read rows as of the given time<br/>(use revisions when needed)"]
    asof --> hide["Leave out quarantined rows"]
    hide --> adj["Apply splits and dividends<br/>only when asked"]
    adj --> notes["Add notices: quarantine gap,<br/>stale data, survivorship bias,<br/>unknown symbol"]
    notes --> out["Result with the adjustment,<br/>the last complete session<br/>and the notices"]
```

---

## Part 2 — Future plan (specs 002 to 012)

### 2.1 Specification dependencies

```mermaid
flowchart LR
    s001["001 Market data"]
    s002["002 Market intelligence"]
    s003["003 Technical analysis"]
    s004["004 Fundamental analysis"]
    s005["005 Multi-factor screener"]
    s006["006 Options analytics"]
    s007["007 AI research analyst"]
    s008["008 Strategy library"]
    s009["009 Backtesting lab"]
    s010["010 Portfolio risk"]
    s011["011 Paper trading"]
    s012["012 Dashboard and alerts"]

    s001 --> s002 & s003 & s004 & s006
    s003 & s004 & s006 --> s005
    s002 --> s007
    s005 --> s007
    s003 & s004 & s006 --> s008
    s008 <--> s009
    s008 --> s010
    s007 --> s012
    s010 --> s011 --> s012

    classDef done fill:#d4edda,stroke:#2e7d32
    classDef planned stroke-dasharray: 5 5
    class s001 done
    class s002,s003,s004,s005,s006,s007,s008,s009,s010,s011,s012 planned
```

### 2.2 Phases and milestones

```mermaid
flowchart LR
    p1["Phase 1 · weeks 1–3<br/>001<br/>clean 10-year history"]
    p2["Phase 2 · weeks 4–6<br/>002, 003<br/>market brief,<br/>technical setups"]
    p3["Phase 3 · weeks 7–9<br/>004, 005<br/>ranked multi-factor<br/>watchlist"]
    p4["Phase 4 · weeks 10–11<br/>006<br/>options view,<br/>IV-rank screen"]
    p5["Phase 5 · weeks 12–13<br/>007<br/>research brief<br/>with sources"]
    p6["Phase 6 · weeks 14–18<br/>008, 009<br/>3+ strategies pass<br/>out-of-sample gate"]
    p7["Phase 7 · weeks 19–22<br/>010, 011<br/>20 days of paper trading,<br/>all orders reconcile"]
    p8["Phase 8 · weeks 23–25<br/>012<br/>dashboard, alerts;<br/>4-week paper review"]

    p1 --> p2 --> p3 --> p4 --> p5 --> p6 --> p7 --> p8

    mvp{{"First usable product:<br/>P1 stories of 001, 002, 003"}}
    p2 -.-> mvp

    classDef done fill:#d4edda,stroke:#2e7d32
    classDef planned stroke-dasharray: 5 5
    class p1 done
    class p2,p3,p4,p5,p6,p7,p8 planned
```

### 2.3 Target architecture

```mermaid
flowchart TB
    subgraph sources["External sources"]
        mdv["Market data vendors<br/>Alpaca, Tiingo"]
        sec["SEC EDGAR filings"]
        fred["FRED macro data"]
        earn["Earnings and estimates<br/>Finnhub or FMP"]
        opt["Options data<br/>paid source, decision D1"]
        llm["Claude models"]
        broker["Broker<br/>Alpaca paper first"]
    end

    subgraph data["Data layer"]
        d001["001 Market data<br/>read API"]
        dstore[("Market and analytics store<br/>DuckDB, Parquet")]
        ostore[("Operational store<br/>orders, fills, audit<br/>SQLite then Postgres")]
    end

    subgraph analysis["Analysis layer"]
        d002["002 Market intelligence<br/>regime, breadth, rotation,<br/>macro, sentiment, brief"]
        d003["003 Technical analysis<br/>indicators, patterns, RS rating"]
        d004["004 Fundamental analysis<br/>statements, scores, valuation"]
        d006["006 Options analytics<br/>IV rank, skew, greeks<br/>(analysis only)"]
        d005["005 Multi-factor screener<br/>combined rank, watchlists"]
        d007["007 AI research analyst<br/>briefs with sources<br/>(advice only)"]
    end

    subgraph quant["Quant layer"]
        d008["008 Strategy library"]
        d009["009 Backtesting lab<br/>walk-forward, Monte Carlo"]
    end

    subgraph trade["Risk and execution layer"]
        d010["010 Risk engine<br/>sizing, limits, PDT rule"]
        d011["011 Paper trading<br/>order life cycle,<br/>reconciliation, stop command"]
    end

    subgraph ux["Experience layer"]
        d012["012 Dashboard, alerts,<br/>schedules, health"]
    end

    mdv --> d001
    d001 --- dstore
    fred --> d002
    sec --> d004
    earn --> d004
    opt --> d006
    llm --> d007

    d001 --> d002 & d003 & d004 & d006
    d003 & d004 & d006 --> d005
    d002 & d005 --> d007
    d003 & d004 & d006 --> d008
    d008 <--> d009
    d002 -. "regime sets the risk budget" .-> d010
    d008 -- "signals" --> d010
    d010 -- "approved order intent<br/>(saved first)" --> d011
    d011 --> ostore
    d011 --> broker
    d002 & d005 & d007 & d009 & d011 --> d012

    classDef done fill:#d4edda,stroke:#2e7d32
    classDef planned stroke-dasharray: 5 5
    class d001,dstore done
    class d002,d003,d004,d005,d006,d007,d008,d009,d010,d011,d012,ostore planned
```

### 2.4 Decision flow from data to an order (planned safety gates)

The constitution sets these gates. They apply to all later specs.

```mermaid
flowchart TD
    regime["Market regime (002)"] --> budget["Risk budget and<br/>active strategies"]
    universe["Universe (001)"] --> scores["Technical, fundamental,<br/>options and event scores<br/>(003, 004, 006, 007)"]
    scores --> rank["Combined rank (005)"]
    rank --> signal["Strategy signal (008)<br/>tested in the lab (009)"]
    budget --> signal
    ai["AI analyst (007)"] -. "advice only:<br/>never creates an order" .-> human

    signal --> asset{"Options<br/>or stock?"}
    asset -- options --> noorder(["Analysis and backtest only<br/>no options order"])
    asset -- stock --> intent["Order intent"]
    intent --> risk{"Risk engine (010)<br/>limits pass?"}
    risk -- no --> reject(["Rejected<br/>with a reason"])
    risk -- yes --> save["Save the intent<br/>before it goes to a broker"]
    save --> mode{"Mode"}
    mode -- "paper (default)" --> paper["Paper broker (011)"]
    mode -- live --> gate{"Live setting AND<br/>human confirmation?"}
    gate -- no --> paper
    gate -- yes --> human["Owner confirms"] --> live["Live broker"]
    paper & live --> recon["Reconcile orders and fills"]
```

- Live trading starts only after 4 or more weeks of paper trading and a sign-off by the owner.

---

## Part 3 — How the work is done

### 3.1 Spec Kit flow for each specification

```mermaid
flowchart LR
    spec["/speckit-specify<br/>spec.md (EARS)"] --> adv1["BMAD advice<br/>analyst, PM"]
    adv1 --> clarify["/speckit-clarify"]
    clarify --> plan["/speckit-plan<br/>plan, data model,<br/>contracts"]
    plan --> adv2["BMAD advice<br/>architect"]
    adv2 --> design["/speckit-qe-testdesign<br/>Gherkin test cases"]
    design --> review["/speckit-qe-testreview"]
    review --> gate{"Verdict<br/>ACCEPT?"}
    gate -- no --> design
    gate -- yes --> tasks["/speckit-tasks"]
    tasks --> analyze["/speckit-analyze<br/>no CRITICAL issue"]
    analyze --> impl["/speckit-implement<br/>test-first, phase by phase"]
    impl --> sonnet["implementer subagent<br/>Sonnet: one task"]
    impl --> opus["reviewer subagent<br/>Opus: each phase"]
```

### 3.2 Branch flow

```mermaid
flowchart LR
    feat["Feature branch<br/>NNN-short-name"] -- "merge when the spec is done" --> develop["develop<br/>working branch"]
    develop -- "pull request when<br/>the work is complete" --> main["main<br/>protected"]
    develop -- "start the next spec" --> feat
```

- Nobody commits directly to `main`. GitHub deletes a pull request's branch after the merge.
