"""Real OS subprocess process-result/exit/resource integration tests (real-subprocess-resource-exit).

Unlike tests/e2e (HTTP-based, assumes an already-running server), this suite launches
`python -m filomesa server start` as an actual `subprocess.Popen` child and observes it
from outside the process: exit code and resource state (open file descriptors, live
child processes) after the process has exited. This is the only place in the test suite
that crosses the process boundary the supervisor's closed process result is defined
over (the runtime recovery contract, "Mandatory recovery supervisor and process result").
"""
