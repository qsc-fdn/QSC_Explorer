# coding=utf-8
# Distributed under the MIT software license, see the accompanying
# file LICENSE or http://www.opensource.org/licenses/mit-license.php.
"""Chinese localisation for the read-only explorer.

The dashboard is built from plain HTML strings, so the UI text is translated
once, at the response boundary: every HTML text node, a few user-visible
attributes (placeholder, aria-label, title) and every JavaScript string literal
is looked up in a table. Text that is not in the table stays English, which
keeps a missing entry visible instead of breaking a page.

Sentences that carry live values ("5 connected / 12 known") are matched by the
pattern list below and rebuilt with the value kept verbatim.
"""
import re

LANGUAGES = ('en', 'zh')
LANGUAGE_HTML = {'en': 'en', 'zh': 'zh-CN'}

MESSAGES = {'zh': {
    # Layout, navigation and footer.
    'Status': '状态', 'Blocks': '区块', 'Transactions': '交易',
    'Unconfirmed': '未确认', 'Rich list': '富豪榜', 'Peers': '节点',
    'Staking': '质押', 'Wallet': '钱包', 'Explorer': '浏览器',
    'Network': '网络', 'PoS network': 'PoS 网络',
    'Read-only · Quantum Safe Coin': '只读 · 量子安全币',
    'Search Q address': '搜索 Q 地址', 'Search address': '搜索地址',
    'Search block, tx or address': '搜索区块、交易或地址',
    'Search block, transaction or address': '搜索区块、交易或地址',
    # Block and transaction detail pages and search.
    'Block': '区块', 'Transaction': '交易', 'Transactions': '交易',
    'Amount': '数量', 'To': '接收方', 'Confirmations': '确认数',
    'confirmed': '已确认', 'All blocks': '全部区块',
    'Parent block': '父区块', 'Proposer': '出块节点',
    'Merkle root': '默克尔根', 'State root': '状态根',
    'Fees rewarded': '手续费奖励', 'Transactions in this block': '本区块内的交易',
    'This block holds no transactions.': '本区块没有交易。',
    'Search': '搜索',
    'Enter a block height, block hash, transaction hash or Q address.':
        '请输入区块高度、区块哈希、交易哈希或 Q 地址。',
    'Toggle theme': '切换主题', 'Switch language': '切换语言',
    'Manual refresh': '手动刷新',
    'QSC Explorer · read-only dashboard': 'QSC 浏览器 · 只读面板',
    # Status page.
    'Height': '高度', 'Finalized': '已最终确认', 'Finality lag': '最终确认延迟',
    'Block time': '出块时间', 'TPS': '每秒交易数', 'TPS (last block)': '每秒交易数（最新区块）',
    'Block reward': '区块奖励', 'Base fee': '基础手续费', 'State size': '状态大小',
    'Total supply': '总供应量', 'Emitted': '已发行', 'Epoch': '纪元',
    'Consensus': '共识', 'Last block': '最新区块', 'Uptime': '运行时间',
    'mainchain tip': '主链顶端', 'signed / quorum': '签名 / 法定数',
    'current target': '当前目标', 'estimated': '估算', 'last block': '最新区块',
    'shor / byte': 'shor / 字节', 'LevelDB': 'LevelDB', 'cap': '上限',
    'rewards + genesis': '奖励 + 创世',
    'user tx/s, last 30 blocks': '用户交易/秒，最近 30 个区块',
    'user tx/s': '用户交易/秒',
    'active block-production mode': '当前出块模式',
    'No block timeseries yet.': '暂无区块时间序列数据。',
    'Metric': '指标', 'Value': '数值', 'Field': '字段',
    'Block time mean': '平均出块时间', 'Block time deviation': '出块时间偏差',
    'Last block hash': '最新区块哈希',
    'n/a (PoS)': '不适用（PoS）',
    # Blocks, transactions and peers.
    'No data': '暂无数据', 'Hash': '哈希', 'Timestamp': '时间戳', 'Txs': '交易数',
    'Type': '类型', 'From': '发送方', 'Fee': '手续费', 'Size': '大小',
    'Unconfirmed transactions': '未确认交易',
    'Node': '节点', 'Role': '角色', 'IP': 'IP', 'P2P': 'P2P', 'Status': '状态',
    'Version': '版本', 'Peer': '对等节点', 'Nodes': '节点一览',
    'connected': '已连接', 'known only': '仅已知', 'this node': '本节点',
    'local feed': '本地推送', 'unreachable': '不可达', 'not visible': '不可见',
    'pending': '待确认',
    'Rank': '排名', 'Address': '地址', 'Balance': '余额',
    'Building the rich list. This page will refresh automatically in a few seconds.':
        '正在构建富豪榜，页面将在几秒后自动刷新。',
    # Staking page and its validator form.
    'Validator': '验证节点', 'Staked': '已质押', 'Min stake': '最低质押',
    'Unbonding': '解锁中', 'Ready at': '可提取高度', 'Pending reward': '待结算奖励',
    'Active validators': '活跃验证节点', 'Votes needed': '所需票数',
    'Bonded stake': '已质押总量', 'Stake needed to finalize': '最终确认所需质押量',
    'Minimum stake per validator': '每个验证节点最低质押',
    'On this machine': '本机上的节点', 'Without this machine': '缺少本机时',
    'Offline validators': '离线验证节点', 'none': '无',
    'Finality health': '最终确认健康状况', 'Local nodes': '本地节点',
    'Bonded vs minimum': '质押量与最低要求',
    'The validator set and quorum come from the on-chain registry, so they follow validators joining or leaving. Once the live-set rule is active, a validator that produces no block for the whole liveness window is left out of the quorum denominator, so the running validators can keep finalizing while it is down.':
        '验证节点集合与法定票数来自链上注册表，会随验证节点加入或退出而变化。'
        '活跃集合规则生效后，在整个存活窗口内未出块的验证节点不计入法定票数的分母，'
        '因此其余在线的验证节点仍可继续完成最终确认。',
    'Staking state of the nodes on this machine. Remote validators are listed on the Peers page only.':
        '本机上各节点的质押状态。远程验证节点仅在“节点”页面列出。',
    'Only addresses at or above the minimum stake are counted for finality.':
        '只有质押量达到最低要求的地址才计入最终确认。',
    'Stake, unstake or withdraw': '质押、解除质押或提取',
    'Local node': '本地节点', 'Action': '操作',
    'Stake (bond QSC)': '质押（锁定 QSC）',
    'Unstake (start unbonding)': '解除质押（开始解锁）',
    'Withdraw (after unbonding)': '提取（解锁完成后）',
    'Validator key (pos-*.json)': '验证节点密钥（pos-*.json）',
    'Read in your browser and used to sign here; it is never uploaded.':
        '密钥在浏览器内读取并用于本地签名，绝不会上传。',
    'Amount (QSC)': '数量（QSC）', 'Fee (QSC)': '手续费（QSC）',
    'Optional': '可选', 'Sign & send': '签名并发送',
    'No node listed in the inventory is running on this machine (a loopback API port that answers). Start the nodes here, or run the explorer next to them, to manage staking.':
        '清单中的节点没有任何一个运行在本机上（无响应的回环 API 端口）。'
        '请在本机启动节点，或在节点旁运行浏览器，才能管理质押。',
    # Wallet page.
    'Look up an address': '查询地址', 'Look up': '查询', 'Create': '创建',
    'Import': '导入', 'Transfer': '转账',
    'Check balance, stake and transaction activity.': '查看余额、质押与交易记录。',
    'Q address or hex': 'Q 地址或十六进制', 'Nonce': '随机数',
    'Unbonding height': '解锁高度', 'Transaction count': '交易数',
    'Create wallet': '创建钱包',
    'Generates a wallet and downloads it. It is not stored on the server.':
        '生成钱包并直接下载，服务器不会保存。',
    'Signature scheme': '签名方案', 'Passphrase (optional)': '口令（可选）',
    'Encrypt the wallet file': '加密钱包文件',
    'Create & download': '创建并下载',
    'Back up the downloaded file and passphrase.': '请备份下载的文件和口令。',
    'Wallet creation is disabled. Restart qsc-dashboard with <code>--allow-wallet-create</code> to enable it.':
        '钱包创建已禁用。使用 <code>--allow-wallet-create</code> 重启 qsc-dashboard 即可启用。',
    'Wallet creation is disabled.': '钱包创建已禁用。',
    'Invalid CSRF token.': 'CSRF 令牌无效。',
    'Unsupported signature scheme.': '不支持的签名方案。',
    'Import wallet': '导入钱包',
    'Parsed in your browser; keys are never uploaded or stored.':
        '在浏览器内解析，密钥不会上传或存储。',
    'Choose a wallet.json file': '选择 wallet.json 文件',
    'Wallet passphrase (encrypted files only)': '钱包口令（仅加密文件）',
    'Leave blank for unencrypted wallets': '未加密钱包请留空',
    'or import a private key': '或导入私钥',
    'Secret key (hex)': '私钥（十六进制）',
    'Paste the hex secret key (hexseed)': '粘贴十六进制私钥（hexseed）',
    'Import private key': '导入私钥',
    'Sign & send from an imported ML-DSA or SLH-DSA wallet. Signing happens in your browser.':
        '从导入的 ML-DSA 或 SLH-DSA 钱包签名发送，签名在浏览器内完成。',
    'From address': '发送地址', 'Recipient': '收款地址',
    'Wallet passphrase (encrypted)': '钱包口令（加密钱包）',
    'Only for encrypted wallets': '仅加密钱包需要',
    # Wallet JavaScript: imported-address table, export and unlock.
    'Unlock': '解锁', 'unsupported scheme': '不支持的方案', 'view only': '仅查看',
    'Loading...': '加载中…', 'Export wallet': '导出钱包',
    'Saves wallet.json on this computer; nothing is sent to the server.':
        '将 wallet.json 保存到本机，不会发送到服务器。',
    'Imported addresses': '已导入地址', 'Scheme': '方案', 'error': '错误',
    ' (locked)': '（已锁定）', ' (unsupported)': '（不支持）',
    '(no imported address with key material)': '（没有带密钥材料的导入地址）',
    'Unlock every address before exporting.': '导出前请先解锁所有地址。',
    'Exported ': '已导出 ', ' address': ' 个地址', 'es': '',
    ' (encrypted; the passphrase is needed to re-import).': '（已加密，重新导入时需要口令）。',
    'Enter the wallet passphrase above, then click Unlock.': '请在上方输入钱包口令，再点击“解锁”。',
    'unlock helper not loaded': '解锁组件未加载',
    'wrong passphrase or corrupted wallet': '口令错误或钱包已损坏',
    'Could not unlock: ': '无法解锁：',
    'No addresses found in this wallet file.': '该钱包文件中没有地址。',
    'Could not parse this wallet file: ': '无法解析该钱包文件：',
    # Transfer and staking JavaScript.
    'Import a wallet first.': '请先导入钱包。',
    'Unsupported signature scheme: ': '不支持的签名方案：',
    'Enter the wallet passphrase to sign with this encrypted address.':
        '请输入钱包口令，以使用该加密地址签名。',
    'Unlock helper not loaded; refresh the page.': '解锁组件未加载，请刷新页面。',
    'Wrong wallet passphrase or corrupted key.': '钱包口令错误或密钥已损坏。',
    'Wallet entry is missing key material.': '钱包条目缺少密钥材料。',
    'Enter an amount greater than 0.': '请输入大于 0 的数量。',
    'Fee must be >= 0.': '手续费必须大于等于 0。',
    'prepare failed (': '构建交易失败（', 'submit failed (': '提交失败（',
    'SLH-DSA signer not loaded; refresh the page.': 'SLH-DSA 签名组件未加载，请刷新页面。',
    'Signer not loaded; refresh the page.': '签名组件未加载，请刷新页面。',
    'Submitted: ': '已提交：', 'Transfer failed: ': '转账失败：',
    'Staking failed: ': '质押操作失败：',
    'After this unstake the validator falls below the minimum stake: ':
        '解除质押后该验证节点将低于最低质押：',
    ' active validator': ' 个活跃验证节点', 's': '',
    ' vote': ' 票', ' needed, ': ' 票，',
    ' on this machine, ': ' 票在本机，', ' remote. ': ' 票在远程。',
    'Quorum would still be reachable without this machine.': '即使缺少本机也能达到法定票数。',
    'Quorum would depend on this machine staying online.': '法定票数将依赖本机保持在线。',
    'not a validator key file (expected public_key and secret_key)':
        '不是验证节点密钥文件（应包含 public_key 与 secret_key）',
    'address derivation failed (': '地址推导失败（',
    'Loaded key ': '已加载密钥 ', 'Key load failed: ': '密钥加载失败：',
    'Choose the validator key file (pos-*.json) first.': '请先选择验证节点密钥文件（pos-*.json）。',
    'It confirms in the next block.': '将在下一个区块确认。',
    'Invalid hex private key.': '私钥的十六进制格式无效。',
    'Unrecognized private-key length (': '无法识别的私钥长度（',
    ' bytes).': ' 字节）。',
    'Importer not ready; refresh the page.': '导入组件未就绪，请刷新页面。',
    'Private key imported. Balance is below; use the Transfer tab for ML-DSA keys.':
        '私钥已导入，余额见下方；ML-DSA 密钥请使用“转账”标签页。',
    'Import failed: ': '导入失败：',
}}

PATTERNS = {'zh': [
    (re.compile(r'^(.+) · QSC Explorer$'), r'\1 · QSC 浏览器'),
    (re.compile(r'^Block #(\d+)$'), r'区块 #\1'),
    (re.compile(r'^#(\d+)$'), r'#\1'),
    (re.compile(r'^(\d+) bytes$'), r'\1 字节'),
    (re.compile(r'^Nothing on this node matches (.+)\.$'), r'本节点上没有与 \1 匹配的内容。'),
    (re.compile(r'^Signed (\S+) transaction, included in a block$'),
     r'已签名的 \1 交易，已包含在区块中'),
    (re.compile(r'^Signed (\S+) transaction, waiting in the mempool$'),
     r'已签名的 \1 交易，正在等待进入区块'),
    (re.compile(r'^(\d+) known$'), r'\1 个已知'),
    (re.compile(r'^(\d+) connected / (\d+) known$'), r'\1 已连接 / \2 个已知'),
    (re.compile(r'^(\d+) blocks$'), r'\1 个区块'),
    (re.compile(r'^(\d+)s avg$'), r'平均 \1 秒'),
    (re.compile(r'^(\d+)s$'), r'\1 秒'),
    (re.compile(r'^Auto-refresh (\d+)s$'), r'自动刷新 \1 秒'),
    (re.compile(r'^network uptime (\d+)s$'), r'网络运行时间 \1 秒'),
    (re.compile(r'^(.+) · updated (.+)$'), r'\1 · 更新于 \2'),
    (re.compile(r'^updated (.+)$'), r'更新于 \1'),
    (re.compile(r'^RPC unavailable: (.+)$'), r'RPC 不可用：\1'),
    (re.compile(r'^Finality data unavailable: (.+)$'), r'最终确认数据不可用：\1'),
    (re.compile(r'^Wallet creation failed: (.+)$'), r'钱包创建失败：\1'),
    (re.compile(r'^(\d+) bonded of (\d+) registered$'), r'已质押 \1 / 注册 \2'),
    (re.compile(r'^(\d+) of (\d+)$'), r'\1 / \2'),
    (re.compile(r'^(\d+) \((.+)\)$'), r'\1（\2）'),
    (re.compile(r'^(.+) \(NAT\)$'), r'\1（NAT）'),
    (re.compile(r'^stop counting after (\d+) blocks without a block of their own$'),
     r'连续 \1 个区块未出块后不再计入'),
    (re.compile(r'^quorum is still reachable \((\d+) remote of (\d+) needed\)$'),
     r'仍可达到法定票数（远程 \1 票，需 \2 票）'),
    (re.compile(r'^quorum needs this machine: (\d+) local of (\d+) votes, (\d+) remote$'),
     r'法定票数需要本机：本机 \1 / 共 \2 票，远程 \3 票'),
    (re.compile(r'^Minimum stake (.+); an unstaked amount stays unbonding for (\d+) blocks '
                r'before it can be withdrawn\.$'),
     r'最低质押 \1；解除质押的金额需解锁 \2 个区块后才能提取。'),
]}

TEXT_NODE = re.compile(r'>([^<>]+)<')
ATTRIBUTE = re.compile(r'(?<=\s)(placeholder|aria-label|title|alt)="([^"]*)"')
SCRIPT_BLOCK = re.compile(r'(<script\b[^>]*>)(.*?)(</script>)', re.S)
STYLE_BLOCK = re.compile(r'(<style\b[^>]*>)(.*?)(</style>)', re.S)
SINGLE_QUOTED = re.compile(r"'((?:[^'\\\n]|\\.)*)'")
DOUBLE_QUOTED = re.compile(r'"((?:[^"\\\n]|\\.)*)"')


def _translate(text, lang):
    """Translate one phrase; surrounding whitespace is kept as it was."""
    table = MESSAGES.get(lang)
    if not table:
        return text
    stripped = text.strip()
    if not stripped:
        return text
    if stripped in table:
        return text.replace(stripped, table[stripped], 1)
    for regex, replacement in PATTERNS.get(lang, ()):
        if regex.match(stripped):
            return text.replace(stripped, regex.sub(replacement, stripped, count=1), 1)
    return text


def localize_html(markup, lang):
    if lang not in LANGUAGE_HTML:
        return markup
    markup = TEXT_NODE.sub(lambda m: '>' + _translate(m.group(1), lang) + '<', markup)
    markup = ATTRIBUTE.sub(
        lambda m: '%s="%s"' % (m.group(1), _translate(m.group(2), lang)), markup)
    return markup


def localize_js(source, lang):
    if lang not in LANGUAGE_HTML:
        return source

    def replace(match, quote):
        body = match.group(1)
        text = localize_html(body, lang) if '<' in body else body
        return quote + _translate(text, lang) + quote

    source = SINGLE_QUOTED.sub(lambda m: replace(m, "'"), source)
    return DOUBLE_QUOTED.sub(lambda m: replace(m, '"'), source)


def localize_document(markup, lang):
    """Translate a whole page, leaving styles and script logic untouched."""
    if lang not in LANGUAGE_HTML or lang == 'en':
        return markup
    styles, scripts = [], []

    def stash_style(match):
        styles.append(match.group(0))
        return '\x00style%d\x00' % (len(styles) - 1)

    def stash_script(match):
        body = match.group(2)
        if body.lstrip().startswith('{'):
            # Plain data (window.QSC_FINALITY): never treat it as messages.
            scripts.append(match.group(0))
        else:
            scripts.append(match.group(1) + localize_js(body, lang) + match.group(3))
        return '\x00script%d\x00' % (len(scripts) - 1)

    markup = STYLE_BLOCK.sub(stash_style, markup)
    markup = SCRIPT_BLOCK.sub(stash_script, markup)
    markup = localize_html(markup, lang)

    def restore(match):
        kind, index = match.group(1), int(match.group(2))
        return (styles if kind == 'style' else scripts)[index]

    return re.sub(r'\x00(style|script)(\d+)\x00', restore, markup)
