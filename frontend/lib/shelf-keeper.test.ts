import assert from "node:assert/strict";
import { test } from "node:test";
import { shelfKeeper, shelfOwner } from "./shelf-keeper.ts";

const MINUTE = 60_000;

/** A keeper with a clock, a tab and a server that answers when told to. */
function stage(every = MINUTE) {
  let at = 1_000_000;
  let shown = true;
  const timers = new Set<{ at: number; act: () => void }>();
  const calls: { answer: (v: string) => Promise<void>; fail: () => Promise<void> }[] = [];
  const settle = () => new Promise<void>((done) => setImmediate(done));
  const keeper = shelfKeeper<string>({
    every,
    now: () => at,
    visible: () => shown,
    later: (act, ms) => {
      const t = { at: at + ms, act };
      timers.add(t);
      return () => void timers.delete(t);
    },
    read: () =>
      new Promise((resolve, reject) =>
        calls.push({
          answer: (v) => (resolve(v), settle()),
          fail: () => (reject(new Error("no")), settle()),
        })
      ),
  });
  const pass = (ms: number) => {
    const end = at + ms;
    for (;;) {
      const next = [...timers].filter((t) => t.at <= end).sort((a, b) => a.at - b.at)[0];
      if (!next) break;
      timers.delete(next);
      at = next.at;
      next.act();
    }
    at = end;
  };
  return { keeper, calls, pass, timers, tab: (on: boolean) => ((shown = on), on && keeper.look()), at: () => at };
}

test("nothing is read until a page needs the list", () => {
  const s = stage();
  s.pass(5 * MINUTE);
  assert.equal(s.calls.length, 0);
  s.keeper.need();
  assert.equal(s.calls.length, 1);
});

test("another page has the numbers at once and does not ask again within a minute", async () => {
  const s = stage();
  const leave = s.keeper.need();
  await s.calls[0].answer("a");
  s.pass(20_000);
  leave();
  s.keeper.need();
  assert.equal(s.keeper.state().data, "a");
  assert.equal(s.calls.length, 1);
  s.pass(39_999);
  assert.equal(s.calls.length, 1);
  s.pass(1);
  assert.equal(s.calls.length, 2, "a minute after the last read, not after the page opened");
});

test("a page opened while the first read is on its way waits for that one", async () => {
  const s = stage();
  s.keeper.need()();
  s.keeper.need();
  assert.equal(s.calls.length, 1);
  await s.calls[0].answer("a");
  assert.equal(s.keeper.state().data, "a");
});

test("while no page needs it, nothing is read; back after a minute the old numbers are there and are read again", async () => {
  const s = stage();
  const leave = s.keeper.need();
  await s.calls[0].answer("a");
  leave();
  s.pass(10 * MINUTE);
  s.tab(false);
  s.tab(true);
  assert.equal(s.calls.length, 1);
  assert.equal(s.timers.size, 0);
  s.keeper.need();
  assert.equal(s.keeper.state().data, "a");
  assert.equal(s.calls.length, 2);
});

test("read every minute in sight, not in a hidden tab, and at once when the tab is back", () => {
  const s = stage();
  s.keeper.need();
  s.pass(3 * MINUTE);
  assert.equal(s.calls.length, 4);
  s.tab(false);
  s.pass(60 * MINUTE);
  assert.equal(s.calls.length, 4);
  s.tab(true);
  assert.equal(s.calls.length, 5);
  s.tab(false);
  s.pass(5000);
  s.tab(true);
  assert.equal(s.calls.length, 5, "it is not a minute old");
  s.pass(MINUTE);
  assert.equal(s.calls.length, 6, "and the minutes go on");
});

test("a read that fails keeps the numbers and their time", async () => {
  const s = stage();
  s.keeper.need();
  await s.calls[0].answer("a");
  const read = s.keeper.state().loadedAt;
  s.pass(MINUTE);
  await s.calls[1].fail();
  assert.deepEqual(s.keeper.state(), { data: "a", failed: true, loadedAt: read });
  s.pass(MINUTE);
  await s.calls[2].answer("b");
  assert.deepEqual(s.keeper.state(), { data: "b", failed: false, loadedAt: s.at() });
});

test("a page opened after a read that failed asks again", async () => {
  const s = stage();
  const leave = s.keeper.need();
  await s.calls[0].fail();
  leave();
  s.keeper.need();
  assert.equal(s.calls.length, 2);
});

test("an older answer that comes late is dropped", async () => {
  const s = stage();
  s.keeper.need();
  void s.keeper.reload();
  await s.calls[1].answer("new");
  await s.calls[0].answer("old");
  assert.equal(s.keeper.state().data, "new");
});

test("reload answers with the list, or with null when it failed", async () => {
  const s = stage();
  const good = s.keeper.reload();
  await s.calls[0].answer("a");
  assert.equal(await good, "a");
  const bad = s.keeper.reload();
  await s.calls[1].fail();
  assert.equal(await bad, null);
});

test("a stopped keeper holds nothing, reads nothing and answers nobody", async () => {
  const s = stage();
  let heard = 0;
  s.keeper.subscribe(() => heard++);
  s.keeper.need();
  await s.calls[0].answer("a");
  const asked = s.keeper.reload();
  s.keeper.stop();
  assert.equal(s.keeper.state().data, null);
  await s.calls[1].answer("late");
  assert.equal(await asked, null);
  assert.equal(s.keeper.state().data, null);
  assert.equal(heard, 1);
  s.pass(5 * MINUTE);
  await s.keeper.reload();
  assert.equal(s.calls.length, 2);
});

test("nobody logged in, or not approved: nothing is read", async () => {
  const keeper = shelfKeeper<string>({ read: null, every: MINUTE });
  keeper.need();
  assert.equal(await keeper.reload(), null);
});

test("the numbers belong to one account with its rights", () => {
  const a = { sub: "a", groups: ["field_team", "datagent"] };
  assert.equal(shelfOwner(a, true), shelfOwner({ ...a, groups: ["datagent", "field_team"] }, true));
  assert.notEqual(shelfOwner(a, true), shelfOwner({ ...a, sub: "b" }, true));
  assert.notEqual(shelfOwner(a, true), shelfOwner({ ...a, groups: ["datagent"] }, true), "a viewer must not keep what the team saw");
  assert.equal(shelfOwner(a, false), null);
  assert.equal(shelfOwner(null, false), null);
});

test("what is out of date is read again at once for an open page, and on opening for the next one", async () => {
  const s = stage();
  s.keeper.stale(); // nobody needs it yet
  assert.equal(s.calls.length, 0);
  const leave = s.keeper.need();
  await s.calls[0].answer("a");
  s.keeper.stale();
  assert.equal(s.calls.length, 2);
  assert.equal(s.keeper.state().data, "a"); // on show until the new answer is in
  await s.calls[1].answer("b");
  leave();
  s.keeper.stale();
  assert.equal(s.calls.length, 2);
  s.keeper.need();
  assert.equal(s.calls.length, 3);
});

test("a tab out of sight reads what is out of date when it is looked at again", async () => {
  const s = stage();
  s.keeper.need();
  await s.calls[0].answer("a");
  s.tab(false);
  s.keeper.stale();
  assert.equal(s.calls.length, 1);
  s.tab(true);
  assert.equal(s.calls.length, 2);
});

test("after a failed read the parts of a page ask for it once, not each for itself", async () => {
  const s = stage();
  const leave = s.keeper.need();
  await s.calls[0].fail();
  leave();
  for (let i = 0; i < 5; i++) s.keeper.need();
  assert.equal(s.calls.length, 2);
  await s.calls[1].fail();
  s.keeper.need(); // the next page asks again
  assert.equal(s.calls.length, 3);
});

test("what is good for half an hour is asked for again after a minute when it could not be read", async () => {
  const s = stage(30 * MINUTE);
  s.keeper.need();
  await s.calls[0].fail();
  s.pass(MINUTE);
  assert.equal(s.calls.length, 2);
  await s.calls[1].answer("a");
  s.pass(29 * MINUTE);
  assert.equal(s.calls.length, 2);
  s.pass(MINUTE);
  assert.equal(s.calls.length, 3);
});
