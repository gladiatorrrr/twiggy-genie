import { useParams } from "react-router";

import { BackButton } from "../components/BackButton";
import { OrderCard } from "../components/Cards";
import { TopBar } from "../components/TopBar";

/** One order's live tracking, on its own page. The server only shows the signed-in user's orders. */
export function OrderPage() {
  const { orderId = "" } = useParams();
  return (
    <div className="app">
      <TopBar />
      <main className="page" aria-label="Order tracking page">
        <BackButton to="/orders" />
        <OrderCard
          key={orderId}
          showLink={false}
          placed={{ order_id: orderId, status: "PLACED", total: 0, eta_minutes: null, restaurant_name: null }}
        />
      </main>
    </div>
  );
}
