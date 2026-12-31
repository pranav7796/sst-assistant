import test from "node:test";
import assert from "node:assert/strict";
import {calculate} from "./app/plan.mjs";
test("credit weighting, target gap and recovery",()=>{
  const a={rating:9,credits:3,score:80,held:12,attended:9};
  const b={rating:5,credits:1,score:50,held:10,attended:6};
  const plan=calculate([a,b],8.5);
  assert.equal(plan.average,8);
  assert.equal(plan.deficit,2);
  assert.deepEqual(plan.ranked.map(x=>x.recovery),[6,0]);
  assert.equal(calculate([a],7).deficit,0);
});
