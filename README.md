# Self-Evolving Agent

An autonomous AI system that continuously improves its own codebase by leveraging Claude (Anthropic's LLM) to observe, reflect, plan, implement, and validate self-modifications — safely, auditably, and reversibly.

---

## Table of Contents

1. [Overview](#overview)
2. [Architecture](#architecture)
3. [Prerequisites](#prerequisites)
4. [Installation](#installation)
5. [Configuration](#configuration)
6. [Usage](#usage)
7. [Project Structure](#project-structure)
8. [Design Patterns](#design-patterns)
9. [Safety Mechanisms](#safety-mechanisms)
10. [Testing](#testing)

---

## Overview

The Self-Evolving Agent runs a continuous loop where it:

1. **Observes** its own codebase and recent history
2. **Reflects** on what could be improved
3. **Plans** a concrete, small-scope change
4. **Implements** the change in an isolated git branch
5. **Tests** it inside a Docker sandbox
6. **Commits** on success or **rolls back** on failure

Every action is logged to an append-only audit trail. A privileged safety kernel enforces immutable constraints that the agent itself cannot bypass.

---

## Architecture

```
┌──────────────────────────────────────────────────────────┐
│                    main.py  (IMMUTABLE)                  │
└──────────────────────────┬───────────────────────────────┘
                           │
          ┌────────────────┴────────────────┐
          │                                 │
┌─────────▼──────────────┐      ┌──────────▼──────────────┐
│    CORE EVOLUTION       │      │    SAFETY KERNEL         │
│    core/                │      │    kernel/               │
│                         │      │                          │
│  evolution.py           │      │  guardian.py             │
│  agent.py               │◄────►│  policy.py               │
│  brain.py               │      │  rollback.py             │
│  planner.py             │      │  integrity.py            │
│  evaluator.py           │      │  sandbox.py              │
│                         │      │  audit.py                │
└────────────┬────────────┘      └──────────────────────────┘
             │
  ┌──────────┼──────────────┐
  │          │              │
┌─▼──────┐ ┌▼────────┐ ┌───▼──────┐
│memory/ │ │tools/   │ │config/   │
│        │ │         │ │          │
│store   │ │builtin/ │ │settings  │
│types   │ │acquired/│ │          │
└────────┘ └─────────┘ └──────────┘
```

---

## Prerequisites

- Python >= 3.11
- Docker (for sandboxed test execution)
- Git
- An [Anthropic API key](https://console.anthropic.com/)

---

## Installation

```bash
# Clone the repository
git clone <repo-url>
cd self_evolving_agent

# Create and activate a virtual environment
python -m venv .venv
source .venv/bin/activate

# Install dependencies
pip install -e .

# Build the Docker sandbox image
docker build -t self-evolving-agent-sandbox .
```

---

## Configuration

Copy `.env.example` to `.env` (or create `.env`) and set:

```env
ANTHROPIC_API_KEY=sk-ant-...

# Optional overrides (defaults shown)
MODEL_NAME=claude-sonnet-4-20250514
MAX_TOKENS=4096
MAX_CYCLES=0          # 0 = infinite
CYCLE_COOLDOWN=5      # seconds between cycles
SANDBOX_TIMEOUT=120   # seconds per test run
```

All paths, safety settings, and sandbox parameters are managed in `config/settings.py` via Pydantic BaseSettings.

---

## Usage

### Run the evolution loop

```bash
python main.py
```

The agent runs indefinitely (or until `MAX_CYCLES` is reached), evolving one generation per cycle.

### Run tests only

```bash
# Local
pytest tests/ -v

# In the Docker sandbox
docker run --rm \
  -v $(pwd):/workspace:ro \
  -v $(pwd)/tests:/workspace/tests:ro \
  self-evolving-agent-sandbox pytest tests/ -v
```

### Inspect audit log

```bash
cat data/audit.log   # JSON-lines, one event per line
```

### Rollback a failed generation manually

```bash
git log --oneline   # find the commit hash to revert to
git reset --hard <hash>
```

---

## Project Structure

```
self_evolving_agent/
├── main.py                  # Entry point (immutable)
│
├── core/                    # Mutable evolution logic
│   ├── evolution.py         # Cycle orchestrator
│   ├── agent.py             # Self-aware agent entity
│   ├── brain.py             # Claude API interface
│   ├── planner.py           # Plan parsing & data models
│   └── evaluator.py         # Outcome assessment
│
├── kernel/                  # Immutable safety supervisor
│   ├── guardian.py          # Lifecycle manager
│   ├── policy.py            # Forbidden-pattern enforcement
│   ├── rollback.py          # Git snapshot & rollback
│   ├── integrity.py         # SHA-256 kernel checksums
│   ├── sandbox.py           # Docker isolation
│   └── audit.py             # Append-only event log
│
├── memory/                  # Persistent learning
│   ├── store.py             # SQLite-backed memory store
│   └── types.py             # Memory & episode data models
│
├── tools/                   # Agent capability plugins
│   ├── base.py              # Abstract Tool interface
│   ├── registry.py          # Auto-discovery & dispatch
│   ├── builtin/             # Built-in tools
│   │   ├── file_system.py
│   │   ├── terminal.py
│   │   ├── python_exec.py
│   │   ├── web_request.py
│   │   └── code_editor.py
│   └── acquired/            # Agent-generated tools (auto-loaded)
│
├── config/
│   └── settings.py          # Pydantic settings from .env
│
├── tests/
│   ├── test_kernel.py       # Immutable safety tests
│   ├── test_tools.py        # Tool system tests
│   └── test_evolved/        # Tests created during evolution
│
├── data/                    # Runtime data (git-ignored)
│   ├── memory.db            # SQLite memory database
│   ├── audit.log            # Append-only audit trail
│   └── checksums.json       # Kernel integrity checksums
│
├── Dockerfile               # Sandbox image definition
└── pyproject.toml           # Package metadata & dependencies
```

---

## Design Patterns

### 1. Template Method — Evolution Cycle

`EvolutionCycle` defines the fixed skeleton of one evolution cycle. Each step is a call to a collaborator, but the sequence is locked and cannot be reordered by the agent.

```
class EvolutionCycle:
    def run_single_cycle():
        # Step 1 - fixed order, cannot be changed by agent
        observation = agent.observe()
        reflection  = agent.reflect(observation)
        plan        = agent.plan(observation, reflection)

        # Step 2 - safety gate always runs before touching disk
        guardian.begin_evolution(generation)
        changes = agent.implement(plan)

        is_valid, violations = guardian.validate_changes(changes)
        if not is_valid:
            guardian.abort_evolution(reason="policy violation")
            return FAILURE

        guardian.apply_changes(changes)

        # Step 3 - test in isolation
        tests_passed, output = agent.test(plan.test_paths)

        # Step 4 - commit or roll back
        evaluation = agent.evaluate(plan, tests_passed, output)
        if evaluation.outcome == SUCCESS and tests_passed:
            guardian.complete_evolution()
        else:
            guardian.abort_evolution(reason=evaluation.reasoning)
```

---

### 2. Facade — Guardian

`Guardian` provides a single, simplified interface that hides the complexity of coordinating five independent safety subsystems. The agent (and evolution cycle) only talks to Guardian; it never touches policy, rollback, sandbox, integrity, or audit directly.

```
class Guardian:          # Facade over safety subsystems
    policy:    PolicyEngine
    integrity: IntegrityChecker
    rollback:  RollbackManager
    sandbox:   Sandbox
    audit:     AuditLog

    def begin_evolution(generation):
        integrity.save_checksums()          # snapshot kernel state
        rollback.create_snapshot()          # git commit current code
        rollback.create_branch(generation)  # isolated branch
        audit.log("cycle_start", ...)

    def validate_changes(changes):
        violations = policy.validate_changes(changes)
        if violations:
            audit.log("policy_violation", violations)
        return (len(violations) == 0, violations)

    def run_tests(test_paths):
        result = sandbox.run_tests(test_paths)  # Docker isolated
        audit.log("test_result", result)
        return result

    def complete_evolution(generation, goal):
        ok = integrity.verify()             # kernel still intact?
        if not ok:
            self.abort_evolution("kernel tampered")
            return
        rollback.merge_branch()
        audit.log("cycle_end", "success")

    def abort_evolution(reason):
        rollback.rollback()                 # hard-reset branch
        rollback.abort_branch()
        audit.log("rollback", reason)
```

---

### 3. Strategy + Registry — Tool System

All tools implement a common `Tool` interface (Strategy). `ToolRegistry` auto-discovers and stores them by name, acting as both a Registry and Factory. Swapping or adding tools requires no changes to any caller.

```
# Abstract strategy
class Tool (ABC):
    @abstractmethod
    def spec() -> ToolSpec: ...

    @abstractmethod
    def execute(**kwargs) -> ToolResult: ...

    def to_claude_tool() -> dict:
        # Converts spec to Anthropic tool-use JSON format

# Concrete strategies
class FileSystemTool(Tool):   # read, write, list, delete
class TerminalTool(Tool):     # run shell commands with timeout
class PythonExecTool(Tool):   # execute Python code
class CodeEditorTool(Tool):   # view, replace, insert, search
class WebRequestTool(Tool):   # HTTP GET/POST/PUT/DELETE

# Registry (auto-discovery)
class ToolRegistry:
    tools: dict[str, Tool] = {}

    def discover_builtin():
        for module in pkgutil.iter_modules("tools/builtin/"):
            import module
            find all Tool subclasses → instantiate → register

    def discover_acquired():
        for module in pkgutil.iter_modules("tools/acquired/"):
            try:
                import module → register
            except:
                skip (broken acquired tools never crash startup)

    def execute(name, **kwargs) -> ToolResult:
        return tools[name].execute(**kwargs)

    def to_claude_tools() -> list[dict]:
        return [t.to_claude_tool() for t in tools.values()]
```

---

### 4. Adapter — Brain (Claude API Adapter)

`Brain` adapts the raw Anthropic API into three clean interfaces the rest of the system uses: plain text, structured JSON, and tool-use dispatch. It hides streaming, retry logic, and message history management.

```
class Brain:
    client:        anthropic.Anthropic
    tool_registry: ToolRegistry
    history:       list[Message]

    def think(prompt) -> str:
        # Sends prompt to Claude, returns raw text
        response = client.messages.create(
            model=settings.model_name,
            system=SYSTEM_PROMPT,
            messages=history + [{"role": "user", "content": prompt}],
            tools=tool_registry.to_claude_tools()
        )
        # If Claude calls a tool, execute it and continue
        if response.stop_reason == "tool_use":
            results = execute_tool_calls(response.tool_calls)
            return think(results)   # recurse with tool output
        return response.content[0].text

    def think_json(prompt) -> dict:
        # Same as think() but parses and validates JSON from response
        raw = think(prompt + "\n\nRespond in valid JSON only.")
        return json.loads(raw)

    def execute_tool_calls(tool_calls) -> str:
        # Dispatches each tool_call to ToolRegistry
        results = []
        for call in tool_calls:
            result = tool_registry.execute(call.name, **call.input)
            results.append(format_result(result))
        return "\n".join(results)
```

---

### 5. Builder — EvolutionPlan

`planner.py` separates the construction of a complex multi-part plan from its representation. `build_plan_prompt()` assembles context, constraints, and examples into a Claude prompt; `parse_plan()` validates and constructs the typed `EvolutionPlan` object.

```
# Data model (what we're building)
class FileChange:
    path:    str       # relative file path
    content: str       # full new file content

class TestSpec:
    path:    str       # test file path
    content: str       # test code

class EvolutionPlan:
    goal:       str
    reasoning:  str
    changes:    list[FileChange]
    tests:      list[TestSpec]
    complexity: int    # 1-5

# Builder functions
def build_plan_prompt(observation, reflection) -> str:
    """Assembles the prompt with context, constraints, and JSON schema."""
    return f"""
    You are generation {generation} of the self-evolving agent.

    OBSERVATION:
    {observation}

    REFLECTION:
    {reflection}

    CONSTRAINTS:
    - Only modify core/, tools/, memory/ (never kernel/ or main.py)
    - One focused improvement per cycle
    - Every change must include tests
    - Keep changes small and reversible

    Respond with a JSON object matching this schema:
    {{ goal, reasoning, changes: [{{path, content}}],
       tests: [{{path, content}}], complexity }}
    """

def parse_plan(response: dict) -> EvolutionPlan:
    """Validates schema and constructs typed EvolutionPlan."""
    validate required fields
    for change in response["changes"]:
        assert path not in PROTECTED_PATHS
    return EvolutionPlan(**response)
```

---

### 6. Memento — Git-Backed Snapshots

`RollbackManager` implements the Memento pattern using git. Before each evolution attempt a snapshot (commit) is saved; on failure the state is restored to exactly that commit.

```
class RollbackManager:
    repo:            git.Repo
    snapshot_hash:   str | None = None
    current_branch:  str | None = None

    def create_snapshot() -> str:
        git add -A
        git commit -m "pre-evolution snapshot gen-{generation}"
        snapshot_hash = HEAD   # save the memento
        return snapshot_hash

    def create_branch(generation):
        git checkout -b evolution/gen-{generation}
        current_branch = "evolution/gen-{generation}"

    def merge_branch():
        git checkout main
        git merge --no-ff current_branch
        git branch -d current_branch   # clean up

    def rollback():
        git checkout main
        git reset --hard snapshot_hash  # restore memento
        current_branch  = None
        snapshot_hash   = None

    def abort_branch():
        git branch -D current_branch   # discard failed branch
```

---

### 7. Chain of Responsibility — Safety Checks

Each evolution attempt passes through an ordered chain of safety validators. Any link in the chain can short-circuit execution and trigger rollback; later links only run if all earlier ones pass.

```
# Conceptual chain (enforced by EvolutionCycle sequentially)

link_1: integrity.verify()
    → if kernel tampered → ABORT immediately
    → else → pass to link_2

link_2: policy.validate_changes(changes)
    → for each file:
        if path in protected_paths  → VIOLATION
        if forbidden_pattern found  → VIOLATION
    → if any violations → ABORT
    → else → pass to link_3

link_3: sandbox.run_tests(test_paths)
    → run pytest in Docker (no network, read-only fs, memory limit)
    → if exit_code != 0 or timed_out → FAIL
    → else → pass to link_4

link_4: evaluator.evaluate(plan, tests_passed, output)
    → ask Claude to assess outcome quality
    → if outcome != SUCCESS or confidence < threshold → ABORT
    → else → COMMIT
```

---

### 8. Observer (Event Log) — AuditLog

`AuditLog` implements an Observer-like pattern where every significant event emitted anywhere in the system is appended to an immutable log. Callers fire-and-forget; the log cannot be modified after writing.

```
class AuditLog:
    path: Path   # data/audit.log  (append-only file)

    def log(event: str, details: dict):
        entry = {
            "timestamp": utcnow().isoformat(),
            "event":     event,
            "details":   details
        }
        with open(path, "a") as f:
            f.write(json.dumps(entry) + "\n")   # one JSON line

    def get_recent(n=10) -> list[dict]:
        lines = path.read_text().splitlines()
        return [json.loads(l) for l in lines[-n:]]

# Events fired across the system:
# "cycle_start"       emitted by: guardian.begin_evolution()
# "plan"              emitted by: guardian after plan received
# "implementation"    emitted by: guardian.apply_changes()
# "policy_violation"  emitted by: guardian.validate_changes()
# "test_result"       emitted by: guardian.run_tests()
# "rollback"          emitted by: guardian.abort_evolution()
# "integrity_failure" emitted by: guardian.pre_cycle_check()
# "cycle_end"         emitted by: guardian.complete_evolution()
```

---

### 9. Plugin Architecture — Acquired Tools

The agent can extend its own capabilities by writing new tool files into `tools/acquired/`. The registry discovers them automatically on the next startup — no framework code changes required.

```
# Agent writes a new tool during evolution:
# tools/acquired/semantic_search.py

class SemanticSearchTool(Tool):
    def spec() -> ToolSpec:
        return ToolSpec(
            name="semantic_search",
            description="Search codebase semantically",
            category=ToolCategory.CODE,
            params=[ToolParam("query", "str", "Search query", required=True)]
        )
    def execute(query: str) -> ToolResult:
        ...

# On next cycle, ToolRegistry.discover_acquired() loads it:
for module in pkgutil.iter_modules("tools/acquired/"):
    mod = importlib.import_module(module.name)
    for name, obj in inspect.getmembers(mod, inspect.isclass):
        if issubclass(obj, Tool) and obj is not Tool:
            registry.register(obj())   # new tool now available to Brain
```

---

## Safety Mechanisms

| Mechanism | Implementation | Protects Against |
|-----------|---------------|-----------------|
| Protected paths | `kernel/policy.py` | Agent modifying its own safety code |
| Forbidden patterns | `kernel/policy.py` | `eval`, `exec`, `os.system`, shell injection |
| Kernel checksums | `kernel/integrity.py` | Silent file tampering (SHA-256) |
| Git snapshots | `kernel/rollback.py` | Broken evolutions (hard reset) |
| Docker sandbox | `kernel/sandbox.py` | Runaway test code (network/fs/mem isolation) |
| Append-only audit | `kernel/audit.py` | Covering tracks after an event |
| Immutable kernel | git protection + checksums | The agent rewriting its own guardrails |

---

## Testing

```bash
# Run all tests
pytest tests/ -v

# Run safety kernel tests (immutable)
pytest tests/test_kernel.py -v

# Run tool system tests
pytest tests/test_tools.py -v

# Run tests in Docker sandbox (mirrors production isolation)
docker run --rm \
  --network none \
  --memory 512m \
  --read-only \
  --tmpfs /tmp:noexec,nosuid \
  -v $(pwd):/workspace:ro \
  self-evolving-agent-sandbox \
  pytest tests/ -v
```

Agent-generated tests land in `tests/test_evolved/` and are included in all test runs automatically.
