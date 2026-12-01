const BGChainsView = {
  props: ["refreshKey"],
  data() {
    return { rows: [], intents: [], mints: [], books: [], error: '', filter: '' };
  },
  computed: {
    filtered() {
      if (!this.filter) return this.rows;
      const f = this.filter.toLowerCase();
      return this.rows.filter(r => JSON.stringify(r).toLowerCase().includes(f));
    },
  },
  template: `
    <section class="panel bridge-panel">
      <header class="panel-head">
        <h2>公链台账 · 公链流水页</h2>
        <p class="hint">公链状态与铸赎流水：按源链归集锁定意图、目标链归集正式铸证，账实同链可核对。</p>
        <input class="filter" v-model="filter" placeholder="筛选关键字…" />
      </header>

      <details class="help-block">
        <summary>守卫台说明 · 公链流水页</summary>
        <p>公链流水只计正式口径：正式铸证为 official+active，赎回入账为 posted 且绑定正式铸证；影子草案不入流水。</p>
        <ul>
          <li>域：其它垂类行业 / web3 跨链桥资产铸赎</li>
          <li>active / paused / deprecated 链态</li>
          <li>账实漂移（赎回未绑正式证）在总览口径灯转红</li>
        </ul>
      </details>
      <p v-if="error" class="err">{{ error }}</p>

      <div class="table-wrap">
        <table class="data-table" v-if="filtered.length">
          <thead>
            <tr>
              <th>ID</th><th>链码</th><th>名称</th><th>原生币</th><th>终局块</th>
              <th>链状态</th><th>源链锁定数</th><th>目标链正式铸证</th><th>RPC</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in filtered" :key="r.id">
              <td>{{ r.id }}</td>
              <td class="mono">{{ r.chain_code }}</td>
              <td>{{ r.display_name }}</td>
              <td>{{ r.native_symbol }}</td>
              <td>{{ r.finality_blocks }}</td>
              <td>
                <span class="badge" :class="r.status === 'active' ? 'badge-ok' : (r.status === 'deprecated' ? 'badge-bad' : 'badge-warn')">
                  {{ r.status }}
                </span>
              </td>
              <td>{{ srcLockCount(r.id) }}</td>
              <td>{{ dstMintCount(r.id) }}</td>
              <td class="mono">{{ r.rpc_hint || '—' }}</td>
            </tr>
          </tbody>
        </table>
        <p v-else class="hint">暂无记录</p>
      </div>
    </section>
  `,
  async mounted() { await this.reload(); },
  watch: { refreshKey() { this.reload(); } },
  methods: {
    srcLockCount(chainId) {
      return this.intents.filter(i => i.src_chain_id === chainId).length;
    },
    dstMintCount(chainId) {
      // 流水只认 active 正式铸证
      return this.mints.filter(m => m.dst_chain_id === chainId && m.voucher_kind === 'official' && m.status === 'active').length;
    },
    async reload() {
      try {
        const [chains, intents, mints, books] = await Promise.all([
          BridgeAPI.list_chains(),
          BridgeAPI.list_intents(),
          BridgeAPI.list_mints(),
          BridgeAPI.list_redeems(),
        ]);
        this.rows = chains;
        this.intents = intents;
        this.mints = mints;
        this.books = books;
        this.error = '';
      } catch (e) { this.error = e.message; }
    },
  },
};
