# Relevansmärkning — hybrid challenge candidates

Kandidaterna är frysta mot semantic-index sha256 nedan. Alla tre poolerna har
passerat `scripts/check_candidate_source_diversity.py` (>= 3 distinkta logiska
källdokument per kanal). Se `EXCLUSIONS.md` för utesluten pool och skäl.

Märk varje rad i första kolumnen:

- `E` expected — ett korrekt svar borde hämta denna
- `C` contradicted — motsäger ett korrekt svar
- `S` stale — relevant men inaktuell
- tom — ingen av dessa

**Sikta på minst 3–4 `E` per case.** Med en enda `expected_ref` vid `top_k: 10`
kan recall bara bli 0.0 eller 1.0 och precision bara 0.0 eller 0.1 — caset mäter
då träff/icke-träff, inte rankningskvalitet.

Märk per case, inte per kanal: `expected_refs` är ett facit för frågan, oavsett
vilken kanal som råkade returnera refen. Kolumnen *även i* visar överlapp.

---

## keyword3

- **challenge_target:** `notebook-keyword`
- **task_class:** `repo-review`
- **query:** `WQL syntax for querying thin client device properties`
- **semantic_index:** `sha256:02a215bca17e59a8146695dfe0ec9288ce267686f990db21577540c758aaeddc`
- **catalog:** `sha256:20bc31ea1ff2773d6ecde0747ae8ab2e97ecf4449471f64aee4f429a85f8ad59`

### notebook-keyword — AVAILABLE, 10 refs

| ? | # | ref | titel / symbol | roll | även i |
|---|---|---|---|---|---|
|   | 1 | `notebook:1r3iZLle2a_eZZq1hjz-dAOz9T18fkEP3` | The Evolving Thin Client and Endpoint Landscape - Virtualizati | source | — |
|   | 2 | `notebook:19BBzH16ZVW8kBkTkIZXJfwK6ecOnUKdA` | The Evolving Thin Client and Endpoint Landscape - Virtualizati | source | — |
|   | 3 | `notebook:1VXV5PbwkcQy42huS_0gvd57K8WLL2g62` | The Thin-Client Landscape, Part 1 - Virtualization Review.html | source | — |
|   | 4 | `notebook:1CTSmehmU2aHTvaAqICdxy16g0IbI8AZP` | The Thin-Client Landscape, Part 1 - Virtualization Review meta | source | — |
|   | 5 | `notebook:1uwJp97nVbYOY7ENyWdWFTjAOaHCNWEKQ` | Architectural Analysis of Smartcard Lifecycle Management in IG | source | — |
|   | 6 | `notebook:18le81c4PI3QBLeHcRcCkvwaNKdLZlOJU` | Integration Guide - Using SafeNet Authentication Client CBA fo | source | — |
|   | 7 | `notebook:1yya7E8wZGLfnM5BEDC9X094ZzN5U8jfQ` | Configuration of IGEL OS 12 Device Settings.html | source | — |
|   | 8 | `notebook:1iQKFnJwavfbx0cfNc8uhtBucbrKOG1w0` | Configuration of IGEL OS 12 Device Settings metadata.json | source | — |
|   | 9 | `notebook:1RNJaErZ50FWwBu7Gyi56vTagbPe8Tg9c` | A How-To Guide for the SafeNet Authentication Client Download  | source | — |
|   | 10 | `notebook:1zmJSdvY8UbfXW_Adb3-hjgs1CZ4iRt_N` | Architectural Analysis of Smartcard Lifecycle Management in IG | source | — |

### notebook-vector — AVAILABLE, 10 refs

| ? | # | ref | titel / symbol | roll | även i |
|---|---|---|---|---|---|
|   | 1 | `notebook:1pE9wuLGJWbScOcuHrFHHrBf5GvwUDA2h` | HOWTO IGEL - IGEL Community Docs.html | source | — |
|   | 2 | `notebook:1XMjor3jqeljTA53PbhlbB-Yb7VIRDcbb` | UML deployment diagrams overview of graphical notation..html | source | — |
|   | 3 | `notebook:1BIvRxoFRWnSjLVNvQ0xicplpNKtLc3ut` | HOWTO UCC Guide OS12 - IGEL Community Docs.html | source | — |
|   | 4 | `notebook:1X_vn9yDKeILnW4aafjrpGvuuXQVDtOLP` | Managing Systemd Logs on Linux with Journalctl - Dash0.html | source | — |
|   | 5 | `notebook:17xm6bddcxPF6_SxENdKo_FyhG6x35zjT` | docs__CODEGRAPH_CONTRACT_MAP.txt.html | source | — |
|   | 6 | `notebook:13mMOXRC-Q91uB7v9RIb8GUlPUUP6es5v` | HOWTO Setup Lab Sandbox Environment - IGEL Community Docs.html | source | — |
|   | 7 | `notebook:1SvBt4ZrOcZovy8NLMAZBKiWCy5cEuI9j` | What_s Changed in ArchiMate 3.2 - Good e-Learning.html | source | — |
|   | 8 | `notebook:1_X02jh3L5tenr1KIddZTkcgxmrTfBKM0` | IGEL OS 12 is the Secure Endpoint Solution for Modern Business | source | — |
|   | 9 | `notebook:1Q6xyNvkjxK8JYiEPqoQUw-n5GhBI7Fk2` | docs__memory-model.txt.html | source | — |
|   | 10 | `notebook:19qss0tihBqDy8SkH0hf9rs_wYRnBRxJL` | News _ Unicon.html | source | — |

### codegraph — AVAILABLE, 29 refs

| ? | # | ref | titel / symbol | roll | även i |
|---|---|---|---|---|---|
|   | 1 | `codegraph:mq_agent/tools/branch_protection_contract.py#GhJsonClient` | mq_agent/tools/branch_protection_contract.py#GhJsonClient |  | — |
|   | 2 | `codegraph:mq_agent/tools/branch_protection_contract.py#json` | mq_agent/tools/branch_protection_contract.py#json |  | — |
|   | 3 | `codegraph:mq_agent/tools/branch_protection_contract.py#stack_protection_check` | mq_agent/tools/branch_protection_contract.py#stack_protection_ |  | — |
|   | 4 | `codegraph:mq_agent/tools/branch_protection_contract.py#calls` | mq_agent/tools/branch_protection_contract.py#calls |  | — |
|   | 5 | `codegraph:mq_agent/tools/branch_protection_contract.py#instantiates` | mq_agent/tools/branch_protection_contract.py#instantiates |  | — |
|   | 6 | `codegraph:mq_agent/tools/branch_protection_contract.py#protection_entry` | mq_agent/tools/branch_protection_contract.py#protection_entry |  | — |
|   | 7 | `codegraph:mq_agent/memory/semantic.py#calls` | mq_agent/memory/semantic.py#calls |  | — |
|   | 8 | `codegraph:mq_agent/memory/semantic.py#SemanticMemoryStatus` | mq_agent/memory/semantic.py#SemanticMemoryStatus |  | — |
|   | 9 | `codegraph:mq_agent/memory/semantic.py#SemanticRefreshResult` | mq_agent/memory/semantic.py#SemanticRefreshResult |  | — |
|   | 10 | `codegraph:mq_agent/memory/semantic.py#resolve_vector_store_id` | mq_agent/memory/semantic.py#resolve_vector_store_id |  | — |
|   | 11 | `codegraph:mq_agent/memory/semantic.py#repo_signal_available` | mq_agent/memory/semantic.py#repo_signal_available |  | — |
|   | 12 | `codegraph:mq_agent/memory/semantic.py#_openai_client` | mq_agent/memory/semantic.py#_openai_client |  | — |
|   | 13 | `codegraph:mq_agent/main.py#calls` | mq_agent/main.py#calls |  | — |
|   | 14 | `codegraph:mq_agent/main.py#instantiates` | mq_agent/main.py#instantiates |  | — |
|   | 15 | `codegraph:mq_agent/main.py#_client` | mq_agent/main.py#_client |  | — |
|   | 16 | `codegraph:mq_agent/main.py#get` | mq_agent/main.py#get |  | — |
|   | 17 | `codegraph:mq_agent/main.py#print_steps` | mq_agent/main.py#print_steps |  | — |
|   | 18 | `codegraph:mq_agent/tools/github_branch_protection.py#calls` | mq_agent/tools/github_branch_protection.py#calls |  | — |
|   | 19 | `codegraph:mq_agent/tools/github_branch_protection.py#IGNORED_CHECKS` | mq_agent/tools/github_branch_protection.py#IGNORED_CHECKS |  | — |
|   | 20 | `codegraph:mq_agent/tools/github_branch_protection.py#GhJsonClient` | mq_agent/tools/github_branch_protection.py#GhJsonClient |  | — |
|   | 21 | `codegraph:mq_agent/tools/github_branch_protection.py#json` | mq_agent/tools/github_branch_protection.py#json |  | — |
|   | 22 | `codegraph:mq_agent/tools/github_branch_protection.py#main` | mq_agent/tools/github_branch_protection.py#main |  | — |
|   | 23 | `codegraph:mq_agent/tools/github_branch_protection.py#instantiates` | mq_agent/tools/github_branch_protection.py#instantiates |  | — |
|   | 24 | `codegraph:mq_agent/tools/context_pack.py#_card_text` | mq_agent/tools/context_pack.py#_card_text |  | — |
|   | 25 | `codegraph:mq_agent/tools/context_pack.py#calls` | mq_agent/tools/context_pack.py#calls |  | — |
|   | 26 | `codegraph:mq_agent/tools/context_pack.py#_bullet_lines` | mq_agent/tools/context_pack.py#_bullet_lines |  | — |
|   | 27 | `codegraph:mq_agent/tools/context_pack.py#SOURCE_EXTS` | mq_agent/tools/context_pack.py#SOURCE_EXTS |  | — |
|   | 28 | `codegraph:mq_agent/tools/context_pack.py#_sanitize_query` | mq_agent/tools/context_pack.py#_sanitize_query |  | — |
|   | 29 | `codegraph:mq_agent/tools/context_pack.py#_repo_relative` | mq_agent/tools/context_pack.py#_repo_relative |  | — |

---

## vector2

- **challenge_target:** `notebook-vector`
- **task_class:** `docs`
- **query:** `comparing endpoint management options for virtual desktop environments`
- **semantic_index:** `sha256:02a215bca17e59a8146695dfe0ec9288ce267686f990db21577540c758aaeddc`
- **catalog:** `sha256:20bc31ea1ff2773d6ecde0747ae8ab2e97ecf4449471f64aee4f429a85f8ad59`

### notebook-keyword — AVAILABLE, 10 refs

| ? | # | ref | titel / symbol | roll | även i |
|---|---|---|---|---|---|
|   | 1 | `notebook:1ABROSZ3qIyXpcZH-h-horJaxEpgS1Smb` | CITRIX AND UNICON - BRING A LIGHTWEIGHT OS AND ENDPOINT MANAGE | source | — |
|   | 2 | `notebook:1YybOcddcSrHeoO_vM9J5vCglVxNVv6ZM` | CITRIX AND UNICON - BRING A LIGHTWEIGHT OS AND ENDPOINT MANAGE | source | — |
|   | 3 | `notebook:1cLESlSyBx8caxoMvqGiVkg8bF64fxLZ6` | Azure Virtual Desktop vs. Citrix vs. Virtual Machines_ Which I | source | — |
|   | 4 | `notebook:1ScByYeD_4APvtfarjX-sgzgt-Cjzm9YL` | Implementing Conditional Access for Azure Virtual Desktop - Pa | source | — |
|   | 5 | `notebook:1udOMovGous6RDJZ-o87f_1Zt9_-6kIwF` | Azure Virtual Desktop Pricing metadata.json | source | — |
|   | 6 | `notebook:1L6F7ev7HhVWaBQ4DTxHHkXANZG_9keAw` | Microsoft Entra joined session hosts in Azure Virtual Desktop  | source | notebook-vector |
|   | 7 | `notebook:175ffmBU9qwTaWbHdl0mi887eStUONTjF` | Licensing Azure Virtual Desktop - What You Need to Know - Enso | source | notebook-vector |
|   | 8 | `notebook:1LmxED-dVSwm9jeL5OocEtZ9_tl0KnoHi` | Virtual Desktop_ Compare Platforms - Nerdio metadata.json | source | — |
|   | 9 | `notebook:1Uz9n5wlJnutN7mXfC3Sq65FD1GWs1qdy` | Azure Virtual Desktop in 2026_ Costs, Licensing, Security, and | source | — |
|   | 10 | `notebook:1a2oVDsYEzs5o-WvZbF2AYb_Fx7vfEttN` | Azure Virtual Desktop Pricing_What You Really Need to Know_ - | source | — |

### notebook-vector — AVAILABLE, 10 refs

| ? | # | ref | titel / symbol | roll | även i |
|---|---|---|---|---|---|
|   | 1 | `notebook:175ffmBU9qwTaWbHdl0mi887eStUONTjF` | Licensing Azure Virtual Desktop - What You Need to Know - Enso | source | notebook-keyword |
|   | 2 | `notebook:19qss0tihBqDy8SkH0hf9rs_wYRnBRxJL` | News _ Unicon.html | source | — |
|   | 3 | `notebook:1BIvRxoFRWnSjLVNvQ0xicplpNKtLc3ut` | HOWTO UCC Guide OS12 - IGEL Community Docs.html | source | — |
|   | 4 | `notebook:1L6F7ev7HhVWaBQ4DTxHHkXANZG_9keAw` | Microsoft Entra joined session hosts in Azure Virtual Desktop  | source | notebook-keyword |
|   | 5 | `notebook:1_X02jh3L5tenr1KIddZTkcgxmrTfBKM0` | IGEL OS 12 is the Secure Endpoint Solution for Modern Business | source | — |
|   | 6 | `notebook:1pE9wuLGJWbScOcuHrFHHrBf5GvwUDA2h` | HOWTO IGEL - IGEL Community Docs.html | source | — |
|   | 7 | `notebook:17epQXZo10TBcqNZ-hC-VUlCp3ViGL8fu` | Analys och jämförelse av marknadens ledande verktyg för fjärrs | source | — |
|   | 8 | `notebook:1SvBt4ZrOcZovy8NLMAZBKiWCy5cEuI9j` | What_s Changed in ArchiMate 3.2 - Good e-Learning.html | source | — |
|   | 9 | `notebook:1Vw1-8A6WQXZ358UcdPYQoRRpYsa0dEtv` | From Terraform to Crossplane_ Unifying Apps and Infrastructure | source | — |
|   | 10 | `notebook:1XCi4qhkFMBZMyAdfj4GnZxLzdoV1oEyd` | HDX Multimedia Settings for an IGEL OS Citrix Session.html | source | — |

### codegraph — AVAILABLE, 20 refs

| ? | # | ref | titel / symbol | roll | även i |
|---|---|---|---|---|---|
|   | 1 | `codegraph:mq_agent/tools/branch_protection_contract.py#get` | mq_agent/tools/branch_protection_contract.py#get |  | — |
|   | 2 | `codegraph:mq_agent/tools/branch_protection_contract.py#compare_protection` | mq_agent/tools/branch_protection_contract.py#compare_protectio |  | — |
|   | 3 | `codegraph:mq_agent/tools/branch_protection_contract.py#compare_check_surface` | mq_agent/tools/branch_protection_contract.py#compare_check_sur |  | — |
|   | 4 | `codegraph:mq_agent/tools/model_routing.py#get` | mq_agent/tools/model_routing.py#get |  | — |
|   | 5 | `codegraph:mq_agent/tools/model_routing.py#calls` | mq_agent/tools/model_routing.py#calls |  | — |
|   | 6 | `codegraph:mq_agent/tools/model_routing.py#_outcome_path` | mq_agent/tools/model_routing.py#_outcome_path |  | — |
|   | 7 | `codegraph:mq_agent/tools/model_routing.py#_split_contracts` | mq_agent/tools/model_routing.py#_split_contracts |  | — |
|   | 8 | `codegraph:mq_agent/tools/model_routing.py#execution_report` | mq_agent/tools/model_routing.py#execution_report |  | — |
|   | 9 | `codegraph:mq_agent/tools/model_routing.py#_read_records` | mq_agent/tools/model_routing.py#_read_records |  | — |
|   | 10 | `codegraph:mq_agent/tools/image_tools.py#image_compare` | mq_agent/tools/image_tools.py#image_compare |  | — |
|   | 11 | `codegraph:mq_agent/tools/image_tools.py#_run` | mq_agent/tools/image_tools.py#_run |  | — |
|   | 12 | `codegraph:mq_agent/tools/image_tools.py#_not_available_msg` | mq_agent/tools/image_tools.py#_not_available_msg |  | — |
|   | 13 | `codegraph:mq_agent/tools/image_tools.py#_mq_image_available` | mq_agent/tools/image_tools.py#_mq_image_available |  | — |
|   | 14 | `codegraph:mq_agent/tools/image_tools.py#image_version` | mq_agent/tools/image_tools.py#image_version |  | — |
|   | 15 | `codegraph:mq_agent/tools/image_tools.py#image_doctor` | mq_agent/tools/image_tools.py#image_doctor |  | — |
|   | 16 | `codegraph:mq_agent/tools/route_divergence.py#compare` | mq_agent/tools/route_divergence.py#compare |  | — |
|   | 17 | `codegraph:mq_agent/tools/route_divergence.py#_pair` | mq_agent/tools/route_divergence.py#_pair |  | — |
|   | 18 | `codegraph:mq_agent/tools/route_divergence.py#_delta` | mq_agent/tools/route_divergence.py#_delta |  | — |
|   | 19 | `codegraph:mq_agent/tools/route_divergence.py#route_divergence` | mq_agent/tools/route_divergence.py#route_divergence |  | — |
|   | 20 | `codegraph:mq_agent/tools/route_divergence.py#_route_summary` | mq_agent/tools/route_divergence.py#_route_summary |  | — |

---

## codegraph3

- **challenge_target:** `codegraph`
- **task_class:** `ci`
- **query:** `release gate checks and contract validation across the stack`
- **semantic_index:** `sha256:02a215bca17e59a8146695dfe0ec9288ce267686f990db21577540c758aaeddc`
- **catalog:** `sha256:20bc31ea1ff2773d6ecde0747ae8ab2e97ecf4449471f64aee4f429a85f8ad59`

### notebook-keyword — AVAILABLE, 10 refs

| ? | # | ref | titel / symbol | roll | även i |
|---|---|---|---|---|---|
|   | 1 | `notebook:1KpcdK4SAqJrY94ik6uaRVRLpkLZnM36F` | mq-stack-system-description.md metadata.json | source | — |
|   | 2 | `notebook:1bUjqbb8OgqCPDM6vhbi6RQj4-R9Ll1Mi` | docs-decision-records-DEC-004-evidence-producer-contract.md.ht | source | — |
|   | 3 | `notebook:1eiySjVyPXnF7vGVId9G98lkkUaOy5ufl` | memory-context-cards-release-state-card.md.html | source | — |
|   | 4 | `notebook:1O0R8srRzjVXiBGk5zAgbNaXnMguJLLWV` | memory-context-cards-release-state-card.md metadata.json | source | — |
|   | 5 | `notebook:185eXd6j72fOuFJye8y09hMlEVj7vVmUl` | mq-stack-system-description.md.html | source | — |
|   | 6 | `notebook:1Mccmwd1O4ThzlUkcbsf0sKUD0m1SRWj6` | memory-context-cards-mq-stack-overview.md metadata.json | source | — |
|   | 7 | `notebook:1TMit4ce-P_GUzLtZ_CjcVKiy7lOBsYGP` | memory-context-cards-mq-stack-overview.md.html | source | — |
|   | 8 | `notebook:1S0E65iYiD8VADScnqkEFXJOVy8w8NHjC` | docs-decision-records-DEC-004-evidence-producer-contract.md me | source | — |
|   | 9 | `notebook:1IHwnpRgVbVml287CJbxqo2w78yCZXEFi` | MQ Stack Intelligence metadata.json | metadata-or-other | — |
|   | 10 | `notebook:1rssRsmj7QDVz2zBh7gC5hyfnIDuBEIuX` | differences between UML 2.5.1 and UML 2.5 - Stack Overflow.htm | source | — |

### notebook-vector — AVAILABLE, 10 refs

| ? | # | ref | titel / symbol | roll | även i |
|---|---|---|---|---|---|
|   | 1 | `notebook:17xm6bddcxPF6_SxENdKo_FyhG6x35zjT` | docs__CODEGRAPH_CONTRACT_MAP.txt.html | source | — |
|   | 2 | `notebook:1KIHklhHj14mImwOWuwCWnhwlYMiv4rTT` | GitHub - Alishahryar1_free-claude-code_ Use Claude Code, Codex | source | — |
|   | 3 | `notebook:19qss0tihBqDy8SkH0hf9rs_wYRnBRxJL` | News _ Unicon.html | source | — |
|   | 4 | `notebook:1Q6xyNvkjxK8JYiEPqoQUw-n5GhBI7Fk2` | docs__memory-model.txt.html | source | — |
|   | 5 | `notebook:1u7hPiy4CMT-cbPQYxOY71cuxoQmGWEXt` | Codesigning - Comet Documentation.html | source | — |
|   | 6 | `notebook:1pE9wuLGJWbScOcuHrFHHrBf5GvwUDA2h` | HOWTO IGEL - IGEL Community Docs.html | source | — |
|   | 7 | `notebook:1Isx9_x7zgB3tuwbbKrUk6e5tD4dKlQad` | New Platform SSO with registration during Automated Device Enr | source | — |
|   | 8 | `notebook:1coMN_4PwUV5HBk6J-xRclOx84oE05LSD` | Qluxzz_avanza_ A Python library for the unofficial Avanza API  | source | — |
|   | 9 | `notebook:1Hx1s0OwT9JcUVgc8-YJagkcce-AcW3gY` | EU AI Act 2026_ Business Compliance Guide - Technova Partners. | source | — |
|   | 10 | `notebook:1Y0zQ0sNEYag7F1tAe0DGl28VdZo02bSE` | Just a moment....html | source | — |

### codegraph — AVAILABLE, 17 refs

| ? | # | ref | titel / symbol | roll | även i |
|---|---|---|---|---|---|
|   | 1 | `codegraph:mq_agent/tools/stack_release.py#record` | mq_agent/tools/stack_release.py#record |  | — |
|   | 2 | `codegraph:mq_agent/tools/stack_release.py#abort` | mq_agent/tools/stack_release.py#abort |  | — |
|   | 3 | `codegraph:mq_agent/tools/stack_release.py#_run_git` | mq_agent/tools/stack_release.py#_run_git |  | — |
|   | 4 | `codegraph:mq_agent/tools/stack_release.py#execute_stack_release` | mq_agent/tools/stack_release.py#execute_stack_release |  | — |
|   | 5 | `codegraph:mq_agent/tools/stack_release.py#_verify_release_shape` | mq_agent/tools/stack_release.py#_verify_release_shape |  | — |
|   | 6 | `codegraph:scripts/check-feedback-release.py#check_contracts` | scripts/check-feedback-release.py#check_contracts |  | — |
|   | 7 | `codegraph:scripts/check-feedback-release.py#fail` | scripts/check-feedback-release.py#fail |  | — |
|   | 8 | `codegraph:scripts/check-feedback-release.py#main` | scripts/check-feedback-release.py#main |  | — |
|   | 9 | `codegraph:scripts/check-feedback-release.py#ROOT` | scripts/check-feedback-release.py#ROOT |  | — |
|   | 10 | `codegraph:scripts/check-feedback-release.py#SCHEMAS` | scripts/check-feedback-release.py#SCHEMAS |  | — |
|   | 11 | `codegraph:scripts/check-feedback-release.py#check_command_boundary` | scripts/check-feedback-release.py#check_command_boundary |  | — |
|   | 12 | `codegraph:mq_agent/tools/contract_validation.py#validate_contract` | mq_agent/tools/contract_validation.py#validate_contract |  | — |
|   | 13 | `codegraph:mq_agent/tools/contract_validation.py#schema_path` | mq_agent/tools/contract_validation.py#schema_path |  | — |
|   | 14 | `codegraph:scripts/check-vendored-contracts.py#differences` | scripts/check-vendored-contracts.py#differences |  | — |
|   | 15 | `codegraph:scripts/check-vendored-contracts.py#load` | scripts/check-vendored-contracts.py#load |  | — |
|   | 16 | `codegraph:scripts/check-vendored-contracts.py#ROOT` | scripts/check-vendored-contracts.py#ROOT |  | — |
|   | 17 | `codegraph:scripts/check-vendored-contracts.py#MANIFEST` | scripts/check-vendored-contracts.py#MANIFEST |  | — |
