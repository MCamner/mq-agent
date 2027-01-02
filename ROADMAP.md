# mq-agent Roadmap

Current version: **v1.43.0**. Release details: [CHANGELOG.md](CHANGELOG.md).

Released: v1.27.0 — Execution instrumentation and evidence integrity.
Released: v1.28.0 — Runtime Provenance.
Released: v1.29.0 — NotebookLM Knowledge Pipeline.
Released: v1.30.0 — Evidence-Grounded Feedback Engine (Observe, Compare, Propose).
Released: v1.31.0 — Evidence-Gated Activation and Recovery.
Released: v1.32.0 — Canary v2.
Released: v1.33.0 — Policy Registry v2.
Released: v1.34.0 — Controlled activation proof and evidence integrity.
Released: v1.35.0 — MCP tool contracts and evidence-gate hardening.
Completed: the Post-v1.30 controlled activation gate has been proven end to end
on real `repo-review` evidence, including approval, Canary v2, promotion,
activation, post-activation verification and exact rollback.
Evidence: [docs/feedback-controlled-activation-e2e-evidence.md](docs/feedback-controlled-activation-e2e-evidence.md).
Completed: learned-routing readiness thresholds were calibrated against the
repository-documented real applied `docs-review` history. The total floor is now
derived as 2 routes x 10 samples = 20; 14 days and 10/route remain conservative
requirements. Automatic routing remains disabled.
Completed: complete-success docs-audit reporting and exact execution linkage
(#401); the `docs-audit-complete-success` quality era opened at that merge
(#410).
Completed: MCP tool contract checking (v1.35.0) — the gate compares
mq-agent's declared tool use with each producer's committed tool surface, and
optionally with the running server.
Next: collect complete successful `docs-review` executions on both allowlisted
routes in the new era: 10 samples per route across at least 14 days, which
`route divergence` enforces, before explicit operator promotion review. No
activation version is assigned. See
[docs/execution-completeness.md](docs/execution-completeness.md).

## Unreleased

* Bounded durable Codex/Claude worker and shared skill; see
  [worker runbook](docs/AGENT_WORKER.md). No release assigned.

## Current status

Released work is complete through v1.43.0, including the read-only durable
follow-up MVP (v1.42.0), its CI/status fixes (v1.42.1) and the explicit approved
PR continuation (v1.43.0), which is disabled in mq-mcp by default.
Future stages below retain their own completion gates.

The control-plane foundation through v1.33.0 remains complete. v1.30.0 added the
evidence-grounded feedback engine (`OBSERVE -> COMPARE -> PROPOSE`), v1.31.0 the
human-gated, task-class-scoped activation and recovery path, v1.32.0 the
bounded Canary v2 PLAN/RESULT lifecycle, and v1.33.0 content-fingerprinted
policy snapshots with rollback addressed by exact activation event.

Since v1.33.0 the control plane has been hardened on `main`:

* approval v2 with repo/commit binding, plus `approval-status` and
  `approval-revoke`
* read-only `canary-preflight`
* a separate promotion approval, so that `activate` needs both the canary
  and the promotion receipt
* `review repo` correlation to `mq.execution-outcome.v1` through task class
  `repo-review`

The controlled gate has now also been proven once end to end on real
`repo-review` evidence: readiness, approval, Canary v2, promotion, activation,
fresh post-activation verification and exact rollback all completed
successfully. The evidence receipt is recorded in
[docs/feedback-controlled-activation-e2e-evidence.md](docs/feedback-controlled-activation-e2e-evidence.md).
The final effective policy was restored to the baseline
`context-pack-v1`. Nothing activates routing, retrieval, memory or tool policy
automatically.

Evidence-based routing activation has now been reconsidered as permitted by the
completed control-plane gate. The decision is **not to enable it yet**: current
`route_readiness()` thresholds are now calibrated for applied routing decisions:
20 total observations derived from 2 routes x 10/route, with the 14-day temporal
gate retained conservatively. The
reconsideration record is in
[docs/learned-routing-activation-reconsideration.md](docs/learned-routing-activation-reconsideration.md).

| Version | Theme | Status |
| --- | --- | --- |
| v1.8.0 | Stack alert | Done |
| v1.9.0 | Stack report + release gate | Done |
| v1.10.0 | Stack release notes | Done |
| v1.11.0 | Stack contract gate | Done |
| v1.12.0 | CI integration for stack gates | Done |
| v1.13.0 | mqobsidian stack truth export | Done |
| v1.14.0 | Stack release orchestration | Done |
| v1.15.0 | Brain-integrated stack workflow | Done |
| v1.16.0 | Runtime consolidation | Done |
| v1.17.0 | Ollama runtime | Done |
| v1.18.0 | Memory engine | Done |
| v1.19.0 | Operator dashboard | Done |
| v1.20.0 | Autonomous stack | Done |
| v1.21.0 | mq-hal operator layer readiness | Done |
| v1.22.0 | Inbox ranking and promotion orchestration | Done |
| v1.23.0 | Cross-repo release automation | Released v1.23.0 |
| v1.24.0 | PR-mediated release flow | Released v1.24.0 |
| v1.24.1 | Post-release stabilization | Released v1.24.1 |
| v1.25.0 | Release Cockpit | Released v1.25.0 |
| v1.25.1 | Release Cockpit post-release audit fix | Released v1.25.1 |
| v1.26.0 | Stack Compatibility Gate | Released v1.26.0 |
| v1.27.0 | Execution instrumentation and evidence integrity | Released v1.27.0 |
| v1.28.0 | Runtime Provenance | Released v1.28.0 |
| v1.29.0 | NotebookLM Knowledge Pipeline | Released v1.29.0 |
| v1.30.0 | Evidence-Grounded Feedback Engine | Released v1.30.0 |
| v1.31.0 | Evidence-Gated Activation and Recovery | Released v1.31.0 |
| v1.32.0 | Canary v2 | Released v1.32.0 |
| v1.33.0 | Policy Registry v2 | Released v1.33.0 |
| v1.34.0 | Controlled activation proof and evidence integrity | Released v1.34.0 |
| v1.35.0 | MCP tool contracts and evidence-gate hardening | Released v1.35.0 |
| v1.36.0 | Semantic-memory status and model-runtime fixes | Released v1.36.0 |
| v1.37.0 | Persistent task queue and semantic-sync progress | Released v1.37.0 |
| v1.38.0 | Measured model token usage | Released v1.38.0 |
| v1.39.0 | Advisory pull-request review | Released v1.39.0 |
| v1.40.0 | Advisory model review for pull requests | Released v1.40.0 |
| v1.41.0 | Per-call image CLI integration | Released v1.41.0 |
| v1.42.0 | Read-only durable task follow-up and memory status | Released v1.42.0 |
| v1.42.1 | Follow-up main-CI and stopped-outcome fixes | Released v1.42.1 |
| v1.43.0 | Approved PR continuation and CodeGraph measurement | Released v1.43.0 |

## Planned — Worker queue scheduler

**Status:** planerad; ingen schemaläggare för worker-kön är implementerad.
**Uppdaterad:** 2027-01-02. Ingen release eller leveransdag är beslutad.
**Ägare:** `mq-agent`; `macos-scripts` / `mqlaunch` äger opt-in launchd-installation
och `mq-hal` visar status utan egen kö- eller återhämtningslogik.

### Problem och mål

Workern kan fortsätta efter att chatten stängts, men start och återhämtning är
manuella. Efter datoromstart saknas en tjänst som återupptar övervakningen och
startar redan godkända köjobb inom deras ursprungliga mandat.

Målet är beständig ködrift med begränsad samtidighet och synlig driftstatus.
Befintlig PR/CI-uppföljning under `follow-up` är en annan funktion; återanvänd
lämpliga driftmönster utan att blanda dess uppdrag med worker-kön.

### Befintlig grund att återanvända

Detta finns redan och räknas inte som leverans av schemaläggaren:

* [x] Beständig uppgiftskö, ägarskap och separata worktrees; se
  [Shared task queue](docs/TASK_QUEUE.md).
* [x] Codex/Claude-worker med explicita mandat, lås, heartbeat, tidsgräns,
  återkallning och PASS-bundet slutförande; se
  [worker runbook](docs/AGENT_WORKER.md) och
  [PR #527](https://github.com/MCamner/mq-agent/pull/527).
* [x] Läsande workerstatus i HAL genom producentens JSON-kontrakt; se
  [mq-hal PR #84](https://github.com/MCamner/mq-hal/pull/84).

### Etapp 0 — Mandat och schemaläggningskontrakt

* [ ] Skilj en vanlig köpost från ett uttryckligen godkänt schemalagt jobb;
  köstatus i sig får aldrig ge körbehörighet.
* [ ] Bind beställningen till uppgift, repo/revision, worktree, agent, modell,
  behörighetsprofil och budget. Definiera startfönster, mandatets giltighet och
  körtidsbudget utan tyst förlängning.
* [ ] Definiera versionerat driftstatuskontrakt med blockeringsorsaker och
  nästa åtgärd; tjänstehälsa ska hållas skild från uppgiftens verifieringsresultat.

### Etapp 1 — Avgränsad körning av godkända köjobb

* [ ] Välj endast körklara, godkända jobb med giltigt mandat; inga nya mandat,
  modellbyten eller försök får skapas automatiskt efter fel.
* [ ] Återanvänd befintlig worker och dess reservationer. Samordna flera
  schemaläggarinstanser atomiskt så att ett jobb aldrig startas dubbelt.
* [ ] Begränsa samtidighet globalt och per repo; respektera paus, avbrytande,
  återkallning och ändrad käll- eller körmiljö före dispatch.

### Etapp 2 — Återhämtning efter process- och datoromstart

* [ ] Läs beständigt tillstånd vid start och skilj levande låsägare från gamla
  heartbeat- och PID-uppgifter; lease-expiry får inte ensam ge rätt att ta över.
* [ ] Starta bara ett ännu inte dispatchat jobb om ursprungligt mandat,
  källbindning och budget fortfarande gäller.
* [ ] Stäm av befintliga verifieringskvitton utan ny agentkörning. Dispatchade
  försök med osäkra sidoeffekter ska kräva operatörsinsats, aldrig spelas om blint.

### Etapp 3 — Opt-in drift och HAL-vy

* [ ] Lägg till explicit installation, aktivering, stopp och avregistrering av
  launchd-tjänsten genom `macos-scripts` / `mqlaunch`; uppgiftsdata ska bevaras.
* [ ] Låt tjänsten återstarta övervakningen vid användarens inloggning, även efter
  datoromstart; tjänsteaktivering får inte godkänna nya modellkörningar.
* [ ] Visa aktivering, senaste heartbeat, pågående jobb, köläge och hinder i HAL
  genom mq-agents kontrakt. Saknad eller oläsbar status får inte bli en frisk tom kö.
* [ ] Uppdatera worker-dokumentation och gemensam Codex/Claude-skill när
  gränssnittet är implementerat; håll kö-, worker- och follow-up-kommandon åtskilda.

### Etapp 4 — Regressioner och driftverifiering

* [ ] Testa två schemaläggare, samtidighetsgränser och krascher före och efter
  dispatch samt mellan verifiering och slutförande, med lokala CLI-stubbar.
* [ ] Testa förbrukade eller utgångna mandat, återkallning och ändrad revision,
  binär eller behörighetsprofil; inget sådant fall får starta en otillåten körning.
* [ ] Verifiera launchd-livscykel och simulerad datoromstart med isolerat
  tjänstenamn och tillstånd, inklusive att historik och reservationer bevaras.
* [ ] Kör relevanta kontrakts-, CLI- och releasekontroller; eventuell betald
  modellpilot ska beställas separat med uttrycklig modell och budget.

**Klart när:** redan godkända jobb hanteras efter omstart inom oförändrade mandat,
samtidighetsgränser håller, HAL visar korrekt driftstatus och osäkra skrivförsök
alltid lämnas till operatören utan automatisk omkörning.

## Proposed — mq-eval: oberoende testbänk för agentresultat

**Status:** etapp 0–2 implementerade; ligger kvar i `mq-agent` tills vidare enligt beslut 2027-01-01. Sex versionsbundna syntetiska fall, separata facit, verifierare och offline-tester finns i `experiments/mq-eval/`. CI validerar sviten mot mqobsidians ägarschema. Lokal runner med macOS-sandlåda, resultatexport och jämförelse finns. Ingen modell har körts. **Uppdaterad:** 2027-01-01.
**Ägare:** `mq-agent` under inkubation; föreslaget eget repo `mq-eval` efter
verifierad prototyp. Ingen release eller leveransdag är beslutad.

**Mål:** jämför modell-, prompt- och retrievalkonfigurationer på samma
versionsbundna uppgifter med exekverbara facit. Befintlig feedback-F3 behåller
metrikjämförelser; routing, godkännande och aktivering stannar i `mq-agent`.

* [x] Etapp 0: förankra ansvar, proveniens och gemensamma eval-kontrakt hos
  kanonisk ägare före konsumentimplementation.
* [x] Etapp 1: bygg kodgranskning, CI-felsökning och dokumentationskontroll med
  facit, negativa kontrollfall och testade verifierare.
* [x] Etapp 2: kör två lokala deterministiska adaptrar på identiska underlag;
  bevisa att planterad regression upptäcks.
* [x] Beslut om eget repo: nej tills vidare (2027-01-01); underlag i
  [extraction-decision.md](experiments/mq-eval/docs/extraction-decision.md).
* [ ] Etapp 3 (pausad): paketera fristående `mq-eval`, offline-CI, JSON-resultat och
  releasegate; föreslagen första version är v0.1.0 efter godkända kriterier.
* [ ] Etapp 4: genomför en separat beställd modellpilot med fast budget,
  samtliga försök redovisade och avgränsade slutsatser.
* [ ] Etapp 5: inför läsande resultatkonsumtion i `mq-agent`; syntetiska
  benchmarkresultat får aldrig räknas som produktionsutfall eller aktivera policy.

**Klart när:** samma uppgiftsunderlag ger reproducerbar verifiering som upptäcker
avsiktlig försämring; saknad eller ojämförbar evidens blir aldrig en förbättring.
**Nästa:** inget planerat. Beslutet omprövas när en riktig konfiguration har
utvärderats eller när ett andra repo behöver testbänken.
Etapp 1 gör de kontroller schemat inte kan: unika `case_id`, att ett resultat
hör till sitt case och att `finished_at` inte ligger före `started_at`.

Detaljer, föreslagna filer, testgates och rollback:
[MQ-eval implementation plan](docs/plans/2026-12-10-mq-eval-roadmap.md).

## Planned — Durable Task Follow-up

**Status:** MVP släppt i v1.42.0 (etapp 0–3 och etapp 5:s pilot). Etapp 4, godkända fortsättningsåtgärder, är implementerad separat i denna ändring och osläppt utan version. **Uppdaterad:** 2026-12-11.
**Ägare:** `mq-agent`.

### Problem och mål

Ett uppdrag som ”bevaka CI och säg till när det är klart” behöver finnas kvar
även när chatten stängs, processen avslutas eller datorn startas om. Under
stackunderhållet behövde operatören återkomma med ”status” och ”fixa” medan
CI väntade på runners. En grön PR-kontroll var dessutom inte samma sak som
verifierad `main` efter merge.

Målet är att operatören ska kunna lämna ett avgränsat uppdrag en gång och få
en verifierad slutrapport eller en tydlig begäran om insats. Uppdragets
slutvillkor, tillstånd och behörigheter ska vara oberoende av chattsessionen.
Schemaläggaren ska kunna återuppta **bevakning**, utan att därmed återuppta
eller få rätt att utföra en skrivåtgärd.

### Befintlig grund att återanvända

Detta är verifierade byggstenar, inte leveranser av den nya funktionen:

* [x] Workflow run state, lagring och explicit resume finns i
  `mq_agent/workflows/state.py`, `storage.py` och `cli.py`.
* [x] Session checkpoints binder återupptagning till befintligt run state;
  se [README:s Session Checkpoints-status](README.md#session-checkpoints-status)
  och `mq_agent/workflows/checkpoint.py`.
* [x] Stackens status, cockpit och operatörssummering finns redan;
  återanvänd `stack status`, `stack cockpit` och `operator_dashboard.py`.
* [x] `stack loop` erbjuder avgränsade, godkända åtgärder. Det är ingen
  bakgrundsbevakare och ska inte behandlas som en sådan.

Bygg uppföljningen runt dessa komponenter. Skapa inte en andra generell
workflowmotor eller en konkurrerande Atlas-loop. En uppföljningspost får
referera en workflow-run; automatisk bevakning får inte kringgå run state,
checkpoint-bindning eller befintliga regler för resume.

### Ansvar och integrationsgränser

| Komponent | Planerat ansvar |
| --- | --- |
| `mq-agent` | Uppdrag, tillståndsmaskin, slutvillkor, kontrollintervall, återhämtning och leveransjournal. |
| `macos-scripts` / `mqlaunch` | Terminalingång och opt-in schemaläggning via launchd; ingen egen beslutande workflowlogik. |
| `mq-hal` | Visa väntande uppdrag, senaste observation, hinder och senaste slutrapport. |
| `mq-mcp` | Befintlig gräns för verktygsanrop och godkända skrivningar; ingen parallell uppdragslagring. |
| `mqobsidian` | Valfri sanerad slutrapport enligt befintliga skrivregler; inte aktiv kö eller runtime-sanning. |

### Etapp 0 — Lås kontrakt och tillstånd

**Syfte:** definiera vad ”klart” betyder innan en bakgrundsprocess byggs.
Kontraktnamn och eventuell CLI bestäms här; kommandon nedan är inga nya
implementerade användarkommandon.

* [x] Beskriv uppdrag med stabilt id, typ, ägare, målreferens, slutvillkor,
  deadline, kontrollbudget, nästa kontrolltid och senaste verifierade observation.
* [x] Lås tillstånd och övergångar: registrerat, bevakar, väntar extern tjänst,
  kräver operatör, pausat, klart, misslyckat, avbrutet och utgånget.
* [x] Håll uppdragstillstånd skilt från källans status: runnerkö, nätverksfel,
  saknad autentisering och avbruten CI är olika observationer.
* [x] Bind PR-observationer till repo, PR och exakt head-SHA; definiera separat
  om slutvillkoret är grön PR, genomförd merge eller verifierad `main`.
* [x] Definiera färskhetskrav. Saknad eller gammal evidens får aldrig bli ”klart”.
* [x] Lås lagringsformat, migrationsregler, retention och sanering.
  Lagra inte tokens, konversationer, råa verktygsloggar eller filinnehåll.
* [x] Dokumentera ansvar, hot mot tillståndsintegritet och sambandet med
  befintliga workflow- och checkpointkontrakt.

Kontrakt och evidensregler: [Durable Task Follow-up](docs/DURABLE_TASK_FOLLOW_UP.md).
Implementerat i `mq_agent/follow_up.py`, med paketerat `mq.follow-up.v1`-schema.
Lagringsreglerna är låsta som kontrakt; filskrivning och worker tillhör etapp 1.

**Acceptans:** tabellstyrda tester täcker tillåtna och förbjudna övergångar.
En PR med gröna kontroller för ett gammalt SHA uppfyller inte slutvillkoret.

### Etapp 1 — Beständig, läsande bevakning

**Syfte:** leverera ett användbart minimum utan automatiska skrivåtgärder.
Första uppdragstypen är uppföljning av PR/CI; stackverifiering kommer därefter.

* [x] Skapa, lista, visa, pausa och avbryt uppdrag via en dokumenterad CLI.
  Registrering och andra lokala tillståndsskrivningar ska vara uttryckliga;
  observationsanropen är läsande mot målrepo och externa tjänster.
* [x] Spara tillstånd atomärt med schemavalidering och skydd mot samtidiga skrivningar.
* [x] Implementera en avgränsad kontrollcykel som kan köras manuellt eller av
  en schemaläggare och sedan avslutas; inget krav på en permanent agentprocess.
* [x] Återuppta förfallna bevakningar efter process- och datoromstart.
  Ingen muterande workflow-step får återköras automatiskt.
* [x] Använd lås eller tidsbegränsad lease per uppdrag så att två workers inte
  tar samma uppdrag. Återställ övergiven lease efter kontrollerad krasch.
* [x] Hantera offline, rate limits och runnerkö med backoff, jitter och övre
  gränser för väntetid, antal försök och anropsfrekvens.
* [x] Stoppa kontroller för avbrutna, utgångna och avslutade uppdrag.
* [x] Visa ”kräver operatör” med konkret orsak när fortsatt bevakning saknar
  nödvändig åtkomst; tolka inte detta som ett testfel.

**Acceptans:** skapa ett PR-uppdrag, avsluta processen och starta om den.
Samma uppdrag fortsätter från sparat läge utan dubbla observationer eller skrivningar.

Implementerat som `mq-agent follow-up` med `follow_up_store.py`, `follow_up_cycle.py`
och `follow_up_github.py`; se [Phase 1](docs/DURABLE_TASK_FOLLOW_UP.md#phase-1--persistent-read-only-watcher).
Liveprov 2026-12-10: `main_verified` kunde inte uppnås för mq-agent eftersom den
obligatoriska kontrollen `Contract and release gates (CI mode)` hoppades över vid push till `main`.
Rättat 2026-12-11: jobbet körs nu även vid push till `main`.

### Etapp 2 — Slutrapport och pålitlig notifiering

**Syfte:** operatören ska få besked utan att fråga efter status igen.

* [x] Skapa en beständig leveranskö separat från bevakningstillståndet.
  Uppdraget kan vara klart även om meddelandet väntar på leverans.
* [x] Börja med lokalt läsbar slutrapport och en opt-in macOS-notifiering.
  Lova inte återkoppling till en stängd chatt utan en verifierad kanal.
* [x] Använd stabil händelsenyckel och leveranskvittens för deduplicering.
  Dokumentera att exakt en synlig leverans inte kan garanteras om kanalen
  saknar stöd för idempotens eller kvittens vid krasch.
* [x] Återförsök tillfälliga leveransfel med separat budget och visa när
  leveransen misslyckats; tappa inte bort den färdiga rapporten.
* [x] Meddela vid verifierat slutresultat eller när operatören behöver agera.
  Upprepade identiska köobservationer ska inte skapa notisspam.
* [x] Låt rapporten ange mål, slutvillkor, exakt verifierad revision,
  resultatets tidpunkt, evidenslänkar och eventuella kvarvarande hinder.

**Acceptans:** simulera notifieringsfel och krasch runt leverans. Rapporten
finns kvar, omleverans följer den dokumenterade garantin och kontrollcykeln
kör inte om uppdragets arbete för att en notis saknar kvittens.

Implementerat i `follow_up_report.py` och `follow_up_delivery.py` med
kommandona `follow-up report`, `deliveries` och `notify`; se
[Phase 2](docs/DURABLE_TASK_FOLLOW_UP.md#phase-2--reports-and-notification).
Garantin är minst en gång: en krasch mellan notis och kvittens kan ge en dubblett.

### Etapp 3 — Lokal drift och HAL-vy

**Syfte:** göra funktionen upptäckbar och skötselbar i den befintliga stacken.

* [x] Lägg till opt-in launchd-integration i `macos-scripts` som anropar
  mq-agent:s kontrollcykel. Installation, avstängning och avinstallation är uttryckliga.
* [x] Definiera beteende vid vila, omstart, inloggning och saknad nätanslutning.
  En missad kontroll ska inte leda till en storm av upphinnande anrop.
* [x] Visa aktiva uppdrag, senaste observation, nästa kontroll, deadline,
  hinder och leveransstatus i HAL via ett strukturerat mq-agent-resultat.
* [x] Lägg till doctor-kontroll för schemaläggare, senaste heartbeat,
  låsproblem och felande leveranskö; skilj avstängd funktion från trasig funktion.
* [x] Dokumentera körning, felsökning, retention och säker bortkoppling.
  Avstängning ska stoppa nya körningar utan att radera uppdrag eller rapporter.

**Acceptans:** ett registrerat uppdrag kan följas genom omstart och HAL visar
samma tillstånd som mq-agent. Avstängd schemaläggning rapporteras tydligt.

Implementerat i tre repon: mq-agent (#494) ger `follow-up status --json`
(`mq.follow-up-status.v1`), `follow-up doctor`, heartbeat och
`follow-up scheduler register|unregister`; `macos-scripts` (#334) ger
`mqlaunch follow-up install|enable|disable|uninstall` för LaunchAgenten
`se.mq.follow-up`; `mq-hal` (#79) ger den läsande vyn `mq-hal follow-up`. Se
[Operations](docs/DURABLE_TASK_FOLLOW_UP.md#operations-phase-3) för vila,
felsökning och bortkoppling. Acceptansen verifierades live 2026-12-10 (#499):
två uppdrag följdes genom omstart med installerad agent, utan manuellt steg,
och HAL visade samma tillstånd som mq-agent.

### Etapp 4 — Godkända fortsättningsåtgärder

**Syfte:** först efter bevisad läsande bevakning kunna slutföra avgränsade
uppdrag som ”merga när kontrollerna passerat”. Denna etapp ingår inte i MVP. Implementerad separat och släppt i v1.43.0; verifierad med falsk GitHub och riktig lokal broker, inte live-merge. Se [PR continuation](docs/PR_CONTINUATION.md).

* [x] Definiera en liten allowlist av fortsättningsåtgärder och återanvänd
  befintlig exekverings- och godkännandegräns i mq-agent/mq-mcp.
* [x] Bind godkännandet till operatör, målrepo, åtgärd, exakt revision,
  förvillkor och giltighetstid. Ny PR-head eller ändrad policy kräver ny prövning.
* [x] Kontrollera branchskydd, obligatoriska checks och aktuellt mål igen
  precis före skrivning. Ingen admin-bypass eller force-push.
* [x] Journalför avsikt och verifiera faktisk extern effekt efter krasch
  innan ett nytt försök. Blind retry av en skrivåtgärd är förbjuden.
* [x] Stöd återkallat godkännande och operatörsstopp även när uppdraget väntar.
* [x] Behandla merge och efterföljande verifiering av `main` som separata steg.
  Bekräfta inte ett bredare slutvillkor utifrån enbart mergekvittot.

**Acceptans:** tester med ny head-SHA, utgånget/återkallat tillstånd,
branchskydd och krasch efter extern effekt visar att ingen otillåten eller
okontrollerat upprepad skrivning sker.

**Historisk bedömning 2026-12-11 (före den separata skrivgränsen):** påbörja inte etappen som den är skriven. Den nya implementationen återanvänder inte workflow-runnern; mq-mcp äger nu ett separat, avstängt-som-standard mergeverktyg.

* Det finns ingen befintlig skrivgräns att återanvända för GitHub. Workflow-
  runnern kör alltid läsande och nekar verktyg med `write` eller stegvis
  godkännande (`mq_agent/workflows/policy.py`). Inget av mq-mcp:s 144 verktyg
  mergar en PR. Ett mergeverktyg vore ny kod, och enligt ansvarsgränserna
  hör det hemma i mq-mcp.
* Det som går att återanvända är godkännandemönstret:
  `hybrid_retrieval_approval` och `feedback_approval_v2` binder redan ett
  godkännande till revision, fingeravtryck och giltighetstid, med återkallelse.
* GitHub binder en merge till en exakt head på serversidan:
  `PUT /repos/O/R/pulls/N/merge` med `sha` nekas om headen har ändrats.
  Inbyggd auto-merge
  (`gh pr merge N --squash --auto --match-head-commit SHA`) täcker
  branchskydd och obligatoriska checks utan admin-bypass, återkallelse
  (`--disable-auto`) och exakt en skrivning. Lokal krasch-och-retry uppstår
  inte, eftersom GitHub utför skrivningen. Auto-merge binder däremot bara
  headen när den slås på (se provet nedan), och saknar giltighetstid och
  lokal journal.
* MVP:ns invariant står kvar: bevakaren (`follow-up run`) skriver aldrig. Om
  en egen skrivväg byggs blir den ett separat kommando med en egen
  godkännandepost, inte en del av bevakningscykeln.
* Verifiering av `main` efter merge vilar på `main_verified`. För mq-agent
  krävde det att `Contract and release gates (CI mode)` även kör vid push
  till `main`; rättat 2026-12-11.

**Prov med auto-merge 2026-12-11** (`allow_auto_merge` påslaget i mq-agent):

| Fråga | Utfall |
| --- | --- |
| Väntar merge på alla obligatoriska checks? | Ja. #507 mergades 8 s efter den sista, macOS-grinden, och inte när `smoke` och `test` blev gröna 18–22 min tidigare. |
| Stoppar en ny commit efter `--auto` mergen? | **Nej.** På slit-PR:en #508 slogs auto-merge på för commit 1; en ny commit pushad 2 s senare lämnade auto-merge påslagen, utan `AutoMergeDisabledEvent`. GitHub hade mergat den nya headen när den blev grön. |
| Nekas `--match-head-commit` med en gammal SHA? | Ja, när auto-merge slås på: `expected head oid does not match the current head oid`. |
| Fungerar `--disable-auto` som återkallelse? | Ja, omedelbart. |

Slutsats: auto-merge räcker för ”merga när kontrollerna passerat” bara om
ingen ny commit pushas efter att den slagits på. `--match-head-commit`
kontrolleras när auto-merge slås på, inte vid själva mergen, så kravet
”ny PR-head kräver ny prövning” uppfylls inte. Den som pushar till en PR
med auto-merge påslagen måste först stänga av den med `--disable-auto`.

Nästa steg: en head-bunden merge kräver `PUT /repos/O/R/pulls/N/merge` med
`sha` i skrivögonblicket. Det är den skrivväg en egen godkänd
fortsättningsåtgärd skulle bygga på: ett verktyg i mq-mcp och en separat
godkännandepost i mq-agent enligt punkterna ovan. Fram till dess gäller
auto-merge med regeln ovan.

### Etapp 5 — Verifiering, pilot och leveransgräns

* [x] Kör deterministiska tester med falsk klocka och testadaptrar för
  tillstånd, backoff, samtidighet, deadlines och notifieringar.
* [x] Kör ett kontrollerat liveprov: PR väntar på runner → kontroller passerar
  → bevakningen återupptas efter omstart → operatören får verifierad slutrapport.
* [x] Prova negativa fall: offline, förlorad åtkomst, ändrad revision,
  misslyckad/avbruten CI, diskfel och otillgänglig notifieringskanal.
* [x] Dokumentera uppmätt kontrollfördröjning, anropsmängd, återhämtningsutfall
  och eventuella leveransdubletter; sätt gränser före piloten och redovisa utfallet.
* [x] Registrera nya kontrakt och konsumenter i berörda repomanifest, med
  kontraktstester, CLI-hjälp och dokumentation innan funktionen deklareras klar.
* [x] Leverera MVP efter etapp 0–3 och deras pilotprov. Etapp 4 kräver en egen
  granskning och får inte blockera en användbar läsande första version.

Läge 2026-12-10 ([plan](docs/plans/2026-12-10-durable-task-follow-up-phase5.md),
[pilot](docs/DURABLE_TASK_FOLLOW_UP.md#pilot-phase-5)): diskfel rapporteras per
uppdrag (#496); gränserna är satta före piloten och anropen räknas med en
gh-shim (#497); offline, förlorad åtkomst, diskfel och otillgänglig
notifieringskanal är provade lokalt (#498). Liveprovet 2026-12-10 (#499)
klarade omstart med installerad schemaläggare. Ändrad revision samt
misslyckad och avbruten CI provades mot GitHub (#500, #501). Alla gränser
hölls: stoppfördröjning 15–259 s (gräns 360 s), högst 4 `GET` per
observation, inga dubbla observationer, en rapport per stopp och en notis per
rapport. Piloten hittade att `head_changed`-rapporten bar den nya headens
CI-utfall; rättat i #502. MVP:n släpptes i v1.42.0.

**Slutkriterium för MVP:** ett uttryckligen registrerat PR/CI-uppdrag överlever
omstart, når sitt evidensbundna slutvillkor eller ett tydligt stopptillstånd,
och lämnar en beständig rapport med verifierbar leveransstatus utan nya
statusfrågor från operatören. Inga repo- eller molnskrivningar sker från bevakaren.

**Rekommenderad start:** etapp 0:s tillståndstabell och ett test som bevisar att
”grön CI på fel SHA” aldrig blir ”klart”. Därefter en manuellt körbar,
läsande kontrollcykel före launchd eller notifieringsintegration.

## Released — v1.30.0 Evidence-Grounded Feedback Engine

* **Status:** Released v1.30.0 (2026-10-06).
* **Priority:** P1 — stack-level capability.
* **Owner:** `mq-agent`.
* **Primary consumers:** `mq-mcp`, `mq-hal`, `mqlaunch`, Codex/Claude through MCP.
* **Evidence sources:** `mq.execution-outcome.v1`, repo/context provenance,
  `repo-signal`, CodeGraph, NotebookLM corpus results, `mq-mcp` review evidence,
  and optional Atlas evaluation.
* **Release boundary:** `OBSERVE -> COMPARE -> PROPOSE` only.

### Why this is the next capability

The stack can already observe repositories, execution outcomes, provenance,
visual artifacts, code structure, durable memory, and an external research
corpus. The remaining system gap is the controlled feedback path between an
observed outcome and the context used by the next run.

Today the components can answer many separate questions:

```text
repo-signal        -> what is true about this repository?
CodeGraph          -> how is the code structurally related?
Notebook corpus    -> what external research material is relevant?
mq-image-analyze   -> what does this visual artifact contain?
mq-mcp             -> what tools/review evidence are available?
mq-agent           -> what actually ran, by which route, with what outcome?
mqobsidian         -> what reviewed knowledge is durable?
```

v1.30.0 closes the next bounded loop:

```text
task
  -> active context/retrieval
  -> real outcome
  -> zero-effect shadow candidate
  -> comparable evidence
  -> improvement candidate
  -> human review
```

The release does **not** make the system self-modifying. It creates the
measurement and proposal layer required before any adaptive behavior can be
considered safely.

### Architecture and ownership

| Capability | Owner | v1.30 boundary |
| --- | --- | --- |
| Experiment orchestration, correlation, comparison and candidate state | `mq-agent` | Authoritative implementation |
| Runtime tool execution, retrieval adapters and MCP exposure | `mq-mcp` | Consumer/delegate; does not own feedback policy |
| Durable reviewed memory, promotion rules and memory truth | `mqobsidian` | Existing promotion boundary remains authoritative |
| Repo intelligence | `repo-signal` | Evidence producer only |
| Visual evidence | `mq-image-analyze` | Evidence producer only |
| Operator presentation | `mq-hal` | Read-only consumer; never recomputes verdicts |
| Terminal menus/entrypoints | `mqlaunch` / `macos-scripts` | Thin delegation only |
| Evidence evaluation | Atlas Core, optional | Evaluator only; never owns activation state |
| Codex / Claude in VS Code | MCP clients | Consume `mq-mcp` tools; never bypass policy |

Hard dependency direction:

```text
Codex / Claude / Bridget
          |
          v
        mq-mcp
          |
          v
        mq-agent <----- mqlaunch / scripts
          |
          +---- runtime feedback state
          |
          +---- mqobsidian promotion boundary
          |
          `---- mq-hal read-only presentation
```

`mq-agent` must not import client-specific behavior for Codex, Claude, VS Code,
Bridget, or mqlaunch. All clients consume the same versioned CLI/JSON contract
directly or through `mq-mcp`.

### State and data boundary

Feedback runtime state must live outside every Git working tree. Recent learn
recovery incidents demonstrated that working-tree storage can be discarded by
checkout/reset and that generated namespaces can overwrite authored material.

Target runtime layout:

```text
~/.mq/feedback/
  experiments.jsonl
  comparisons.jsonl
  candidates.jsonl
  activations.jsonl        # reserved; no activation writes in v1.30
  runs/
    <feedback-run-id>.json
```

Rules:

* [x] Keep runtime records outside Git repos and outside `mqobsidian` canonical
  durable memory.
* [x] Make event records append-only; never rewrite historical experiment or
  comparison records in place.
* [x] Use atomic writes/locking so concurrent runs cannot interleave or truncate
  JSONL records.
* [x] Give every record a stable `feedback_run_id` and correlate it to the
  existing execution `run_id` when one exists.
* [x] Support an overrideable state root for tests and ephemeral environments.
* [x] Isolate all tests from the operator's real `~/.mq/feedback` store.
* [x] Bound retention/rotation; storage growth must not be unlimited.
* [x] Provide an explicit purge command for runtime feedback state.
* [x] Never store raw prompts, full diffs, source-file bodies, credentials,
  private paths, or unrestricted tool stdout in feedback records.

### Contract strategy

Do not create one oversized contract. Separate immutable observations from
derived comparison and proposal state.

Planned mq-agent-owned runtime contracts:

* [x] `mq.feedback-experiment.v1` — identifies task class, active strategy,
  shadow strategy, common snapshot/provenance, execution correlation and
  experiment terminal state.
* [x] `mq.feedback-comparison.v1` — measured deltas and evidence references;
  absent metrics remain absent rather than being invented as zero.
* [x] `mq.feedback-candidate.v1` — a reviewable proposal describing exactly
  what might change, why, scope, evidence, limitations and rollback target.
* [x] `mq.feedback-report.v1` — stable aggregate surface for MCP, HAL, scripts
  and CI consumers.
* [x] Register shipped contracts in `.mq/repo-contract.json`, package schemas
  in the wheel, and add positive/negative schema tests.
* [x] Preserve backwards readability if a later contract version is introduced;
  never rewrite old evidence into the newest shape. Done for every later
  version so far: `mq.feedback-approval.v2` and `mq.feedback-policy-event.v2`
  are written new while v1 records stay readable through schema dispatch, and
  no v1 record is rewritten.

`mqobsidian` remains the owner of durable memory/promotion contracts. v1.30
must not invent a second durable-memory schema merely to store a feedback
candidate. Promotion is a separate explicit handoff after review.

### Decision vocabulary

Feedback conclusions must use bounded states rather than a hidden composite
score:

```text
NO_DATA
INSUFFICIENT_EVIDENCE
NO_MATERIAL_DIFFERENCE
CANDIDATE_BETTER
CANDIDATE_WORSE
CONFLICTING_EVIDENCE
BLOCKED
```

* [x] Define deterministic precedence for the decision states.
* [x] Require evidence references for every conclusion except `NO_DATA`.
* [x] Never emit `CANDIDATE_BETTER` from a model's self-assessment alone.
* [x] Keep uncertainty explicit when metrics are missing or incomparable.
* [x] Do not collapse conflicting metrics into one opaque score in v1.30.

### Phase F0 — Baseline, threat model and storage

**Status:** Complete in the v1.30 F0 implementation slice. Full pytest, Ruff,
mypy, docs/gate parity, wheel install and the macOS release gate passed before
this roadmap sync.

Goal: create a safe place to record feedback experiments before any shadow
comparison changes execution behavior.

* [x] Document the trust boundary for local files, OpenAI-hosted/vector
  retrieval, NotebookLM/Drive material, CodeGraph and model-based evaluators.
* [x] Inventory the currently available execution/context metrics and mark
  which are measured, inferred, optional or unavailable.
* [x] Define representative task classes for the first evaluation set;
  start with `repo-review` and do not claim generality from one task class.
* [x] Implement the `~/.mq/feedback` state root with append-only event writers.
* [x] Add redaction and bounded-field validation before persistence.
* [x] Add corruption handling: a malformed historical line is reported and
  skipped or quarantined; it must not silently change a verdict.
* [x] Add retention/rotation and purge behavior.
* [x] Add concurrency and crash-interruption tests.
* [x] Add test fixtures proving secrets, prompts, diffs and source bodies are
  not persisted.

**F0 exit gate:** met. An experiment record can be written, read, validated,
rotated and correlated without touching a Git working tree or durable memory.
The store also reports an interrupted/truncated final record instead of treating
it as valid history. The operator-facing purge **command** remains F1 work; F0
ships only the bounded purge primitive.

### Phase F1 — Read-only operator surface

**Status:** Complete in the v1.30 F1 implementation slice. The full pytest,
Ruff, mypy, docs/gate parity, generated command-reference check, wheel/install
smoke, stack gates and macOS release gate passed before this roadmap sync.

Goal: make the new state inspectable before adding experiment execution.

Initial CLI:

```bash
mq-agent feedback status
mq-agent feedback status --json
mq-agent feedback inspect <feedback-run-id>
mq-agent feedback recent
mq-agent feedback report --task-class repo-review --since 30d
```

* [x] Implement `feedback status` with storage health, counts, newest record,
  task-class coverage and degraded-state reasons.
* [x] Implement `feedback inspect` for one immutable experiment/comparison chain.
* [x] Implement bounded `feedback recent` with stable ordering.
* [x] Implement `feedback report` using `mq.feedback-report.v1`.
* [x] Report unknown/missing metrics as unavailable, never as zero.
* [x] Add human/JSON parity tests: the human view may summarize but may not
  change the machine verdict.
* [x] Keep every F1 command read-only.

**F1 exit gate:** met for the evidence available through F1. An operator can
inspect storage health, list retained experiments, trace one experiment to its
exact store file/line, and produce a schema-valid aggregate report without
opening JSONL files manually. Comparison/candidate verdicts remain explicitly
unavailable until F3/F4; F1 does not invent them.

### Phase F2 — Active-versus-shadow context experiment

**Status:** Complete. The zero-effect repo-review experiment surface, pinned
snapshot/provenance checks, bounded collection budgets and terminal evidence
passed the full repository gate before this roadmap sync.

Goal: compare context/retrieval strategies without affecting the real task.

First supported experiment type: **context selection for `repo-review`**.

```text
same task
same repo/ref/snapshot
same evidence authorization boundary
        |
        +--> ACTIVE context strategy
        |
        `--> SHADOW context strategy
                 |
                 `--> zero execution effect
```

* [x] Add `mq-agent feedback run --task-class repo-review --repo <path> --task
  <text>` in shadow-only mode.
* [x] Record the exact active and candidate strategy identifiers.
* [x] Pin both sides to the same repository snapshot/ref and evidence
  authorization boundary.
* [x] Refuse comparison when the snapshot drifts between active and shadow
  collection unless both sides can be reconstructed against the same snapshot.
* [x] Guarantee the shadow path cannot modify prompts, routing, memory, repo
  files, tools, approvals or the real task result.
* [x] Measure retrieval/context latency independently from downstream model
  latency.
* [x] Capture context size as measured lines/bytes and tokens when a tokenizer
  is available; do not estimate a token count and label it measured.
* [x] Record source identities, freshness/provenance coverage and deduplication
  results without storing source bodies.
* [x] Make network/API use explicit per side.
* [x] Add a hard budget for candidate retrieval so shadow experiments cannot
  create unbounded latency or cost.
* [x] Add cancellation and timeout handling with terminal evidence.

**F2 exit gate:** met. Active and shadow context are collected from the same
clean Git snapshot and evidence authorization boundary, and feedback state is
operational evidence only; deleting it leaves production behavior unchanged.

### Phase F3 — Comparable evidence and evaluation

**Status:** Complete. Deterministic metric deltas, explicit relevance fixtures,
advisory-only Atlas evidence and bounded verdict precedence are implemented and
verified by regression fixtures.

Goal: decide whether a candidate is better only when the measurements support
that statement.

Baseline metrics:

* context lines/bytes and tokens when measured;
* retrieval latency;
* source count and deduplicated source count;
* provenance coverage;
* stale/contradicted source rate when deterministically knowable;
* external API/backend use;
* optional cost/tokens reported by the runtime;
* task-specific relevance/recall only when explicit labels or a deterministic
  verifier exist.

* [x] Implement deterministic delta calculation for comparable metrics.
* [x] Add a comparison validity check before any verdict.
* [x] Keep per-metric direction visible; do not hide a latency regression
  behind a retrieval-quality improvement.
* [x] Support explicit relevance fixtures for repeatable precision/recall
  evaluation.
* [x] Allow Atlas Core as an optional evidence evaluator for bounded questions,
  but require its claims to resolve to the experiment's observed evidence.
* [x] Treat model-only preference as advisory metadata, never as the verdict.
* [x] Add negative-query fixtures where the correct retrieval result is no
  answer/material.
* [x] Add stale-memory and contradictory-memory fixtures.
* [x] Add regression tests where a candidate retrieves more plausible but
  irrelevant material; this must not be classified as better.

**F3 exit gate:** met. `CANDIDATE_BETTER` is derived from stored measurements,
explicit fixtures and evidence references; evaluator prose cannot produce the
verdict.

### Phase F4 — Improvement candidates

**Status:** Complete. Candidates are append-only review proposals linked to
immutable comparisons; review states and mqobsidian handoff are explicit and no
activation state exists.

Goal: convert measured differences into a reviewable proposal without changing
the active system.

Candidate examples:

```text
context strategy candidate
retrieval ordering candidate
task-class-specific source weighting candidate
memory candidate for existing review/promotion flow
routing experiment candidate (proposal only; no activation)
```

* [x] Implement `mq-agent feedback candidates` and
  `mq-agent feedback candidate <id>`.
* [x] Require candidate scope: task class, current strategy, proposed strategy
  and exact evidence window.
* [x] Require candidate rationale, measured gains/regressions, limitations and
  safe rollback target.
* [x] Link each candidate to immutable comparison IDs.
* [x] Deduplicate materially identical candidates without deleting history.
* [x] Mark superseded/rejected/deferred candidates explicitly.
* [x] For durable knowledge, map an approved learning candidate into the
  existing mqobsidian review/promotion path rather than writing durable memory
  directly.
* [x] Do not let frequency, similarity or a high metric automatically promote
  memory or policy.

**F4 exit gate:** met. Candidate detail exposes its comparison history,
per-metric gains/regressions, limitations, rollback target and source evidence;
review state never activates production policy.

### Phase F5 — Ecosystem access

**Status:** Complete. mq-mcp, Codex/Claude profiles, mq-hal, mqlaunch and direct
JSON consumers all delegate to the same mq-agent Feedback Engine. Client rules
are documented in [docs/feedback-engine-clients.md](docs/feedback-engine-clients.md).

Implementation evidence:

* mq-mcp PR #95 — thin MCP bridge, safety classes, discovery parity and
  `feedback-review` skill;
* mq-hal PR #49 — read-only operator consumer with neutral future-state
  rendering;
* macos-scripts PR #246 — thin `mqlaunch feedback` delegation with preserved
  arguments, JSON and exit status.

Goal: expose the engine once through stable contracts, not through separate
Codex-, Claude-, Bridget- and mqlaunch-specific implementations.

#### mq-mcp / Codex / Claude

Planned MCP consumer surface after the corresponding mq-agent commands are
stable:

```text
mq_feedback_status
mq_feedback_inspect
mq_feedback_compare
mq_feedback_report
mq_feedback_candidates
mq_feedback_run
```

* [x] Keep `mq-mcp` as a delegate/adapter; comparison policy remains in
  `mq-agent`.
* [x] Expose read-only feedback tools as Class A.
* [x] Classify `mq_feedback_run` separately because it consumes bounded
  compute/API resources even though it has zero production mutation effect.
* [x] Do not expose activation/policy mutation tools to Codex or Claude in
  v1.30.
* [x] Add MCP contract/discovery tests so Codex and Claude see the same
  feedback surface.
* [x] Add one thin `feedback-review` skill/instruction surface for clients;
  the skill may describe workflow but must contain no policy implementation.

#### mq-hal

* [x] Add a read-only `mq-hal feedback` consumer after
  `mq.feedback-report.v1` is stable.
* [x] HAL must render mq-agent's verdict, evidence counts, deltas and next
  review action without recomputing them.
* [x] Unknown future states/reason codes must render neutrally, not be mapped
  to an invented local verdict.

#### mqlaunch / macos-scripts

* [x] Add a thin `mqlaunch feedback` entrypoint/menu after the mq-agent CLI is
  stable.
* [x] Delegate status, run, inspect, compare and candidate views; keep no
  feedback state or comparison logic in shell.
* [x] Preserve delegated exit codes.

#### scripts / CI / other MQ tools

* [x] Treat `mq-agent feedback ... --json` as the direct machine interface.
* [x] Document that other tools may consume reports but may not write
  `~/.mq/feedback` directly.

**F5 exit gate:** met. Codex, Claude, HAL, mqlaunch and scripts consume the
same authoritative mq-agent result without duplicated decision logic. MCP and
HAL render/delegate; mqlaunch forwards; direct clients consume `--json`; only
mq-agent owns feedback state and verdict policy.

### Phase F6 — Release hardening

**Status:** Complete in the v1.30 release-hardening slice. End-to-end/mutation
fixtures, installed-wheel checks, the canonical feedback release gate, public
docs, v1 migration coverage and two real-repo shadow runs are all in place.
Measured real-run evidence is recorded in
[docs/feedback-engine-release-evidence.md](docs/feedback-engine-release-evidence.md).

* [x] Add end-to-end fixture: one active strategy, one shadow strategy,
  comparison, candidate and report.
* [x] Add mutation tests for missing provenance, mixed snapshots, duplicated
  run IDs, stale evidence, malformed records and unavailable metrics.
* [x] Verify wheel-installed schemas and CLI behavior, not checkout-only paths.
* [x] Add release-check coverage for the feedback contracts and packaged data.
* [x] Add public-safe documentation with no private paths or captured task data.
* [x] Add README command examples and architecture diagram.
* [x] Add a migration/readability test proving historical v1 records remain
  readable after a schema extension.
* [x] Run a real `repo-review` shadow experiment against at least two MQ repos
  before release and record limitations as well as gains.
* [x] Require main CI, release-check, contract-check and stack protection check
  to pass before tagging v1.30.0.

### v1.30.0 non-goals

The following are explicitly **not** part of this release:

* [x] **No automatic activation.** A candidate may be proposed but cannot
  replace the active retrieval/context/routing policy.
* [x] **No autonomous routing.** Existing routing behavior remains authoritative.
* [x] **No direct durable-memory writes from feedback.** mqobsidian review and
  promotion boundaries remain intact.
* [x] **No new generic memory engine.** Reuse current keyword/vector/CodeGraph
  and memory surfaces.
* [x] **No graph database requirement.** A provenance graph/projection may be
  consumed later, but v1.30 must not require Neo4j/Kuzu/another service.
* [x] **No client-specific engines.** Codex, Claude, Bridget and VS Code do not
  get separate feedback implementations.
* [x] **No raw conversation capture.** Session continuity work must use typed,
  sanitized facts only and is not required for v1.30.
* [x] **No opaque global score.** Per-metric evidence stays visible.
* [x] **No claim that one task class generalizes to all MQ workflows.**
* [x] **No replacement of existing execution telemetry.** Feedback correlates
  to `mq.execution-outcome.v1`; it does not duplicate it.

These are boundary checkboxes, not implementation work; they are complete only
when release tests prove the forbidden behavior is absent.

### v1.30.0 release checkpoint

* [x] F0-F6 Feedback Engine implementation is complete on `main`.
* [x] Read-only activation readiness is implemented without any activation path.
* [x] Exact-code review receipts are verified and persisted by content address.
* [x] The shell hard-block list matches `docs/SAFETY_CONTRACT.md`.
* [x] Stack protection governance reports `WORKFLOW_MUTATION_RISK` for
  push-to-main workflows that attempt direct commit/push.
* [x] PR #333 passed tests, lint, type checks, docs consistency, install smoke,
  macOS release-check and stack contract/release gates before merge.
* [x] GitHub's live `main` branch summary reports the six declared required
  mq-agent status contexts, each pinned to GitHub Actions app id 15368.
* [x] Tag and publish `v1.30.0` from the merged release-prep commit.
* [x] Verify the published release artifact and installed runtime identity.

### Post-v1.30 gate — controlled activation and rollback

This follow-up is intentionally **not committed to a version** until v1.30 has
produced enough real evidence. It begins only when the experiment corpus can
justify an activation design.

* [x] Define per-task-class promotion criteria from observed outcomes rather
  than adopting a provisional threshold as policy. Promotion readiness now
  correlates comparison -> experiment -> exact execution outcome, derives
  bounded sample/temporal/success criteria from that task-class population,
  and binds human approval to the exact readiness fingerprint.
* [x] Require human approval bound to the exact candidate, evidence window,
  active policy and proposed policy.
* [x] Make approval expire when the candidate readiness/fingerprint or active
  policy changes; canary evidence must be recorded after approval.
* [x] Activate one task class independently; never switch all workloads at once.
* [x] Record activation as an append-only event.
* [x] Provide deterministic rollback to the immediately prior policy.
* [x] Compare post-activation outcomes against the measured shadow baseline and
  surface material regressions.
* [x] Keep a kill switch that restores pre-feedback behavior without deleting
  historical evidence.
* [x] Only after this gate is proven may evidence-based routing activation be
  reconsidered. Reconsidered 2026-10-13 after the real `repo-review` E2E proof:
  automatic learned routing remains disabled and operator approval remains
  mandatory.
* [x] Calibrate learned-routing readiness thresholds against real applied
  `docs-review` history. The documented progression reached 14 observations,
  2 routes, 3.502 days and 5/route without becoming eligible. Calibration removes
  only the redundant 30-total floor: with 2 routes and 10/route, the total floor
  is derived as 20. The 10/route and 14-day gates remain conservative because
  the real history did not reach them. See
  [docs/learned-routing-readiness-calibration.md](docs/learned-routing-readiness-calibration.md).
  Passing readiness still permits only operator review; it never authorizes or
  enables routing automatically.

### v1.33.0 Policy Registry v2 checkpoint

* [x] Define and package `mq.feedback-policy-snapshot.v1`.
* [x] Record immutable before/after snapshots for every new activation.
* [x] Content-fingerprint snapshots and re-verify before rollback.
* [x] Address rollback by exact activation policy event id.
* [x] Refuse rollback when the activation is historical, already rolled back or
  predates snapshot binding.
* [x] Append the rollback result as a new immutable policy snapshot and event.
* [x] Surface current policy snapshot through `feedback policy`.
* [x] Preserve existing `context pack --codegraph auto` behavior.

### Perception Review v2 checkpoint

* [x] mq-image-analyze owns and content-addresses canonical `perception.v1`
  evidence; mq-agent never re-opens or reinterprets image pixels.
* [x] mq-mcp vendors the canonical producer schema and validates both schema and
  evidence fingerprint before review.
* [x] mq-mcp performs bounded risk/architecture review without reopening the
  image and emits `mq.perception-review.v1` findings with exact evidence refs.
* [x] Optional `mq.perception-review-receipt.v1` binds perception id, review id,
  reviewer runtime identity and an exact repository commit when requested.
* [x] mq-agent `review perception` orchestrates producer -> review -> receipt,
  validates both consumer contracts, and fails closed on mismatched references
  or a refused requested receipt.
* [x] Codex and Claude discover the same `review_perception` mq-mcp tool surface.
* [x] Receipt payloads contain no raw image bytes, OCR body, detected regions or
  local image path.

### State Recovery v2 checkpoint

* [x] Define and package content-addressed `mq.state-snapshot.v2` while keeping
  historical `mq.state-snapshot.v1` readable and restorable.
* [x] Record logical path, state format/schema version, byte size and SHA-256
  fingerprint for every v2 snapshot file.
* [x] Add only versioned local Notebook state: Drive inventory, corpus catalog,
  corpus build checkpoint, incremental sync state and disposable semantic index.
* [x] Validate Notebook schema identity before snapshot and again during verify;
  unknown versions fail closed.
* [x] Refuse sensitive-key fields and raw source-text fields in newly allowlisted
  Notebook state.
* [x] Make v2 manifest metadata itself content-addressed and reject tampering.
* [x] Add full restore dry-run with zero writes; actual restore remains
  explicitly approval-gated.
* [x] Preserve unrelated current files during restore and never delete state.
* [x] Keep generic memory, HAL free-form notes, environment-sensitive state,
  Notebook source bodies and remote vector-store state/contents excluded.

### Session Checkpoints checkpoint

* [x] Define and package content-addressed `mq.workflow-checkpoint.v1`.
* [x] Build checkpoints only over existing paused/failed workflow run state;
  keep `WorkflowRun` authoritative rather than creating a second state machine.
* [x] Bind exact run bytes and the exact current workflow template fingerprint.
* [x] Require an explicit owner label and bounded 1-168 hour expiry.
* [x] Persist only typed resume references: run id/status, repo name, current
  step, passed/resumable step ids and replan count.
* [x] Exclude task prose, tool args/results, raw transcripts, file bodies,
  credentials/environment data and private absolute repository paths.
* [x] Fail closed on owner mismatch, expiry, checkpoint tamper, run drift,
  template drift, repository identity drift and step-state drift.
* [x] Add read-only checkpoint status and zero-write resume dry-run.
* [x] Require explicit approval before resume persistence or tool execution.
* [x] Make checkpoints single-use by persisting resumed run state before
  execution, invalidating the checkpoint's exact run fingerprint.

### Outcome-derived Promotion Criteria checkpoint

* [x] Correlate promotion evidence through comparison -> feedback experiment ->
  exact `mq.execution-outcome.v1` run id.
* [x] Keep feedback task class authoritative; do not map `repo-review` onto the
  separate execution-outcome task-class vocabulary.
* [x] Require a minimum calibration population before deriving criteria.
* [x] Derive bounded candidate sample size from task-class population size.
* [x] Derive temporal coverage from observed task-class cadence.
* [x] Require candidate-linked real outcomes to meet the task-class success-rate
  baseline.
* [x] Fingerprint calibration population and exact linked outcome evidence.
* [x] Bind new human approvals to that readiness fingerprint and fail closed on
  subsequent evidence drift.
* [x] Keep human approval, Canary v2 and explicit activation requirements
  unchanged; no automatic promotion or routing is introduced.

### Hybrid Retrieval v2 checkpoint

* [x] Define and package `mq.hybrid-retrieval.v2` without changing the historical
  `mq.hybrid-retrieval-shadow.v1` contract.
* [x] Keep authoritative mq-mcp semantic memory unchanged and run every added
  retrieval channel as zero-effect shadow evidence.
* [x] Measure vector, keyword, Notebook and installed CodeGraph MCP channels
  independently, preserving unavailable/skipped state instead of fabricating zeroes.
* [x] Merge normalized references with deterministic reciprocal-rank fusion and
  stable tie-breaking; preserve per-channel rank provenance on every merged ref.
* [x] Deduplicate Notebook identity across lexical and semantic retrieval channels.
* [x] Measure precision, recall, contradiction rate and stale rate only against an
  explicit relevance fixture; otherwise report those quality metrics unavailable.
* [x] Measure per-channel latency and a deterministic retrieval-payload token
  estimate without retaining query text or retrieved bodies.
* [x] Require the active semantic baseline plus at least one additional measured
  channel for PASS.
* [x] Keep `promotion_eligible=false`; PASS means the measurement ran, not that
  any retrieval policy may be activated.
* [x] Preserve existing `context pack --codegraph auto` semantics.

### Hybrid Retrieval v2 evidence-collection checkpoint

* [x] Define and package operator-input `mq.hybrid-retrieval-suite.v1`.
* [x] Define and package content-addressed
  `mq.hybrid-retrieval-evidence-set.v1`.
* [x] Execute every suite case through the real Hybrid Retrieval v2 channel
  adapters; CI fixtures verify the mechanism but are never labeled real-run evidence.
* [x] Require an explicit relevance fixture for every evidence case.
* [x] Persist each v2 run by content fingerprint and bind the evidence set to
  exact run, query and fixture hashes.
* [x] Aggregate task-class coverage, PASS/INSUFFICIENT counts, precision, recall,
  contradiction, stale, token-delta and channel-latency metrics.
* [x] Keep raw queries, local paths and retrieved bodies out of persisted
  evidence sets.
* [x] Verify referenced run content and query/fixture binding before reporting
  a stored evidence set as VERIFIED.
* [x] Keep evidence zero-effect and `promotion_eligible=false`; representativeness
  remains an operator review question rather than a hard-coded promotion threshold.
* [x] Run the suite against the operator's live mq-mcp + Notebook runtime and
  review the resulting task-class coverage. The first fixture-backed run covered
  repo-review, ci and docs with mq-mcp semantic + Notebook keyword, measured
  recall 1.0 and precision 0.10, and kept CodeGraph explicitly unavailable.
* [x] Add Notebook vector as a third live channel and rerun the same cases. The
  bounded D8 index was technically available but did not improve measured
  precision and increased retrieval payload size, exposing sampling bias in the
  experiment index rather than evidence for promotion.
* [x] Fix D8 bounded sampling to filter unsupported MIME before selection and
  spread selected files across notebooks before taking a second item from any
  notebook; retain source-before-derived ordering and explicit build trace.
* [x] Rebuild the operator D8 semantic index with the balanced sampler and rerun
  the exact same fixture-backed evidence suite before changing fusion policy.
  The controlled 2026-10-08 rerun selected 50 text-capable files across 50
  notebooks, fetched 22 files from 22 notebooks, built 120 chunks at 768
  dimensions, and produced evidence set
  `sha256:00631f506409075ee77e7aff0907df0b2425ebab8fba67dc4b5ab20a173834ca`.
  Precision remained 0.10, recall 1.0, contradiction/stale rates 0.0, and mean
  token delta versus the active baseline was +2962.67. Balanced sampling fixed
  the experiment bias but produced no measured retrieval-quality benefit, so no
  RRF/promotion change is justified by this evidence.
* [x] Bind exact Notebook catalog and semantic-index content fingerprints into
  each Hybrid Retrieval v2 run/evidence chain so a vector result proves which
  local D8 state it measured. New writes hash the exact JSON byte stream consumed
  by each Notebook channel, project those bindings into the evidence case and
  verify case-to-run equality. Historical v2 runs/evidence without the extension
  remain readable.
* [x] Connect CodeGraph as an independently measured Hybrid Retrieval channel
  for operator runs. Prefer a connected `codegraph_explore` MCP tool; when
  mq-agent is itself outside an MCP client, use CodeGraph's local read-only
  `codegraph explore` CLI equivalent against the selected repository root.
  Missing CLI/index/root remains explicit UNAVAILABLE evidence.
* [x] Rerun the unchanged fixture-backed live suite with CodeGraph available and
  record its channel coverage, quality, payload and latency separately before
  considering any fusion-policy change. The controlled 2026-10-08 run used the
  same suite fingerprint
  `sha256:71d617e60fc1947dcf3c51f0188175cc4494150df287f49196b951eda885cb52`,
  measured CodeGraph AVAILABLE in 3/3 cases with no unavailable channels, and
  produced evidence set
  `sha256:328144cca7b3e30164700836a738b6ad3fcb1775d565cf3fb5f7afa6593ae49e`.
  Precision remained 0.10, recall remained 1.0, contradiction/stale rates
  remained 0.0, while mean token delta versus the active baseline rose from
  +2962.67 in the balanced-D8 run to +8722.33 (+5759.66, about +194%). Mean
  total channel latency was 1032.71 ms. CodeGraph availability is now proven,
  but this fixture set shows no measured quality gain and a large payload cost;
  no RRF or promotion change is justified by this evidence.
* [x] Add deterministic Hybrid Retrieval channel-ablation support over the same
  fixture-backed suite. New runs bind explicit Notebook keyword, Notebook vector
  and CodeGraph channel selection; `hybrid-evidence ablate` measures an
  active-only baseline plus the seven fixed optional-channel combinations and
  persists a content-addressed `mq.hybrid-retrieval-ablation.v1` record whose
  evidence references, channel selections and aggregate deltas are independently
  verifiable. Historical v2/evidence records remain readable.
* [x] Run the unchanged live repo-review, ci and docs suite through the ablation
  matrix and record each optional channel's marginal precision/recall, payload
  and latency contribution before any fusion-policy change. The controlled
  2026-10-08 ablation
  `sha256:84ce33fc6e7b1d523f25569cf8054e25586fdb4f8601b0810e8c5d338f5ff814`
  measured active-only at precision/recall 1.0/1.0 with zero token delta.
  Keyword, vector and CodeGraph singleton variants each kept recall at 1.0 but
  reduced precision to 0.1 while adding about +1643.67, +1319.0 and +5760.67
  tokens respectively. The all-channel variant remained 0.1/1.0 at +8723.33
  tokens. No optional channel earned admission from this evidence.
* [x] Add a read-only, task-class-isolated Evidence-Gated Channel Admission
  contract. `hybrid-evidence admission` re-verifies one content-addressed
  ablation and its singleton evidence, requires identical case identity, and
  marks a channel ELIGIBLE only when measured quality improves with no
  precision/recall/contradiction/stale regression. Token/latency deltas are
  reported but no budget threshold is invented. The gate cannot activate or
  mutate runtime policy.
* [x] Run the admission gate against the live ablation and persist/verify the
  resulting task-class decision before designing any runtime policy consumer.
  Admission
  `sha256:371494446413675d7f08984623b02233b3f472ee63e9995d9a24b06efeed6022`
  verified with no errors on 2026-10-08. The global decision and each of
  repo-review, ci and docs are ACTIVE_ONLY with no eligible optional channels;
  all gate requirements pass and `next_action=keep-active-only`.
* [x] Add a content-addressed read-only Hybrid Retrieval runtime policy plan.
  `hybrid-evidence policy-plan` requires a verified admission and exact task
  class, then emits proposed and effective channel selections separately.
  ACTIVE_ONLY remains effective active-only; even when future evidence makes an
  optional channel eligible, the plan can only mark it proposed/REVIEW_REQUIRED.
  There is no apply command or runtime consumer and unknown task classes fail
  closed.
* [x] Add a fail-closed policy-plan closure audit for an exact operator-supplied
  plan set. `hybrid-evidence policy-plan-audit` re-verifies every referenced
  content address, requires one shared expected admission, requires an exact
  unique task-class set, and refuses any non-ACTIVE_ONLY decision, eligible
  optional channel, or non-active-only proposed/effective selection. The audit
  remains read-only and cannot enable runtime consumption.
* [x] Run and verify policy plans for the live ci, docs and repo-review decisions
  before considering any runtime consumer. The 2026-10-08 closure audit verified
  all three exact plans with no errors against admission
  `sha256:371494446413675d7f08984623b02233b3f472ee63e9995d9a24b06efeed6022`:
  ci `sha256:7815c1ef2d628bcb45d1dea2e8b33353802e645c67c850be50c03139fa185d8a`,
  docs `sha256:5290ef69987e46db86b075f299c16ea41ef6fdc0004bcb18e4098bc32d69ac33`,
  repo-review `sha256:ab09e581e5592bbb4180b0984c6b8555fcca890f508daa6efebf5af0bb33ca56`.
  Every decision is ACTIVE_ONLY, all expected task classes are present exactly
  once, effective optional channels remain false, and runtime consumption is
  unavailable.
* [x] Add a discriminating zero-effect Hybrid Retrieval challenge contract and
  runner. Suite cases may declare an optional `challenge_target` for Notebook
  keyword, Notebook vector or CodeGraph. `hybrid-evidence challenge` runs the
  unchanged fixed ablation matrix, binds the exact suite SHA, keeps PASS
  measurement success separate from `discriminating=true`, and requires at
  least one measured non-ceiling singleton quality gain per optional channel
  before calling the suite discriminating. Challenge evidence is
  content-addressed and re-verifiable; runtime consumption remains unavailable.
* [x] Add read-only live challenge candidate discovery.
  `hybrid-evidence challenge-candidates` runs the existing zero-effect retrieval
  channels without a relevance fixture, exposes real normalized optional-channel
  refs plus bounded local Notebook metadata, identifies optional overlap, and
  keeps relevance explicitly operator-reviewed. It never persists candidates or
  writes fixtures automatically.
* [x] Curate and run the live discriminating challenge suite where active-only
  does not already saturate precision/recall at 1.0/1.0. First use
  `challenge-candidates` to select real Notebook keyword/vector and CodeGraph
  refs, then author fixture-backed target cases and require `status=PASS`,
  `discriminating=true` and VERIFIED challenge evidence before reopening
  admission or runtime-consumption design.
  Three operator-authored cases, one per optional channel, three expected refs
  each: `status=PASS`, `discriminating=true`, challenge
  `sha256:f700fae0…` VERIFIED. Baseline was 0.0/0.0 on every case, so none
  saturated. Deltas against active-only: notebook-keyword +0.3 precision /
  +1.0 recall, notebook-vector +0.3 / +1.0, codegraph +0.2 / +0.667.
  CodeGraph's 0.667 is the first intermediate recall in this chain; a single
  expected ref at `top_k: 10` can only yield 0.0 or 1.0, which is why the
  earlier placeholder suite reported identical deltas for all three channels
  and measured hit/miss rather than ranking.
  Two preconditions were added to get here. The semantic index was rebuilt
  after the embedding request was bounded by its timeout rather than by the
  corpus (#367) and P1 was made to refuse a PASS for an index that fetched
  nothing (#368): 1982 chunks over 252 documents across all 201 notebooks,
  17 of them MQ-domain, against 120 chunks over 22 documents with zero MQ
  material before. Keyword/vector ref overlap fell from 66% to ~15%.
  Case selection is gated on candidate source diversity (#369) so a pool of
  derivatives cannot stand in for a measurable one; exclusions and the reason
  for each are recorded in `.mq/hybrid-challenge/EXCLUSIONS.md`.
  Known limit: three expected refs resolve recall in steps of 0.33, and two of
  the three channels landed at 1.0. Finer resolution needs more
  operator-authored refs per case, not a code change.

* [x] Re-evaluate admission against the discriminating challenge's verified
  ablation. On 2026-10-11, admission `sha256:9526d1b1…` was persisted and
  VERIFIED with no errors: codegraph eligible for ci, notebook-keyword and
  notebook-vector for docs, notebook-keyword for repo-review. Three new
  zero-effect policy plans individually verify and return REVIEW_REQUIRED.
  The existing ACTIVE_ONLY closure audit refuses this positive proposal set;
  runtime consumption remains unavailable.

* [x] Add a separate read-only positive-proposal review gate.
  `hybrid-evidence policy-proposal-review` verifies the exact policy-plan set,
  admission and discriminating challenge against the same ablation and suite.
  The live ci/docs/repo-review set returns VERIFIED with no errors and
  REVIEW_REQUIRED; the ACTIVE_ONLY closure audit remains unchanged.

* [x] Add mq-agent-owned Hybrid Retrieval approval and revocation contracts.
  Initial scope is repo-review/notebook-keyword. Receipts bind exact proposal,
  challenge/admission evidence, measured catalog, observed runtime commit,
  explicit token/timeout budgets and expiry. CLI approval and revocation require
  --approve; verification fails closed on stale or revoked receipts.

* [x] Implement an explicit single-channel reference consumer.
  `memory retrieve` supports receipt-bound repo-review/Notebook keyword opt-in
  with fixed measured top-k=10, unchanged RRF, subprocess timeout, token budget
  and active-only fallback. `MQ_HYBRID_CONSUMPTION=off` disables consumption.
  Existing semantic search and agent routing remain unchanged.

* [x] Validate bounded operator consumption and rollback on 2026-10-11.
  The approved repo-review/keyword run returned HYBRID with 183 additional
  estimated tokens and 791.052 ms optional latency, within limits of 2,000 tokens
  and 5,000 ms. The receipt had a 15-minute validity period and was immediately
  revoked. Kill-switch and revocation returned unchanged active-only references.
  See the [validation evidence](docs/plans/2026-10-11-hybrid-runtime-consumption.md#task-4-bounded-operator-validation).

Next roadmap item: **Broaden repo-review retrieval evidence** — define more
operator-authored cases and relevance labels before proposing automatic agent
integration. One live case verifies consumption and rollback, not general
retrieval quality. Keep fixed RRF/top-k and require a new explicit receipt for
any further optional consumption.
The [expanded evidence plan](docs/plans/2026-10-11-hybrid-repo-review-evidence.md)
measured five operator-confirmed questions: keyword returned one answer-bearing
source in 50 reviewed candidates (AI-drafted, operator-confirmed labels). The
verified ablation does not support automatic agent integration.
That run predates a Swedish stop-word fix in the keyword channel. A verified
re-measurement with the same questions and fresh operator labels rose from 1 to
9 answer-bearing references in 50; exact title-token matching remains a limit.

### v1.32.0 Canary v2 checkpoint

* [x] Define and package `mq.feedback-canary.v1`.
* [x] Bind each plan to exact candidate fingerprint, approval, task class,
  strategy pair and policy snapshot.
* [x] Bound runs by execution count, minimum evidence, maximum duration and
  maximum failure rate.
* [x] Append one immutable RESULT per plan with deterministic
  PASS/FAIL/INSUFFICIENT_EVIDENCE.
* [x] Aggregate measured latency, grounding and context deltas; keep fallback
  delta unavailable until correlated measured evidence exists.
* [x] Fail closed on approval drift, policy drift, duplicate result or stale
  evidence references.
* [x] Require Canary v2 PASS before activation; legacy comparison canary checks
  remain read-only.
* [x] Re-verify referenced feedback runs/comparisons before activation.
* [x] Preserve existing `context pack --codegraph auto` behavior.

### Post-v1.30 P0-P3 control-plane checkpoint

Implemented after v1.30.0 without changing the released v1.30 boundary:

* [x] Approval receipts are content-bound, expiring and explicit-write gated.
* [x] `feedback canary-run` creates new post-approval zero-effect evidence.
* [x] Task-class activation is append-only and consumed only through explicit
  `context pack --codegraph policy`; the existing `auto` default is unchanged.
* [x] Rollback is append-only and `MQ_FEEDBACK_ACTIVATION=off` is a non-destructive
  kill switch.
* [x] Structured measured runtime fallback evidence records from/to/reason/stage.
* [x] `review perception` delegates extraction to mq-image-analyze and preserves
  producer risk signals without a second vision engine.
* [x] Allowlisted runtime state supports inventory, content-hashed snapshot,
  verification and explicit restore; free-form notes, credentials and remote
  vector state are excluded.
* [x] Typed session facts can enter the existing `memory-observation.v1`
  review/promotion path without raw transcript capture or automatic promotion.
* [x] Hybrid retrieval can run in zero-effect shadow mode across existing
  mq-mcp semantic memory and optional Notebook lexical/semantic channels.
* [x] Replace the provisional promotion threshold with per-task-class criteria
  derived from accumulated real outcomes. Missing/ambiguous execution
  correlation fails closed; no feedback/execution task-class mapping is
  invented, and approval is bound to the exact calibrated evidence set.

### Definition of done — v1.30.0

* [x] `mq-agent feedback status|inspect|recent|report` are stable and tested.
* [x] A `repo-review` active-vs-shadow experiment runs against one pinned
  evidence snapshot with zero effect on the production result.
* [x] Comparisons expose per-metric evidence and bounded decision states.
* [x] Improvement candidates are reviewable, immutable by reference and never
  auto-activated.
* [x] Runtime feedback data survives Git checkouts because it does not live in
  a working tree.
* [x] Secrets/raw prompts/diffs/source bodies are absent from persisted records.
* [x] Tests cannot contaminate the operator evidence store.
* [x] Stable JSON is sufficient for mq-mcp, mq-hal, mqlaunch and scripts to
  integrate without importing mq-agent internals.
* [x] At least one Codex/Claude MCP workflow can read/report feedback evidence
  through mq-mcp without direct filesystem access.
* [x] At least one mqlaunch/HAL path can present the same authoritative verdict.
* [x] No activation command or MCP policy-mutation tool ships in v1.30.0.
* [x] README, command docs, repo contract, changelog and public roadmap agree
  on the release boundary.

### Recommended implementation order

1. F0 storage, threat model and contracts.
2. F1 read-only status/inspect/report.
3. F2 one `repo-review` context shadow experiment.
4. F3 deterministic comparison and evaluation fixtures.
5. F4 candidate generation and review lifecycle.
6. F5 mq-mcp first, then mq-hal and mqlaunch consumers.
7. F6 end-to-end hardening and real-repo evidence.
8. Release v1.30.0.
9. Collect evidence before deciding whether controlled activation deserves a
   follow-up release.

### Success test

The release is successful when the stack can answer this question with
traceable evidence:

> For this task class, did the candidate context/retrieval strategy improve the
> measured result enough to justify human review, without changing production
> behavior to find out?

If the answer cannot be reproduced from stored evidence, the feedback engine is
not ready regardless of how plausible the recommendation sounds.

## Released — v1.29.0 NotebookLM Knowledge Pipeline

Released 2026-09-29. NotebookLM material is now a governed MQ knowledge source
rather than a loose Drive archive.

* [x] Deterministic corpus builder and `notebook-corpus-index.v1`.
* [x] Quota-aware Google Drive inventory and mixed legacy/canonical layout support.
* [x] Metadata/text search, bounded selective retrieval, cross-notebook research,
  and interaction-gap analysis.
* [x] Local Ollama semantic retrieval with disposable, provenance-bearing vectors.
* [x] P0-P5 operator pipeline: build, status, sync, evidence, and Atlas handoff.
* [x] Reconciled manifest integrity gate with verified SHA-256 overlay.
* [x] Incremental NEW/CHANGED/REMOVED/UNCHANGED sync with vector reuse.
* [x] Atlas evidence workspace that keeps derived/interactions non-claim-eligible.
* [x] Signal/mq-mcp ingress provenance hardening and CI/release-gate parity.

## Completed — v1.24.1 Post-release stabilization

The release path now supports `direct`, `pull_request`, and `manual` contract
modes. This release aligned dry-run planning, execution policy, contract-check
coverage, and operator documentation.

* [x] Make single-repo dry-run plans release-mode aware.
* [x] Include `mqobsidian` in contract-check coverage.
* [x] Document prepare, merge, finalize, and direct/manual behavior.
* [x] Set current direction to post-v1.24 stabilization.
* [x] Restore a green repo-wide Ruff baseline.
* [x] Centralize release-mode policy used by single- and multi-repo flows.

## Completed — v1.25.0–v1.25.1 Release Cockpit

Released 2026-08-10. v1.25.1 fixed the post-release audit classification so
an aligned published release resolves to `AUDITED` rather than treating its
existing tag and lack of unreleased commits as prepare blockers.

### Product direction

v1.24.1 proved the PR-mediated release chain end to end. v1.25 made that safe
machinery understandable from one operator-facing surface: `mq-agent` shows
the current release state, explains blockers in plain language, and recommends
exactly one safe next action.

The release engine already exists. v1.25.0 improves the experience around it;
it does not introduce another release mechanism.

### Goals

#### 1. Add `mq-agent ship status`

* [x] Add a read-only `mq-agent ship status` command.
* [x] Show repository, current and target versions, latest tag and target,
  local `main` state, CI state, release-check, contract-check, stack preflight,
  open release PR, and GitHub Release state.
* [x] Make the default output answer: “Can I release safely right now?”
* [x] Add a stable `--json` representation for future CI and `mqlaunch`
  consumers.

#### 2. Define one release state model

* [x] Define and test these states:
  `IDLE`, `BLOCKED`, `PREFLIGHT_READY`, `PREPARED_PR`, `PR_GREEN`, `MERGED`,
  `FINALIZED`, `PUBLISHED`, and `AUDITED`.
* [x] Give states an explicit precedence so one snapshot cannot resolve to
  multiple states.
* [x] Require a target version before reporting `PREFLIGHT_READY`; aligned
  current version and tag without a target remains `IDLE`.
* [x] Treat `AUDITED` as a verified snapshot, not permanent stored truth.

State meanings:

| State | Meaning |
| --- | --- |
| `IDLE` | No target release is in progress; current version and tag align |
| `BLOCKED` | At least one safety prerequisite prevents progress |
| `PREFLIGHT_READY` | A target exists and all prepare prerequisites pass |
| `PREPARED_PR` | A release PR exists; no release tag exists |
| `PR_GREEN` | The release PR is open, reviewed as required, and CI is green |
| `MERGED` | The release PR is merged; the release tag does not yet exist |
| `FINALIZED` | The annotated tag exists and targets the verified mergecommit |
| `PUBLISHED` | Tag, GitHub Release, and version surfaces align |
| `AUDITED` | A post-release audit currently passes without blockers |

#### 3. Recommend exactly one next action

* [x] Return one deterministic next action for every state.
* [x] Include a copy-pasteable command only when the action is local and safe
  for the current state.
* [x] Return `No action needed` when the latest release is audited.
* [x] Keep human review and merge decisions explicit; do not present them as
  automatic execution.

#### 4. Explain blockers in operator language

* [x] Map dirty or missing repos, failed CI, failed release or contract gates,
  blocked stack preflight, existing tags, an unmerged release PR, a wrong tag
  target, and a missing GitHub Release to bounded explanations.
* [x] Include the affected repo or release identifier when known.
* [x] Preserve the underlying machine-readable reason in JSON output.
* [x] Do not hide partial or unavailable checks behind a green summary.

#### 5. Add `mq-agent ship proof`

* [x] Add a read-only proof view for the current or selected release.
* [x] Include version, release PR, mergecommit, tag name and type, tag target,
  GitHub Release status and URL, CI status, release and contract checks, stack
  preflight, and local `main` cleanliness.
* [x] Add `--json`.

#### 6. Add `mq-agent ship audit`

* [x] Verify that local `main` is clean and synced with `origin/main`.
* [x] Verify version surfaces, latest tag, annotated tag target, GitHub
  Release, main CI, release-check, contract-check, and zero preflight blockers.
* [x] Remain read-only by default.
* [x] Add `--json` with evidence for every check.

#### 7. Keep `stack release` as the engine

* [x] Reuse existing release planning, contract, preflight, prepare, and
  finalize primitives instead of duplicating policy.
* [x] Keep `stack release` as the lower-level implementation surface.
* [x] Keep the first `ship` release read-only: status, proof, and audit only.
Optional `ship prepare`, `ship finalize`, and `ship publish` wrappers are
deferred until operational use shows that wrappers improve safety without
hiding the lower-level release evidence.

### Non-goals

* [x] No new release mechanism.
* [x] No automatic merge or automatic post-merge finalize.
* [x] No GitHub Release publication without explicit approval.
* [x] No unrelated lint or cleanup work.
* [x] No replacement of technical evidence with simplified status text.

### Definition of done

* [x] `mq-agent ship status`, `ship status --json`, `ship proof`, and
  `ship audit` exist.
* [x] State precedence, blocker mapping, and next-action selection are tested.
* [x] Existing `stack release` behavior remains unchanged.
* [x] PR-mediated releases cannot tag before a verified merge.
* [x] Documentation names `ship` as the operator surface and `stack release`
  as the engine.
* [x] README, command-surface docs, public roadmap, and GitHub Pages index are
  synchronized when the commands ship.
* [x] Main CI, release-check, contract-check, and stack preflight pass without
  blockers.

### Recommended implementation order

1. State model, `ship status`, and JSON contract.
2. Plain-language blockers and deterministic next action.
3. `ship proof` and `ship audit`.
4. Command reference, release-cockpit guide, README, and Pages links.

## Completed — v1.27.0 Execution instrumentation and evidence integrity

* **Status:** Released 2026-09-06. Phases 0–4 and the readiness gate are
  delivered, along with the evidence-integrity work that followed them. Numbered v1.27.0 because it ships before MCP tool contract
  checking, which is deferred and not started — releasing this as v1.28.0
  would leave a v1.27.0 that could only ever be published as an older version
  than something already released.
* **Priority:** P1 — foundation contract required by route evaluation, learned
  routing, skill evaluation, and execution learning. Implement before consumers
  create independent outcome representations.
* **Owner:** `mq-agent`
* **Consumers:** `mq-hal` (presentation), `mqobsidian` (retention of promoted
  findings)
* **Contract:** `mq.execution-outcome.v1`

### Problem

The routing contract and the commands that read it already exist:
`route report`, `route history`, `route review`, and the schema
`schemas/model_route_outcome.schema.json`. What does not exist is anything
that writes to it during real work.

`record_route_outcome` has exactly one call site in production code:
`mq_agent/main.py:3022`, inside `route shadow`. No execution path emits an
outcome — not `Executor.run_plan`, not `run_task`, not `Swarm.run`, and none
of the five agents in `mq_agent/agents/`.

The result, measured on 2026-08-18 in `~/.mq-agent/route-outcomes.jsonl`:

```text
130 records
130  task_class = diff-summary      (every record)
130  selected_route = local-shadow  (every record)
recorded 2026-08-06 to 2026-08-07, nothing since
```

That is 130 invocations of one debug command, not production data. So:

* `route report` describes a shadow experiment, not how the system behaves.
* There is no comparison between routes or agents anywhere in the data, because
  every record is the same route.
* Learned routing, skill evaluation, and any learning orchestrator would read
  this well and learn nothing — or worse, learn from one task class.

Coverage alone does not fix it. The required fields in v1 —
`selected_route`, `authoritative_agent`, `model_output_received`,
`schema_valid`, `verification`, `accepted_by_agent`, `accepted_by_operator`,
`escalated` — describe a shadow experiment. A release run or a swarm run has no
`schema_valid` and no `accepted_by_operator`. With `additionalProperties: false`
in the schema, writing real runs into it means inventing values for fields that
do not apply. Instrumenting the execution paths and defining a contract for
execution outcomes are therefore one change, not two.

### Goal

Every significant agent run emits exactly one outcome record, and
`route report` describes production behaviour rather than an experiment.

```bash
mq-agent route report --since 30d
mq-agent route report --task-class repo-review --json
mq-agent route readiness          # how far the data is from learned routing
```

### Ownership and boundaries

* `mq-agent` owns the contract, the emit points, and the report.
* Telemetry must never change execution: a failed write is logged and dropped,
  never raised into the run.
* Telemetry must be switchable off with a documented environment variable.
* Records carry classifications and counters only — no prompt bodies, no diff
  or file content, no secrets.
* Shadow records and execution records must never be averaged into one success
  rate.
* `mq-hal` may read and present the result but must not duplicate the logic.
* v1 records stay readable. The file is append-only and is never rewritten.

### Phase 0 — Contract

**Deliverable:** `mq.execution-outcome.v1`

A new contract at v1, not a v2 of the route contract. The record describes the
outcome of a run, and routing is one dimension of it alongside agent, model,
tools, cost, and result. Naming it after routing would lock the semantics
before skill evaluation, Pulse, or tool performance start reading it.

Routing therefore becomes a field, not the subject:

```json
{
  "route": {
    "selected": "codex",
    "policy": "static",
    "confidence": null
  }
}
```

* [x] Define `mq.execution-outcome.v1` covering task, route, agent, model,
  tools, latency, retries, fallbacks, cost, result, and loop or budget events.
* [x] Require `run_id` on every record so a run can be correlated across repos.
* [x] Require `latency_ms`, `result`, and exit status — the values every
  runtime has. `tool_calls`, `retries`, and `fallbacks` are **optional**, not
  required as first planned: `Swarm.run` measures none of them, and requiring
  them would mean writing zeros. The same rule as `tokens` and `cost` applies
  to every counter — absent is not zero, and a runtime that starts measuring
  one simply begins sending it.
* [x] Make `tokens` and `cost` optional, populated only when the runtime
  reports them; absent is not zero.
* [x] Record the skill or agent that handled the run.
* [x] Define the `task_class` values from the classes real runs actually
  produce, derived from the existing agents (`audit`, `ci`, `docs`, `release`,
  `signal`). An operator can name a swarm anything, so an unrecognized class is
  recorded as `unclassified` rather than failing validation.
* [x] Leave `mq.model-route-outcome.v1` untouched. Shadow experiments keep
  writing it; the separation between experiment and production is by contract,
  so no `kind` discriminator is needed and no historical record is migrated.
* [x] Teach `route report` and `route history` to read both contracts and
  present them separately, never merged into one rate. An execution record in a
  routing source is a valid record of another contract, so it counts as neither
  a valid routing outcome nor an invalid record. Execution is reported as counts
  only: a rate is a judgement, and it belongs to the phase that acts on it.
* [x] Schema tests, including negative tests for a route record read as an
  execution record and for a file holding both.

### Phase 1 — One emit point

* [x] Instrument a single path end to end. `Swarm.run` is the richest
  candidate: it already has agents, elapsed time, safety classes, and pass or
  fail per agent.
* [x] Prove one real run appends exactly one record. Verified against a live
  `mq-agent swarm run ci .`: 40.7 s, two agents, one record with per-agent
  latencies.
* [x] Prove a failing run still records, with the failure classified as
  `error` or `aborted`.
* [x] Prove telemetry off writes nothing and changes no exit code.
* [x] Prove a write failure — read-only path, full disk — does not fail the run.
* [x] Prove a dry run records nothing: it executed nothing, so it has no
  outcome.
* [x] Prove an agent that never ran reports no latency. A skipped agent was
  never timed, and `0 ms` would read as "it ran instantly".
* [x] Keep the test suite out of the operator's evidence store. Three tests
  drive a real `SwarmRunner.run`, so every `pytest` run appended records
  indistinguishable from real runs to `~/.mq-agent/execution-outcomes.jsonl`.
  Learned routing is meant to read that file — test data in it is corrupted
  evidence, not untidiness. An autouse fixture isolates it, so emit points added
  in Phase 2 are isolated by default rather than by remembering to opt in.
* [x] Ship the schema inside the wheel. Without the `force-include` the
  installed schema path does not exist, the emit swallows the
  `FileNotFoundError`, and every installed runtime records nothing while
  looking healthy. Verified against a built wheel, not only a checkout.

### Phase 2 — Remaining execution paths

One execution is one operator action, and the outermost level owns the record.
The paths below are nested — `Swarm.run` calls the agents, every agent calls
`Executor.run_plan`, and `run_task` is reachable as a registered tool — so
instrumenting each one separately would write five records for a single
`swarm run ci` and make every later rate count a wide swarm as more runs than a
narrow one. Entrypoints are therefore instrumented, never the shared code they
share, which makes nesting impossible by construction rather than by
convention.

* [x] `run_task` — at the `task run` entrypoint, not in the function. It is
  reachable through `run_task_tool` in the tool registry, so an agent can call
  it; instrumenting the function would nest a record inside an agent execution.
* [x] `audit_agent`, `ci_agent`, `docs_agent`, `release_agent`, `signal_agent`
  — at their CLI commands, not in the agent classes. The same agent runs
  standalone and inside a swarm, and a swarm record already carries per-agent
  results.
* [x] `Executor.run_plan` — deliberately not instrumented. It is only ever
  reached from inside an agent, so it is never an execution in its own right.
* [x] Each path names its own `task_class`; no path fills in verification or
  acceptance fields that do not apply to it. `task` joins the enum for the task
  runner.
* [x] The record answers "could the run be carried out", not "is the repo
  healthy". An audit that finds problems ran perfectly well, so it records
  `PASS`; conflating the two would make every future success rate a measure of
  the repositories rather than of the runtime. A failing task step is the
  opposite case: the runtime could not do what it was asked.
* [x] `--dry-run` on an agent means "make no writes", not "run nothing" — the
  planner, the repo reads and the read-only steps all execute — so those runs
  record. `release-check` and `fix-ci` default to `dry_run=True`, so skipping
  them would have left the most common invocation invisible. Only the swarm and
  task-runner dry runs execute nothing, and only those record nothing.

### Phase 3 — Report on production data

* [x] Group `route report` by `task_class` and route. Records without measured
  route data are shown as `unreported`, never inferred as `none`.
* [x] Add time windows: 7, 30, and 90 days.
* [x] Report success rate, median and p90 latency, tool calls, retries, and
  fallbacks.
* [x] Show shadow and execution records in separate sections, never merged.
* [x] Keep JSON output stable for `mq-hal` through versioned report shapes.

### Phase 4 — Retention

* [x] Bound the outcome file by size with rotation (10 MiB, three prior files).
* [x] Document retention and the `MQ_AGENT_OUTCOME_MAX_BYTES` override.
* [x] Confirm no field can carry prompt or file content; the closed schema has
  no arbitrary event-detail field.

### Data requirement for learned routing

Learned routing, skill benchmarking, and any recommendation engine stay blocked
until the data can support them. The gate is explicit and machine-checked:

```yaml
eligibility:
  minimum_observations: 20       # derived: 2 routes x 10 samples per route
  minimum_candidate_routes: 2    # distinct routes observed
  minimum_window_days: 14        # so one afternoon's batch cannot qualify
  minimum_samples_per_route: 10  # each compared route, not just the winner
```

The fourth gate is what makes the other three mean anything. Without it,
28 Codex runs and 2 Claude runs pass a 30/2/14 check and the comparison is
still noise.

These are eligibility thresholds, not statistical proof. Twenty observations do
not make a conclusion safe; they make the system allowed to open its mouth.
Nothing in the implementation or the documentation may present a passing gate
as evidence that a difference is real.

Larger consequences take stricter gates:

| Decision | observations | routes | window | per route |
| --- | --- | --- | --- | --- |
| Model selection | 20 | 2 | 14 days | 10 |
| Agent selection | 50 | 2 | 21 days | 15 |
| Tool policy | 100 | 2 | 30 days | 25 |
| Privilege and safety | learned routing must not decide | | | |

**The thresholds govern when the system may produce a recommendation, not when
it may change routing on its own.** Passing every gate still yields a proposal
that a person promotes.

`mq-agent route readiness` reports how far each task class is from its
thresholds and names every failing gate. No `route learn` command exists; a
future promotion surface must remain a separate explicitly approved capability
rather than training on whatever evidence happens to be present.

Applied to the current file, every class fails every gate: one class, one
route, two days, and nothing to compare against.

### Non-goals

* No learned routing in this release. It is what the release makes possible.
* No loop guard. `Planner.create_plan` makes one model call and `Executor`
  runs the resulting steps, so mq-agent has no open tool-calling loop to guard;
  the loops happen inside the delegated Claude Code and Codex sessions, where
  budgets and cancellation are the right control, not tool-call pattern
  detection.
* No new dashboard. A panel belongs in `mq-hal` after the data exists.
* No change to routing behaviour. This release only observes.

### Definition of done

* [x] Every significant run emits exactly one record.
* [x] Telemetry cannot fail or slow a run, and can be turned off.
* [x] Shadow and execution records stay in separate contracts and are never
  merged into one rate.
* [x] Existing `mq.model-route-outcome.v1` records remain readable.
* [x] `route report` answers "which route works better for this task class"
  from production data, or states that it cannot yet.
* [x] `route readiness` reports the distance to every eligibility threshold.
* [x] A passing gate yields `AWAITING_OPERATOR_APPROVAL`, never an automatic
  route change.

### Recommended starting point

Phase 0 and Phase 1 together, on `Swarm.run` alone. One instrumented path with
a settled contract is worth more than seven paths writing a shape that has to
change.

## Released — v1.28.0 Runtime Provenance

* **Status:** Released 2026-09-12. Phase 0 through Phase 5 complete. The
  contracts are frozen, every layer from checkout to running process is
  observed, and `mq-hal` v2.4.0 presents the record. At release time,
  `signal --brain` ingress was deferred to mq-mcp. The post-release ingress
  path has since been closed: mq-agent gets an identified live receiver, and
  mq-mcp gates the write before persistence.
* **Priority:** P1 — the layer directly above execution evidence. An outcome
  record says what a run did; before this release it could not say which build
  produced it.
* **Owner:** `mq-agent`
* **Contracts:** `mq.runtime-identity.v1`, `mq.stack-provenance.v1`
* **Semantics:** `docs/RUNTIME_PROVENANCE.md`

### Problem

Several identity surfaces can each be individually correct and jointly
contradictory: the checkout, the installed package, a running process,
`VERSION`, `pyproject.toml`, the repo contract, the latest tag, the GitHub
release, and the commit each of those points at.

v1.27.0 shipped a live example. The repo contract carried `version: 1.27.0`
beside `next_focus: "v1.27.0 — MCP tool contract checking"` — the release
naming the thing that came after it. Both fields were syntactically valid;
nothing compared them, so nothing noticed.

`runtime_guard.py` states the other half in its own docstring: it sees the
working tree, not the interpreter, so a checkout that is clean and integrated
can still be running an editable install of something else.

### Decisions

* Identity is `component + version + commit`. Two builds can carry the same
  semver, so a version alone does not identify a runtime. The human form is a
  fingerprint, `mq-agent@1.27.0+abc1234` — not a hash of the environment,
  dependencies, working tree, host or user.
* A missing commit weakens the identity rather than being filled in from the
  latest tag. `identity_quality` is `verified`, `partial` or `unknown`, and the
  schema constrains it so a record cannot claim more than it carries.
* `null` is not `false`. True means checked and matching, false means checked
  and differing, null means not observed or not applicable — a CLI has no
  long-lived process to compare against.
* No generic `synced`, `healthy`, `current` or `aligned` boolean. Each edge of
  checkout → installed → running answers a different question, and one flag
  over all of them answers none. A schema test forbids the words.
* An ordinary mismatch is `WARN`; an unobservable identity is `UNAVAILABLE`;
  `FAIL` is reserved for identity data that is malformed or self-contradictory.
  Unknown is never automatically failure.
* Provenance reports facts and owns no blocking decision. The release cockpit
  keeps release blocking, `runtime_guard` keeps evidence-write policy, and a
  schema test forbids a `blocked` field in the contract.
* Default operation is local, network-free and read-only. Remote verification
  is opt-in through `--refresh`, and an unverified remote is the normal state,
  not staleness.
* `mq.execution-outcome.v1` is untouched until runtime identity is stable, and
  no historical record is ever rewritten or backfilled.
* The contract is named `mq.stack-provenance.v1`, not `mq.stack-runtime.v1`:
  `mq_stack_runtime.v1` already exists as the `stack run` pipeline result, and
  two contracts differing only in punctuation would be exactly the confusion
  this feature exists to detect.

### Phase 0 — Contracts and semantics

* [x] `mq.runtime-identity.v1` — component, version, commit, install type and
  identity quality, with the quality constrained by what the record carries.
* [x] `mq.stack-provenance.v1` — checkout, integration, remote, installed,
  running and release kept as separate layers, with one comparison per edge.
* [x] Status semantics: `PASS`, `WARN`, `UNAVAILABLE`, `FAIL`.
* [x] Reason-code registry, `RTP001`–`RTP017`. `RTP016_CHECKOUT_HEAD_MISSING`
  and `RTP017_CANONICAL_REF_MISSING` were added to the original list because
  `runtime_guard.check()` already reaches both states; a code list that cannot
  name a state the system already observes is incomplete on arrival.
* [x] Null semantics, next-action precedence, ownership and blocker policy
  written down in `docs/RUNTIME_PROVENANCE.md`.
* [x] `installed` and `running` are `mq.runtime-identity.v1` records by
  reference, so one definition exists and a malformed layer fails validation
  rather than passing as "an object".
* [x] Every invariant is enforced by the schema rather than described: an
  identity cannot claim more than it carries, a comparison against an
  unobserved layer must be `null`, and a verified remote must say what it saw
  and when.
* [x] Schema and invariant tests, including a packaging test for both schemas.
  The banned-field tests traverse property names rather than grepping the
  text — the ban is on a field meaning "everything is fine", not on the English
  word, so a description may still say "reinstall from the current checkout".

### Phase 1 — `mq-agent` self identity

Can `mq-agent` prove which code `mq-agent` itself is running?
`mq_agent/core/runtime_identity.py`.

* [x] The schema registry moved from the contract tests into module code. The
  identity reference resolves from the packaged schemas, never the network, so
  a validator built without both registered raises `Unresolvable` —
  fail-closed, but every consumer must supply the registry.
* [x] Installed identity from the imported module, package metadata and
  `sys.executable` — never from the working directory.
* [x] Checkout identity, reusing `repository_root()` and the git probe already
  in `runtime_guard.py` rather than duplicating them.
* [x] `installed_matches_checkout`, including the same version at a different
  commit, and abbreviated hashes matching the full ones they abbreviate.
* [x] `install_type` is proven, never guessed, and PEP 610 proves less than it
  first appears. `dir_info` means a local directory, so only `editable: true`
  proves an editable install and any other directory install is `unknown`.
  `archive_info` covers source archives *and* wheels — "When `url` refers to a
  source archive or a wheel, the `archive_info` key MUST be present" — so only
  a URL naming a `.whl` proves a wheel. An index install carries no record at
  all, and its absence does not distinguish pip from pipx from `uv tool`, so
  those stay `unknown` until a phase can prove them.
* [x] A VCS install states its own commit, which PEP 610 requires, so
  `pip install git+…` yields a `verified` identity even though its install
  shape stays `unknown`. Provenance and install form are separate questions.
* [x] Malformed `direct_url.json` degrades to `unknown` rather than raising. A
  broken record is a weaker identity, not a failed observation.
* [x] A wheel carries no commit metadata yet, so its identity is `partial` —
  weaker and honest, rather than filled in from the latest tag. Verified
  against a real wheel installed into a clean environment: `install_type`
  wheel, `commit` null, `checkout` None, and the comparison `None` rather than
  false.

Not in Phase 1, and deliberately: stack aggregation, the `stack provenance`
CLI, release or tag identity, remote verification, `mq-mcp`, any change to
`runtime_guard`'s policy, and any change to execution outcomes.

### Phase 2 — Checkout, integration and release identity

Checkout identity landed in Phase 1. This adds the two layers around it, in
`runtime_identity.py`, because they observe the same checkout and share the
same git probes. Aggregating components, deciding a status and choosing a next
action is a different job and stays out of that module.

* [x] Integration identity: `head_is_main`, `head_integrated_in_main`,
  `head_pushed`, `ahead`, `behind`, `diverged`. Reported separately rather than
  reduced to one word, because "behind" and "not integrated" call for different
  actions. A repository with no `origin/main` — never cloned, or no remote yet
  — reports `null` for what depends on it, not `false`.
* [x] Release identity: declared version, latest tag, and that tag's commit.
  `github_release_tag` needs the network and stays `null`.
* [x] `release_matches_checkout` and `release_matches_installed`. Both `null`
  when either side is unobserved.
* [x] The tag is never a source for filling in anything else. A checkout ahead
  of its latest tag is the normal state between releases, not a fault.
* [x] Still no network. Every ref is the one the machine already has;
  `origin/main` is read, never fetched.

This repository demonstrates why version equality is not identity: it declares
`1.27.0` and its latest tag is `v1.27.0`, yet the tag names `61a0bba` while
`main` is three commits past it. Both fields agree and the code they describe
is different.

### Phase 2b — Reduction and the CLI

`mq_agent/core/stack_provenance.py` reduces observations in one direction:
observation → comparison → reason code → status → next action.

* [x] `None` is not `False` anywhere in the reduction. An unobserved layer
  produces no reason code, no degraded status and no action. A repository with
  no `origin/main` cannot say whether HEAD was pushed; that is a dimension
  nobody read, not an unpushed commit.
* [x] Status is derived, never asserted — a pure function of the reason codes,
  which are a pure function of the observations. A test requires every code in
  the contract to have a severity here, since a code the reducer does not know
  would pass silently as no finding.
* [x] An unobservable identity outranks a confirmed mismatch: an identity
  nobody could read may be hiding more differences than the one that was seen.
* [x] Exactly one next action, by declared precedence. Reinstalling precedes
  restarting, because a restart re-runs whatever is installed.
* [x] `RTP004_REMOTE_NOT_VERIFIED` carries severity `PASS`: worth recording,
  and not a finding. The default command contacts no network, so an unverified
  remote is its normal state.
* [x] A checkout ahead of its latest tag is ordinary progress, not a finding.
  Distinguishing it from a tag that is not in this history at all needed an
  observation the contract did not have, so `release.tag_reachable_from_head`
  was added. Without it every repository would sit at `WARN` from the first
  commit after a release and the status would stop meaning anything.
* [x] `mq-agent stack provenance`, `--json`. Read-only, local, network-free,
  and it always exits 0 — provenance reports facts, and blocking belongs to the
  release cockpit and to `runtime_guard`.

Not in this phase: aggregating repositories other than the running one. The
reduction takes a list of components and the CLI passes one; Phase 4 adds the
second when `mq-mcp` can report itself.

### Phase 3 — Explicit remote verification

* [x] `--refresh` populates `remote_origin_main`, `verified` and `verified_at`.
  It is the only step that uses the network, and it uses `git ls-remote` rather
  than `fetch`: a query does not change the checkout being observed, and an
  observation must not alter its subject.
* [x] Three states stay distinct — never asked, asked and unreachable,
  confirmed. `verified: false` alone cannot tell the first two apart, so
  `remote.verification_attempted` records whether anyone asked. A remote that
  could not be reached is `UNAVAILABLE`, never `false` and never "stale".
* [x] `--refresh` changes freshness, not semantics. A finding means the same
  thing whether `origin/main` came from disk or was confirmed against the
  remote, and a test asserts that reduction is unchanged either way.
* [x] `RTP005` is issued only against a verified remote, and its documented
  meaning was narrowed to what is actually measured: a verified remote main
  that is not the ref this checkout has. Being *behind* it cannot be proven
  without the commits themselves.

### Phase 4 — Live runtime identity

* [x] `mq-mcp` reports `mq.runtime-identity.v1` about itself (mq-mcp #59);
  `mq-agent` compares `running` against `installed` and `checkout`. The
  transport is mq-mcp's existing loopback observability route.
* [x] The identity is taken once, at process start, and never re-read. A
  producer that reads `VERSION` and `HEAD` when the request arrives would let a
  process started from commit A report itself as B after the checkout moved —
  which is precisely the drift v1.28 exists to expose.
* [x] `mq-mcp` does not import the `mq-agent` package. The contract crosses the
  repository boundary; the implementation does not.
* [x] A transport failure is never a mismatch. No process observed leaves
  `running` null and its comparisons null; a malformed identity is `RTP013`.
* [x] `running: null` says why. A CLI has no process to ask and a stopped
  server was asked and found nothing, so `running_probe` records whether anyone
  asked — the same distinction Phase 3 drew for the remote.
* [x] `installed` stays null for mq-mcp. This process can read its own
  distribution metadata, not another environment's, and guessing would be the
  mistake the feature exists to catch.

**Completion criterion.** Phase 4 is not complete until a live `mq-mcp` process
started from commit A still self-reports A after its checkout has moved to B,
and `mq-agent` reports the resulting running↔checkout mismatch.

Stated here because the phase's ordinary outcome is `running: null` — correct,
silent, and passing. Without a live proof, a large number of correct nulls
would become the practical evidence that the feature works, and they prove
nothing about the case it was built for.

**Met**, in #269, against a real process rather than a fixture: checkout
`0fd2f44` clean, a running mq-mcp still reporting `0e9e073`,
`running_matches_checkout: false`, `RTP010_RUNNING_CHECKOUT_MISMATCH` at `WARN`,
and the next action naming the restart. The control case was run too — with the
server stopped, `running` is null, both comparisons are null, and no reason code
is issued.

### Phase 5 — Consumers

* [x] **5.0 — bind this runtime's identity to the code it imported.** A
  distribution name is not a subject; version, commit and install type come
  from the distribution shown to own the imported file. The precondition for
  trusting the signal at all.
* [x] **5.1 — identity correctness.** A revision the contract cannot express is
  absent rather than coerced, so a non-git VCS install no longer produces a
  record this repository's own validator rejects. `runtime_guard` refuses a
  runtime that cannot express an internally valid identity — an observation
  that raises, or a record that contradicts its contract. `unknown` and
  `partial` pass.
* [x] **5.1 — no RTP007 gate, and the reason recorded.** An installed↔checkout
  mismatch is not reachable for mq-agent: editable derives both identities from
  one tree, a wheel has no checkout, and 5.0 closed the stranger distribution
  that used to fabricate the difference. Gating on it would be a refusal that
  can never fire. See `docs/RUNTIME_PROVENANCE.md`.
* [x] **5.2a — contract versioning decided before any code.** mqobsidian owns
  `mq.execution-outcome.v1`, and DEC-006 settles it: additive optional fields
  extend `v1`, and a `v2` is reserved for a change that invalidates historical
  records. A version bump would not have helped the case it was proposed for —
  an older reader knows an unfamiliar schema identity no better than an
  unfamiliar field.
* [x] **5.2b — the fingerprint's shape.** `component`, `version`, `commit`,
  `identity_quality`. Deliberately smaller than `mq.runtime-identity.v1`:
  install type, process metadata and local paths answer a different question,
  and comparison, status and reason codes answer a third.
* [x] **5.2c — the forward-compatibility debt measured, not inferred.** A
  closed contract means an older schema rejects a newer record;
  `tests/test_mixed_version_store.py` shows it landing in `invalid_records`
  while the reader's own records still read. Whether that deserves a third
  classification is left open.
* [x] **5.2d — the fingerprint is a projection, not a second observation.**
  `runtime_guard` establishes the identity and its verdict carries it; the
  writer narrows that same fact. Observing again at write time would attribute
  a run to whatever the checkout had become.
* [x] **5.2e — RTP010 is not a `runtime_guard` input.** Measured before
  decided: nine guarded execution paths, one of which touches mq-mcp at all,
  and that contact is a `--brain` write forty-eight lines after the execution
  record closed. The dependency cone is empty, so there are zero mq-agent
  executions RTP010 can legitimately refuse. Not the RTP007 case: that signal
  was unreachable, while this one is reachable and a stack-wide gate would
  genuinely fire — every refusal simply unrelated to the execution it protects,
  because no guarded mq-agent execution takes input from mq-mcp. RTP010 remains
  a provenance finding, a candidate
  release-gate blocker, and a policy input for an operation that actually
  consumes the stale component. Do not add a stack-wide RTP010 guard without
  first establishing that the affected component lies in the execution's
  dependency cone. See `docs/RUNTIME_PROVENANCE.md`.
* **`signal --brain` — post-release ingress path closed.** At release time,
  `signal --brain` ingress was deferred to mq-mcp. The post-release path has
  since been closed: mq-agent supplies producer identity, gets an identified
  live receiver by reusing or starting mq-mcp, sends the receiver observation,
  and mq-mcp owns the pre-write admission decision and provenance persistence.

  It does not block the release, and the reason is structural rather than a
  judgement call. The write happens after the execution record has closed —
  `mq_agent/main.py` opens `_execution_outcome` around the assessment and posts
  to the bridge below it — so no mq-agent record can be falsified by a stale
  peer on the receiving end. The release's own success criterion asks which of
  four layers differ and what to do next; it is answerable without this. What
  remains is a policy question about evidence arriving at mq-mcp, owned by
  mq-mcp, and 5.2e already established the precondition for anything stricter:
  do not add a stack-wide RTP010 guard without first showing the affected
  component lies in the execution's dependency cone. For `signal --brain` it
  does not.
* [x] **5.3a — a remedy is only as precise as the evidence behind it.** `RTP010`
  reduced to "restart {component}" unconditionally, which is a guess whenever
  `installed` was not observed — the ordinary case for a component in another
  environment. Restart and reinstall-then-restart are both consistent with the
  same observation, and the wrong one looks like it worked. The action now
  narrows to a restart only where `running.source_path` is the checkout being
  compared, and otherwise widens to "verify or update the installation against
  the current checkout, then restart". Not "reinstall": which world this is, is
  exactly what was not established.
* [x] **5.3b — the evidence is on screen, and the renderer concludes nothing.**
  An unobserved `installed` layer said `—` four times, which reads as a layer
  that was looked at and found empty; it now says `not observed`, kept distinct
  from an `identity` of `unknown`. `running.source_path` is shown, because
  after 5.3a it is what separates the two remedies and the operator could
  otherwise see the remedy without its reason. The renderer prints
  `summary.next_action` and never re-derives it — pinned by a sentinel.
  `--json` is unchanged.
* [x] **5.4a₀ — declare the producer before any consumer declares the edge.**
  mq-agent has produced `mq.stack-provenance.v1` since Phase 0 without saying
  so in its repository contract. The compatibility engine reads `contracts` as
  what a repo produces, so the omission was invisible until a consumer declared
  the other half: `mq-hal` adding `compatibility.consumes` would have produced
  `MQC013_CONTRACT_UNPRODUCED` against *itself* and no relationship at all —
  measured with synthetic repos rather than predicted. Declaring the contract
  first turns the same pair into an edge. No schema, runtime behaviour or
  provenance semantics change.
* [x] **5.4 — `mq-hal` presentation.** Delivered in `mq-hal` v2.4.0, released
  2026-09-09, as its 5.4a/5.4b/5.4c. `mq-hal provenance` renders the record and
  `--json` prints the producer's bytes unchanged; `.mq/repo-contract.json`
  declares `mq.stack-provenance.v1` under `compatibility.consumes`, which is the
  other half of 5.4a₀ above and the first consumption edge `mq-hal` declares.
  Transport and presentation are separate modules held to opposite rules, and
  exit codes separate transport from verdict — any obtained record exits 0
  whatever its status. `mq-hal` owns no reason codes, comparisons, status or
  remediation, and `mq-hal` `docs/INTEGRATION.md` carries that as a durable
  rule. Nothing further is owed here by `mq-agent`.

### Success criterion

After the release, this is answerable mechanically: are the source checkout,
the installed runtime, the running runtime and the release identity the same
code — and if not, which two layers differ and what is the next action?

## MCP tool contract checking (no version assigned)

* **Status:** Phases 1–2 implemented. Originally pencilled in as v1.29.0;
  that version shipped the NotebookLM Knowledge Pipeline instead. Plan:
  [docs/plans/2026-10-14-mcp-tool-contract-checking.md](docs/plans/2026-10-14-mcp-tool-contract-checking.md).
* **Priority:** P2
* **Owner:** `mq-agent` (checker, manifest, MQC codes)
* **Producer of the surface:** `mq-mcp` (`mq-mcp.tool-surface.v1`)

* [x] mq-mcp publishes `contracts/tool_surface.v1.json` from its in-process
  registry: names, ADR-003 classes and parameters. A test fails when it is
  stale (mq-mcp #103).
* [x] mq-agent declares the tools it calls in `schemas/mcp_tool_requirements.json`.
  A test holds the declaration to the code.
* [x] The compatibility gate reports MQC019–MQC023 and reads committed files
  only. A producer without a surface is `SKIPPED`.
* [x] Two consumer defects the check found are fixed:
  `get_architecture_decision` and `store_semantic_memory` sent parameter
  names mq-mcp does not declare (#404).
* [x] `learn store` called `record_learning` with `relative_path`, which that
  tool does not take. Decided: `learn store <candidate-id>` stores one
  explicitly chosen inbox candidate (mq-mcp #104 added `candidate_id`), with
  the operator's `--validation`.
* [x] mq-image-analyze publishes the same surface (mq-image-analyze #40).
  `image_perception` and `observe_architecture` are checked against it and
  pass.
* [x] Fail closed instead of guessing a class from the tool name when a
  declared producer gives none. `extract_coding_conventions` is declared C but
  guessed read-only. mq-mcp and mq-image-analyze tools without a class are now
  `unknown`, and `run-tool` blocks them. Third-party servers keep name guessing.
* [x] Optional `--live` comparison of a running server with its committed
  surface (WARN only, never a release gate). `stack compatibility --live`
  reports MQC024 with both commits. A server that does not answer is
  UNAVAILABLE and leaves the status alone.

Delivered in other repos: the `mq-hal` read-only compatibility surface
(mq-hal #59) and the `mqlaunch` delegation (macos-scripts #276). Neither
reimplements the assessment.

## Completed — verifier excerpt integrity

A real docs-audit exposed a false verification failure: execution completed
all discovered fan-out work, but `Verifier.verify()` received only a bounded
result excerpt and interpreted the excerpt boundary as runtime truncation.

The fix separates verifier-input completeness from execution completeness.

* [x] Record executor-owned fan-out metadata on each plan step:
  `source_item_count`, `executed_call_count`, and `fan_out_complete`.
* [x] Keep verifier material bounded while exposing excerpt state separately
  through `result_excerpt_truncated` and `result_length`.
* [x] Send executor-owned fan-out truth separately as
  `fan_out {source_item_count, executed_call_count, complete}`.
* [x] Prevent the verifier from inferring runtime truncation from a bounded
  verifier excerpt.
* [x] Preserve real fan-out truncation semantics — an actual cap still reports
  how many of the discovered items ran.
* [x] Preserve existing tool exception, empty-output, collection-integrity,
  and safety failures.
* [x] Add regression coverage for a complete fan-out whose combined result
  exceeds the verifier excerpt limit.
* [x] Add coverage proving an actual fan-out cap remains explicitly incomplete.
* [x] Keep existing production observations unchanged. No new quality era: the
  fix corrects verifier interpretation, not observation semantics.

Implementation:
`92688b1 fix: separate verifier excerpts from execution completeness (#250)`

Status:
completed and merged to `main` in PR #250.

Merge commit:
`92688b1c0a461318693c684b1002f1e475b37348`

Operational verification:
two real Atlas-core docs-audit runs passed on 2026-09-04 after the merge
(execution runs `d3fd8aa6` and `49df4789`). The Python docstring step read
19 of 19 discovered files and produced a 32 KB combined result — eight times
the 4000-character verifier excerpt — without being reported as runtime
truncation. The correlated route observation is `applied` but escalated with
`model-unavailable`, so these runs are execution evidence, not route quality
evidence.

## Completed — execution evidence integrity

Production observations now represent identifiable executions rather than
configuration failures or unverifiable development state.

* [x] Unify the local-route execution budget at 600 seconds across every entry
  point that can issue the same local generation request (#253).
* [x] Add `generation-timeout` as a distinct routing outcome, so an in-flight
  generation that exceeds its deadline is not reported as `model-unavailable`
  (canonical contract in mqobsidian #96, consumer and writer in #254).
* [x] Move credential resolution ahead of execution recording, so a run that
  never starts produces no execution outcome (#255).
* [x] Add a runtime preflight guard that stops a dirty, unintegrated or
  otherwise unverifiable checkout from writing production evidence, while
  leaving released-wheel execution and explicitly redirected scratch stores
  untouched (#256).
* [x] Verify the guard operationally against the real installation in all three
  relevant states: dirty checkout blocked, redirected stores allowed, clean
  integrated `main` allowed.

The guard proves integration only against the locally known `origin/main`; it
performs no network verification. Existing observations are unchanged and no
quality-era boundary is introduced.

Remaining evidence work is observational rather than implementation work. The
600-second budget still needs a naturally occurring generation that exceeds the
previous 180-second limit before its boundary is verified, and the routing
cohort stays insufficient for comparison until more genuine applied
observations exist.

## Completed — v1.26.0 Stack Compatibility Gate

Released 2026-08-14. `mq-agent stack compatibility` assesses dependency and
contract drift across repository boundaries, read-only and deterministic, with
`blocks_release` enforced by CI and the release path.

* **Status:** Released — Phase 0 through Phase 6 delivered in `mq-agent`;
  the `mq-hal` and `mqlaunch` surfaces are owned by those repos, and MCP tool
  signature checking is deferred to v1.29
* **Priority:** P1
* **Owner:** `mq-agent`
* **Consumers:** `mq-hal`, `macos-scripts`, CI
* **Contract:** `mq.stack-compatibility.v1`

### Problem

Individual MQ repositories can be green while the stack still contains a
latent incompatibility.

This happened when `mq-image-analyze` and `mq-mcp` used the same removed
FastMCP import and both allowed MCP 2.x. `mq-image-analyze` failed after its
dependencies were resolved again. `mq-mcp` remained green only because
`uv.lock` kept MCP 1.27.1 in place.

Repository-specific tests and lockfiles therefore cannot prove on their own
that:

* declared dependency ranges match known API contracts;
* locked versions remain within declared ranges;
* two MQ repositories use compatible versions of a shared protocol;
* a fresh dependency resolution will not break the stack; or
* consumers and producers use the same contract version.

### Goal

Introduce a read-only, deterministic compatibility command:

```bash
mq-agent stack compatibility
mq-agent stack compatibility --json
mq-agent stack compatibility --fresh-resolve
```

The command should detect dependency and contract drift across repository
boundaries before it reaches installation, release, or runtime.

### Ownership and boundaries

* `mq-agent` owns orchestration, aggregation, and the final assessment.
* Each repository owns its declared dependencies and compatibility metadata.
* `.mq/repo-contract.json` is the repository's machine-readable input.
* `mqobsidian` documents stack architecture but does not own runtime status.
* `mq-hal` may read and present the result but must not duplicate the logic.
* `macos-scripts` may delegate to the command but must not implement its own
  compatibility assessment.
* The command must not modify dependencies, lockfiles, or working trees.
* Missing repositories, tools, or metadata must be reported as `UNAVAILABLE`.

### Phase 0 — Contract and scope

**Deliverable:** `mq.stack-compatibility.v1`

* [x] Define the JSON schema for compatibility reports.
* [x] Reuse `PASS`, `WARN`, `FAIL`, `SKIPPED`, and `UNAVAILABLE`.
* [x] Define structured evidence and `next_action`.
* [x] Distinguish declared, locked, installed, mutually compatible, and freshly
  resolved versions.
* [x] Define stable error and warning codes.
* [x] Document which findings block release.
* [x] Add schema and negative contract tests.

Example:

```json
{
  "schema": "mq.stack-compatibility.v1",
  "status": "WARN",
  "components": [],
  "relationships": [],
  "findings": [],
  "next_action": "Declare the actual compatibility boundary in mq-mcp"
}
```

#### Definition of done

* The schema is versioned.
* Human and JSON output have identical semantics.
* Unknown status values and incomplete evidence are rejected.
* No runtime or repository changes are performed.

### Phase 1 — Repository inventory

**Deliverable:** discovery of MQ repositories and compatibility metadata.

* [x] Discover active MQ repositories from configuration or explicit paths.
* [x] Read `.mq/repo-contract.json`.
* [x] Read supported dependency sources, including `pyproject.toml`, `uv.lock`,
  and `constraints.txt`.
* [x] Identify each repository's version and role.
* [x] Report missing or invalid contracts.
* [x] Preserve repository, file, field, and observed value as provenance.
* [x] Support `mq-mcp` and `mq-image-analyze` as the first vertical slice.

#### Definition of done

* Both MCP repositories are discovered without hardcoded private paths.
* Declared and locked MCP versions are reported correctly.
* Missing repositories or files produce `UNAVAILABLE`.
* The command is read-only and supports `--json`.

### Phase 2 — Declared compatibility

**Deliverable:** machine-readable compatibility data in repository contracts.

Proposed structure:

```json
{
  "compatibility": {
    "protocols": {
      "mcp_api": "1.x-fastmcp"
    },
    "dependencies": {
      "mcp": ">=1.27.1,<2"
    },
    "produces": ["mq-mcp.tools.v1"],
    "consumes": ["mq.feedback.v1"]
  }
}
```

* [x] Extend the repository contract without breaking existing consumers.
* [x] Declare critical protocols and dependency boundaries.
* [x] Declare produced and consumed MQ contracts.
* [x] Validate declarations against `pyproject.toml`.
* [x] Validate that locked versions fit declared ranges.
* [x] Distinguish missing metadata from inconsistent metadata.

The gate reads and enforces the block. Declaring it in `mq-mcp` and
`mq-image-analyze` is a separate change in those repos.

#### Definition of done

* `mq-mcp` and `mq-image-analyze` declare the MCP 1.x contract.
* A locked version outside the declared range produces `FAIL`.
* An open range that contradicts the API contract produces `FAIL`.
* Missing optional metadata remains explicit and non-blocking during rollout.

### Phase 3 — Stack relationships and overlap

**Deliverable:** compatibility checks between producers and consumers.

* [x] Match produced and consumed contracts.
* [x] Calculate overlap between shared dependency ranges.
* [x] Detect parallel protocol tracks in the same stack.
* [x] Detect consumers requiring a contract no producer offers.
* [x] Detect producer schema changes without corresponding consumer updates.
  `MQC018_CONTRACT_VERSION_SKEW` — delivered with Phase 6, since it needed the
  contract matching that phase added.
* [x] Check MCP tool names, safety classes, and schema signatures. mq-mcp
  publishes `mq-mcp.tool-surface.v1` from its registry; the gate compares it
  with mq-agent's declared tool use (MQC019–MQC023). See "MCP tool contract
  checking".
* [x] Present relationships as evidence, not only a summary status.

Example finding:

```text
FAIL  mq-mcp ↔ mq-image-analyze
      Shared protocol: MCP
      mq-mcp API contract: 1.x-fastmcp
      mq-image-analyze API contract: 1.x-fastmcp
      Declared dependency ranges overlap: yes
      Unbounded major-version exposure: no
```

#### Definition of done

* Known compatible ranges produce `PASS`.
* Ranges without overlap produce `FAIL`.
* Different MCP tracks produce at least `WARN`, or `FAIL` on one runtime path.
* Every assessment includes source files and observed values.

### Phase 4 — Fresh resolve

**Deliverable:** an isolated check of what a new installation would select.

```bash
mq-agent stack compatibility --fresh-resolve
```

* [x] Run only when explicitly requested.
* [x] Create temporary environments outside repository working trees.
* [x] Never modify existing lockfiles.
* [x] Resolve dependencies from declared specifications.
* [x] Compare freshly resolved and locked versions.
* [x] Test critical imports and bounded, declared contract smokes.
* [x] Clean temporary environments after the run.
* [x] Support timeouts and explicit network-error handling.
* [x] Report network or registry failures as `UNAVAILABLE`, not incompatibility.

Initial critical import:

```python
from mcp.server.fastmcp import FastMCP
```

Import probes are declared by each repository under
`compatibility.import_probes`; the central map is only the fallback for repos
that have not declared theirs.

#### Definition of done

* MCP 2.x resolved against a FastMCP 1.x contract produces `FAIL`.
* An older lockfile cannot make the result green on its own.
* Working trees and real lockfiles remain unchanged.
* Network failures remain distinguishable from incompatibility.

### Phase 5 — CLI, dashboard, and CI

**Deliverable:** operator surfaces and automated gates.

* [x] Add `stack compatibility`, `--json`, and `--fresh-resolve`.
* [x] Show the summary in `mq-agent dashboard`.
* [x] Expose the result read-only through `mq-hal`. Owned by `mq-hal`
  (`mq-hal compatibility`, mq-hal #59): it runs `mq-agent stack compatibility
  --json`, renders the report as given and passes the exit code through.
* [x] Delegate from `mqlaunch` without duplicated logic. Owned by
  `macos-scripts` (`mqlaunch hal compatibility` and the mq-hal menu,
  macos-scripts #276): both call `mq-hal compatibility`.
* [x] Run static checks in relevant PR and release workflows. Deliberately not
  on pull requests: only the checkout exists there, so every sibling reports
  `UNAVAILABLE` and the gate says nothing. It runs on push to `main`.
* [x] Run fresh resolution on a schedule or before release.
* [x] Preserve exit codes and human/JSON parity.
* [x] Document which statuses block merge or release.

Proposed exit codes:

* `0` — `PASS`
* `1` — `WARN` in strict mode
* `2` — `FAIL`
* `3` — `UNAVAILABLE`
* `130` — interrupted

#### Definition of done

* CLI, JSON, and dashboard show the same findings.
* `mq-hal` and `mqlaunch` delegate to `mq-agent`.
* CI distinguishes incompatibility from an unavailable check.
* No surface performs automatic dependency upgrades.

### Phase 6 — Extend across the MQ stack

* [x] Enforce `blocks_release` in `stack release-check` and the release
  cockpit. Both read the static check only and refuse a release for every
  repository a blocking finding implicates; a report that could not be
  produced is `UNAVAILABLE` and blocks nothing. Pairwise findings gained a
  `repos` list, because naming only the left-hand repo blocked one half of an
  incompatible pair and let the other half release.
* [x] Add `mq-agent`, `mq-hal`, `repo-signal`, `macos-scripts`, and
  `mqobsidian`. They were already in the inventory but were assessed against a
  single hardcoded dependency, so a repo that does not use `mcp` reported
  `PASS` having had nothing assessed — a verdict shape for an absence of one.
  The gate now discovers what to track: every dependency declared by two or
  more repos, plus every dependency any contract names.
* [x] Add `mq-ums` where machine-readable contracts exist. It declares no
  Python dependencies and stays `SKIPPED` for them, but its registered
  contracts now enter the stack's producer set, so the JSON side assesses it.
* [x] Check shared Python and JSON contracts. Python: the discovery pass above.
  JSON: `produces` falls back to the contract's existing `contracts` list, so
  all eight repos contribute without a parallel declaration first.
* [x] Check versioned observations, feedback, and memory schemas.
  `MQC018_CONTRACT_VERSION_SKEW` fails a consumer left on `X.v1` when the
  producer moved to `X.v2`, and blocks both repos. Contract ids match on family
  and version with separators normalised, because the same contract is spelled
  `inbox-manifest.v1` in mq-agent and `inbox_manifest.v1` in mqobsidian —
  matching raw strings called a correctly wired contract unproduced.
* [x] Add regression fixtures for previous real drift failures. The MCP
  incident is preserved exactly as stated below, including the check that a
  green lockfile does not make it pass and that the same stack with the
  boundary actually declared does.
* [x] Document exceptions for components using different package managers or
  runtimes. `mqlaunch` (shell), `mq-hal` (shell) and `mq-ums` (Node) declare no
  Python dependencies and are reported `SKIPPED` — nothing to assess, as
  opposed to a check that could not run.

### First regression case

Preserve the MCP incident as a fixture:

* both repositories import FastMCP from MCP 1.x;
* both declare an open range that accepts MCP 2.x;
* one repository has no protective lock;
* the other has an older locked version;
* local CI is green in the locked repository; and
* the stack check must still report the exposure.

The fixture must distinguish **works with today's lock** from **declares a
genuinely compatible future resolution**.

### Non-goals

The first version will not:

* migrate a server to MCP 2.x;
* update dependencies or rewrite lockfiles automatically;
* replace repository-specific tests or duplicate `repo-signal`;
* interpret every package manager;
* infer compatibility without evidence;
* make GitHub changes; or
* make `mqobsidian` a runtime authority.

### Proposed PR series

1. **Contract:** schema, models, and negative tests.
2. **Inventory:** repository discovery and dependency/lock data for `mq-mcp`
   and `mq-image-analyze`.
3. **Compatibility:** API declarations, range overlap, and locked-versus-
   declared checks.
4. **Fresh resolve:** temporary resolution, import probes, and read-only gates.
5. **Surfaces:** CLI, dashboard, `mq-hal`, and `mqlaunch` delegation.
6. **CI and expansion:** PR/release gates, the MCP regression fixture, and
   incremental support for the remaining repositories.

### Final definition of done

* [x] `mq-agent stack compatibility` works without network access.
* [x] `--json` conforms to `mq.stack-compatibility.v1`.
* [x] `--fresh-resolve` changes no repositories or lockfiles.
* [x] Latent major-version exposure is detected even when the lockfile is green.
* [x] Producer and consumer contracts are compared across repositories.
* [x] Every assessment contains evidence and `next_action`.
* [x] Human, JSON and dashboard results are semantically identical. The `mq-hal`
  surface is owned by `mq-hal` and is not part of this repo's release.
* [x] `mqlaunch` and `mq-hal` duplicate no compatibility logic. `mq-hal` has
  no code-to-severity map or blocking rule of its own, and `mqlaunch` only
  calls `mq-hal`. Verified end to end on `main`: exit 0 on PASS, 2 on FAIL.
* [x] The MCP regression case remains permanently tested.
* [x] Documentation, command references, and architecture maps are updated.
* [x] The full `mq-agent` suite and relevant stack contracts are green.

### Recommended starting point

Start with PR1 and PR2 only. They provide a stable contract and measurable,
network-free inventory without dependency installation or changes in other
repositories. Do not activate a blocking CI gate until it has run in shadow
mode and false positives have been reviewed.

## Deferred work

### Optional `ship` write wrappers

Do not add `ship prepare`, `ship finalize`, or `ship publish` in v1.26. The
read-only cockpit contract is stable, but the existing `stack release` engine
already owns mutation and approval policy. Reconsider wrappers only with
operator evidence that they reduce mistakes without obscuring proof.

### Inbox evidence ingestion

Accepting `repo-signal` readiness and `mq-mcp` review output as inbox evidence
remains blocked on producer-owned, candidate-bearing bounded JSON with explicit
`producer` and `schema_id`. `mq-agent` must not invent those upstream contracts.

## Historical release archive

The sections below preserve completed milestones, superseded checklists, and
implementation checkpoints. They are historical evidence, not active work.

## v1.16.0 — Runtime consolidation

Goal: keep mq-agent focused as the orchestrator while reducing parallel paths.

The rule remains:

```text
mqlaunch → starts
mq-agent → orchestrates
mq-mcp → runs
repo-signal → measures
mqobsidian → remembers
ollama → reasons
mq-hal → presents
```

* [x] Consolidate overlapping entrypoints by making `mq-agent run --stack`
  the canonical root runtime while keeping `signal`, `review`, `learn`, and
  `truth-export` as focused escape hatches.
* [x] Define one canonical orchestration pipeline in runtime output:
  discover → repo-signal → review → learn → truth-export → release → dashboard.
* [x] Add `mq-agent stack run` as the first stack runtime surface with
  `--dry-run`, `--json`, `--markdown`, `--brain`, `--ci`, and `--approve`;
  expose it from the canonical root surface as `mq-agent run --stack`.
* [x] Add `docs/MQ_CONTROL_PLANE.md` — one system map for signal, review,
  learn, memory and release.

## v1.17.0 — Ollama runtime

Goal: make Ollama a first-class runtime dependency with explicit model
profiles instead of incidental learn-backend support.

* [x] Add `mq-agent models` command group.
* [x] Add `mq-agent models list` for local Ollama inventory.
* [x] Add `mq-agent models current` for active profile/model visibility.
* [x] Add `mq-agent models switch` with explicit `--approve` for writes to
  `~/.mq-agent/models.json`.
* [x] Add `mq-agent models bench` for a small local model smoke test.
* [x] Surface active model profile in `mq-agent stack run` Ollama checks.
* [x] Add release docs/status sync for v1.17.0.
* [x] Run full suite and release gates before PR.

Default profiles:

```text
fast
review
planner
memory
```

## Planned after v1.17.0

## v1.18.0 — Memory engine

Goal: make mqobsidian usable as a local long-term memory engine from mq-agent,
not just a write target for exports.

* [x] Add `mq-agent memory ingest` for a read-only Markdown index across
  truth, reviews, learn, releases, architecture, decisions and stack runs.
* [x] Add `mq-agent memory query` / `memory search-vault` for local vault
  search without requiring mq-mcp or a vector store.
* [x] Add `mq-agent memory summarize` for section-level note, word and tag
  summaries.
* [x] Add `mq-agent memory link` for read-only link candidates between notes.
* [x] Register `memory_engine.v1` in the repo contract.
* [x] Add `docs/MEMORY_ENGINE.md`.
* [x] Keep write-backed links out of v1.18.0 and defer them to a later
  explicit approval flow.

## Planned after v1.18.0

* [x] v1.19.0 — Operator dashboard foundation: `mq-agent dashboard`
  read-only snapshot for stack health, release, brain, Ollama, repos and
  contracts.
* [x] TUI startup now shows the operator snapshot before command execution.
* [x] Add refresh-oriented TUI panels for stack, release, brain and models.
* [x] Add operator dashboard reference documentation.
* [x] Add dashboard documentation to the GitHub Pages index.
* [x] v1.20.0 — Autonomous stack foundation: `mq-agent stack loop`
  controlled planning and approved one-step execution.
* [x] Add explicit loop contract schema and rollback behaviour documentation.
* [x] Add mqlaunch menu entry for manual `mq-agent stack loop` planning.
* [x] Add approved execution after command-specific rollback behaviour is
  implemented and tested.

## v1.21.0 — mq-hal operator layer readiness

Goal: keep `mq-agent` as the control-plane truth producer and make its
operator-facing outputs stable enough for `mq-hal` to become the daily
operator layer.

`mq-agent` should produce the truth. `mq-hal` should show the truth.
`mqobsidian` should remember the truth.

* [x] Lock stable JSON outputs for the surfaces `mq-hal` should read:
  `mq-agent stack cockpit --json`, `mq-agent stack brain-gate --json`,
  `mq-agent run --stack --json`, `mq-agent stack release-check --json`, and
  `mq-agent dashboard --json`.
* [x] Add or update contract tests for the fields needed by `mq-hal stack`,
  `mq-hal brain-status`, `mq-hal release-status`, and `mq-hal next-action`.
* [x] Document the `mq-agent → mq-hal` read contract, including that `mq-hal`
  must not own gates or write flows.
* [x] Add a compact `next_action` contract section covering source command,
  severity, suggested route and whether approval is required.
* [x] Add stack-loop audit history now that the `mq-hal` operator layer can
  display approved execution attempts cleanly.
* [x] Register `mq_hal_operator_contract.v1` in the repo contract.

## v1.22.0 — Inbox ranking and promotion orchestration

Goal: make `mq-agent` the owned execution layer for inbox analysis, ranking,
and review-gated promotion, reading truth from `mqobsidian` exports and never
taking over truth ownership or shell runtime.

`mq-agent` runs the workflow. `mqobsidian` owns the schema and remembers the
result. `mqlaunch` stays a thin delegate surface.

* [x] Add `mq-agent obsidian inbox list` / `inbox read` over canonical
  `mqobsidian` inbox exports (read-only).
* [x] Add `mq-agent obsidian inbox rank`: score candidates against the
  canonical ranking fields, merging evidence across sources.
* [x] Add a review-needed vs auto-promotable classification flow using the
  `mqobsidian` promotion-state model.
* [x] Add `mq-agent obsidian promote --dry-run` and `--confirm`, plus
  `reject/defer` and `rollback/deprecate` flows.
* [x] Require traceable source evidence before any promotion; keep mutation
  paths explicit and review-gated.
* [x] Validate expected `mqobsidian` manifests/views before workflow
  execution; fail safely on stale, missing, or drifted truth surfaces.
* Deferred upstream evidence ingestion is tracked under **Deferred work**;
  v1.22 shipped without taking ownership of producer contracts.
* [x] Expose a stable, machine-readable CLI/API surface for `mqlaunch` to
  delegate to; keep ranking and promotion logic out of shell.
* [x] Register `inbox_promotion_orchestration.v1` in the repo contract.

## v1.23.0 — Cross-repo release automation

Goal: automate the MQ release workflow across repos while preserving repo
ownership boundaries, branch protection, and review gates.

Release automation should coordinate:

* `mq-agent` as the orchestration and contract authority
* `repo-signal` for readiness and release gate scoring
* `mqobsidian` for durable truth and release manifest exports
* `mq-mcp` for local test/review orchestration and machine-readable output
* `mq-hal` for operator visibility and next-action guidance

### v1.23.0 checklist (superseded — do not work through this list)

**Superseded 2026-07-17 by the reframe below.** This list predates `stack
release` and most of it would rebuild what already ships. It is kept for
provenance only; the live checklist is under *Recommended reframe*. The
unchecked boxes here are not open work.

* [ ] Add `mq-agent release plan` to generate a repo-aware release plan from
  current `CHANGELOG.md`, `VERSION`, and `repo-signal` readiness output.
  * This plan should list repos, next version, blockers, and proposed branch
    or PR flow.
* [ ] Add `mq-agent release prepare --repo <name>` for single-repo release
  preparation.
  * Validate `CHANGELOG.md` contains the planned version.
  * Validate `README.md` version badge matches `VERSION`.
  * Validate `repo-signal` readiness and `mq-mcp` review pass status.
  * Update `VERSION`, README badge, and release section in one atomic step.
* [ ] Add `mq-agent release execute --repo <name>` to commit, tag, and push.
  * For non-protected repos, push directly to the release branch.
  * For protected repos, create a `chore/release-v<version>` branch and push
    the changes there.
  * Optionally support `--create-pr` to open the branch as a PR.
* [ ] Add `mq-agent release sync` to align branch protection requirements with
  actual repo rule state.
  * Detect repos needing PR-based flow vs direct push.
  * Use protected repo workflow rules to choose whether to open a PR.
* [ ] Add `mq-agent release gate --json` as a machine-readable release gate
  step for CI and `mq-hal`.
  * Output should include `repository`, `version`, `blocked`, `blockers`, and
    `evidence`.
* [ ] Add `mq-agent release-check --codegraph` to automatically validate
  release workflow impact when `.codegraph/` is available.
  * Auto-query callers/impact for `mq-agent stack release-check`, `stack
    release`, and release-related release orchestration files.
  * Include `codegraph_applied`, `codegraph_queries`, and `codegraph_findings`
    in JSON output.
* [ ] Add `repo-signal readiness --format json` compatibility for release
  automation.
* [ ] Add `mqobsidian release manifest` export for each planned release.
  * Include repo version, changelog heading, branch/PR target, and gate status.
* [ ] Add `mq-hal release-status` and `mq-hal next-action` to show pending
  releases and which repos need PR creation, review, or merge.
* [ ] Add a `docs/STACK_RELEASE.md` update section describing the new cross-repo
  release workflow and PR gating behavior.

### Agent context pipeline — Claude/Codex optimization

Goal: make Claude/Codex grounding fast and low-cost by prioritizing compact,
controlled exports before falling back to the full `mqobsidian` vault.

* [x] Run `mq-agent agent-views rebuild` as the first prepare step
  * Explanation: builds `memory/learn/agent/<system>.md` from `hot.md` + `index.md`.
  * Result: model step‑0 view; small, focused first-read surface.
* [x] Export `.mq/context/*` snapshots for relevant repos
  * Explanation: `mq-agent context export --repo <repo> --output-root <dir>`
  * Result: repo-local `repo-card.md`, `integration-map.md`, `token-budget.md`, `active-contract.md`.
* [x] Prioritize read order in agent workflows
  * Explanation: prefer `memory/learn/agent` → `.mq/context/*` → full vault as fallback.
  * Result: reduced token usage, faster grounding, less noise.
* [x] Add drift guard in CI/prep
  * Explanation: `mq-agent agent-views check` fails when views are stale.
  * Result: CI can refuse runs when generated views are out of sync.
* [x] Create a repeatable prepare step (script/CI target)
  * Explanation: combine rebuild + export into one prepare step —
    `mq-agent context prepare --all` (rebuild, export, then drift check).
  * Result: deterministic, reproducible context preparation for all agent runs.

### Why this is the next big automation

1. Release automation is the highest-leverage workflow because it spans all
   repos and is currently the biggest source of manual coordination.
2. It preserves the existing architecture: `mq-agent` remains the orchestrator,
   `mqobsidian` remains the durable memory, `repo-signal` remains the gate,
   `mq-mcp` remains the runtime/assertion engine, and `mq-hal` remains the
   operator UI.
3. It reduces human error by turning `Unreleased`/version mismatch/changelog
   drift into deterministic validation and release branch creation.
4. It gives the operator layer an observable workflow rather than a hidden,
   manual sequence of commits and tags.

### Success criteria

* `mq-agent release plan` shows all repos and planned next versions.
* `mq-agent release prepare --repo <name>` passes only if the repo is ready.
* `mq-agent release execute --repo <name>` either pushes a release branch or
  opens a PR when required.
* `mq-hal release-status` shows a coherent release pipeline state for all
  MQ repos.
* Protected repos no longer require manual branch selection for release.
* Release notes and truth exports are generated consistently after each
  successful release.

### Scoping note — 2026-07-17

The checklist above predates `stack release`. Before building it, reconcile it
with what already ships.

**Already built.** `mq_agent/tools/stack_release.py` implements single-repo
release automation end to end: `plan_stack_release` (gate + clean-tree +
on-main + unreleased-commits + semver check) and `execute_stack_release`
(bump-version → sync-contract → update-changelog → commit → tag → push →
truth-export, with rollback of pre-commit edits on any failed step). The
planned `mq-agent release plan|prepare|execute` items are largely this under
new names — building them as specified would duplicate `stack release`, the
exact consumer-before-producer / duplicate-work pattern this stack has now hit
four times.

**The real gap this session surfaced.** Each repo also carries its own
`release.sh`, and that path — not `stack release` — is the one operators used.
`release.sh` bumps `VERSION` but never `.mq/repo-contract.json`, so three repos
shipped tags (`macos-scripts v1.0.1`, `mq-mcp v2.0.1`, `repo-signal v1.4.1`)
with the contract one version behind, each tagged off a feature branch and
never merged to `main`. (Correction 2026-07-19: `macos-scripts v1.0.1` does not
hold up on inspection — see the tag-disposition item below. Only `mq-mcp
v2.0.1` and `repo-signal v1.4.1` were actually drifted.) The drift stayed
invisible because those repos had no contract-version gate. Gates now exist
across the stack (mq-agent#135, mq-hal#15, mq-mcp#45, repo-signal#14, and the
pointer check on macos-scripts main), so drift fails a repo's own CI instead of
mq-agent's stack gate — but a gate only catches drift after the fact. It does
not stop the two-path, tagged-off-main release shape that produced it.

**Recommended reframe.** Point v1.23.0 at making the correct path the only
path, not at rebuilding the plan/prepare/execute surface:

* [x] Converge the release paths: either retire each repo's `release.sh` in
  favour of `stack release`, or make `release.sh` sync `.mq/repo-contract.json`
  through the same logic, so the contract cannot drift regardless of which path
  runs. Done — each repo's `release.sh` now syncs the contract (or validates
  it): mq-mcp #46, macos-scripts #55, repo-signal #15.
* [x] Add multi-repo orchestration over the existing single-repo primitive
  (`stack release` is one repo at a time) — refuse any repo that is dirty, off
  main, or already tagged at the target version. `stack release --all` (#141)
  aggregates the per-repo plan; the plan refuses dirty and off-main, and now
  also refuses a target version whose tag already exists locally or on origin —
  the drift shape that would otherwise abort mid-release after the commit.
* [x] Enforce on-main releases: a tag cut off a feature branch that never
  reaches `main` is the failure mode that produced the current drift. The plan
  blocks off-main, and `execute_stack_release` now re-verifies on-main and a
  clean tree against the live repo before any mutation — so a plan built on main
  cannot cut a tag once the checkout has moved off main or gone dirty. Broader
  enforcement (server-side branch protection) stays out of scope; this is the
  local release-shape guard.
* [~] Multi-repo execute (`stack release --all --execute`) — design locked in
  [docs/STACK_RELEASE_ALL_EXECUTE.md](docs/STACK_RELEASE_ALL_EXECUTE.md)
  (fail-fast preflight gate, stop-on-first-failure, no destructive rollback).
  Slice 1 **shipped**: the read-only preflight hook `stack release --all
  --preflight` (`preflight_stack_release_all`, schema
  `mq_stack_release_all_execute.v1`) — the full refusal surface incl. each repo's
  `release-check.sh` (`repo_release_check.v1`), never mutates. Slice 2 (per-repo
  `release-check.sh` rollout) **done — 8/8**: mq-agent #147, mq-hal #17,
  mqobsidian #50, repo-signal #17, mq-mcp #48, mq-ums #13, mq-image-analyze #11,
  macos-scripts #57. The five that were off-main in the live drive have since
  landed on `main`; verified by running `release-check.sh --json` in each repo —
  all eight answer with schema `repo_release_check.v1` and status `READY`, and
  `stack release --all --preflight` reports `blocked 0`. Slice 2 is **closed**;
  the rollout needs no further work.
* [x] **Multi-repo execute (`--execute --approve`) — done.**
  `execute_stack_release_all` runs the read-only preflight, fail-fast gates on
  any `BLOCKED` repo before a single mutation, then executes the `READY` repos
  in explicit `MQ_STACK_REPOS` (dependency) order with stop-on-first-failure.
  Repos after a failure are reported `SKIPPED` and never started; an
  already-released repo is left released, because un-releasing it would mean
  deleting a pushed tag or rewriting history. `--execute` without `--approve`
  prints what would be released and touches nothing. Both locked execute-phase
  tests ship with it — repo 2 of 5 fails → 3–5 `SKIPPED`, and the released repo
  keeps its commit and its pushed tag — and the failure is real (one repo is
  given no reachable remote so its `git push` fails mid-run) rather than a
  patched return value.
* [x] Disposition of the drifted tags — **decided 2026-07-19: keep as known-bad
  history and fix forward.** Tag deletion was rejected as destructive; the
  operator's rule for these operations is run from clean `main`, verify the
  target tag does not already exist, no remote tag deletion, no force-push, no
  history rewrite, protected `main` → branch/PR, and stop on any deviation.
  * `mq-mcp v2.0.1` — kept as known-bad. Fixed forward to `v2.0.2`: the package,
    stability, tool-contract and repo-contract surfaces had stayed at `2.0.0`.
    The fix also stopped `tests/test_cli.py` and
    `tests/test_server_observability.py` asserting a hardcoded `"2.0.0"` — they
    read `VERSION` from disk now, which is what let the drift ship.
  * `repo-signal v1.4.1` — kept as known-bad. Fixed forward to `v1.4.2`: the
    repo contract had stayed at `1.4.0`.
  * `macos-scripts v1.0.1` — **not** drifted, contrary to the earlier note
    above. Verified 2026-07-19: annotated tag, an ancestor of `main`, and
    `.mq/repo-contract.json` reads `1.0.1` at the tag, matching `VERSION`.
    Nothing to fix forward; its next release proceeds normally.
  * `stack release --all --preflight` is clean — `blocked 0`.

### Release-mode contract — 2026-07-19

Releasing v1.23.0 exposed a structural gap the design had not modelled.
`stack release --execute` pushes straight to `main`; three stack repos
(`mq-agent`, `macos-scripts`, `mqobsidian`) require a pull request, so the
push was refused with `GH013` **after** the bump, commit and tag already
existed locally. All of it had to be unwound by hand.

The tool knew versions, tags, clean tree, unpushed commits, `release-check.sh`,
README and `uv.lock` — but nothing about whether a repo may be pushed to at
all, so it learned about branch protection by failing at the most expensive
possible point.

* [x] `release_mode` is declared data in `.mq/repo-contract.json`, read before
  any mutation (#157). Execute refuses anything that is not `direct`, and an
  absent field is refusal rather than permission. `--all --preflight` stays a
  pure readiness measurement; the mode gate belongs to the mutating path.
* [x] **PR-mediated release path.** `pull_request` repos use
  release branch → PR → merge → tag the merged SHA, as a first-class flow
  rather than a manual recovery.
* [x] Declare `release_mode` across the configured stack repos.
* [x] Fold README's status badge and status section into the declared version
  surfaces. `stack release` bumps VERSION, pyproject, `uv.lock` and the
  contract; README drifted and only CI's docs job caught it, while
  `release-check.sh --json` still reported `READY`. Two gates, two different
  definitions of releasable.

### Checkpoint — 2026-07-19

State of v1.23.0 at the point the work was paused. Four of five reframed
slices are done: release paths converged, multi-repo dry-run orchestration,
on-main enforcement, and the read-only preflight incl. the 8/8
`release-check.sh` rollout. The tag disposition is decided — `mq-mcp v2.0.1`
and `repo-signal v1.4.1` kept as known-bad, fixed forward to `v2.0.2` and
`v1.4.2`, no tag deletion, no force-push, no history rewrite.

Last preflight run for this checkpoint (`stack release --all --preflight
--json`, schema `mq_stack_release_all_execute.v1`):

```text
ready 7   blocked 0   up-to-date 1
would_execute true    aborted_phase none
```

All eight repos are on `main` and clean. `repo-signal` is the up-to-date one
(`v1.4.2` already released). `mq-mcp` reads `READY 2.0.2 -> 2.0.3` rather than
up-to-date because of one docs commit landed after its tag (#50) — expected,
not drift.

Only the execute slice remains open, and it is deliberately a separate work
session. This checkpoint added no wiring, no tags, and ran no releases.

## v1.15.0 — Brain-integrated stack workflow

Goal: make mq-agent the stable conductor of the full loop —
repo status → review → learn extract → brain write → stack truth export
→ next action. mq-agent orchestrates; mq-mcp thinks/runs, repo-signal
measures, mqobsidian remembers, mqlaunch launches.

* [x] `mq-agent stack cockpit` — one table for the whole stack:
  repo, status, branch, dirty, version, contract, release gate,
  brain export freshness, next action. Later the input to mq-hal.
* [x] Consistent flag behaviour across write-capable commands:
  `--dry-run` never writes, `--json` machine-readable, `--brain`
  never writes without an explicit command, `--approve` required
  for write flows.
* [x] Standard mqobsidian export structure: `memory/stack-truth/`,
  `memory/reviews/`, `memory/learn/`, `mq-stack/runs/`, `mq-stack/roadmaps/`
  — `mq-agent brain structure` (check / `--init --approve`)
* [x] Brain release gate: `mq-agent stack brain-gate` — `contract-check` +
  `release-check` + truth-export dry-run + vault structure + the
  review→brain write path, all green before release
* [x] Docs sync: README, docs/ROADMAP, MQ_ECOSYSTEM, CHANGELOG, repo-contract
* [x] Tag v1.15.0

## v1.14.0 — Stack release orchestration

Goal: close the loop. The stack suite observes (`status`, `report`, `sweep`,
`history`), gates (`alert`, `release-check`, `contract-check`), remembers
(`truth-export`), and drafts (`release-notes`) — but the release itself is
still manual, per repo, across 7 repos. `stack release` makes the pipeline act.

* [x] `mq-agent stack release --repo <name>` — orchestrated single-repo release:
  release-check as pre-gate, version bump, changelog update from the
  release-notes draft, tag, push
* [x] Dry-run by default (same pattern as `sweep`); `--execute` to apply
* [x] `--json` — machine-readable output for CI
* [x] Automatic `truth-export` after a successful release, so the release
  lands in mqobsidian memory
* [x] Abort cleanly on any failed step — no half-released repos
* [x] `docs/STACK_RELEASE.md` — reference doc
* [x] Tests for gate refusal, dry-run plan, step failure rollback (27 tests)
* [x] Tag v1.14.0

## v1.13.0 — mqobsidian stack truth export

Goal: turn stack gate results into durable mqobsidian memory, not transient CI logs.

* [x] `mq-agent stack truth-export` — truth note from contract-check + release-check
* [x] `mq-agent stack export` kept as backwards-compatible alias
* [x] Dated default note path under `~/mqobsidian/memory/stack-truth/`
* [x] `--ci` mode for stack gates; two-job CI workflow (fast PR gate + full stack gate)
* [x] 25 new tests (439 total)
* [x] Tag v1.13.0

See [docs/ROADMAP.md](docs/ROADMAP.md) for the full release history.
