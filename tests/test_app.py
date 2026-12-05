# coding=utf-8
# Distributed under the MIT software license, see the accompanying
# file LICENSE or http://www.opensource.org/licenses/mit-license.php.
from unittest import TestCase
from unittest.mock import Mock

from qsc_explorer.app import create_app
from qsc.generated import qsc_pb2


class TestDashboard(TestCase):
    def _stub(self):
        stub = Mock()
        info = qsc_pb2.NodeInfo(
            version='test', network_id='qsc-testnet',
            state=qsc_pb2.NodeInfo.SYNCED, block_height=12,
            finalized_height=10, num_connections=2, num_known_peers=3,
            uptime=60, base_fee=1)
        stub.GetNodeState.return_value = qsc_pb2.GetNodeStateResp(info=info)
        stats = qsc_pb2.GetStatsResp(
            block_last_reward=40000000000000000, coins_total_supply=40000000000000000,
            coins_emitted=0, block_time_mean=60, block_time_sd=1, epoch=0)
        stats.block_timeseries.add(number=10, difficulty='100', hash_power=12.5,
                                   time_movavg=60)
        stats.block_timeseries.add(number=11, difficulty='110', hash_power=13.5,
                                   time_movavg=61)
        stub.GetStats.return_value = stats
        stub.GetChainStats.return_value = qsc_pb2.GetChainStatsResp(
            state_size_mb='1.5', state_size_gb='0.0')
        stub.GetFinalityCertificate.return_value = qsc_pb2.GetFinalityCertificateResp(
            finalized_height=10)
        return stub

    def test_address_page_is_read_only_and_wallet_url_is_optional(self):
        stub = self._stub()
        stub.GetOptimizedAddressState.return_value = Mock(state=Mock(
            balance=1500000000, nonce=4, staked_balance=0, unbonding_balance=0,
            unbonding_height=0, transaction_hash_count=3))
        address = 'Q' + '11' * 64
        app = create_app(stub, refresh_seconds=0, wallet_url='https://wallet.example')
        app.testing = True
        client = app.test_client()
        page = client.get('/address?address=' + address)
        self.assertEqual(200, page.status_code)
        self.assertIn(b'1.5000 QSC', page.data)
        self.assertIn(b'live in the separate QSC wallet app', page.data)
        # Signing moved out: no create/import/transfer endpoints here.
        self.assertEqual(404, client.post('/wallet/create').status_code)
        self.assertEqual(404, client.post('/api/transfer/prepare').status_code)
        redirect = client.get('/wallet?address=' + address)
        self.assertEqual(302, redirect.status_code)
        self.assertTrue(redirect.headers['Location'].startswith('/address?address='))

    def test_address_page_has_no_wallet_link_without_configuration(self):
        stub = self._stub()
        stub.GetOptimizedAddressState.return_value = Mock(state=Mock(
            balance=1, nonce=0, staked_balance=0, unbonding_balance=0,
            unbonding_height=0, transaction_hash_count=0))
        app = create_app(stub, refresh_seconds=0)
        app.testing = True
        page = app.test_client().get('/address?address=' + 'Q' + '11' * 64)
        self.assertNotIn(b'wallet.example', page.data)


    def test_tps_uses_recent_block_transactions(self):
        stub = self._stub()
        latest = qsc_pb2.GetLatestDataResp()
        for index, count in enumerate((11, 21, 31)):
            block = latest.blockheaders.add()
            block.header.block_number = index + 1
            block.header.timestamp_seconds = 1000 + index * 10
            block.transaction_count.count[0] = count
        stub.GetLatestData.return_value = latest
        app = create_app(stub, refresh_seconds=3)
        app.testing = True
        data = app.test_client().get('/api/stats').get_json()
        self.assertEqual('3.00', data['tps'])  # 60 user txs over 20 seconds
        self.assertEqual('3.00', data['tps_last'])
        self.assertTrue(data['tps_points'])

    def test_page_and_json(self):
        app = create_app(self._stub(), refresh_seconds=3)
        app.testing = True
        client = app.test_client()
        page = client.get('/')
        self.assertEqual(200, page.status_code)
        self.assertIn(b'qsc-testnet', page.data)
        self.assertIn(b'12', page.data)
        api = client.get('/api/stats')
        self.assertEqual(200, api.status_code)
        self.assertEqual(12, api.get_json()['height'])
        self.assertTrue(api.get_json()['hash_points'])

    def _chain_stub(self):
        """A stub that also serves one block and one transaction."""
        stub = self._stub()
        recipient = b'\x11' * 32
        block = qsc_pb2.Block()
        block.header.block_number = 12
        block.header.hash_header = b'\x22' * 32
        block.header.hash_header_prev = b'\x33' * 32
        block.header.timestamp_seconds = 1_700_000_000
        block.header.reward_block = 4 * 10 ** 16
        block.header.reward_fee = 1000
        block.header.base_fee = 1
        block.header.merkle_root = b'\x44' * 32
        block.header.state_root = b'\x55' * 32
        transfer = block.transactions.add()
        transfer.transaction_hash = b'\x66' * 32
        transfer.master_addr = b'\x11' * 32
        transfer.fee = 10
        transfer.nonce = 3
        transfer.transfer.addrs_to.append(recipient)
        transfer.transfer.amounts.append(2 * 10 ** 9)
        stub.GetBlockByNumber.return_value = qsc_pb2.GetBlockByNumberResp(block=block)
        found = qsc_pb2.GetTransactionResp(
            tx=transfer, confirmations=2, block_number=12,
            block_header_hash=block.header.hash_header)

        def get_transaction(request, *args, **kwargs):
            if bytes(request.tx_hash) == b'\x66' * 32:
                return found
            return qsc_pb2.GetTransactionResp()

        stub.GetTransaction.side_effect = get_transaction
        latest = qsc_pb2.GetLatestDataResp()
        listed = latest.blockheaders.add()
        listed.header.CopyFrom(block.header)
        listed.transaction_count.count[0] = len(block.transactions)
        stub.GetLatestData.return_value = latest
        return stub

    def test_block_page_lists_transactions(self):
        app = create_app(self._chain_stub(), refresh_seconds=3)
        app.testing = True
        client = app.test_client()
        page = client.get('/block/12')
        self.assertEqual(200, page.status_code)
        self.assertIn(b'Block #12', page.data)
        self.assertIn(b'/tx/' + b'66' * 32, page.data)
        self.assertIn(b'2.0000 QSC', page.data)  # the transfer amount
        blocks = client.get('/blocks')
        self.assertIn(b'href="/block/12"', blocks.data)

    def test_transaction_page_shows_status(self):
        app = create_app(self._chain_stub(), refresh_seconds=3)
        app.testing = True
        client = app.test_client()
        page = client.get('/tx/' + '66' * 32)
        self.assertEqual(200, page.status_code)
        self.assertIn(b'confirmed', page.data)
        self.assertIn(b'href="/block/12"', page.data)
        missing = client.get('/tx/' + '99' * 32)
        self.assertEqual(200, missing.status_code)
        self.assertIn(b'not known to this node', missing.data)

    def test_search_resolves_heights_hashes_and_addresses(self):
        app = create_app(self._chain_stub(), refresh_seconds=3)
        app.testing = True
        client = app.test_client()
        self.assertEqual('/block/12', client.get('/search?q=12').headers['Location'])
        self.assertTrue(client.get('/search?q=' + '66' * 32).headers['Location'].startswith('/tx/'))
        address = 'Q' + '11' * 32
        self.assertEqual('/address?address=' + address,
                         client.get('/search?q=' + address).headers['Location'])
        miss = client.get('/search?q=not-a-hash')
        self.assertEqual(200, miss.status_code)
        self.assertIn(b'Nothing on this node matches', miss.data)
