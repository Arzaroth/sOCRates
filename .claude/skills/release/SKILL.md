---
name: release
description: Prepare a separately authorized sOCRates version or private rollout.
---

Read [the deployment procedure](../../../README.md#updating). On a topic branch, bump the version in package.blood and update the changelog. End the release commit with `Decision: DEC-20261228-c420f8`. Run the full gate and deliver through a ready GitHub PR. Do not tag, publish or change the host unless explicitly requested. Verify the exact merged tree and retain the prior build for rollback. Never roll back the attempt ledger.
