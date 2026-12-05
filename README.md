# QSC explorer

Read-only web explorer for a QSC node. It speaks only to the node's public gRPC
API (`qsc.PublicAPI`, loopback `127.0.0.1:19009` by default), renders the chain as
HTML with a Flask/waitress app, and serves a small JSON API for the local node
publisher.

It was extracted from the `QSC_node` repository, which no longer ships a
dashboard. It lives at <https://github.com/qsc-fdn/QSC_Explorer>.

## Pages

| Route | Shows |
| --- | --- |
| `/` | Node state, height/finality, TPS and block-time charts |
| `/blocks` | Recent block headers, newest first |
| `/block/<height>` | One block: header fields, proposer, reward, its transactions |
| `/transactions` | Recent confirmed transactions |
| `/tx/<hash>` | One transaction: status, block, addresses, amount, fee, size |
| `/unconfirmed` | Transactions still waiting in the mempool |
| `/richlist` | Largest balance holders, built in the background |
| `/peers` | Live peers, plus the node inventory and the local push feed |
| `/staking` | Finality health, local validator state, stake/unstake/withdraw |
| `/address` | Read-only address lookup: balance, nonce, stake, transaction count |

Block heights and transaction hashes link to their pages, and the search box
(`/search?q=`) resolves a block height, a transaction hash, a block hash (to its
height) or a Q address. A value of up to 10 digits is read as a height, because a
64-character hex hash can be all digits.

Creating, importing and spending from a wallet is a separate app,
[`QSC_wallet`](https://github.com/qsc-fdn/QSC_wallet); keys never leave its
browser. `--wallet-url` (or `QSC_WALLET_URL`) links an address page to it, and
`/wallet?address=…` redirects to `/address` so old links keep working.

`/api/stats` returns the status page's data as JSON; `/api/nodes/status` accepts
the peer-status pushes described under *Deploy*.

## Layout

```
src/qsc_explorer/app.py     Flask app, pages, JSON API, CLI (python -m qsc_explorer)
src/qsc_explorer/i18n.py    Chinese localisation applied at the response boundary
tests/test_app.py           page/JSON/address/detail-page/search tests, mocked gRPC stub
deploy/nodes.yml            cloud inventory (the Peers page of the Oracle explorer)
deploy/nodes.local.yml      local inventory (explorer run on the Mac)
tools/deploy_explorer.sh    sync + restart the Oracle container
tools/qsc_explorer_reconcile.sh  cron watchdog: reattach after a node netns change
```

## Dependency on the node package

The explorer reads chain state through the node's generated gRPC stubs and uses
its crypto and transaction classes for the wallet pages, so `qsc` must be
importable. The node package is not published to a package index; install it from
a checkout:

```sh
python -m venv .venv && . .venv/bin/activate
pip install -e ../QSC_node -e '.[test]'
```

## Run locally

```sh
qsc-explorer --rpc-host 127.0.0.1 --rpc-port 19109 \
  --nodes deploy/nodes.local.yml --port 8080
# or
python -m qsc_explorer --rpc-host 127.0.0.1 --rpc-port 19109 \
  --nodes deploy/nodes.local.yml --port 8080
```

`--nodes` takes the inventory to label the Peers page; `--config` takes the
node's `config.yml` to show the consensus mode; `--wallet-url` points the address
page at the wallet app. `?lang=zh` (or the `qsc-lang` cookie, or
`Accept-Language`) switches the UI to Chinese.

## Tests

```sh
python -m pytest -q
```

## Deploy to the Oracle host (validator-f)

```sh
tools/deploy_explorer.sh              # sync source, recreate the container, verify
tools/deploy_explorer.sh --no-restart # sync only
tools/deploy_explorer.sh --status
```

The container shares the node's network namespace (`--network container:qsc-node`,
because the node's gRPC only listens on loopback inside it) and reuses the node's
published 8080 port. It runs the same image as the running node, with this
project's source bind-mounted read-only at `/opt/qsc-explorer/src`, so a code
change needs no image build. `QSC_ORACLE_HOST`, `QSC_ORACLE_USER`,
`QSC_ORACLE_KEY` and `QSC_NODES_FILE` override the defaults, and
`QSC_NODES_PUSH_TOKEN` is passed into the container for `/api/nodes/status`.
