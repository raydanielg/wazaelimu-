# Reviewer Operations

Manual assignment is implemented. Administrators assign active users who hold review permission and are not the submitting creator. Reviewers can accept, release or start assigned cases. Assignment events are written to history.

The active queue excludes completed approved/rejected/closed cases and orders urgent/high before normal/low using a deterministic priority rank. Filtering by status is supported. Pagination uses the shared API paginator.

Not yet implemented: automatic workload balancing, reviewer absence scheduling, specialist assignment policy, secondary-review enforcement and organizational queue partitioning beyond the existing Module 03 scope primitives.
