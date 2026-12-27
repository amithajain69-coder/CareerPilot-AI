#!/usr/bin/env bash
set -euo pipefail

: "${AWS_REGION:?Set AWS_REGION in the GitHub environment}"
: "${AWS_INSTANCE_ID:?Set AWS_INSTANCE_ID in the GitHub environment}"
: "${BACKEND_IMAGE:?Set BACKEND_IMAGE from the publish job}"
: "${FRONTEND_IMAGE:?Set FRONTEND_IMAGE from the publish job}"

REMOTE_COMMAND="$(
  python -c 'import shlex,sys; command="for attempt in $(seq 1 120); do if [ -x /usr/local/sbin/careerpilot-deploy ]; then exec /usr/local/sbin/careerpilot-deploy " + " ".join(shlex.quote(value) for value in sys.argv[1:]) + "; fi; sleep 5; done; echo \"Deploy utility was not installed before timeout.\" >&2; exit 1"; print("sudo bash -c " + shlex.quote(command))' \
    "$BACKEND_IMAGE" "$FRONTEND_IMAGE"
)"
PARAMETERS="$(
  python -c 'import json,sys; print(json.dumps({"commands":[sys.argv[1]]}))' \
    "$REMOTE_COMMAND"
)"
COMMAND_ID="$(
  aws ssm send-command \
    --instance-ids "$AWS_INSTANCE_ID" \
    --document-name AWS-RunShellScript \
    --parameters "$PARAMETERS" \
    --query Command.CommandId \
    --output text
)"

for attempt in $(seq 1 120); do
  STATUS="$(
    aws ssm get-command-invocation \
      --command-id "$COMMAND_ID" \
      --instance-id "$AWS_INSTANCE_ID" \
      --query Status \
      --output text 2>/dev/null || printf 'Pending'
  )"
  case "$STATUS" in
    Success)
      aws ssm get-command-invocation \
        --command-id "$COMMAND_ID" \
        --instance-id "$AWS_INSTANCE_ID" \
        --query StandardOutputContent \
        --output text
      exit 0
      ;;
    Failed|Cancelled|TimedOut|Cancelling)
      aws ssm get-command-invocation \
        --command-id "$COMMAND_ID" \
        --instance-id "$AWS_INSTANCE_ID" \
        --query StandardErrorContent \
        --output text
      exit 1
      ;;
    *)
      sleep 5
      ;;
  esac
done

printf 'SSM deployment command %s did not complete before the timeout.\n' "$COMMAND_ID" >&2
exit 1
