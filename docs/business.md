# Generate a local business

Use a trusted checkout with the [locked Python environment](../README.md#python-dependencies).
Generation and preview run offline. Each definition describes one fictional
business in the existing operations application. Omit the options to
randomise all choices. Use a new output file outside the checkout.

```sh
python3 -B -m artexpit.generate create "$HOME/business.json" \
  --industry wholesale --size small --complexity standard
python3 -B -m artexpit.generate preview "$HOME/business.json"
```

Preview prints JSON with the company, application, internal domain,
navigation label, brand colour, counts, first three employees and a
sample order with its customer. The file stores only the definition.
Copying it recreates the baseline. It carries no activity, passwords,
keys, sessions or changes made by visitors.

## Download from the console

Sign in as an administrator in the [local console](management.md#browser-setup)
and open **Businesses**. Pick any combination of industry, company size
and complexity, then choose **Preview business**. Each field left on
**Random** is chosen for you. **Randomise all** clears all three choices
and opens a new preview.

Check the brand, staff and sample order. Choose **Download definition**
to save `business.json` privately. **Edit choices** discards the current
preview, including its seed. Download first if you want to keep a copy.
The browser cannot apply a definition. [Run it separately](#run-a-reviewed-definition)
once you have checked the file with the preview command above.

## Version 1

| Field | Meaning |
|---|---|
| `version` | Integer 1. All five fields are required on import. |
| `industry` | `freight`, `wholesale` or `manufacturing`. Changes the operation name, navigation, primary department, goods and jobs. |
| `size` | `small` (12 employees), `medium` (60) or `large` (240). |
| `complexity` | `quiet`, `standard` or `busy`. Creates one, three or six linked order sets per employee in the total workload. |
| `seed` | 16 lower-case hexadecimal digits. A fresh value is generated unless you provide `--seed`. It determines omitted choices and the brand. |

For an identical baseline use the same definition and generator revision.
Compare the full preview identity, as names can repeat. Files must be
regular UTF-8 JSON files of at most 16 KiB. Unknown fields, duplicate
keys, unsupported versions and symbolic links to files are rejected.
Treat seeds as public fictional data. Never enter personal information.

## Run a reviewed definition

Follow the [standalone instructions](../README.md#run) to prepare a
separate operator public key and private state location. Use isolated
loopback testing only. Put only the reviewed definition where the
simulator account can read it. For a **new** installation under that
account, with the public key in the indicated location, run

```sh
ARTEXPIT_BUSINESS="$HOME/business.json" \
ARTEXPIT_STATE="$HOME/loopwell-business-state" \
OPERATOR_PUBKEY="$HOME/operator-pub.pem" \
ARTEXPIT_HOST=127.0.0.1 python3 -B -m artexpit.server
```

The definition is read once at process startup. It takes precedence
over the company, application, domain, world seed, employee count and
simulation ID settings. The ID is `business-` plus the first 32 digits
of the preview identity. The database checks the full fingerprint.
Use the same file and state on restart and for the offline reset tool.
The first two new fictional visitors receive the dispatcher and auditor
roles. Submitted credentials cannot select a role or grant operator access.

For Compose, set `ARTEXPIT_BUSINESS` to the absolute host file path and
use the [business overlay](../docker-compose.business.yml) with your
existing public key and a new, unique Compose project name. The default
CLI file is private. Give container UID 65532 read access to a dedicated
copy of this non-secret file. Keep the original state volumes separate.

```sh
export ARTEXPIT_BUSINESS="$HOME/business.json"
docker compose -p loopwell-example -f docker-compose.yml \
  -f docker-compose.business.yml config
```

Confirm the read-only file mount, loopback binding, project name and
public key before replacing `config` with `up --build`. Keep the same
project name and overlays on restart. Without the overlay, Compose uses
the existing simulator settings.

Stop before switching businesses. Keep separate state directories or
volumes, signing keys and browser profiles even when using different
simulation IDs. The recorder is shared within one state directory.
For rollback preserve the stopped installation and return to the original
software with its matching state, settings and keys. See [recovery](recovery.md).
