import { test } from "node:test";
import assert from "node:assert/strict";
import { renderOrder } from "../src/orders.js";

test("renders an order", () => {
  assert.equal(renderOrder({ item: "book", quantity: 2 }), "2 × book");
});
