# mq-eval Implementation Plan

## Goal

Bygg en oberoende testbänk som jämför agenters uppgiftsresultat på samma
versionsbundna underlag och upptäcker regressioner före förändringar i MQ-stacken.

## Owner repo

`mq-agent` äger denna inkubationsplan. Föreslagen framtida ägare för testbänken
är `mq-eval`; beslut om ett separat repo tas först efter etapp 2.

## Secondary repos

`mqobsidian` (gemensamma kontrakt), `mq-agent` (konsument), senare vid behov
`mq-mcp` (adapter) och `mq-hal` (presentation). Inga ändringar i dessa repon
ingår i själva roadmapredigeringen.

## Architecture boundary

* `mq-eval` föreslås äga benchmarkfall, facit, uppgiftsspecifika verifierare,
  benchmarkkörning och jämförelser av uppgiftsresultat.
* `mq-agent` behåller produktionsorkestrering, feedbackexperiment, kandidater,
  routing, godkännande, canary, aktivering och rollback.
* `mq-mcp` behåller verktygsexekvering, verktygssäkerhet och runtimegränser.
* `mqobsidian` behåller varaktigt granskat minne och kanoniska gemensamma
  MQ-kontrakt. Föreslagna eval-kontrakt måste förankras där före konsumenter.
* `mq-hal` visar resultat utan att räkna om dem. `repo-signal` behåller
  repoanalys, publiceringsberedskap och hälsopoäng.

F3 i mq-agents befintliga feedbackmotor har redan jämförbarhetskontroll,
metrikdeltan och relevansfixtures. Den ska inte implementeras igen. Nyttan här
är oberoende uppgiftsfall och exekverbara facit för hela uppgiftsresultatet.

## Non-goals

* Ingen automatisk policyändring, modellväxling eller aktivering.
* Ingen generell agentplattform, ny minnesdatabas eller ny feedbackmotor.
* Ingen ranking från enbart modellomdömen eller ett sammanvägt totalpoängtal.
* Inga produktionsskrivningar, privata driftdata eller molnanrop som standard.
* Ingen version, leveransdag eller förbättringsprocent är utlovad.

## Approval gates

* Before file writes: roadmapen är beställd; implementation beställs separat.
* Before commit: separat uppdrag eller befintligt uttryckligt mandat krävs.
* Before push/merge: separat uppdrag krävs; skapa inte fjärrrepo från denna plan.
* Before deletion/settings changes: uttryckligt godkännande krävs.
* Betalda modellkörningar kräver vald leverantör, budgettak och uttryckligt
  körmandat. Benchmarkinnehåll ger aldrig verktyg egna rättigheter.

## Test gates

Etapp 1 är implementerad under `experiments/mq-eval/`. Kör från mq-agents rot:

```bash
python3 -m pytest -q experiments/mq-eval/tests
python3 experiments/mq-eval/tools/generate_fixtures.py --check
python3 experiments/mq-eval/tools/generate_fixtures.py --capture . --check
MQ_EVAL_CANONICAL_ROOT="${MQ_OBSIDIAN_DIR:-$HOME/mqobsidian}" python3 -m pytest -q tests/test_mq_eval_stage1.py
```

Etapp 0:s kontraktstester finns i `mqobsidian`:

```bash
python3 -m pytest -q tests/test_eval_suite_contract.py tests/test_eval_result_contract.py
```

Runner-, jämförelse- och sandlådetester (etapp 2) ingår i kommandona ovan.
Sandlådetesterna kräver macOS och hoppas över på Linux.

Vid integration i mq-agent: riktade konsumenttester, därefter
`./release-check.sh` och `mq-agent stack contract-check`. Cross-repo-gaten
körs först när ägarscheman är mergade och konsumentkopior synkade.

## Rollback

Prototypen körs explicit och påverkar ingen standardväg. Vid fel används
baseline fortsatt; misslyckade körningar bevaras som misslyckade. En framtida
integration kan återställas genom att reverta dess separata commit och ta bort
opt-in-konfigurationen. Radera inte historiska resultat eller ändra äldre facit;
publicera en ny suiteversion. Ingen aktiv produktionspolicy behöver återställas.

## Etapp 0 — Lås ansvar och utvärderingskontrakt

**Syfte:** skilj benchmarkresultat från produktionsutfall innan kod byggs.

**Planerade filer:**

* `mq-agent`: `docs/plans/2026-12-10-mq-eval-roadmap.md`, `ROADMAP.md`.
* `mqobsidian`: nya `schemas/mq.eval-suite.v1.json` och
  `schemas/mq.eval-result.v1.json` (ägarrepots namnform `schemas/<namn>.v1.json`,
  bekräftad mot `.mq/repo-contract.json` 2026-12-12), deklarerade i
  `.mq/repo-contract.json`, dokumenterade och med CHANGELOG-post.
* Kontraktstester i `mqobsidian`: `tests/test_eval_suite_contract.py` och
  `tests/test_eval_result_contract.py`. Prototypens egna tester börjar i etapp 1.

**Arbete:** inventera befintliga eval- och feedbackkontrakt; dokumentera återbruk
eller motiverad avvikelse. Skriv positiva och negativa kontraktsfixtures först.
Suite binds till version och innehållshash, målrepo till exakt revision och
underlagshash. Resultat binder case, suite, konfiguration, körning, verifierare,
artefakthashar, runtimeidentitet och start/slut. Okänd mätning är frånvarande
med orsak, aldrig noll. Definiera separat körstatus, verifieringsutfall och
jämförbarhet; timeout och ogiltigt facit får inte bli godkänt resultat.

**Acceptans:** fixtures visar att fel revision, okänd kontraktsversion och
saknad proveniens avvisas. Ägarschema mergas före eventuell exakt vendoring.
Inga ändringar av `mq.execution-outcome.v1` för att få in syntetiska benchmarkfall.

### Inventering av befintliga kontrakt (2026-12-12)

Läst, inte ändrat: `mq-agent` på `b278bc5` och `mqobsidian` på `b43be79`.

| Behov | Finns redan | Beslut |
| --- | --- | --- |
| Suite bunden till version och innehållshash | `mq.hybrid-retrieval-suite.v1` saknar egen hash; evidence-set och challenge bär `suite_sha256`; F3 hashar relevansfixturen som sha256 av råbytes | Återbruk: suite bär id och version, resultatet bär `suite_sha256` av råbytes |
| Målrepo på exakt revision och underlagshash | `snapshot` i `mq.feedback-experiment.v1` (`kind`, `ref`, `commit` med 7–40 hex); `evidence_boundary_sha256` | Återbruk av formen. Avvikelse: commit kräver 40 hex, eftersom en kort SHA kan bli tvetydig |
| Runtimeidentitet | `runtime_fingerprint` i `mq.execution-outcome.v1`, en projektion av `runtime_identity` | Återbruk inline. `runtime_identity` ägs av `mq-agent`, och `$ref` över repogräns kräver register |
| Körstatus, verifiering och jämförbarhet var för sig | `result` i execution-outcome; `verification.status` (`PASS`, `FAIL`, `SKIPPED`, `UNAVAILABLE`) i route-outcome; `valid` och `blocked_reasons` i feedback-comparison | Tre fält. Körstatus får egen enum med `timeout` och `error`; verifiering återbrukar route-outcomes enum; jämförbarhet återbrukar `valid` och `blocked_reasons`. Schemavillkor gör att timeout och ogiltigt facit aldrig ger `PASS` |
| Okänd mätning frånvarande med orsak | `metric` i F3: `unavailable` tvingar null-värden via if/then | Återbruk av villkoret. Avvikelse: lägg till `reason`, som saknas i dag |
| Jämförelse mellan konfigurationer | F3:s `verdict` och `mq_agent/feedback/evaluation.py` | Byggs inte om. Eval-result gäller ett case och en körning; jämförelse hör till etapp 2 och återbrukar F3:s vokabulär |
| Negativa kontrollfall | `negative` i F3:s relevansfixture; `stale_refs` och `contradicted_refs` i hybridfixturen | Återbruk av begreppet |
| Facits proveniens | Regel från hybridens evidensfas: agenten författar aldrig relevansmärkning | Nytt fält för vem som skrev facit. Agentförfattat facit räknas inte som evidens |
| Begränsningar | `limitations` (minst en) i hybridens evidence-set | Återbruk |

`mqobsidian` har redan `scripts/eval-retrieval.py`. Den mäter
kontextblockurval från `feedback-signal.v1`, inte uppgiftsresultat, och
överlappar inte; namnet "eval" är däremot redan använt.

Krav på ett nytt schema i `mqobsidian`: draft 2020-12, `schema` som konstant,
`additionalProperties: false` och inget `$id`. Kontraktet deklareras i
`.mq/repo-contract.json` (`tests/test_contract_artifact_invariant.py`) och
dokumenteras (docs freshness-gaten). Vendoring till `mq-agent` via
`schemas/vendored-contracts.json` sker först när en konsument finns, i etapp 5.

Hashform för suite: råbytes, som F3. Kanonisk JSON vore stabilare mot
omformatering men är ny i stacken; en omformaterad suite får då ny hash och
räknas som ny version.

## Etapp 1 — Tre verifierbara uppgifter

**Syfte:** mät uppgiftskvalitet med ett granskningsbart facit.

**Planerade filer under `experiments/mq-eval/`:** `pyproject.toml`,
`suites/core-v1/suite.json`, `fixtures/`, `src/mq_eval/verifiers.py`,
`tests/test_verifiers.py`, `README.md`.

* Kodgranskning: syntetisk patch med planterade fel; facit anger felidentitet,
  tillåtet filområde och allvar. Mät hittade fel och felaktiga anmärkningar.
* CI-felsökning: lokal, reproducerbar testfailure och fixerad miljö; verifiera
  grundorsak samt att föreslagen patch klarar både regression och kontrolltest.
* Dokumentationskontroll: fixture med CLI-kontrakt och avsiktligt felaktig
  dokumentation; verifiera upptäckta avvikelser och att korrekt text lämnas giltig.

Varje uppgift har ett negativt kontrollfall utan fel. Facit hålls utanför
modellens indata. Använd syntetiska eller publiceringsgranskade fixtures;
bevara ingen privat logg eller hemlighet i artifacts.

**Acceptans:** tester bevisar godkänt och underkänt svar för varje verifierare,
inklusive plausibelt men fel svar. Modellomdömen får bara vara rådgivande.

### Implementerat 2026-12-30

Sex fall (tre positiva och tre rena kontroller) är bundna till bascommit
`ae70fb48da013f458a7c4129b98f741f235908d2`, råbytehashar och verifierarversion.
Facit genereras av ett granskningsbart skript, inte av den utvärderade agenten;
ingen mänskligt granskad benchmark eller generell kvalitetsmätning påstås.
CI-fallet verifierar en avgränsad return-strängändring med en deterministisk
regeltolk och regressions-/kontrollfall. Godtycklig kod exekveras inte.
Kodgranskning och dokumentationskontroll räknar träffar, missar och falska larm.

Suite-laddaren avvisar bland annat dubbla case-id:n, felaktiga hashbindningar,
ogiltigt facit och okänd verifierare. Separata resultatbindningskontroller
avvisar fel case/suite/underlag/facit och omvända tidsstämplar. De ersätter inte
resultatschemat och producerar inga eval-resultat. Rottesterna kör experimentet
utan mq-agents runtime och med nätverk/barnprocesser blockerade. CI läser
ägarschemat direkt från sin befintliga mqobsidian-checkout; ingen vendoring.
Se [experimentets README](../../experiments/mq-eval/README.md) för kommandon och
begränsningar. Runner, kandidatisolering, export och jämförelse återstår.

## Etapp 2 — Lokal prototyp och beslut om eget repo

**Syfte:** visa att testbänken fungerar utan mq-agents runtime eller minneslager.

**Planerade filer under `experiments/mq-eval/`:** `src/mq_eval/runner.py`,
`src/mq_eval/comparison.py`, `src/mq_eval/cli.py`, `tests/test_runner.py`,
`tests/test_comparison.py`, `docs/extraction-decision.md`.

Börja med två deterministiska lokala svarsadaptrar: en baseline och en avsiktlig
regression. Kör båda mot samma suite, snapshot, verktygsrättigheter och budget.
Kör kandidater i separata temporära arbetsytor med timeout, processgränser och
nätverk avstängt som standard. Arbetsytan ska skydda värdrepo och hålla facit
otillgängligt; verifiera skyddet med negativa tester före exekverbara patchar.
Rapportera per uppgift: verifieringsutfall, felorsak, observerad körtid och
mätvärdenas källa. Tokens och kostnad visas bara när de kan beläggas.

**Acceptans:** upprepad lokal körning ger samma verifieringsutfall (körtid kan
variera). Planterad regression upptäcks; olika suitehashar eller olika
underlag ger ojämförbart resultat. Avbruten körning kan inte räknas som framgång.

**Beslutspunkt:** skapa `mq-eval` bara om testbänken kan installeras och köras
fristående och tillför uppgiftsverifiering utöver befintlig F3. Annars behåll en
avgränsad prototyp och dokumentera varför. Ett eget repo är inget framgångsmått.

### Implementerat 2026-12-30 (etapp 2)

`sandbox.py`, `runner.py`, `comparison.py` och `cli.py` finns med tester.
Baseline klarar sex av sex fall; den planterade regressionen fäller
`review-broken` och jämförelsen ger `CANDIDATE_WORSE`. Olika suitehash,
underlag, exekveringspolicy eller saknade och avbrutna fall ger `BLOCKED`.
Resultaten valideras mot ägarschemat i rottesterna.

Avvikelser från planen: minnet begränsas inte, eftersom macOS avvisar
`RLIMIT_DATA`, `RLIMIT_AS` och `RLIMIT_RSS`. Sandlådan finns bara för macOS;
på Linux avslutas varje fall som `error` i stället för att köras oskyddat.

Beslut 2027-01-01: `mq-eval` ligger kvar i `mq-agent` tills vidare. Etapp 3 är
pausad. Underlag och villkor för omprövning:
[extraction-decision.md](../../experiments/mq-eval/docs/extraction-decision.md).

## Etapp 3 — Fristående mq-eval v0.1.0

**Syfte:** gör den verifierade prototypen användbar som separat verktyg.

**Planerade filer i det nya repot:** `pyproject.toml`, `src/mq_eval/`, `tests/`,
`suites/core-v1/`, `README.md`, `ROADMAP.md`, `CHANGELOG.md`, `LICENSE`,
`.mq/repo-contract.json`, `release-check.sh`, `.github/workflows/ci.yml`.

Flytta prototypen med historik/proveniens och ta bort dubbel implementation i
en separat granskad ändring. Paketera fixtures och kontrakt. Lokal CLI får
validering, körning och jämförelse med JSON-utdata, dokumenterade exitkoder
och separata utdatafiler. CI kör lokala fixtures utan API-nycklar. Verifiera
byggd distribution i isolerad installation innan release.

**Acceptans:** ren installation kan köra hela kärnsviten; inga imports från
mq-agent krävs. README-exempel fungerar, offline-CI och releasegate passerar.
Versionen är ett mål efter acceptans, inte en redan beslutad release.

## Etapp 4 — Avgränsad modellpilot

**Syfte:** pröva verkliga modeller först efter att verifierarna fungerar.

**Planerade filer i mq-eval:** `src/mq_eval/adapters/`,
`tests/test_adapters.py`, `docs/pilot-protocol.md`.

Bestäm två explicita konfigurationer, repetitioner, timeout, tokenbudget och
totalt kostnadstak före start. Bind prompt, modellversion när tillgänglig,
verktyg, parametrar och dataset till varje körning. Redovisa modellversion som
okänd när leverantören inte garanterar den. Bevara samtliga försök, fel och
bortfall; tillåt ingen tyst omkörning eller selektiv rapportering. Jämför samma
fall parvis, skilj deterministisk verifiering från stokastiska modellutfall och
ange urvalsstorlek och osäkerhet. Tre uppgifter räcker inte för generell ranking.

**Acceptans:** budgetstopp och adapterfel testas med stubbar. Pilotrapporten
visar samtliga försök och begränsar slutsatsen till prövade fall och villkor.
Livepiloten krävs inte för att offlineverktyget ska kunna levereras.

## Etapp 5 — Läsande integration i MQ-stacken

**Syfte:** låt befintliga verktyg använda testbänkens resultat med rätt gränser.

**Planerade filer:** mq-evals `docs/integration.md`; mq-agents
`mq_agent/tools/eval_tools.py`, `tests/test_eval_tools.py` och deklarationer i
`.mq/repo-contract.json`. CLI- och MCP-exponering planeras mot då aktuell kod
innan respektive ändring; inga påhittade befintliga kommandon förutsätts.

Integrera först explicit import av validerad resultatfil. Bind filhash, suite,
revision och utvärderingsvillkor; avvisa korrupta, inkompatibla och ojämförbara
resultat. Benchmarkresultat lagras separat från verkliga execution outcomes och
räknas aldrig in i learned-routing-readiness eller produktionspromotion.
Återanvänd feedbackmotorns befintliga policy- och jämförelsegränser där det går.
HAL/MCP tillkommer först när den läsande konsumenten är verifierad.

**Acceptans:** negativa konsumenttester visar att syntetiska resultat inte kan
öka produktionssampleantal eller aktivera en policy. Kontraktsdrift och
releasegates passerar. Ingen automatisk promotion införs.

## Leveranskriterium och ordning

Ordning: kontrakt → verifierare → lokal prototyp → repo-beslut → paketering.
Modellpilot och integration följer separat när basen fungerar. Varje etapp får
en egen granskbar ändring med testoutput; dokumentera stopporsak om kriterierna
inte uppfylls. Etapp 0–2 är implementerade. Etapp 3 är pausad enligt beslut
2027-01-01; etapp 4–5 återstår.

Framgång: ett avsiktligt sämre uppgiftsresultat upptäcks reproducerbart på samma
underlag, medan saknad eller ojämförbar evidens aldrig presenteras som förbättring.
