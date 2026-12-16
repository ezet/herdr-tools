import assert from 'node:assert/strict';
import {test} from 'node:test';
import {describe, groups, elapsed} from './agent-rail/rows.js';

const agent = {app:'claude-code',title:'✳  Add a widget',space_name:'widgets',status:'idle',since:1000};
test('pins first, then workspace order, including split panes', () => {
  const list = [{space:'x',address:'a'},{space:'y',address:'b'},{space:'x',address:'c'},{space:'y',address:'d',pinned:true}];
  assert.deepEqual(groups(list).map(g => g.map(a => a.address)), [['d'],['a','c'],['b']]);
});
test('compact display omits repeated repo and Claude prefix', () => {
  const info = {repo:'widgets', model:'Claude Opus 5.5 (1M context)',effort:'medium',used:52400,max:1000000};
  const row = describe(agent, {}, info, 121000);
  assert.equal(row.title,'Add a widget');
  assert.equal(row.meta,'Opus 5.5 med  ·  52k');
  assert.match(row.detail,/52k \/ 1M/);
  assert.equal(row.clock,'2m');
  assert.equal(elapsed(null,121000),'');
});
test('only blocked rows show a question; program survives missing metrics', () => {
  const term = {report:{msg:'answer: Which\nlayout?'}};
  assert.equal(describe(agent,term,{},1).message,'');
  const row = describe({...agent,app:'codex',status:'blocked'},term,{},1);
  assert.equal(row.message,'Which layout?');
  assert.equal(row.meta,'codex');
});
test('an interrupted question is visible only while idle, never over a new dialog', () => {
  const info = {interrupted:'Blue or green?'};
  assert.equal(describe(agent,{},info,1).message,'Interrupted: Blue or green?');
  assert.equal(describe({...agent,status:'working'},{},info,1).message,'');
  assert.equal(describe({...agent,status:'blocked'},{report:{msg:'New?'}},info,1).message,'New?');
});
test('proxy models, worktrees and pins', () => {
  const row = describe({...agent,pinned:true},{},{model:'gpt-6.3-astra',effort:'high',repo:'api'},10);
  assert.equal(row.meta,'widgets  ·  api  ·  Astra 6.3 high');
});
