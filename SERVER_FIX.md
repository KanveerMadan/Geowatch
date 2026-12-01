# Server queue repair

## Cause

The public deployment already ran one analysis at a time. The blockage came
from running the analysis inside a Python thread. A thread cannot stop an
Earth Engine request that blocks below Python. Several stages permit long
wall-clock waits, including the former 50-minute hydrology limit, so a stalled
request could occupy the only Render worker while every later visitor saw an
unbounded waiting message. Restarting Render discards in-memory jobs and its
worker threads, so it cannot leave a durable phantom slot, although old job
links become unavailable after a restart.

The live health check on 1 December 2026 reported a healthy service-account
configuration. The local research project name is `vaulta-499707`. Render's
environment is intentionally not readable from the application, so the live
project name cannot be proven through the HTTP API.

## Repair

Production analyses now run in a child process. The parent ends that process
on cancel, after five minutes without a stage heartbeat, or after fifteen
minutes total. Each long stage emits a heartbeat every fifteen seconds. One
worker and five waiting jobs are retained for Render's 512 MB free instance.
The last verified 4 km² production run peaked at 263.3 MiB, so one worker
leaves operational headroom.

Quota and rate-limit failures stop the job immediately. New submissions are
held for five minutes with the same plain-language message. Cached results
still bypass the queue. The API supports DELETE for a queued or running job.
The explorer shows queue position, estimated upper-bound wait, a cancel action
and a retryable terminal message. It calls `/health` while the map opens so a
sleeping Render service starts waking early.

## Separate live Earth Engine project

If Render uses the research project above, create a separate Google Cloud
project, enable Earth Engine API, register it for noncommercial Earth Engine
use, create a service account, grant it Earth Engine Resource Viewer and
Service Usage Consumer, then add its JSON as Render secret file `ee-key.json`.
Set Render's `GEE_PROJECT_ID` to the new project and redeploy.

## Summary

Jobs no longer hold the web queue indefinitely. The site reports a real queue
state, can cancel work, and fails fast while the satellite provider is busy.

## Production verification

The deployed API at commit `40731eb` reported one worker and a five-job queue.
Two small Delhi analyses were submitted together. The second reported queued
position 1. Cancelling the first while it was running changed it to
`cancelled`, and the second entered `running` in 0.61 seconds. The second was
then cancelled too, leaving no live analysis running.
