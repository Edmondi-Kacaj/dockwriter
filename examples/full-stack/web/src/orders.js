export function renderOrder(order) {
  return `${order.quantity} × ${order.item}`;
}

if (typeof document !== "undefined") {
  const list = document.getElementById("orders");
  const orders = await (await fetch("/api/orders")).json();
  list.innerHTML = orders.map((o) => `<li>${renderOrder(o)}</li>`).join("");
}
