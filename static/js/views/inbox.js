/**
 * 保单收件箱视图（v1.11）。
 *
 * 流程：NAS 文件夹里丢 PDF → 后台扫描 / 点「立即扫描」→ 这里列出待确认条目 →
 * 选中一条：左边预览原 PDF，右边是**预填好**的新增保单表单 → 核对后「保存并建档」，
 * 保单创建的同时把这份 PDF 挂成它的附件。
 *
 * 设计要点：
 * - 识别结果只是**建议值**，表单字段都可改；没识别出来也能手动填；
 * - 收件箱里的原文件不移动、不删除（点「移除记录」只删收件箱里的这一条记录）；
 * - 表单复用 `components/policyForm.js`，字段校验与「新增保单」完全一致。
 */

import * as api from '../api.js';
import * as store from '../store.js';
import { escapeHtml, fmtFileSize, fmtInt } from '../format.js';
import { createPolicyForm } from '../components/policyForm.js';

const SOURCE_LABEL = { text: '文字层', ocr: '图片识别', none: '未识别出文字' };
const STATUS_LABEL = { pending: '待确认', imported: '已建档', ignored: '已忽略', failed: '无法解析' };

/** 视图状态（模块级：重进页面会重建）。 */
let state = null;

/**
 * ISO 时间 → `YYYY-MM-DD HH:MM`。
 * @param {string|null|undefined} value
 * @returns {string}
 */
function dateTimeText(value) {
  if (!value) return '—';
  return String(value).replace('T', ' ').slice(0, 16);
}

/**
 * 把识别结果变成表单初始值：把识别出的姓名匹配到家庭成员 id。
 * @param {object} item
 * @returns {object}
 */
function buildDraft(item) {
  const extracted = item.extracted || {};
  const draft = { ...extracted };
  const findMember = (name) => state.members.find((m) => m.name === name);

  const holder = (extracted.policyholderName && findMember(extracted.policyholderName)) || state.members[0];
  const insured = (extracted.insuredName && findMember(extracted.insuredName)) || holder;
  if (holder) draft.policyholderId = holder.id;
  if (insured) {
    draft.insuredIds = [insured.id];
    draft.primaryInsuredId = insured.id;
  }
  // 这几个是「识别辅助字段」，不是表单字段
  delete draft.policyholderName;
  delete draft.insuredName;
  delete draft.policyNo;
  // 没识别出缴费方式时给最常见的「年缴」（表单自身默认项是月缴，填保单时往往要改）
  if (!draft.paymentFrequency) draft.paymentFrequency = '年缴';
  return draft;
}

/**
 * 左侧列表 HTML。
 * @returns {string}
 */
function listHtml() {
  const items = state.items.filter((item) => state.filter === 'all' || item.status === 'pending');
  if (!items.length) {
    return `<div class="inbox-empty">
      ${state.filter === 'pending' ? '没有待确认的保单。' : '收件箱是空的。'}
      <span>把保单 PDF 放进 NAS 的「我的保单」文件夹，稍等片刻或点右上角「立即扫描」。</span>
    </div>`;
  }
  return items
    .map((item) => {
      const product = (item.extracted && item.extracted.productName) || '';
      const active = item.id === state.selectedId ? ' active' : '';
      return `<button class="inbox-item${active}" type="button" data-id="${escapeHtml(item.id)}">
        <span class="inbox-item-name" title="${escapeHtml(item.fileName)}">${escapeHtml(item.fileName)}</span>
        <span class="inbox-item-meta">
          <span class="inbox-chip chip-${escapeHtml(item.status)}">${escapeHtml(STATUS_LABEL[item.status] || item.status)}</span>
          ${product ? `<span class="inbox-item-product">${escapeHtml(product)}</span>` : `<span class="inbox-item-product muted">${escapeHtml(SOURCE_LABEL[item.sourceKind] || item.sourceKind)}</span>`}
        </span>
      </button>`;
    })
    .join('');
}

/**
 * 右侧详情 HTML（不含表单，表单在挂载时插入）。
 * @param {object} item
 * @returns {string}
 */
function detailHeadHtml(item) {
  const extractedCount = Object.keys(item.extracted || {}).length;
  const body =
    item.status === 'pending'
      ? extractedCount === 0
        ? `<div class="inbox-banner inbox-banner-warn">这份 PDF 没识别出可用字段（可能是扫描件、加密文件或版式特殊）。请对着左边原文手动填写。</div>`
        : ''
      : item.status === 'imported'
        ? `<div class="inbox-banner inbox-banner-ok">这条 PDF 已经建档，并挂成了该保单的附件。</div>`
        : item.status === 'ignored'
          ? `<div class="inbox-banner">已忽略。<button class="btn small ghost" type="button" data-action="restore" data-id="${escapeHtml(item.id)}">恢复为待确认</button></div>`
          : `<div class="inbox-banner inbox-banner-warn">这份文件无法自动解析${item.error ? `：${escapeHtml(item.error)}` : ''}。可以移除记录，或到「保单列表」手动新增。</div>`;

  return `
    <div class="inbox-detail-head">
      <div>
        <h3>${escapeHtml(item.fileName)}</h3>
        <p class="inbox-meta">
          ${escapeHtml(SOURCE_LABEL[item.sourceKind] || item.sourceKind)}
          · ${escapeHtml(fmtFileSize(item.fileSize))}
          · 已识别 ${fmtInt(extractedCount)} 项
          · 入队 ${escapeHtml(dateTimeText(item.createdAt))}
        </p>
      </div>
      <div class="inbox-detail-actions">
        ${item.status === 'pending' ? `<button class="btn small ghost" type="button" data-action="ignore" data-id="${escapeHtml(item.id)}">忽略</button>` : ''}
        <button class="btn small danger" type="button" data-action="remove" data-id="${escapeHtml(item.id)}">移除记录</button>
      </div>
    </div>
    ${body}
    <div class="inbox-split">
      <div class="inbox-preview">
        <div class="inbox-preview-bar">
          <button class="btn small ghost" type="button" data-action="prev-page" data-id="${escapeHtml(item.id)}"${state.page <= 0 ? ' disabled' : ''}>上一页</button>
          <span class="inbox-page-info">${state.page + 1} / ${state.pageCount}</span>
          <button class="btn small ghost" type="button" data-action="next-page" data-id="${escapeHtml(item.id)}"${state.page >= state.pageCount - 1 ? ' disabled' : ''}>下一页</button>
          <a class="inbox-open" href="${escapeHtml(api.inboxFileUrl(item.id))}" target="_blank" rel="noopener">打开原 PDF</a>
        </div>
        <img class="inbox-page-img" src="${escapeHtml(api.inboxPageUrl(item.id, state.page))}" alt="保单第 ${state.page + 1} 页预览">
      </div>
      <div class="inbox-form" id="inbox-form-slot"></div>
    </div>
    <details class="inbox-raw">
      <summary>识别原文（${fmtInt((item.rawText || '').length)} 字）——对照着改，比盲填快</summary>
      <pre>${escapeHtml(item.rawText || '（未识别出文字）')}</pre>
    </details>
  `;
}

/**
 * 刷新预览区页码显示与翻页按钮状态。
 */
function updatePager() {
  if (!state || !state.container) return;
  const info = state.container.querySelector('.inbox-page-info');
  if (info) info.textContent = `${state.page + 1} / ${state.pageCount}`;
  const prev = state.container.querySelector('[data-action="prev-page"]');
  const next = state.container.querySelector('[data-action="next-page"]');
  if (prev) prev.disabled = state.page <= 0;
  if (next) next.disabled = state.page >= state.pageCount - 1;
}

/**
 * 异步取当前条目的页数（列表接口不带页数，避免每次列列表都开 PDF）。
 */
async function loadMeta() {
  const id = state.selectedId;
  if (!id || state.metaFor === id) return;
  state.metaFor = id;
  try {
    const info = await api.getInboxItemMeta(id);
    if (state.selectedId === id) {
      state.pageCount = Math.max(1, Number(info.pageCount) || 1);
      if (state.page > state.pageCount - 1) state.page = state.pageCount - 1;
      updatePager();
    }
  } catch (error) {
    /* 取不到页数就按 1 页显示，不影响建档 */
  }
}

/**
 * 切换到相邻页。
 * @param {number} delta
 */
function gotoPage(delta) {
  const next = Math.min(Math.max(0, state.page + delta), state.pageCount - 1);
  if (next === state.page) return;
  state.page = next;
  const img = state.container.querySelector('.inbox-page-img');
  if (img) img.src = api.inboxPageUrl(state.selectedId, state.page);
  updatePager();
}

/**
 * 渲染右侧详情并挂载表单。
 */
function paintDetail() {
  const element = state.container.querySelector('#inbox-detail');
  if (!element) return;
  const item = state.items.find((i) => i.id === state.selectedId);
  if (!item) {
    element.innerHTML = `<div class="inbox-empty">左边选一条记录查看。</div>`;
    state.form = null;
    return;
  }

  element.innerHTML = detailHeadHtml(item);
  const slot = element.querySelector('#inbox-form-slot');
  state.form = null;

  if (item.status !== 'pending') {
    slot.innerHTML = '';
    return;
  }
  if (!state.members.length) {
    slot.innerHTML = `<div class="inbox-banner">还没有家庭成员，请先到「家庭成员」页添加，再回来建档。</div>`;
    return;
  }

  const draft = buildDraft(item);
  const form = createPolicyForm(state.enums, state.members, draft, {});
  state.form = form;

  const footer = document.createElement('div');
  footer.className = 'inbox-save';
  footer.innerHTML = `
    <span class="inbox-save-hint">以上是自动识别的候选值，<strong>请对照左侧 PDF 核对</strong>后再保存。</span>
    <button class="btn primary" type="button" data-action="save">保存并建档</button>
  `;
  slot.append(form.element, footer);
}

/**
 * 渲染左右两栏。
 */
function paint() {
  const meta = state.meta || {};
  const pending = meta.pendingCount || 0;
  const shell = `
    <div class="view-header">
      <div>
        <h1 class="view-title">保单收件箱</h1>
        <p class="view-sub">把保单 PDF 放进 NAS 的「我的保单」文件夹，系统会自动识别，这里核对后保存即建档。</p>
      </div>
      <div class="inbox-head-actions">
        <div class="inbox-tabs">
          <button class="inbox-tab${state.filter === 'pending' ? ' active' : ''}" type="button" data-filter="pending">待确认 ${fmtInt(pending)}</button>
          <button class="inbox-tab${state.filter === 'all' ? ' active' : ''}" type="button" data-filter="all">全部 ${fmtInt((state.items || []).length)}</button>
        </div>
        <button class="btn" type="button" data-action="scan">立即扫描</button>
      </div>
    </div>
    ${meta.inboxExists === false ? `<div class="inbox-banner inbox-banner-warn">找不到收件箱目录 <code>${escapeHtml(meta.inboxDir || '')}</code>。请确认 docker-compose 里已经把「我的保单」文件夹挂到容器内的 <code>/app/inbox</code> 并重启容器。</div>` : ''}
    <div class="inbox-layout">
      <aside class="inbox-list" id="inbox-list">${listHtml()}</aside>
      <section class="inbox-detail" id="inbox-detail"></section>
    </div>
  `;
  state.container.innerHTML = shell;
  paintDetail();
}

/**
 * 拉列表（可选择先扫一遍）。
 * @param {boolean} scanFirst
 */
async function reload(scanFirst = false) {
  if (scanFirst) {
    try {
      state.meta = await api.scanInbox();
    } catch (error) {
      store.notify(error.message, 'error');
    }
  }
  const data = await api.getInboxItems();
  state.meta = data;
  state.items = data.items || [];

  const visible = state.items.filter((i) => state.filter === 'all' || i.status === 'pending');
  if (!visible.some((i) => i.id === state.selectedId)) {
    state.selectedId = visible.length ? visible[0].id : null;
    state.page = 0;
    state.pageCount = 1;
    state.metaFor = null;
  }
  paint();
  loadMeta();
}

/**
 * 绑定事件（只绑一次，全部走事件委托）。
 * @param {HTMLElement} container
 */
function bind(container) {
  container.addEventListener('click', async (event) => {
    const tab = event.target.closest('[data-filter]');
    if (tab) {
      state.filter = tab.dataset.filter;
      await reload(false);
      return;
    }

    const itemButton = event.target.closest('.inbox-item');
    if (itemButton) {
      state.selectedId = itemButton.dataset.id;
      state.page = 0;
      state.pageCount = 1;
      state.metaFor = null;
      state.container.querySelectorAll('.inbox-item').forEach((el) => {
        el.classList.toggle('active', el.dataset.id === state.selectedId);
      });
      paintDetail();
      loadMeta();
      return;
    }

    const pager = event.target.closest('[data-action="prev-page"], [data-action="next-page"]');
    if (pager) {
      gotoPage(pager.dataset.action === 'prev-page' ? -1 : 1);
      return;
    }

    const action = event.target.closest('[data-action]');
    if (!action) return;
    const id = action.dataset.id;

    if (action.dataset.action === 'scan') {
      action.disabled = true;
      action.textContent = '扫描中…';
      try {
        const summary = await api.scanInbox();
        await reload(false);
        if (summary.added > 0) {
          store.notify(`新识别 ${summary.added} 份保单`, 'success');
        } else if (!summary.exists) {
          store.notify('收件箱目录不存在，请检查挂载', 'error');
        } else {
          store.notify('没有发现新文件', 'info');
        }
      } catch (error) {
        store.notify(error.message, 'error');
        await reload(false);
      }
      return;
    }

    try {
      if (action.dataset.action === 'ignore') {
        await api.ignoreInboxItem(id);
        await reload(false);
      } else if (action.dataset.action === 'restore') {
        await api.restoreInboxItem(id);
        await reload(false);
      } else if (action.dataset.action === 'remove') {
        if (!window.confirm('从收件箱列表移除这条记录？\n（NAS 文件夹里的 PDF 不会被删除）')) return;
        await api.deleteInboxItem(id);
        await reload(false);
      } else if (action.dataset.action === 'save') {
        if (!state.form) return;
        const result = state.form.collect();
        if (!result.ok) return;
        action.disabled = true;
        action.textContent = '保存中…';
        await api.importInboxItem(id, result.payload);
        store.notify('已建档，PDF 已挂为附件', 'success');
        state.selectedId = null;
        await reload(false);
      }
    } catch (error) {
      store.notify(error.message, 'error');
      await reload(false);
    }
  });
}

/**
 * 视图入口：每次进入都重新扫描 / 拉取。
 * @param {HTMLElement} container
 */
export async function render(container) {
  state = {
    container,
    items: [],
    selectedId: null,
    meta: null,
    filter: 'pending',
    enums: null,
    members: [],
    form: null,
    page: 0,
    pageCount: 1,
    metaFor: null,
  };
  if (!container.dataset.inboxBound) {
    bind(container);
    container.dataset.inboxBound = '1';
  }
  container.innerHTML = `<div class="inbox-loading">正在扫描收件箱…<span>首次识别扫描件需要几秒钟</span></div>`;
  try {
    const [enums, members] = await Promise.all([store.ensureEnums(), api.getMembers()]);
    state.enums = enums;
    state.members = members || [];
    await reload(true);
  } catch (error) {
    container.innerHTML = `<div class="report-error"><p>收件箱加载失败：${escapeHtml(error.message)}</p></div>`;
  }
}
