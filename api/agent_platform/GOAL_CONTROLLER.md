# Legacy Personal workflow architecture (retired)

The legacy Personal wake, goal controller, and execution graph scheduling implementations are removed in this review branch. New work uses the canonical native durable workflow contract, subject to its own authority and admission. Existing Personal goal and graph records remain intact and available through owner-scoped historical lookup and eligible cancellation. The retired implementation and its original tests remain in Git history for rollback/reference; no production database migration or scheduler mutation is performed by this change.

See [native_workflows.py](native_workflows.py), [personal_goal_tools.py](personal_goal_tools.py), [persistent_graph.py](persistent_graph.py), and the [historical PostgreSQL regression](../tests/test_persistent_graph_postgres.py).
