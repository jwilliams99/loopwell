# Upgrade and recovery checklist

Use this checklist for a local, isolated installation. The [image review](image-review.md)
still blocks distribution. Run commands from the checkout that matches
the image. Use synthetic sign-ins throughout the rehearsal.

If management is enabled, stop its API and follow the [operator
checkpoint and restore procedure](management.md#restore-operator-access).
Do not use a historical operator database as current access evidence.

## Before changing anything

1. Record the current commit, image ID, Compose project and volume name.
   Save the effective configuration securely. Record the simulation ID,
   generator version, world seed, domain, company, size, page and segment
   limits. Keep an independent trusted copy of the server public key and
   the last verified sequence and record hash.
2. Stop incoming traffic. Run `docker compose stop artexpit` and confirm
   that no process has the volume open. Stop a standalone process with
   SIGTERM and wait for exit. Keep the old image available.
3. Back up the **entire stopped state** to protected storage. Include
   hidden files, all SQLite databases and sidecars, both server keys,
   numbered segments, active log and any `records.stopped` marker.
   Preserve permissions. Compare the file list and checksums after copying.
   Keep the original untouched. Never put an operator private key in a
   state backup, image, container or source checkout.
4. Upgrade the offline reader first using the [runtime lock](../README.md#python-dependencies).
   Assemble copies of every previously archived segment and the current
   files together on that host. Reject conflicting filenames. Run
   [offline verification](#verify-a-copy) before testing an upgrade.

## Verify a copy

Run on the offline host with paths to the assembled copy, independently
trusted public key and offline operator key. Send decrypted output to a
protected destination. For a verification-only pass use the following.

```sh
python3 -B tools/verify.py "$COPY/records.jsonl" \
  --server-pub "$TRUSTED_SERVER_PUBLIC" \
  --operator-key "$OPERATOR_PRIVATE" --out /dev/null
```

Require exit status zero, zero failures and `chain: ok`. Check the first
sequence, last sequence, final hash and record count against the independent
checkpoint. Signatures alone cannot detect a missing tail. Investigate
missing segments, duplicate numbers, partial lines, signature errors and
a missing active log. A new installation has no events until first use.
A retained suffix may pass server startup even if the offline history is
incomplete. After successful verification, read checkpoint values from
the same unchanged copy. The verifier reports counts and chain status.
This command prints only the first and last sequence and the final hash.

```sh
python3 -B - "$COPY/records.jsonl" <<'PYTHON'
import json
import sys
from pathlib import Path
from artexpit import crypto, stats

first = last = None
for path in stats.record_files(Path(sys.argv[1])):
    with path.open() as stream:
        for line in stream:
            if line.strip():
                last = json.loads(line)
                if first is None:
                    first = last
if last is None:
    raise SystemExit("No checkpoint available")
print(first.get("seq", "unchained"), last.get("seq", "unchained"),
      crypto.chain_hash(last))
PYTHON
```

For older unchained records, compare the verified count and final hash.
Keep checkpoint values outside the volume after each verified backup.

## Rehearse on a separate writable copy

- For a fresh install use an empty named volume. For an upgrade, restore
  into a **different** named volume. Mount the backup read-only for the
  copy operation. Inspect the destination for unexpected links or devices.
  Older volumes may belong to root. With the service stopped, give only
  the restored volume and its files to UID and GID 65532. Have the
  directory owner set mode 0700 and keep `server-key.pem` at 0600. A standalone
  installation uses its own service account. Never run the service as root
  to get around a permission error.
- Confirm both signing keys match and compare the public key with the
  independent trusted copy. Restore lost keys from backup. A matching
  replacement pair cannot establish the original identity.
- Start the candidate on an isolated network with the same world settings
  and operator public key. Keep the application filesystem read-only.
  Confirm the expected database opens and the original signing key stays
  unchanged. Check that a dispatcher can read an existing export and an
  auditor cannot. Sign in again after restart. Sessions are temporary.
- Verify new test records offline against the previous chain. Check that
  login values are absent from decrypted events, SQLite files, application
  logs and exports. Check a second restart and the expected next sequence.
  Keep rehearsal records separate from the live chain.
- For cutover, restore another clean copy of the stopped backup. Repeat
  the identity and state checks before allowing traffic. Keep one writer
  per state directory. Do not promote a copy containing rehearsal events.

## If storage fills up

The [default limits](../README.md#limits-and-recovery) allow eight 16 MiB
segments including the active file. Reserve extra space for SQLite,
journals, keys, filesystem overhead and recovery copies. Monitor both free
space and the number of closed segments. Loopwell never removes them.

1. Stop traffic and the service on a recording failure. A response may
   already have reached a client. Further requests get 503 while the
   recorder is suspended. A full filesystem can prevent even the fault
   marker from being created.
2. Preserve the entire failed state. Inspect a copy for a partial last
   line. Never truncate or edit a signed segment. Verify the assembled
   history offline and reconcile any gap before accepting writes.
3. Restore capacity. For manual archival, copy complete numbered segments
   off-host, verify checksums and the full chain, then move only verified
   old closed segments out of the working copy. Retain the latest intact
   record and active log. If rotation left no active records, keep the
   newest closed segment. Never discard the only copy.
4. After resolving the fault, move `records.stopped`, if present, into
   the protected incident archive. Restart in isolation. Verify the first
   new sequence and previous hash before resuming traffic.

## Roll back

Stop writes and preserve the failed copy. Before cutover, start the prior
image with its own configuration and another restore of its matching
backup. Never run a v1-only writer against a v2 chain. Never downgrade
the only database or remove a volume to fix startup.

If the candidate accepted traffic, first preserve and reconcile all later
records and database changes offline. Keep traffic stopped until the
operator can account for changes and resume a single continuous history.
Verify identity, roles, saved exports and sequence continuity again.
