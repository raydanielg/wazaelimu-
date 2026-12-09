# Performance and service-level objectives

Expected design targets for normal operation:

- internal event acceptance: p95 under 300 ms excluding queue processing;
- inbox list/unread count: p95 under 300 ms for paginated user data;
- due outbox claim: every 30 seconds with batch limit 50 per worker invocation;
- scheduled event execution: within one minute of due time under normal beat operation;
- durable zero-loss target: once accepted, a notification must not depend on process memory.

Database indexes exist on recipient/read state, outbox status/due time, provider references, device ownership and provider event uniqueness. High-volume production use still requires load testing with realistic template counts, devices and provider latency. No production load-test evidence exists yet in this implementation, so formal throughput and latency SLOs remain unverified targets rather than certified measurements.
