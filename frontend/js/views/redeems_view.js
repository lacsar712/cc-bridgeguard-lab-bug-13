const BGRedeemsView = {
  props: ["refreshKey"],
  data() {
    return {
      rows: [],
      mints: [],
      error: '',
      filter: '',
      bindingBookId: null,
      bindVoucherId: '',
      busy: false,
    };
  },
  computed: {
    officialMints() {
      return this.mints.filter(m => m.voucher_kind === 'official' && m.status === 'active');
    },
    filtered() {
      if (!this.filter) return this.rows;
      const f = this.filter.toLowerCase();
      return this.rows.filter(r => JSON.stringify(r).toLowerCase().includes(f));
    },
    postedCount() { return this.rows.filter(r => r.status === 'posted').length; },
    draftCount() { return this.rows.filter(r => r.status === 'draft').length; },
  },
  template: `
    <section class="panel bridge-panel">
      <header class="panel-head">
        <h2>赎回册 · 赎回过账页</h2>
        <p class="hint">赎账附铸证号：posted 行必须绑定本意图 active 正式铸证；无证赎只落 draft 影子草案，绑证后投影升正。</p>
        <input class="filter" v-model="filter" placeholder="筛选关键字…" />
      </header>

      <details class="help-block">
        <summary>守卫台说明 · 赎回过账页（赎回落绑证埋雷修复口径）</summary>
        <p>甲路径：无正式铸证仍赎回入账时整笔拒写，正式赎回行零增。乙路径：无证赎只落影子赎草案，补绑正式凭证后升正。</p>
        <ul>
          <li>域：其它垂类行业 / web3 跨链桥资产铸赎</li>
          <li>draft 影子草案不计入赎回入账，禁止赎册叠绿</li>
          <li>绑证升正把铸证号写回赎入账，禁止只改队列角标</li>
        </ul>
      </details>

      <div class="stat-grid">
        <div class="stat"><span>已入账 posted</span><b>{{ postedCount }}</b></div>
        <div class="stat"><span>影子草案 draft</span><b>{{ draftCount }}</b></div>
      </div>
      <p v-if="error" class="err">{{ error }}</p>

      <div class="table-wrap">
        <table class="data-table" v-if="filtered.length">
          <thead>
            <tr>
              <th>ID</th><th>册号</th><th>意图</th><th>铸证号</th><th>证种口径</th>
              <th>金额</th><th>状态</th><th>入账时间</th><th>绑证升正</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in filtered" :key="r.id">
              <td>{{ r.id }}</td>
              <td class="mono">{{ r.book_code }}</td>
              <td>#{{ r.intent_id }}</td>
              <td class="mono">{{ r.voucher_code || ('证#' + r.mint_voucher_id) }}</td>
              <td>
                <span class="badge" :class="r.voucher_kind === 'official' ? 'badge-ok' : 'badge-shadow'">
                  {{ r.voucher_kind === 'official' ? '正式凭证' : (r.voucher_kind || '未知证种') }}
                </span>
              </td>
              <td class="mono">{{ r.redeem_amount }}</td>
              <td>
                <span class="badge" :class="r.status === 'posted' ? 'badge-ok' : (r.status === 'void' ? 'badge-bad' : 'badge-draft')">
                  {{ r.status === 'posted' ? '已入账' : (r.status === 'draft' ? '影子草案' : r.status) }}
                </span>
              </td>
              <td class="mono">{{ r.posted_at ? new Date(r.posted_at * 1000).toLocaleString() : '—' }}</td>
              <td>
                <template v-if="r.status === 'draft'">
                  <button class="btn ghost btn-sm" type="button" @click="openBind(r)">补绑正式证</button>
                  <div v-if="bindingBookId === r.id" class="bind-box">
                    <select v-model="bindVoucherId">
                      <option value="">选择 active 正式凭证…</option>
                      <option v-for="m in officialMints" :key="m.id" :value="m.id">
                        {{ m.voucher_code }}（意图 #{{ m.intent_id }}）
                      </option>
                    </select>
                    <button class="btn btn-sm" type="button" :disabled="busy || !bindVoucherId" @click="confirmBind(r)">升正</button>
                    <button class="btn ghost btn-sm" type="button" @click="cancelBind">取消</button>
                  </div>
                </template>
                <span v-else class="muted">—</span>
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
        const [books, mints] = await Promise.all([
          BridgeAPI.list_redeems(),
          BridgeAPI.list_mints(),
        ]);
        this.rows = books;
        this.mints = mints;
        this.error = '';
      } catch (e) { this.error = e.message; }
    },
    openBind(row) {
      this.bindingBookId = row.id;
      this.bindVoucherId = '';
      this.error = '';
    },
    cancelBind() {
      this.bindingBookId = null;
      this.bindVoucherId = '';
    },
    async confirmBind(row) {
      if (!this.bindVoucherId) return;
      this.busy = true;
      try {
        await BridgeAPI.bind_redeem_voucher(row.id, Number(this.bindVoucherId));
        this.cancelBind();
        await this.reload();
      } catch (e) {
        this.error = e.message;
      } finally {
        this.busy = false;
      }
    },
  },
};
