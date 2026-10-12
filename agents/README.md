# agents/: agent plane

LangGraph `StateGraph` with typed state, reducers and a Postgres checkpointer; one thread per incident.

```
incident.open
     |
     v
   Triage --> Commander --+--> Forensics --+
                          +--> Physicist --+--> Strategist --> Verifier
                          +--> Analyst ----+        ^             |
                                                    +-- reject ---+
                                                                  | pass
          HITL gate (LangGraph interrupt) <-----------------------+
```

- Literal-constrained routing with a deterministic fallback, a retry taxonomy and step budgets.
- Verifier failures loop back to Strategist at most twice.
- After approval and actuation, a monitor step watches KPIs recover and writes the verified episode to memory.

Planned for Phase 3. Status: not started.
