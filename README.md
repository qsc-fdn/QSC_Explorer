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
| `/richlist` | Largest holders by balance, stake and unbonding, built in the background |
| `/peers` | Live peers, plus the node inventory and the local push feed |
| `/staking` | Finality health, local validator state, stake/unstake/withdraw |
| `/address` | Read-only address lookup: balance, nonce, stake, transaction count |

Block heights and transaction hashes link to their pages, and the search box
(`/search?q=`) resolves a block height, a transaction hash, a block hash (to its
height) or a Q address. A value of up to 10 digits is read as a height, because a
64-character hex hash can be all digits.

Creating, importing and spending from a wallet is a separate app, `QSC_wallet`
(a sibling checkout); keys never leave its browser. `--wallet-url` (or
`QSC_WALLET_URL`) links an address page to it, and `/wallet?address=…` redirects
to `/address` so old links keep working.

`/api/stats` returns the status page's data as JSON; `/api/nodes/status` accepts
the peer-status pushes sent by the local nodes.

## Layout

```
src/qsc_explorer/app.py     Flask app, pages, JSON API, CLI (python -m qsc_explorer)
src/qsc_explorer/i18n.py    Chinese localisation applied at the response boundary
tests/test_app.py           page/JSON/address/detail-page/search tests, mocked gRPC stub
deploy/nodes.local.yml      local inventory (explorer run on the Mac)
deploy/nodes.example.yml    inventory format for a local run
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
qsc-explorer --rpc-host 127.0.0.1 --rpc-port 19009 \
  --nodes deploy/nodes.local.yml --config ~/.qsc-mainnet-validators/node-a/config.yml \
  --bind 127.0.0.1 --port 8080
# or
python -m qsc_explorer --rpc-host 127.0.0.1 --rpc-port 19009 \
  --nodes deploy/nodes.local.yml --config ~/.qsc-mainnet-validators/node-a/config.yml \
  --bind 127.0.0.1 --port 8080
```

`19009` is the local validator's API. `deploy/nodes.local.yml` lists the three
validators and marks `validator-a` as the node this instance queries; the cloud
entries have no `api` on purpose (their gRPC is loopback-only inside the node
container), so their height comes from the local node's peer stats.

`--nodes` takes the inventory to label the Peers page; `--config` takes the
node's `config.yml` to show the consensus mode; `--wallet-url` points the address
page at the wallet app. `?lang=zh` (or the `qsc-lang` cookie, or
`Accept-Language`) switches the UI to Chinese.

## Tests

```sh
python -m pytest -q
```

## Deploy

Deployment lives in the `QSC_deploy` project, next to the node deployer:
`docs/explorer-deployment.md` there covers the Oracle (`validator-f`) and GCP
targets, the container shape, the cron netns watchdog, the firewall and the
verification curls. Its `tools/deploy_explorer.sh` deploys this tree's
`src/qsc_explorer` (sibling checkout, or `QSC_EXPLORER_DIR`), keeps the cloud
inventory in `QSC_deploy/deploy/nodes.yml`, and is also reachable as
`./qscdeploy explorer`.
