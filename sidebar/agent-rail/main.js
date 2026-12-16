import { View, div, svg } from 'gpui-kit';
import { h_flex, v_flex, ScrollHandle } from 'gpui-base';
import { agents, appHome, checking, exec, layout, run, setAgentOrder, shared, terminals, theme } from 'herdr';
import { describe, groups } from './rows.js';

function dot(color, size = 7) {
  return div().size(size).flex_none().rounded_full().bg(color);
}
function state(t, status) {
  if (status === 'working') return svg('mods/workspace-chrome/spinner.svg').size(12).text_color(t.working).spin(900);
  if (status === 'blocked') return div().font_semibold().text_size(14).text_color(t.blocked).child('!');
  if (status === 'done') return dot(t.done, 8);
  return div().size(8).rounded_full().border(1.5).border_color(t.idle || t.dim);
}
function color(t, palette, id) {
  const key = palette[id];
  return /^#[a-f0-9]{6}$/i.test(key || '') ? key : t[key] || t.accent;
}

export default class AgentRail extends View {
  init(_, cx) {
    this.scroll = ScrollHandle.new();
    this.metrics = {};
    this.activeIndex = -1;
    if (checking()) return;
    cx.timer.every(5000, cx => { this.poll(cx); cx.notify(); });
    cx.timer.after(250, cx => this.poll(cx));
  }

  poll(cx) {
    if (this.busy) return;
    const local = agents().filter(a => a.app === 'claude-code' && /^t[a-z0-9]+$/.test(a.address));
    if (!local.length) { this.metrics = {}; this.error = ''; return; }
    this.busy = true;
    cx.spawn(async cx => {
      try {
        const file = `${appHome()}/mods/agent-rail/metrics.py`;
        const r = await exec('python3', ['-I', file, ...local.map(a => a.address)], {timeout:10000});
        if (r.code) throw Error(r.stderr || 'Metrics unavailable');
        this.metrics = JSON.parse(r.stdout);
        this.error = '';
      } catch (error) {
        this.error = String(error);
        this.metrics = {};
      } finally { this.busy = false; cx.notify(); }
    });
  }

  row(a, term, t, narrow, hue, now) {
    const info = a.app === 'claude-code' ? this.metrics[a.address] || {} : {};
    const text = describe(a, term, info, now);
    const hot = !!text.message;
    const row = h_flex().id(`rail-${a.address}`).flex_none().min_w(0).items_center().rounded(6)
      .gap(narrow ? 2 : 6).py(5).px(narrow ? 2 : 7).cursor_pointer()
      .when(a.focused, el => el.bg(t.selected)).hover(s => s.bg(t.hover)).tooltip(text.detail)
      .on_click(() => run('agent.focus', {terminal:a.address}))
      .on_hover((over,cx) => { this.hovered = over ? a.address : null; cx.notify(); });
    const mark = h_flex().flex_none().w(13).justify_center().items_center().child(state(t, hot ? 'blocked' : a.status));
    if (narrow) return row.justify_center().child(dot(hue,5)).child(mark)
      .child(div().text_size(10).text_color(t.muted).child(String(a.tab_index)));
    const top = h_flex().min_w(0).items_center().gap(6).child(mark)
      .when(info.tasks > 0, el => el.child(dot('#f9e2af').tooltip(`${info.tasks} background task(s)`)))
      .child(div().flex_none().text_color(t.dim).text_size(11).child(String(a.tab_index)))
      .child(div().flex_1().min_w(0).truncate().text_size(13).text_color(t.foreground)
        .when(a.focused, el => el.font_semibold()).child(text.title))
      .when(this.hovered === a.address || a.pinned, el => el.child(
        h_flex().id(`pin-${a.address}`).size(16).items_center().justify_center().rounded(4)
          .hover(s => s.bg(t.selected)).tooltip(a.pinned ? 'Unpin' : 'Pin to top')
          .on_click((_,cx) => { cx.stop_propagation(); run('terminal.pin',{terminal:a.address,pinned:!a.pinned}); })
          .child(svg('mods/workspace-chrome/pin.svg').size(12).text_color(a.pinned ? t.accent : t.muted))));
    const detail = h_flex().min_w(0).pl(19).gap(6).items_center().text_size(11.5).text_color(t.muted)
      .child(div().flex_1().min_w(0).truncate().child(text.meta))
      .child(div().flex_none().text_color(hot ? t.blocked : t.dim).child(text.clock));
    const body = v_flex().flex_1().min_w(0).gap(2).child(top).child(detail);
    if (hot) body.child(div().pl(19).min_w(0).truncate().text_color(t.blocked).text_size(12).child(text.message));
    return row.child(body);
  }

  render(cx) {
    const t = theme(), list = agents(), now = Date.now();
    const narrow = (layout()?.children?.find(n => n.id === 'sidebar')?.size?.px ?? 340) < 160;
    const reports = new Map(terminals().map(term => [term.address,term]));
    const palette = shared('space.colors') || {};
    const ordered = groups(list);
    setAgentOrder(ordered.flat().map(a => a.address));
    const blocked = list.filter(a => describe(a, reports.get(a.address), this.metrics[a.address] || {}, now).message).length;
    const heading = h_flex().h(32).items_center().px(14).gap(7).text_size(12).text_color(t.muted)
      .child(div().font_medium().child('Agents')).child(div().text_color(t.dim).child(String(list.length)))
      .when(blocked > 0, el => el.child(div().text_color(t.blocked).child(`${blocked} waiting`)))
      .when(!!this.error, el => el.child(div().text_color(t.blocked).tooltip(this.error || '').child('Metrics offline')));
    const rows = [];
    this.activeIndex = -1;
    for (const members of ordered) {
      const first = members[0];
      const hue = color(t,palette,first.space);
      if (!narrow) rows.push(h_flex().id('rail-group-' + (first.pinned ? 'pins' : first.space))
        .h(23).flex_none().items_center().gap(7).px(8).text_size(11.5).text_color(t.muted)
        .child(dot(first.pinned ? t.accent : hue)).child(div().min_w(0).truncate().font_medium().child(first.pinned ? 'Pinned' : first.space_name))
        .child(div().text_color(t.dim).child(String(members.length))));
      for (const a of members) {
        if (a.focused) this.activeIndex = rows.length;
        rows.push(this.row(a,reports.get(a.address),t,narrow,color(t,palette,a.space),now));
      }
    }
    const active = list.find(a => a.focused)?.address;
    if (active !== this.active || this.narrow !== narrow) {
      this.active = active; this.narrow = narrow;
      if (active) cx.timer.after(20, cx => { if (this.activeIndex >= 0) this.scroll.scroll_to_item(this.activeIndex); cx.notify(); });
    }
    return v_flex().size_full().min_h(0).when(!narrow, el => el.child(heading))
      .when(!narrow && !list.length, el => el.child(div().px(14).text_color(t.dim).text_size(12).child('No active agents')))
      .child(v_flex().id('agent-rail-list').flex_1().min_h(0).px(narrow ? 0 : 7)
        .overflow_y_scrollbar().mode('hover').track_scroll(this.scroll).children(rows));
  }
}
