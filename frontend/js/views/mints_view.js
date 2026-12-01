const BGMintsView = {
  props: ["refreshKey"],
  data() {
    return { rows: [], error: '', filter: '' };
  },
  computed: {
    filtered() {
      if (!this.filter) return this.rows;
      const f = this.filter.toLowerCase();
      return this.rows.filter(r => JSON.stringify(r).toLowerCase().includes(f));
    },
    officialCount() { return this.rows.filter(r => r.voucher_kind === 'official' && r.status === 'active').length; },
    shadowCount() { return this.rows.filter(r => r.voucher_kind === 'shadow').length; },
  },
  template: `
    <section class="panel bridge-panel">
      <header class="panel-head">
        <h2>铸造凭证 · 铸造凭证页</h2>
        <p class="hint">正式证须先封存见证；赎回册只认本意图 active 正式铸证，影子证不得入账（赎回落绑证硬闸）。</p>
        <input class="filter" v-model="filter" placeholder="筛选关键字…" />
      </header>

      <details class="help-block">
        <summary>守卫台说明 · 铸造凭证页</summary>
        <p>正式铸造凭证须先封存见证；未封存只能落影子凭证草案。赎回过账跨文件核对本页凭证口径。</p>
        <ul>
          <li>域：其它垂类行业 / web3 跨链桥资产铸赎</li>
          <li>official+active 才具备赎回入账资格</li>
          <li>shadow 仅草案，绑定它回写赎回册将被整笔拒写</li>
        </ul>
      </details>

      <div class="stat-grid">
        <div class="stat"><span>active 正式凭证</span><b>{{ officialCount }}</b></div>
        <div class="stat"><span>影子凭证</span><b>{{ shadowCount }}</b></div>
      </div>
      <p v-if="error" class="err">{{ error }}</p>

      <div class="table-wrap">
        <table class="data-table" v-if="filtered.length">
          <thead>
            <tr>
              <th>ID</th><th>凭证号</th><th>意图</th><th>见证</th><th>证种</th>
              <th>状态</th><th>目标链</th><th>金额</th><th>赎回资格</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in filtered" :key="r.id">
              <td>{{ r.id }}</td>
              <td class="mono">{{ r.voucher_code }}</td>
              <td class="mono">{{ r.intent_code || ('#' + r.intent_id) }}</td>
              <td>#{{ r.attestation_id ?? '—' }}</td>
              <td>
                <span class="badge" :class="r.voucher_kind === 'official' ? 'badge-ok' : 'badge-shadow'">
                  {{ r.voucher_kind === 'official' ? '正式' : (r.voucher_kind === 'shadow' ? '影子' : r.voucher_kind) }}
                </span>
              </td>
              <td>
                <span class="badge" :class="r.status === 'active' ? 'badge-ok' : 'badge-bad'">{{ r.status }}</span>
              </td>
              <td>#{{ r.dst_chain_id }}</td>
              <td class="mono">{{ r.minted_amount }}</td>
              <td>
                <span v-if="r.voucher_kind === 'official' && r.status === 'active'" class="badge badge-ok">可绑赎回</span>
                <span v-else class="badge badge-bad">禁止赎入账</span>
              </td>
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
    async reload() {
      try {
        this.rows = await BridgeAPI.list_mints();
        this.error = '';
      } catch (e) { this.error = e.message; }
    },
  },
};
