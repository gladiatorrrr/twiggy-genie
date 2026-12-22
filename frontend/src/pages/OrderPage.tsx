import { Link, useParams } from "react-router";
import { ArrowLeft } from "lucide-react";

import { OrderCard } from "../components/Cards";
import { TopBar } from "../components/TopBar";

/** One order's live tracking, on its own page. The server only shows the signed-in user's orders. */
export function OrderPage() {
  const { orderId = "" } = useParams();
  return (
    <div className="app">
      <TopBar />
      <main className="page" aria-label="Order tracking page">
        <Link to="/chat" className="button ghost small back">
          <ArrowLeft size={16} aria-hidden="true" /> Back to chat
        </Link>
        <OrderCard
          key={orderId}
          showLink={false}
          placed={{ order_id: orderId, status: "PLACED", total: 0, eta_minutes: null, restaurant_name: null }}
        />
      </main>
    </div>
  );
}
