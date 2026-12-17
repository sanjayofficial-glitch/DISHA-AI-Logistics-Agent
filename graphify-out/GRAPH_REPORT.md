# Graph Report - DISHA-AI-Logistics-Agent  (2026-12-05)

## Corpus Check
- 81 files · ~51,057 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 6 file(s) not represented in the graph (top: (none) 4, .example 1, .css 1)

## Summary
- 755 nodes · 1578 edges · 35 communities (22 shown, 13 thin omitted)
- Extraction: 94% EXTRACTED · 6% INFERRED · 0% AMBIGUOUS · INFERRED: 88 edges (avg confidence: 0.9)
- Token cost: 0 input · 0 output

## Community Hubs (Navigation)
- Request Context & Graph Wiring
- Frontend App & Chat View
- Storage Layer (SQLite <-> Supabase)
- Config & Provider Abstraction
- Backend Entry & Store Bootstrap
- JWT Authentication
- Test Suite (pytest Fixtures)
- Marketplace Tools
- Frontend Tooling Dependencies
- Structured Logging
- CI Workflow
- TypeScript Configuration
- MarketplaceStore Interface
- Competition Blueprint & UI Redesign
- Event Store
- Architecture Concepts
- Honesty Rules & QA
- Supervisor & Intake Agents
- Freight Agent Chain (LS-03/04/05)
- Settings & Demo Mode
- Zero-Budget Build Strategy
- Approval Gate & Security
- Deployment & Migration
- Test & Security Verification
- Risk Register & Boundaries
- Environment Verification
- Frontend HTML Entry

## God Nodes (most connected - your core abstractions)
1. `SQLiteStore` - 37 edges
2. `demo_token()` - 30 edges
3. `auth_headers()` - 30 edges
4. `DishaState` - 24 edges
5. `SupabaseStore` - 22 edges
6. `ProviderError` - 22 edges
7. `_build_graph()` - 21 edges
8. `verify_token()` - 19 edges
9. `utcnow()` - 18 edges
10. `MarketplaceStore` - 18 edges

## Surprising Connections (you probably didn't know these)
- `coordinate/execute Write Gate` --semantically_similar_to--> `Human Approval Gate (interrupt_before=execute)`  [INFERRED] [semantically similar]
  docs/disha/DISHA_ARCHITECTURE.md → DISHA_AUDIT_REPORT.md
- `verifyClerkJwt.ts Contract` --semantically_similar_to--> `HS256 JWT Auth (Clerk→Supabase)`  [INFERRED] [semantically similar]
  docs/disha/DISHA_REPOSITORY_AUDIT.md → DISHA_AUDIT_REPORT.md
- `llmChat.ts Provider Chain` --semantically_similar_to--> `LLM Provider Failover Chain`  [INFERRED] [semantically similar]
  docs/disha/DISHA_REPOSITORY_AUDIT.md → DISHA_Free_Build_Playbook.md
- `Implemented Honesty Rules` --semantically_similar_to--> `Competition Honesty Rules`  [INFERRED] [semantically similar]
  docs/disha/DISHA_ARCHITECTURE.md → DISHA_Free_Build_Playbook.md
- `Competition Recording Storyboard` --semantically_similar_to--> `Five-Scene Competition Demo Script`  [INFERRED] [semantically similar]
  docs/disha/DISHA_QA_REPORT.md → DISHA_Free_Build_Playbook.md

## Import Cycles
- None detected.

## Hyperedges (group relationships)
- **Multi-Agent LangGraph Pipeline** — docs_disha_disha_architecture_supervisor, docs_disha_disha_architecture_ls01, docs_disha_disha_architecture_ls03, docs_disha_disha_architecture_ls05, docs_disha_disha_architecture_cargo_compatibility, docs_disha_disha_architecture_ls04, docs_disha_disha_architecture_ls06, docs_disha_disha_architecture_coordinate_execute [EXTRACTED 1.00]
- **Honesty and Demo Labeling Framework** — disha_free_build_playbook_honesty_rules, docs_disha_disha_architecture_honesty_rules, disha_zero_budget_policy_honesty_rule, disha_audit_report_demo_mode_labels, disha_zero_budget_policy_synthetic_data_labeling [INFERRED 0.85]
- **LLM Provider Failover Chain** — disha_free_build_playbook_provider_failover, docs_disha_disha_repository_audit_llmchat_chain, disha_implementation_plan_zero_budget_ollama_provider, disha_zero_budget_policy_demo_planner_fallback [INFERRED 0.85]

## Communities (35 total, 13 thin omitted)

### Community 0 - "Request Context & Graph Wiring"
Cohesion: 0.05
Nodes (55): current_token(), current_user_id(), _build_graph(), _action_payload(), _action_summary(), cargo_compatibility(), coordinate(), current_token_ctx() (+47 more)

### Community 1 - "Frontend App & Chat View"
Cohesion: 0.06
Nodes (76): dependencies, lucide-react@^0.454.0, react@^19.0.0, react-dom@^19.0.0, App(), Tab, ApprovalCard(), CandidateCard() (+68 more)

### Community 2 - "Storage Layer (SQLite <-> Supabase)"
Cohesion: 0.05
Nodes (20): _norm_city(), SQLiteStore, SupabaseStore, utcnow(), ensure_demo_seeded(), main(), seed(), _capacity_score() (+12 more)

### Community 3 - "Config & Provider Abstraction"
Cohesion: 0.07
Nodes (21): _demo_intent_fallback(), BaseProvider, ProviderError, DemoProvider, _extract_any_id(), _extract_budget(), _extract_date(), _extract_goods() (+13 more)

### Community 4 - "Backend Entry & Store Bootstrap"
Cohesion: 0.06
Nodes (26): get_store(), add_memory(), approve(), ApproveBody, chat(), ChatBody, _check_rate_limit(), delete_memory() (+18 more)

### Community 5 - "JWT Authentication"
Cohesion: 0.07
Nodes (23): create_dev_token(), _now(), _reject(), require_token(), require_user(), TokenClaims, verify_token(), clear_request_context() (+15 more)

### Community 6 - "Test Suite (pytest Fixtures)"
Cohesion: 0.09
Nodes (27): auth_headers(), client(), demo_token(), test_endpoint_accepts_valid_token(), _create_pending_request(), parse_stream(), test_accept_offer_flow(), test_approve_writes_pending_request() (+19 more)

### Community 7 - "Marketplace Tools"
Cohesion: 0.08
Nodes (25): AcceptOfferArgs, clean_city(), ConfirmRequestArgs, _create_shipment_request(), _create_transporter_offer(), CreateShipmentRequestArgs, CreateTransporterOfferArgs, MarketStatsArgs (+17 more)

### Community 8 - "Frontend Tooling Dependencies"
Cohesion: 0.10
Nodes (26): devDependencies, autoprefixer@^10.4.20, postcss@^8.4.49, tailwindcss@^3.4.15, @types/react@^19.0.0, @types/react-dom@^19.0.0, typescript@~5.6.3, vite@^6.0.3 (+18 more)

### Community 9 - "Structured Logging"
Cohesion: 0.14
Nodes (10): configure_logging(), get_logger(), _is_sensitive_key(), JsonFormatter, sanitize(), _format(), test_log_line_is_json(), test_nested_secrets_redacted() (+2 more)

### Community 10 - "CI Workflow"
Cohesion: 0.11
Nodes (22): runs-on, steps, runs-on, steps, jobs, backend, frontend, name (+14 more)

### Community 11 - "TypeScript Configuration"
Cohesion: 0.11
Nodes (17): compilerOptions, allowImportingTsExtensions, isolatedModules, jsx, lib, module, moduleDetection, moduleResolution (+9 more)

### Community 13 - "Competition Blueprint & UI Redesign"
Cohesion: 0.18
Nodes (11): Demo Mode Labeling, eligible_trucks_found Metric Bug, Event Store (Node Transitions), Single LangGraph Agent (5 Nodes), LS-01–LS-14 Specialized Agents (Blueprint), 7-Stage Agent Pipeline Visualization, Backend SSE/Case API Gap (Adapter Shim), Design Tokens (tokens.css) (+3 more)

### Community 15 - "Architecture Concepts"
Cohesion: 0.20
Nodes (10): HS256 JWT Auth (Clerk→Supabase), Read-Only Marketplace Tools, Deterministic Matching Engine, Two-Sided Freight Booking Flow, LLM Provider Failover Chain, llmChat.ts Provider Chain, Reusable Contracts, RLS Policies (+2 more)

### Community 16 - "Honesty Rules & QA"
Cohesion: 0.25
Nodes (6): Command Center Measured Metrics, Five-Scene Competition Demo Script, Synthetic Data Labeling, 15-Journey QA Verdict, Known Limitations (Honest), Competition Recording Storyboard

### Community 17 - "Supervisor & Intake Agents"
Cohesion: 0.25
Nodes (8): LS-01 Shipper Intake Agent, Ollama Local LLM Provider, Supervisor/Router Node, Deterministic Demo Planner Fallback, Ollama Primary Local Inference, LS-01 Shipper Intake, Multi-Agent State Extensions, Supervisor Node

### Community 18 - "Freight Agent Chain (LS-03/04/05)"
Cohesion: 0.36
Nodes (8): Cargo Compatibility Engine, LS-03 Address Normalization Agent, LS-04 Quote Agent, LS-05 Matchmaker Agent, Cargo Compatibility Node, LS-03 Address Normalization, LS-04 Quote Agent, LS-05 Matchmaker

### Community 20 - "Zero-Budget Build Strategy"
Cohesion: 0.29
Nodes (5): Backend Demo Mode, Backend Design Points, Free Coding Agent Rotation, Thirteen-Phase Prompt Sequence, DISHA Agent Overview

### Community 21 - "Approval Gate & Security"
Cohesion: 0.29
Nodes (7): Human Approval Gate (interrupt_before=execute), ShipperPortal Auto-Approve Bypass, LS-06 Booking Confirmation Agent, coordinate/execute Write Gate, LS-06 Booking Confirmation, Security Boundaries, Approval Card with Before/After Diffs

### Community 22 - "Deployment & Migration"
Cohesion: 0.40
Nodes (4): SQLite ↔ Supabase Storage Migration Path, Cloud Run Backend Deployment, Rollback Plan, Vercel Frontend Deployment

### Community 23 - "Test & Security Verification"
Cohesion: 0.40
Nodes (5): Phase Status Tracker (0–19), Remaining Security Risks, Verified Security Controls, Manual Verification Performed, Backend Test Suites

### Community 24 - "Risk Register & Boundaries"
Cohesion: 0.40
Nodes (4): Existing Disha Coach UI, Freddy Agent (agent-router), Separate Production Repository, Risk Register (11 Risks)

## Knowledge Gaps
- **25 isolated node(s):** `SSE Client (EventSource)`, `Design Tokens (tokens.css)`, `LS-01–LS-14 Specialized Agents (Blueprint)`, `ShipperPortal Auto-Approve Bypass`, `eligible_trucks_found Metric Bug` (+20 more)
  These have ≤1 connection - possible missing edges. (Counts symbols only; 247 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **13 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `SQLiteStore` connect `Storage Layer (SQLite <-> Supabase)` to `Backend Entry & Store Bootstrap`, `Test Suite (pytest Fixtures)`, `Marketplace Tools`?**
  _High betweenness centrality (0.038) - this node is a cross-community bridge._
- **Are the 19 inferred relationships involving `DishaState` (e.g. with `_build_graph()` and `cargo_compatibility()`) actually correct?**
  _`DishaState` has 19 INFERRED edges - model-reasoned connections that need verification._
- **What connects `SSE Client (EventSource)`, `Design Tokens (tokens.css)`, `LS-01–LS-14 Specialized Agents (Blueprint)` to the rest of the system?**
  _25 weakly-connected nodes found - possible missing edges._
- **Should `Request Context & Graph Wiring` be split into smaller, more focused modules?**
  _Cohesion score 0.0506578947368421 - nodes in this community are weakly interconnected._
- **Why does `get_store()` connect `Backend Entry & Store Bootstrap` to `Request Context & Graph Wiring`, `Storage Layer (SQLite <-> Supabase)`, `MarketplaceStore Interface`?**
  _High betweenness centrality (0.035) - this node is a cross-community bridge._
- **Should `Frontend App & Chat View` be split into smaller, more focused modules?**
  _Cohesion score 0.05811965811965812 - nodes in this community are weakly interconnected._
- **Why does `MarketplaceStore` connect `MarketplaceStore Interface` to `Storage Layer (SQLite <-> Supabase)`, `Backend Entry & Store Bootstrap`?**
  _High betweenness centrality (0.028) - this node is a cross-community bridge._